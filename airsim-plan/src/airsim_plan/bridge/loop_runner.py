"""Le entrega el manifiesto compilado a ``airsim-loop``.

``airsim-loop`` es un paquete Python separado con su propio grafo, pero
exporta ``compile_workflow`` y ``DroneState``. Lo invocamos in-process si
es importable; si no, caemos a ``python -m`` como subproceso.

:class:`LoopRunner` centraliza tres cosas:

* El pre-vuelo de AirSim (delegado a :class:`AirSimBridge`).
* La inyección de pre-prompt (paso 3 del pipeline).
* Correr el lazo táctico hasta ``RETURN_TO_LAUNCH`` o KeyboardInterrupt.
"""
from __future__ import annotations

import importlib
import re
import runpy
import sys
import time
from pathlib import Path
from typing import Any, Dict, Optional

from ..config import Settings, get_settings
from ..missions.manifest import MissionManifest
from .airsim_bridge import AirSimBridge, BridgeError


# Linea con la que main.py anuncia el .jsonl de la corrida (de ahi sale el directorio a cerrar).
_RUN_LOG_RE = re.compile(r"\[FlightLogger\] Telemetria de esta corrida en (.+?\.jsonl)")
FINALIZE_TIMEOUT_S = 600.0


class LoopRunnerError(RuntimeError):
    """Se lanza cuando el lazo táctico no puede iniciarse."""


class LoopRunner:
    """Coordina el pre-vuelo de AirSim + la invocación de ``airsim-loop``."""

    LOOP_PACKAGE = "airsim_loop"

    def __init__(
        self,
        manifest: MissionManifest,
        *,
        bridge: Optional[AirSimBridge] = None,
        settings: Optional[Settings] = None,
        loop_path: Optional[Path] = None,
        loop_hz: float = 0.5,
    ) -> None:
        self._manifest = manifest
        self._settings = settings or get_settings()
        self._bridge = bridge or AirSimBridge(settings=self._settings)
        self._loop_path = loop_path  # si es None, usamos import in-process
        self._loop_hz = max(loop_hz, 0.05)
        # Estado de la mision: idle -> running (desde run()) -> done. El subproceso del lazo y su
        # archivo de detencion (ver stop()) se guardan para poder cortarlo desde WebDCS.
        self._state = "idle"
        self._process: Any = None
        self._loop_exit_ok = False
        self._run_dir: Optional[Path] = None
        import tempfile
        self._stop_file = Path(tempfile.gettempdir()) / f"airsim_plan_stop_{manifest.mission_id}_{id(self)}"

    # ------------------------------------------------------------------ #
    # Propiedades                                                       #
    # ------------------------------------------------------------------ #
    @property
    def manifest(self) -> MissionManifest:
        return self._manifest

    @property
    def bridge(self) -> AirSimBridge:
        return self._bridge

    @property
    def is_running(self) -> bool:
        """True desde que se crea (lanzamiento pendiente) y durante run(), despegue incluido, hasta
        que el lazo termina."""
        if self._state == "done":
            return False
        return self._process is None or self._process.poll() is None

    STOP_GRACE_S = 90.0  # aterrizaje suave (~25 s) + cierre de registros y video

    def stop(self, grace_s: Optional[float] = None) -> None:
        """Solicita la detención de la misión en ejecución.

        En proceso: variable de entorno STOP_MISSION_<id>. En subproceso (WebDCS) el entorno del
        lazo no se puede cambiar: se crea el archivo AIRSIM_PLAN_STOP_FILE, el lazo aterriza, cierra
        sus registros y sale. Si sigue vivo pasados `grace_s` segundos, se termina el proceso."""
        import os
        import threading

        os.environ[f"STOP_MISSION_{self._manifest.mission_id}"] = "1"
        try:
            self._stop_file.write_text("stop", encoding="utf-8")
        except OSError:  # pragma: no cover
            pass
        proc = self._process
        if proc is None or proc.poll() is not None:
            return
        grace = self.STOP_GRACE_S if grace_s is None else grace_s

        def _enforce() -> None:
            try:
                proc.wait(timeout=grace)
            except Exception:
                print(f"[LoopRunner] El lazo no termino en {grace:.0f} s tras la detencion: se termina el proceso.")
                proc.terminate()

        threading.Thread(target=_enforce, daemon=True).start()

    # ------------------------------------------------------------------ #
    # Inyección de pre-prompt                                           #
    # ------------------------------------------------------------------ #
    def build_initial_state(self) -> Dict[str, Any]:
        """Arma el ``DroneState`` inicial inyectado en ``airsim-loop``."""
        return {
            "mission_id": self._manifest.mission_id,
            "waypoints": [w.model_dump() for w in self._manifest.waypoints],
        }

    # ------------------------------------------------------------------ #
    # API pública                                                       #
    # ------------------------------------------------------------------ #
    def run(self, *, takeoff_altitude: Optional[float] = None) -> None:
        """Despega y conduce el lazo táctico hasta que se interrumpa."""
        import os
        os.environ.pop(f"STOP_MISSION_{self._manifest.mission_id}", None)
        self._stop_file.unlink(missing_ok=True)
        self._state = "running"
        try:
            try:
                self._bridge.hand_off(altitude=takeoff_altitude)
            except BridgeError as exc:
                raise LoopRunnerError(str(exc)) from exc

            initial_state = self.build_initial_state()
            try:
                if self._loop_path is not None:
                    self._run_as_subprocess(initial_state)
                else:
                    self._run_in_process(initial_state)
            finally:
                # En subproceso, si el lazo termino bien ya aterrizo y desarmo por su cuenta: pedir
                # otro aterrizaje dejaba este hilo colgado en landAsync().join() (sin control de API).
                # Solo se aterriza desde aca si el lazo fallo o corre en proceso.
                if not (self._loop_path is not None and self._loop_exit_ok):
                    try:
                        self._bridge.land()
                    except BridgeError:  # pragma: no cover
                        pass
                self._bridge.disconnect()
                self._finalize_run_dir()
        finally:
            self._state = "done"
            self._stop_file.unlink(missing_ok=True)

    # ------------------------------------------------------------------ #
    # Ejecución in-process                                              #
    # ------------------------------------------------------------------ #
    def _run_in_process(self, initial_state: Dict[str, Any]) -> None:
        try:
            loop_module = importlib.import_module(self.LOOP_PACKAGE)
        except Exception as exc:
            raise LoopRunnerError(
                f"Could not import {self.LOOP_PACKAGE!r} in-process "
                f"({exc}). Pass `loop_path` to fall back to subprocess."
            ) from exc

        if not hasattr(loop_module, "compile_workflow"):
            raise LoopRunnerError(
                f"{self.LOOP_PACKAGE!r} does not expose compile_workflow()."
            )

        graph = loop_module.compile_workflow()
        sleep_s = 1.0 / self._loop_hz
        print(
            f"[LoopRunner] Entering tactical loop "
            f"(mission={self._manifest.mission_id}, hz={self._loop_hz})."
        )
        try:
            while True:
                t0 = time.time()
                try:
                    state = graph.invoke(dict(initial_state))
                except Exception as exc:  # pragma: no cover - graph runtime
                    print(f"[LoopRunner] graph.invoke failed: {exc}")
                    time.sleep(sleep_s)
                    continue
                action = state.get("next_action", "")
                if action == "RETURN_TO_LAUNCH":
                    print("[LoopRunner] RETURN_TO_LAUNCH received. Stopping loop.")
                    break
                elapsed = time.time() - t0
                time.sleep(max(0.0, sleep_s - elapsed))
        except KeyboardInterrupt:
            print("\n[LoopRunner] KeyboardInterrupt — stopping loop.")

    # ------------------------------------------------------------------ #
    # Fallback a subproceso                                             #
    # ------------------------------------------------------------------ #
    @staticmethod
    def _echo(line: str) -> None:
        """Reenvia una linea del lazo a nuestra salida; un caracter que la consola no
        puede representar se reemplaza en vez de cortar el reenvio (y la mision)."""
        try:
            sys.stdout.write(line)
        except UnicodeEncodeError:
            enc = getattr(sys.stdout, "encoding", None) or "ascii"
            sys.stdout.write(line.encode(enc, errors="replace").decode(enc, errors="replace"))
        sys.stdout.flush()

    def _finalize_run_dir(self) -> None:
        """Cierra la corrida si el lazo no llego a hacerlo (CSV, video y viewer.html).

        main.py escribe el visor en su finally; si el proceso se termina (no respondio a la
        detencion) o falla, la corrida queda sin visor. finalize_run.py es idempotente.
        """
        import subprocess

        run_dir = self._run_dir
        if self._loop_path is None or run_dir is None or not run_dir.is_dir():
            return
        has_video = any(run_dir.glob("*.webm"))
        has_viewer = any(run_dir.glob("*.viewer.html"))
        if self._loop_exit_ok and (has_viewer or not has_video):
            return
        script = Path(self._loop_path).resolve().parent / "experiments" / "finalize_run.py"
        if not script.exists():
            print(f"[LoopRunner] No se encontro {script}: la corrida {run_dir.name} queda sin cerrar.")
            return
        print(f"[LoopRunner] El lazo no cerro la corrida {run_dir.name}: generando CSV, video y visor...")
        try:
            result = subprocess.run(
                [sys.executable, str(script), str(run_dir)],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=FINALIZE_TIMEOUT_S,
            )
            for line in (result.stdout + result.stderr).splitlines():
                self._echo(line + "\n")
        except Exception as exc:
            print(f"[LoopRunner] Error cerrando la corrida {run_dir.name}: {exc}")

    def _run_as_subprocess(self, initial_state: Dict[str, Any]) -> None:
        import os
        import subprocess
        import sys
        
        script = Path(self._loop_path).resolve()
        if not script.exists():
            raise LoopRunnerError(f"loop script not found: {script}")

        # Usar el manifiesto ya guardado en flightplans/ — no crear archivo temporal.
        flightplans_dir = self._settings.mission_dir / "flightplans"
        manifest_path = flightplans_dir / f"{self._manifest.mission_id.lower()}.json"
        if not manifest_path.exists():
            # Fallback: escribir directamente en flightplans/ si no existe aún.
            manifest_path.parent.mkdir(parents=True, exist_ok=True)
            manifest_path.write_text(self._manifest.to_json(indent=2), encoding="utf-8")

        # Preparar las variables de entorno para el nuevo proceso
        env = os.environ.copy()
        env["AIRSIM_PLAN_MANIFEST"] = str(manifest_path)
        # La salida del lazo se lee siempre como UTF-8 y sin fallar ante bytes raros. Con la
        # codificacion por defecto de Windows (cp1252), la barra de progreso de transformers
        # ("Loading weights", caracteres como U+258D) no se podia decodificar: el reenvio fallaba,
        # run() lo tomaba como error y su finally aterrizaba y desarmaba el dron en pleno vuelo.
        env["PYTHONIOENCODING"] = "utf-8"
        env["AIRSIM_PLAN_STOP_FILE"] = str(self._stop_file)

        try:
            # Lanzar el script del loop en un proceso del SO completamente aislado, con salida sin buffer (-u)
            process = subprocess.Popen(
                [sys.executable, "-u", str(script)],
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1  # buffer por línea
            )
            self._process = process

            # Imprimir la salida en tiempo real directo a sys.stdout
            if process.stdout:
                for line in process.stdout:
                    self._echo(line)
                    if self._run_dir is None:
                        match = _RUN_LOG_RE.search(line)
                        if match:
                            self._run_dir = Path(match.group(1).strip()).parent
                    
            process.wait()
            self._loop_exit_ok = process.returncode == 0
            if process.returncode not in (None, 0):
                raise LoopRunnerError(f"loop process exited with code {process.returncode}")
        except Exception as exc:
            raise LoopRunnerError(f"Failed to execute loop subprocess: {exc}") from exc
