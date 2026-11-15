"""Monta laboratorio/index.html (un solo fichero) a partir de cuerpo.html, estilo.css, app.js y datos.json."""
from pathlib import Path
L = Path('laboratorio')
html = f"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Laboratorio fiscal de la tributación del capital</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Archivo:wdth,wght@75..100,500..800&family=IBM+Plex+Sans:wght@400;500;600&family=IBM+Plex+Mono:wght@400;500&display=swap" rel="stylesheet">
<style>{(L / 'estilo.css').read_text(encoding='utf-8')}</style>
</head>
<body>
{(L / 'cuerpo.html').read_text(encoding='utf-8')}
<script>
const D = {(L / 'datos.json').read_text(encoding='utf-8')};
{(L / 'app.js').read_text(encoding='utf-8')}
</script>
</body>
</html>
"""
(L / 'index.html').write_text(html, encoding='utf-8')
print(len(html), 'bytes')
