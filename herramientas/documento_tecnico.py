"""Genera laboratorio/documento.html (documento técnico del laboratorio) desde docs/documento_tecnico.md.

  python herramientas/documento_tecnico.py

Usa pandoc (en el PATH o el de `pip install pypandoc_binary`). El HTML es un único fichero con el estilo del
laboratorio, tabla de contenidos y fórmulas en MathML, sin recursos externos. Se enlaza desde «Método y límites».
"""
import shutil
import subprocess
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
FUENTE = RAIZ / "docs" / "documento_tecnico.md"
SALIDA = RAIZ / "laboratorio" / "documento.html"

CSS = """
:root{--fondo:#f7f8f9;--panel:#fff;--tinta:#17212b;--tenue:#5b6670;--linea:#dde2e6;--acento:#0c6b6b}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){--fondo:#12181e;--panel:#1a222a;--tinta:#e8edf1;--tenue:#98a5b1;--linea:#2f3a45;--acento:#4fc2bd}}
:root[data-theme="dark"]{--fondo:#12181e;--panel:#1a222a;--tinta:#e8edf1;--tenue:#98a5b1;--linea:#2f3a45;--acento:#4fc2bd}
html{background:var(--fondo)}
body{margin:0 auto;max-width:860px;padding:28px 16px 60px;background:var(--fondo);color:var(--tinta);
  font:16px/1.6 "IBM Plex Sans",system-ui,-apple-system,"Segoe UI",sans-serif}
header#title-block-header{border-bottom:1px solid var(--linea);margin-bottom:20px;padding-bottom:12px}
h1.title{font-size:30px;line-height:1.15;margin:0 0 6px}
p.subtitle{font-size:18px;color:var(--tenue);margin:0 0 8px}
p.author,p.date{margin:0;color:var(--tenue);font-size:14px}
h1{font-size:23px;margin:34px 0 8px}h2{font-size:18px;margin:24px 0 6px}
a{color:var(--acento)}
nav#TOC{background:var(--panel);border:1px solid var(--linea);border-radius:6px;padding:10px 18px;font-size:14.5px}
nav#TOC ul{padding-left:18px;margin:4px 0}
table{border-collapse:collapse;width:100%;font-size:14.5px;margin:10px 0 16px;display:block;overflow-x:auto}
th,td{border-bottom:1px solid var(--linea);padding:6px 8px;text-align:left;vertical-align:top}
th{color:var(--tenue);font-weight:600}
math{font-size:1.05em}
.volver{font-size:14px;margin:0 0 14px}
figure{margin:18px 0}img{max-width:100%;height:auto;background:#fff;border-radius:4px}
figcaption{font-size:14px;color:var(--tenue);margin-top:4px}
"""


def pandoc():
    exe = shutil.which("pandoc")
    if exe:
        return exe
    import pypandoc
    return pypandoc.get_pandoc_path()


def main():
    with tempfile.TemporaryDirectory() as d:
        css = Path(d) / "estilo.css"
        css.write_text(CSS, encoding="utf-8")
        cab = Path(d) / "cab.html"
        cab.write_text('<p class="volver"><a href="index.html#metodo">← Volver al laboratorio</a></p>', encoding="utf-8")
        subprocess.run([pandoc(), str(FUENTE), "-o", str(SALIDA), "--standalone", "--embed-resources", "--mathml",
                        "--toc", "--toc-depth=1", "--css", str(css), "--include-before-body", str(cab),
                        "--metadata", "toc-title=Contenido", "--resource-path", str(RAIZ / "docs")], check=True)
    print(f"Escrito {SALIDA.relative_to(RAIZ)} ({SALIDA.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
