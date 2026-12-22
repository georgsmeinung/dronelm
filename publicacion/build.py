"""
Genera el HTML y el PDF de la publicación, en español y en inglés, con la identidad de la Universidad Austral.
Uso: python publicacion/build.py [--html-only]
Requiere: markdown y playwright (los mismos que usa el informe).

Salida en docs/publicacion/:
  index.html  dronelm-hallazgos.pdf   (español)
  en.html     dronelm-findings.pdf    (inglés; es el que corresponde subir a arXiv)
"""
import argparse
import base64
import re
import sys
from pathlib import Path

import markdown

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "docs" / "publicacion"
LOGO = HERE.parent / "informe" / "img" / "logo-austral-horizontal.png"

VERSIONES = [
    dict(lang="es", md="dronelm-hallazgos.md", html="index.html", pdf="dronelm-hallazgos.pdf",
         otro=("en.html", "English version"), descarga="Descargar PDF", corto="Reconocer no es medir"),
    dict(lang="en", md="dronelm-findings.md", html="en.html", pdf="dronelm-findings.pdf",
         otro=("index.html", "Versión en español"), descarga="Download PDF", corto="Recognizing Is Not Measuring"),
]

# Google Fonts entrega a Chrome fuentes variables, que Chromium incrusta en el PDF como Type3, y arXiv las rechaza.
# Con un user agent genérico entrega TrueType estáticas, que se incrustan como contornos.
# Lo mismo pasa si falta un peso y Chromium simula la negrita: todo peso usado debe estar en FUENTES.
UA_ESTATICAS = "Mozilla/5.0"

FUENTES = ("https://fonts.googleapis.com/css2?family=Inter:ital,wght@0,400;0,600;0,700;1,400"
           "&family=JetBrains+Mono:wght@400;700&family=Montserrat:wght@600;700&display=swap")


def cuerpo(texto: str, lang: str) -> str:
    # Espacio duro entre número y unidad
    texto = re.sub(r"(\d) (%|m|cm|km|s|ms|GB|M|B)(?![\w/])", "\\1\u00a0\\2", texto)
    html = markdown.markdown(texto, extensions=["tables", "toc", "attr_list", "md_in_html", "sane_lists"]
                             + (["smarty"] if lang == "en" else []))

    # Figuras: SVG en línea, para que usen las fuentes de la página, con su epígrafe
    def figura(m):
        svg = (HERE / m["src"]).read_text(encoding="utf-8")
        svg = re.sub(r'(<svg[^>]*?) width="\d+" height="\d+"', r"\1", svg, count=1)
        svg = re.sub(r"<title>.*?</title>", lambda _: f'<title>{m["alt"]}</title>', svg, count=1)
        return f'<figure>{svg}<figcaption>{m["cap"]}</figcaption></figure>'
    html, n = re.subn(r'<p><img alt="(?P<alt>[^"]*)" src="(?P<src>[^"]+\.svg)" /></p>\s*<p><em>(?P<cap>.*?)</em></p>',
                      figura, html, flags=re.S)
    assert n == 3, f"figuras encontradas: {n}"

    # Tablas: epígrafe arriba, unido a la tabla
    html, n = re.subn(r"<p><em>((?:Tabla|Table) \d+\..*?)</em></p>\s*<table>(.*?)</table>",
                      r'<div class="tabla"><p class="epigrafe">\1</p><table>\2</table></div>', html, flags=re.S)
    assert n == 6, f"tablas encontradas: {n}"

    # «Figura 1.» / «Tabla 1.» en negrita
    html = re.sub(r'(<figcaption>|<p class="epigrafe">)((?:Figura|Figure|Tabla|Table) \d+\.)', r"\1<strong>\2</strong>", html)

    # Portada: título, autor y nota van en <header>; los resúmenes, en un recuadro
    i = html.index("<h2")
    portada, resto = html[:i], html[i:]
    j = resto.index('<h2 id="1-')
    return f'<header class="portada">{portada}</header><section class="resumen">{resto[:j]}</section>{resto[j:]}'


def pagina(v: dict) -> str:
    texto = (HERE / v["md"]).read_text(encoding="utf-8")
    titulo = re.search(r"^# (.+)$", texto, re.M)[1]
    logo = base64.b64encode(LOGO.read_bytes()).decode()
    css = (HERE / "paper.css").read_text(encoding="utf-8").replace("{{CORTO}}", v["corto"])
    return f"""<!DOCTYPE html>
<html lang="{v['lang']}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{titulo}</title>
<meta name="author" content="Jorge Enrique Nicolau, Ezequiel Nuske">
<link rel="stylesheet" href="{FUENTES}">
<style>
{css}
</style>
</head>
<body>
<nav class="barra"><a href="{v['pdf']}">{v['descarga']}</a><a href="{v['otro'][0]}">{v['otro'][1]}</a></nav>
<main>
<img class="logo" src="data:image/png;base64,{logo}" alt="Universidad Austral">
{cuerpo(texto, v["lang"])}
</main>
</body>
</html>
"""


def pdfs() -> None:
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        nav = p.chromium.launch()
        pag = nav.new_page(user_agent=UA_ESTATICAS)
        for v in VERSIONES:
            pag.goto((OUT / v["html"]).as_uri(), wait_until="networkidle")
            pag.evaluate("document.fonts.ready.then(() => true)")
            if not pag.evaluate("document.fonts.check('16px Inter') && [...document.fonts].some(f => f.status === 'loaded')"):
                sys.exit("ERROR: no se cargaron las fuentes web; revisá la conexión.")
            pag.pdf(path=str(OUT / v["pdf"]), prefer_css_page_size=True, print_background=True,
                    tagged=True, outline=True)
            datos = (OUT / v["pdf"]).read_bytes()
            if b"/Type3" in datos:
                sys.exit(f"ERROR: {v['pdf']} tiene fuentes Type3; arXiv lo rechazaría.")
            print(f"  {v['pdf']}  {len(datos) // 1024} KB, {len(re.findall(rb'/Type /Page[^s]', datos))} páginas")
        nav.close()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--html-only", action="store_true")
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    for v in VERSIONES:
        (OUT / v["html"]).write_text(pagina(v), encoding="utf-8", newline="\n")
        print(f"  {v['html']}")
    if not args.html_only:
        pdfs()
