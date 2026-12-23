"""Ruta del borrador del artículo de Patrimonio, que no está en el repositorio (solo en el equipo del autor).

Las pruebas que lo leen se saltan si no existe.
"""
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
_C = sorted((RAIZ / "docs" / "patrimonio").glob("borrador_articulo_*.md"))
# Datos con los que se escribió el borrador; los de datos/ siguen al motor.
DATOS_BORRADOR = RAIZ / "docs" / "patrimonio" / "datos_envio"
BORRADOR_IP = _C[0] if _C else RAIZ / "docs" / "patrimonio" / "borrador_articulo.md"
