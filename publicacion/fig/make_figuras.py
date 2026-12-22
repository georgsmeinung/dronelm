"""
Genera las figuras SVG de la publicación. Solo usa la biblioteca estándar.
Uso: python publicacion/fig/make_figuras.py
Cada figura sale en español (figN_*.svg) y en inglés (figN_*.en.svg).

- fig1_sistema.svg   esquema del sistema (dibujado a mano)
- fig2_auc.svg       AUC por fuente; valores de NB5 e informe cap. 11 (IT.11.0)
- fig3_forest.svg    delta de Cliff en los escenarios con obstrucción; lee v4_comparaciones.csv (NB1)
"""
import csv
from pathlib import Path

HERE = Path(__file__).resolve().parent
CSV = HERE.parents[1] / "airsim-loop" / "notebooks" / "output" / "v4_comparaciones.csv"

AZUL, GRIS, TINTA, TINTA2, GRILLA, FONDO = "#0F29A2", "#8A8F98", "#1F2328", "#5B616B", "#E3E5E9", "#FFFFFF"
FUENTE = "Inter, Arial, Helvetica, sans-serif"
LANG = "es"


def t(es, en):
    return es if LANG == "es" else en


def texto(x, y, s, size=14, color=TINTA, anchor="start", weight=400):
    return (f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" '
            f'text-anchor="{anchor}" font-weight="{weight}">{s}</text>')


def guardar(nombre, w, h, titulo, partes):
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" '
           f'role="img" font-family="{FUENTE}"><title>{titulo}</title>'
           f'<rect width="{w}" height="{h}" fill="{FONDO}"/>' + "".join(partes) + "</svg>\n")
    if LANG == "en":
        nombre = nombre.replace(".svg", ".en.svg")
    (HERE / nombre).write_text(svg, encoding="utf-8")
    print(nombre)


def sistema():
    p = ['<defs><marker id="f" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" '
         f'orient="auto-start-reverse"><path d="M0 0L10 5L0 10z" fill="{TINTA2}"/></marker></defs>']

    def caja(x, y, w, h, titulo, lineas, borde=GRIS):
        p.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="8" fill="{FONDO}" '
                 f'stroke="{borde}" stroke-width="1.5"/>')
        p.append(texto(x + 16, y + 28, titulo, 15, weight=600))
        for i, l in enumerate(lineas):
            p.append(texto(x + 16, y + 52 + 20 * i, l, 13, TINTA2))

    def flecha(x1, y1, x2, y2):
        p.append(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{TINTA2}" '
                 'stroke-width="1.5" marker-end="url(#f)"/>')

    p += [texto(20, 26, t("En tierra, antes de despegar", "On the ground, before takeoff"), 13, TINTA2, weight=600),
          texto(400, 26, t("A bordo, durante el vuelo", "On board, in flight"), 13, TINTA2, weight=600)]
    caja(20, 44, 270, 134, t("Plan de ruta: VLM", "Route plan: VLM"), [
        t("Reconoce qué hay en recortes", "Recognizes what is in patches"), t("del mapa cenital y elige entre", "of the overhead map and picks"), t("rutas candidatas.", "among candidate routes."), t("Una vez por misión.", "Once per mission.")])
    caja(400, 44, 380, 114, t("Lazo rápido: flujo óptico", "Fast loop: optical flow"), [
        t("Guiado, evasión y detección de bloqueos.", "Guidance, avoidance and stall detection."), t("Ciclo nominal de 200 ms.", "Nominal 200 ms cycle."),
        t("El único que comanda velocidades.", "The only one that commands velocities.")], AZUL)
    caja(400, 226, 380, 114, t("Lazo lento: profundidad estimada", "Slow loop: estimated depth"), [
        t("Juzga qué sectores están libres a 15 m.", "Judges which sectors are clear to 15 m."), t("Unos 110 ms, en otro hilo.", "About 110 ms, in its own thread."),
        t("Propone sub-metas; no comanda.", "Proposes sub-goals; never commands.")])
    flecha(290, 101, 396, 101)
    p.append(texto(343, 91, "waypoints", 12, TINTA2, "middle"))
    flecha(500, 158, 500, 222)
    p.append(texto(490, 195, t("imagen y pose", "image and pose"), 12, TINTA2, "end"))
    flecha(680, 226, 680, 162)
    p.append(texto(690, 195, t("sub-meta", "sub-goal"), 12, TINTA2))
    guardar("fig1_sistema.svg", 800, 360, t("Esquema del sistema: plan de ruta en tierra y dos lazos a bordo", "System overview: route planning on the ground and two loops on board"), p)


def auc():
    grupos = [
        (t("¿Se puede avanzar 15 m? (mismos 1080 sectores, cámara frontal)", "Can the drone advance 15 m? (same 1080 sectors, front camera)"), [
            (t("Profundidad estimada (25 M de parámetros)", "Estimated depth (25 M parameters)"), 0.84, False),
            (t("VLM, pregunta por región", "VLM, per-region question"), 0.62, True),
            (t("VLM, pregunta de vuelo (1.6 B de parámetros)", "VLM, in-flight question (1.6 B parameters)"), 0.53, True),
            (t("Segmentación semántica", "Semantic segmentation"), 0.50, False)]),
        (t("¿La ruta está libre? (59 candidatas en 11 tramos, mapa cenital)", "Is the route clear? (59 candidates over 11 legs, overhead map)"), [
            (t("VLM, recortes del mapa", "VLM, map patches"), 0.81, True)]),
    ]
    x0, x1, y = 350, 740, 60
    px = lambda v: x0 + (v - 0.4) / 0.6 * (x1 - x0)
    p, filas = [], []
    for titulo, items in grupos:
        # fondo para que la grilla no cruce el título (sin stroke: Chromium lo pasaría a Type3 en el PDF)
        filas.append(f'<rect x="16" y="{y - 15}" width="{470 - 16}" height="22" fill="{FONDO}"/>')
        filas.append(texto(20, y, titulo, 13, TINTA, weight=600))
        y += 32
        for nombre, v, es_vlm in items:
            c = AZUL if es_vlm else GRIS
            filas += [texto(x0 - 20, y + 5, nombre, 13, TINTA, "end"),
                      f'<line x1="{px(.5):.1f}" y1="{y}" x2="{px(v):.1f}" y2="{y}" stroke="{c}" stroke-width="2"/>',
                      f'<circle cx="{px(v):.1f}" cy="{y}" r="6" fill="{c}"/>',
                      texto(round(px(v) + 13, 1), y + 5, f"{v:.2f}", 13, weight=600)]
            y += 32
        y += 18
    fondo = y - 20
    for v in (0.4, 0.6, 0.7, 0.8, 0.9, 1.0):
        p += [f'<line x1="{px(v):.1f}" y1="76" x2="{px(v):.1f}" y2="{fondo}" stroke="{GRILLA}"/>',
              texto(round(px(v), 1), fondo + 20, f"{v:.1f}", 12, TINTA2, "middle")]
    p += [f'<line x1="{px(.5):.1f}" y1="76" x2="{px(.5):.1f}" y2="{fondo}" stroke="{TINTA2}" stroke-dasharray="4 3"/>',
          texto(round(px(.5), 1), fondo + 20, t("0.5 (azar)", "0.5 (chance)"), 12, TINTA2, "middle"),
          texto((x0 + x1) / 2, fondo + 44, "AUC", 13, TINTA2, "middle"),
          f'<circle cx="26" cy="22" r="6" fill="{AZUL}"/>', texto(38, 27, "VLM", 13, TINTA2),
          f'<circle cx="92" cy="22" r="6" fill="{GRIS}"/>', texto(104, 27, t("Otra fuente", "Other source"), 13, TINTA2)]
    guardar("fig2_auc.svg", 780, int(fondo + 60), t("AUC de cada fuente en cada tarea", "AUC of each source on each task"), p + filas)


def forest():
    escenarios = {"D": t("Corredor arbolado", "Tree-lined corridor"), "E": t("Bloqueo frontal", "Frontal block"), "F": t("Rodeo de manzanas", "City-block detour")}
    nombre = {"slm x depth": "depth2loop", "fsm x depth": "fsm:depth", "fsm x blind": "fsm:blind"}
    with CSV.open(encoding="utf-8") as f:
        filas = [r for r in csv.DictReader(f) if r["lote"] in escenarios]
    assert len(filas) == 9
    x0, x1, y, lote = 290, 740, 58, None
    px = lambda v: x0 + (v + 1) / 2 * (x1 - x0)
    p, m = [], []
    for r in filas:
        if r["lote"] != lote:
            y += 12 if lote else 0
            lote = r["lote"]
            m.append(texto(20, y + 5, escenarios[lote], 13, weight=600))
            y += 28
        d, lo, hi = (float(r[k]) for k in ("cliff", "cliff_lo", "cliff_hi"))
        sig = r["significativa"] == "True"
        c = AZUL if sig else GRIS
        m += [texto(x0 - 24, y + 5, f'{nombre[r["a"]]} vs. {nombre[r["b"]]}', 13, TINTA, "end"),
              f'<line x1="{px(lo):.1f}" y1="{y}" x2="{px(hi):.1f}" y2="{y}" stroke="{c}" stroke-width="2"/>',
              f'<circle cx="{px(d):.1f}" cy="{y}" r="6" fill="{c if sig else FONDO}" stroke="{c}" stroke-width="2"/>',
              texto(x1 + 22, y + 5, f"{d:+.2f}".replace("-", "−"), 13, weight=600 if sig else 400)]
        y += 28
    fondo = y - 6
    for v in (-1, -.5, 0, .5, 1):
        p += [f'<line x1="{px(v):.1f}" y1="46" x2="{px(v):.1f}" y2="{fondo}" stroke="{TINTA2 if v == 0 else GRILLA}"/>',
              texto(px(v), fondo + 20, f"{v:g}".replace("-", "−"), 12, TINTA2, "middle")]
    p += [texto(px(-1), fondo + 42, t("← mejor la segunda", "← second is better"), 12, TINTA2),
          texto(px(1), fondo + 42, t("mejor la primera →", "first is better →"), 12, TINTA2, "end"),
          texto(px(0), fondo + 42, t("δ de Cliff", "Cliff's δ"), 13, TINTA2, "middle"),
          f'<circle cx="26" cy="20" r="6" fill="{AZUL}"/>', texto(38, 25, t("Significativa tras Bonferroni", "Significant after Bonferroni"), 13, TINTA2),
          f'<circle cx="252" cy="20" r="6" fill="{FONDO}" stroke="{GRIS}" stroke-width="2"/>',
          texto(264, 25, t("No significativa", "Not significant"), 13, TINTA2)]
    guardar("fig3_forest.svg", 820, int(fondo + 58), t("Delta de Cliff sobre SPL en los escenarios con obstrucción", "Cliff's delta on SPL in the obstructed scenarios"), p + m)


if __name__ == "__main__":
    for LANG in ("es", "en"):
        sistema()
        auc()
        forest()
