"""Publica en el sitio (docs/vuelos/) los visores de auditoria de vuelos seleccionados de v4.

GitHub Pages no admite archivos de mas de 100 MB y los .webm de cada corrida los
superan; por eso los medios (videos frontal y FollowCam, fotogramas photo-*.png) y
los datos crudos de la corrida se suben a un dataset de Hugging Face, y en docs/
queda solo una copia del viewer.html con una etiqueta <base href> que apunta a la
carpeta de la corrida en ese dataset. El viewer.html generado por
src/logging/flight_viewer.py no se modifica: todas sus rutas son relativas
(video, FollowCam, fotogramas), asi que <base> basta para resolverlas contra el
dataset.

Uso (desde la raiz del repo):
    python airsim-loop/experiments/publicar_vuelos.py            # genera docs/vuelos/
    python airsim-loop/experiments/publicar_vuelos.py --upload   # ademas sube los medios a HF

La subida usa la CLI `hf` con el login local (hf auth login).
"""
from __future__ import annotations

import argparse
import html
import json
import re
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
V4 = REPO / "airsim-runs" / "produccion" / "v4"
OUT = REPO / "docs" / "vuelos"
HF_REPO = "jorgenicolau/dronelm-v4"
HF_BASE = f"https://huggingface.co/datasets/{HF_REPO}/resolve/main/"
SITE = "https://jorgenicolau.ar/dronelm/"

ARMS = {"slm": "depth2loop", "fsm": "fsm", "reactive": "reactive"}

# (slug, carpeta relativa a v4, que mirar en el vuelo)
RUNS = [
    ("l3-depth2loop-s89", "lote3_townsim_ini/townsim_ini/slm/depth/seed_89_20261021T221951Z",
     "GIRAR_90 en el corredor arbolado; completa la misión."),
    ("l3-reactive-s89", "lote3_townsim_ini/townsim_ini/reactive/depth/seed_89_20261021T215926Z",
     "Misma semilla que la anterior: sin evasión ni salida de bloqueos, queda bloqueado hasta el tope de 1200 s."),
    ("l4-depth2loop-s137", "lote4_townsim_calib_cruce_frontal/townsim_calib_cruce_frontal/slm/depth/seed_137_20261022T061401Z",
     "Resuelve el bloqueo frontal con el barrido de cuatro rumbos."),
    ("l4-depth2loop-s131", "lote4_townsim_calib_cruce_frontal/townsim_calib_cruce_frontal/slm/depth/seed_131_20261022T053751Z",
     "Aborta por physics_locked en el bloqueo frontal."),
    ("l6-depth2loop-s271", "lote6_citysim_pilot/citysim_pilot/slm/depth/seed_271_20261027T152339Z",
     "Rodeo de manzanas en CitySim; la corrida más rápida del lote."),
    ("l6-fsm-blind-s251", "lote6_citysim_pilot/citysim_pilot/fsm/blind/seed_251_20261027T125350Z",
     "Tope de tiempo: el escape vertical ciego no alcanza."),
]

EXCLUDE = ["desktop.ini", "*.viewer.html"]


def run_meta(rel: str) -> dict:
    d = V4 / rel
    s = json.loads(next(d.glob("*.summary.json")).read_text(encoding="utf-8"))
    lote = rel.split("_", 1)[0].replace("lote", "Lote ")
    strat = Path(rel).parent.name
    arm = ARMS.get(s["arm"], s["arm"])
    if s["arm"] == "fsm":
        arm = f"fsm:{strat}"
    return {"dir": d, "summary": s, "lote": lote, "arm": arm, "seed": s["seed"], "scenario": s["scenario"]}


def build_viewer(slug: str, rel: str, note: str, m: dict) -> Path:
    src = next(m["dir"].glob("*.viewer.html"))
    page = src.read_text(encoding="utf-8")
    label = f"{m['lote']} · {m['arm']} · seed {m['seed']}"
    base = f'<base href="{HF_BASE}{rel}/">'
    page, n = re.subn(r"<head>", "<head>\n" + base, page, count=1)
    assert n == 1, f"{src}: sin <head>"
    page = page.replace("<title>Auditoria de vuelo</title>",
                        f"<title>Auditoría de vuelo · {html.escape(label)} — dronelm</title>", 1)
    page = page.replace(
        "<h1>Auditoria de vuelo — video sincronizado con el CSV por ciclo</h1>",
        f'<h1><a href="{SITE}vuelos/" style="color:inherit">← Vuelos</a> · {html.escape(label)} '
        f'({html.escape(m["scenario"])}) — {html.escape(note)}</h1>', 1)
    dst = OUT / slug / "index.html"
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(page, encoding="utf-8")
    return dst


def card(slug: str, rel: str, note: str, m: dict) -> str:
    s = m["summary"]
    res = "completa" if s["success"] else (s.get("termination_reason") or "tope de tiempo")
    datos = f"https://huggingface.co/datasets/{HF_REPO}/tree/main/{rel}"
    return f"""          <div class="card">
            <h4><a href="{slug}/">{html.escape(m['lote'])} · <code>{html.escape(m['arm'])}</code> · seed {m['seed']}</a></h4>
            <p><code>{html.escape(m['scenario'])}</code> · {html.escape(res)} · {s['duration_s']:.0f} s · {s['path_length_m']:.0f} m recorridos</p>
            <p>{html.escape(note)}</p>
            <p><a href="{slug}/">Abrir visor</a> · <a href="{datos}" target="_blank" rel="noopener">datos crudos</a></p>
          </div>"""


INDEX = """<!DOCTYPE html>
<html lang="es">

<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <meta name="description" content="Visores de auditoría fotograma a fotograma de vuelos seleccionados de la corrida productiva v4 de la tesis dronelm." />
  <title>Vuelos de prueba — Navegación Autónoma de Drones con Visión Monocular</title>
  <link rel="icon" type="image/svg+xml" href="../favicon.svg" />
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap" rel="stylesheet">
  <link rel="stylesheet" href="../styles.css">
  <script src="../js/theme-init.js"></script>
</head>

<body>
  <header class="nav">
    <div class="wrap">
      <a class="nav-brand" href="../index.html"><img src="../favicon.svg" alt="" width="20" height="20" /><span>dronelm</span></a>
      <nav class="nav-links" aria-label="Sitio">
        <a href="../index.html">Resumen</a>
        <a href="../grafo-de-control.html">Grafo de control</a>
        <a href="../explorador.html">Explorador 3D</a>
        <a href="../informe/00-COVER.html">Informe</a>
        <a href="index.html" aria-current="page">Vuelos</a>
        <a class="out" href="https://github.com/georgsmeinung/dronelm" target="_blank" rel="noopener">GitHub</a>
      </nav>
      <button class="theme-toggle" id="theme-toggle" type="button" aria-label="Cambiar modo claro u oscuro">
        <svg class="icon-moon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z" /></svg>
        <svg class="icon-sun" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="4" /><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" /></svg>
      </button>
    </div>
  </header>

  <main>
    <header class="hero">
      <div class="wrap">
        <p class="eyebrow">corrida productiva v4 · auditoría post-vuelo</p>
        <h1>Vuelos de prueba</h1>
        <p class="lead-subtitle">
          Un visor por corrida: la cámara frontal (lo que ve el grafo) y la cámara externa sincronizadas con el
          registro por ciclo — DroneState, ObstacleField por sector, acción elegida y fotogramas consultados.
          La tabla de ciclos es navegable y salta el video al ciclo elegido.
        </p>
        <div class="badges-row">
          <a class="badge-pill badge-blue" href="https://huggingface.co/datasets/__HF_REPO__" target="_blank" rel="noopener">Medios y datos: Hugging Face · __HF_REPO__</a>
          <a class="badge-pill badge-gray" href="../informe/04-PLANIFICACION-MISION-GCS.html#44-estacion-terrena-webdcs-y-auditoria-post-vuelo">Informe · 4.4 auditoría post-vuelo</a>
        </div>
      </div>
    </header>

    <div class="wrap">
      <section id="vuelos">
        <div class="card-grid">
__CARDS__
        </div>
        <p>Los videos se cargan desde Hugging Face; la primera reproducción puede tardar unos segundos.</p>
      </section>
    </div>
  </main>

  <footer class="footer">
    <div class="wrap">
      <div class="footer-meta">
        <p>Facultad de Ingeniería — Maestría en Ciencia de Datos — Universidad Austral</p>
        <p>dronelm · vuelos de prueba v4</p>
      </div>
      <nav aria-label="Páginas del sitio">
        <a class="nav-page" href="../index.html">Volver al resumen del proyecto</a>
      </nav>
    </div>
  </footer>

  <script src="../js/site.js"></script>
</body>

</html>
"""


def upload(rel: str) -> None:
    cmd = ["hf", "upload", HF_REPO, str(V4 / rel), rel, "--repo-type", "dataset",
           "--exclude", *EXCLUDE, "--commit-message", f"v4: {rel}"]
    print("->", " ".join(cmd), flush=True)
    subprocess.run(cmd, check=True)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--upload", action="store_true", help="Subir medios y datos de cada corrida al dataset de HF.")
    a = ap.parse_args()
    cards = []
    for slug, rel, note in RUNS:
        m = run_meta(rel)
        dst = build_viewer(slug, rel, note, m)
        cards.append(card(slug, rel, note, m))
        print(f"{slug}: {dst.relative_to(REPO)} ({dst.stat().st_size / 1e6:.0f} MB)")
    (OUT / "index.html").write_text(
        INDEX.replace("__CARDS__", "\n".join(cards)).replace("__HF_REPO__", HF_REPO), encoding="utf-8")
    print(f"indice: {(OUT / 'index.html').relative_to(REPO)}")
    if a.upload:
        subprocess.run(["hf", "repo", "create", HF_REPO, "--repo-type", "dataset", "--exist-ok"], check=True)
        for _, rel, _ in RUNS:
            upload(rel)
    return 0


if __name__ == "__main__":
    sys.exit(main())
