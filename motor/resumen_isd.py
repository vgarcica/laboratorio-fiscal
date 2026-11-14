"""Resumen compacto del texto ISD de una CCAA: secciones clave por año, sin regímenes especiales.
Uso: python3 -m motor.resumen_isd <CCAA> año [año...]"""
import re, sys
from .ip import RAIZ
RUIDO = re.compile(r"^\s*$|Tributación Autonómica|Secretaría|Subdirección|IV - |^\s*\d+\s*$")
EXCL = re.compile(r"discapac|minusv|empresa|explotac|agrari|seguro|hist[óo]ric|terroris|v[íi]ctima|forestal|cultural|fundaci|mecenazgo|indemniz|s[íi]ndrome|investigaci|nueva creaci|emprend|rehabilit|adopc|acogi", re.I)
def main():
    c, anios = sys.argv[1], sys.argv[2:]
    for y in anios:
        L = [re.sub(r"\s+", " ", l).strip() for l in open(RAIZ / "fuentes" / "txt" / y / f"ISD_{c}.txt", encoding="utf-8") if not RUIDO.search(l)]
        # párrafos: cortar en viñetas / cabeceras
        pars, cur = [], []
        for l in L:
            if re.match(r"^(y |3 |• ||| |[A-ZÁÉÍÓÚ ]{12,}$|Reducciones|Tarifa|Cuant|Deducciones|Por |Grupo|Mejora|Reducción|Bonificación)", l) and cur:
                pars.append(" ".join(cur)); cur = []
            cur.append(l)
        pars.append(" ".join(cur))
        print(f"################ {c} {y}")
        for p in pars:
            if EXCL.search(p) and not re.search(r"Grupo I|parentesco", p): continue
            print(" -", p[:330])
if __name__ == "__main__": main()
