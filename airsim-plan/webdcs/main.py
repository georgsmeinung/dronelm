from __future__ import annotations

import logging
import os
import sys
from pathlib import Path

try:
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).resolve().parents[2] / "config" / ".env")
except Exception:
    pass

# Desactivar logs de acceso HTTP repetitivos de uvicorn
logging.getLogger("uvicorn.access").disabled = True

# Agregar el directorio 'src' al path para poder importar airsim_plan
src_path = Path(__file__).resolve().parent.parent / "src"
if str(src_path) not in sys.path:
    sys.path.insert(0, str(src_path))

# pyrefly: ignore [missing-import]
from fastapi import FastAPI, HTTPException, BackgroundTasks
# pyrefly: ignore [missing-import]
from fastapi.middleware.cors import CORSMiddleware
# pyrefly: ignore [missing-import]
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from airsim_plan.missions import MissionPlanner, PlannerError, load_manifest
from airsim_plan.missions.manifest import MissionManifest, save_manifest
from airsim_plan.config import get_settings
from airsim_plan.bridge import LoopRunner, BridgeError

# Guardar los runners activos para poder detenerlos
active_runners: dict[str, LoopRunner] = {}

app = FastAPI(
    title="WebDCS - Ground Control Station Planner",
    description="Interfaz web para compilación y visualización de manifiestos de vuelo",
    version="1.0.0",
)

# Permitir CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

class CompileRequest(BaseModel):
    instruction: str

class SaveRequest(BaseModel):
    manifest: dict

@app.post("/api/compile")
async def compile_instruction(req: CompileRequest):
    if not req.instruction.strip():
        raise HTTPException(status_code=400, detail="La instrucción no puede estar vacía")
    
    planner = MissionPlanner()
    try:
        manifest = planner.compile(req.instruction)
        return manifest.model_dump()
    except PlannerError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Error inesperado del planificador: {exc}")

@app.post("/api/save")
async def save_manifest_endpoint(req: SaveRequest):
    planner = MissionPlanner()
    try:
        manifest = MissionManifest.from_dict(req.manifest)

        target_dir = planner.settings.mission_dir / "flightplans"
        target_dir.mkdir(parents=True, exist_ok=True)
        filename = f"{manifest.mission_id.lower()}.json"
        path = target_dir / filename
        
        save_manifest(manifest, path)
        return {
            "status": "success",
            "filename": filename,
            "path": str(path),
            "manifest": manifest.model_dump()
        }
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=f"Error de validación: {exc}")
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Error al guardar el manifiesto: {exc}")

@app.post("/api/launch")
async def launch_mission(req: SaveRequest, background_tasks: BackgroundTasks):
    settings = get_settings()
    planner = MissionPlanner()
    # Un solo dron: dos lazos a la vez se pisan las ordenes (2026-12-18, A_CITY_WITH_PLAN).
    running = _running_missions()
    if running:
        raise HTTPException(
            status_code=409,
            detail=f"Ya hay una misión en vuelo ({', '.join(running)}). Detenela antes de lanzar otra.",
        )
    try:
        manifest = MissionManifest.from_dict(req.manifest)

        # Guardar manifiesto antes de lanzar para persistencia
        target_dir = planner.settings.mission_dir / "flightplans"
        target_dir.mkdir(parents=True, exist_ok=True)
        filename = f"{manifest.mission_id.lower()}.json"
        path = target_dir / filename
        save_manifest(manifest, path)
        # Purgar cualquier señal de detención residual previa para esta misión
        os.environ.pop(f"STOP_MISSION_{manifest.mission_id}", None)

        loop_path = Path(__file__).resolve().parent.parent.parent / "airsim-loop" / "main.py"
        if not loop_path.exists():
            loop_path = None
        runner = LoopRunner(manifest, loop_path=loop_path)
        active_runners[manifest.mission_id] = runner

        # Lanzar la misión en segundo plano
        def run_loop():
            try:
                runner.run()
            except Exception as e:
                print(f"Error ejecutando LoopRunner: {e}")
            finally:
                if active_runners.get(manifest.mission_id) is runner:
                    active_runners.pop(manifest.mission_id, None)
                print(f"[WebDCS] Runner de misión {manifest.mission_id} liberado.")

        import threading
        thread = threading.Thread(target=run_loop, daemon=True)
        thread.start()

        return {
            "status": "success",
            "message": f"Misión {manifest.mission_id} lanzada con éxito.",
            "manifest": manifest.model_dump()
        }
    except BridgeError as exc:
        detail=(
            f"Error de conexión con AirSim: {exc}. "
            f"(Configuración: host={settings.airsim_host}, "
            f"port={settings.airsim_port}, "
            f"vehicle={settings.airsim_vehicle_name})"
        )
        print("Detail: ", detail)
        raise HTTPException(
            status_code=400,
            detail=detail
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=f"Error de validación: {exc}")
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Error al lanzar la misión: {exc}")


# ---------------------------------------------------------------------------
# Plan de ruta con el VLM antes del vuelo (airsim-loop/src/planning/route_planner.py)
# ---------------------------------------------------------------------------
# Es el mismo plan que usan experiments/runner.py y batch_runner.py: el VLM evalua
# rutas candidatas sobre el mapa cenital y los vertices de la elegida se insertan
# como waypoints VIA_<WP>_<k> (planned_via=true). La webapp lo pide antes de
# /api/launch y recibe el progreso en vivo (NDJSON, un evento por linea).

_LOOP_ROOT = Path(__file__).resolve().parents[2] / "airsim-loop"


def _route_planner():
    if str(_LOOP_ROOT) not in sys.path:
        sys.path.insert(0, str(_LOOP_ROOT))
    from src.planning import route_planner  # noqa: WPS433 (import diferido: cv2/openai)
    return route_planner


def _check_vlm(model: str) -> str | None:
    """None si el servidor del VLM responde y tiene el modelo; si no, el motivo."""
    import json
    import urllib.request

    base = os.getenv("LOCAL_LLM_URL", "http://localhost:11434/v1").rstrip("/")
    try:
        with urllib.request.urlopen(f"{base}/models", timeout=3) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except Exception as exc:
        return f"el servidor del VLM no responde en {base} ({exc}). Inicialo con startOllama.ps1."
    ids = [m.get("id") for m in data.get("data") or []]
    if ids and model not in ids:
        return f"el modelo {model} no esta cargado en {base} (disponibles: {', '.join(ids)})."
    return None


@app.get("/api/route-plan/config")
async def route_plan_config():
    mode = os.getenv("ROUTE_PLAN_MODE", "vlm").strip().lower()
    model = os.getenv("ROUTE_LLM_MODEL_NAME") or os.getenv("LOCAL_LLM_MODEL_NAME", "")
    return {"enabled_default": mode != "off", "model": model}


@app.post("/api/route-plan")
def route_plan(req: SaveRequest):
    import json
    import queue
    import threading

    from fastapi.responses import StreamingResponse

    try:
        manifest = MissionManifest.from_dict(req.manifest)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=f"Error de validación: {exc}")
    data = manifest.model_dump()

    # El plan asocia los puntos de paso a la etiqueta del waypoint destino:
    # completar las que falten y rechazar repetidas.
    own = [w for w in data["waypoints"] if not w.get("planned_via")]
    for i, w in enumerate(own):
        w["label"] = w.get("label") or f"WP_{i + 1}"
    labels = [w["label"] for w in own]
    dup = sorted({l for l in labels if labels.count(l) > 1})
    if dup:
        raise HTTPException(status_code=400, detail=f"Etiquetas de waypoint repetidas: {', '.join(dup)}")
    if len(own) < 2:
        raise HTTPException(status_code=400, detail="El plan de ruta necesita al menos dos waypoints.")

    events: "queue.Queue[dict | None]" = queue.Queue()

    def emit(kind: str, **payload):
        events.put({"type": kind, **payload})

    def work():
        try:
            emit("status", msg="Cargando el planificador de ruta...")
            rp = _route_planner()
            model = rp.model_name()
            n_legs = len(rp.legs(data))

            key = rp.plan_key(data)
            prev = data.get("route_plan") or {}
            if prev.get("key") == key:
                emit("status", msg=f"El plan de ruta {key} ya estaba calculado para estos waypoints: se reutiliza.")
                emit("result", manifest=data, cached=True, summary=prev, legs=[])
                return

            emit("status", msg=f"Verificando el VLM ({model})...")
            problem = _check_vlm(model)
            if problem:
                emit("error", msg=f"No se puede planificar la ruta: {problem}")
                return

            emit("status", msg=f"Analizando el mapa {data.get('map')} con {model}: "
                               f"{n_legs} tramo(s), rutas candidatas por tramo...")
            emit("progress", legs_done=0, legs_total=n_legs, queries=0, errors=0)
            counters = {"legs": 0, "queries": 0, "errors": 0}

            def patch_query(img):
                counters["queries"] += 1
                try:
                    return rp.default_patch_query(img)
                except Exception:
                    counters["errors"] += 1
                    raise
                finally:
                    if counters["queries"] % 5 == 0:
                        emit("progress", legs_done=counters["legs"], legs_total=n_legs,
                             queries=counters["queries"], errors=counters["errors"])

            def log(msg: str):
                if msg.startswith("[route_plan]") and "->" in msg:
                    counters["legs"] += 1
                    emit("progress", legs_done=counters["legs"], legs_total=n_legs,
                         queries=counters["queries"], errors=counters["errors"])
                emit("log", msg=msg)

            out_dir = get_settings().mission_dir / "route_plans" / data["mission_id"].lower()
            planned, plan = rp.plan_route(data, out_dir=out_dir, log=log, patch_query=patch_query)
            MissionManifest.from_dict(planned)  # que el resultado siga siendo un manifiesto valido

            if counters["queries"] and counters["errors"] == counters["queries"]:
                emit("error", msg="El VLM no respondio ninguna consulta: no hay plan de ruta. "
                                  "Revisá el servidor del VLM antes de lanzar.")
                return
            legs_summary = [{"from": l["from"], "to": l["to"], "chosen": l["chosen"],
                             "reason": l["reason"], "vias": len(l["vias"])} for l in plan["legs"]]
            emit("result", manifest=planned, cached=False, summary=planned["route_plan"],
                 legs=legs_summary, elapsed_s=plan.get("elapsed_s"),
                 queries=counters["queries"], errors=counters["errors"], out_dir=str(out_dir))
        except Exception as exc:  # pragma: no cover - errores de entorno (cv2, mapa, VLM)
            emit("error", msg=f"Fallo el plan de ruta: {exc}")
        finally:
            events.put(None)

    threading.Thread(target=work, daemon=True).start()

    def stream():
        while True:
            ev = events.get()
            if ev is None:
                break
            yield json.dumps(ev, ensure_ascii=False) + "\n"

    return StreamingResponse(stream(), media_type="application/x-ndjson")


def _running_missions() -> list[str]:
    """Misiones cuyo lazo sigue vivo. Un runner terminado se descarta aunque su hilo no haya
    salido todavia (antes quedaba en active_runners si el hilo se colgaba)."""
    for mission_id, runner in list(active_runners.items()):
        if not runner.is_running:
            active_runners.pop(mission_id, None)
    return list(active_runners.keys())


@app.get("/api/status")
def mission_status():
    return {"running": _running_missions()}


@app.post("/api/stop")
def stop_mission():
    # El lazo recibe la orden (archivo de detencion), aterriza, cierra sus registros y sale;
    # LoopRunner termina el proceso si no sale a tiempo. El runner sigue en active_runners hasta
    # que el lazo termina, asi no se puede lanzar otra mision mientras aterriza.
    running = _running_missions()
    for mission_id in running:
        try:
            active_runners[mission_id].stop()
        except Exception as e:
            print(f"Error al detener runner {mission_id}: {e}")
    if not running:
        return {"status": "success", "stopped": [], "message": "No hay misiones en vuelo."}
    return {"status": "success", "stopped": running,
            "message": f"Deteniendo {', '.join(running)}: el dron aterriza y el lazo cierra sus registros."}

@app.post("/api/reset")
def reset_simulation():
    # Sincrono a proposito: FastAPI lo corre en un hilo aparte. El cliente RPC de
    # AirSim (msgpackrpc/tornado) detiene el event loop en el que se crea; dentro
    # de un handler async eso tiraba abajo uvicorn.
    settings = get_settings()
    try:
        import cosysairsim as airsim
        client = airsim.MultirotorClient(ip=settings.airsim_host, port=settings.airsim_port)
        client.confirmConnection()
        client.reset()
        client.enableApiControl(False, settings.airsim_vehicle_name)
        return {"status": "success", "message": "Simulación reseteada con éxito."}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error al resetear simulación: {e}")

@app.get("/api/manifests")
async def list_manifests():
    settings = get_settings()
    mission_dir = settings.mission_dir / "flightplans"
    if not mission_dir.exists():
        return []

    manifests = []
    for path in sorted(mission_dir.glob("*.json")):
        if ".preloop" in path.name:
            continue
        try:
            manifest = load_manifest(path)
            manifests.append({
                "filename": path.name,
                "manifest": manifest.model_dump()
            })
        except Exception:
            pass
    return manifests

@app.delete("/api/manifests/{filename}")
async def delete_manifest_endpoint(filename: str):
    settings = get_settings()
    mission_dir = settings.mission_dir / "flightplans"
    path = mission_dir / filename
    if not path.exists():
        raise HTTPException(status_code=404, detail="El archivo no existe")
    try:
        path.unlink()
        return {"status": "success", "message": f"Archivo {filename} eliminado"}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"No se pudo eliminar el archivo: {exc}")

@app.get("/api/maps")
async def list_maps():
    maps_dir = Path(__file__).resolve().parent.parent / "missions" / "maps"
    if not maps_dir.exists():
        return []
    allowed_extensions = {".png", ".jpg", ".jpeg", ".webp"}
    maps = []
    for p in maps_dir.glob("*"):
        if p.suffix.lower() in allowed_extensions:
            maps.append(p.name)
    return sorted(maps)


_MAP_SCALES_PATH = Path(__file__).resolve().parent.parent / "missions" / "maps" / "map_scales.json"


@app.get("/api/map-config")
async def get_map_config():
    import json
    if not _MAP_SCALES_PATH.exists():
        return {}
    return json.loads(_MAP_SCALES_PATH.read_text(encoding="utf-8"))


class MapConfigRequest(BaseModel):
    config: dict


@app.put("/api/map-config")
async def save_map_config(req: MapConfigRequest):
    import json
    _MAP_SCALES_PATH.write_text(
        json.dumps(req.config, indent=2, ensure_ascii=False),
        encoding="utf-8"
    )
    return {"status": "success"}

# Servir mapas desde missions/maps
missions_maps_dir = Path(__file__).resolve().parent.parent / "missions" / "maps"
app.mount("/maps", StaticFiles(directory=str(missions_maps_dir)), name="maps")

# Servir archivos estáticos del frontend
static_dir = Path(__file__).resolve().parent / "static"
app.mount("/", StaticFiles(directory=str(static_dir), html=True), name="static")
