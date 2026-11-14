#!/usr/bin/env python3
"""Descarga de la AEAT las tablas del Impuesto sobre el Patrimonio 2023 y 2024 por comunidad autónoma.

Uso:   python3 descargar_aeat_ccaa.py        (en Windows: py descargar_aeat_ccaa.py)
Solo biblioteca estándar. Crea aeat_ccaa/ junto al script, se salta lo ya descargado, espera 1 s entre
peticiones y al final crea aeat_ccaa.zip para enviármelo.

Qué baja (68 páginas):
  - "Resumen del impuesto por CCAA" de cada comunidad (2023 y 2024): declarantes e importes de base imponible,
    base liquidable, cuota íntegra, cuota minorada (tras el límite), bonificación y resultado.
  - "Distribución del patrimonio por decilas" de cada comunidad (2023 y 2024).
  - Cuatro tablas con todas las CCAA juntas por año: declarantes y patrimonio acumulados por decilas,
    composición por decilas y recaudación del IP y del ITSGF.
Las direcciones salen de las páginas que guardaste a mano (la AEAT usa nombres de fichero con un código
interno). Si alguna cambiara, el script lo avisa y basta con guardar esa página a mano.
"""
import pathlib
import re
import time
import urllib.error
import urllib.request
import zipfile

BASE = "https://sede.agenciatributaria.gob.es/AEAT/Contenidos_Comunes/La_Agencia_Tributaria/Estadisticas/Publicaciones/sites/patrimonio/"
RAIZ = pathlib.Path(__file__).resolve().parent / "aeat_ccaa"
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/124.0 Safari/537.36", "Accept-Language": "es-ES,es;q=0.9"}

PAGINAS = [  # (fichero local, ruta relativa a BASE, nombre de la CCAA que debe figurar en la página o None)
    ('AEAT_2023_resumen_AND.html', '2023/jrubik6a798ed8365096eadb6cec1d2b9ad7964850b4eb.html', 'Andalucía'),
    ('AEAT_2023_resumen_ARA.html', '2023/jrubik320c1b3ed03eded905dc769368a4450417cf6b38.html', 'Aragón'),
    ('AEAT_2023_resumen_AST.html', '2023/jrubik12d2e67fcaef8f1a3688e2b61454bca63ec92790.html', 'Asturias, Principado de'),
    ('AEAT_2023_resumen_BAL.html', '2023/jrubike402e0e1e225e1dc723c97c766058dc51fcba18.html', 'Balears, Illes'),
    ('AEAT_2023_resumen_CAN.html', '2023/jrubikf3dec2f4be4438769979a2748441c7a9de78752e.html', 'Canarias'),
    ('AEAT_2023_resumen_CNT.html', '2023/jrubikf4bd4d938bbd2afd4c17aa6003d0a2b3007244c6e.html', 'Cantabria'),
    ('AEAT_2023_resumen_CLM.html', '2023/jrubikf4d297ef7152cae2d9da865949c115a4ca866684e.html', 'Castilla - La Mancha'),
    ('AEAT_2023_resumen_CYL.html', '2023/jrubikf2cdc0923c5eb0aa0708e3c41bbe5172b5a771103.html', 'Castilla y León'),
    ('AEAT_2023_resumen_CAT.html', '2023/jrubik6ff2b9da4f0003c84569e9c8c0dccf2969282eec.html', 'Cataluña'),
    ('AEAT_2023_resumen_EXT.html', '2023/jrubik289df01582bf5334882ecb4ef206d6758e064d0d.html', 'Extremadura'),
    ('AEAT_2023_resumen_GAL.html', '2023/jrubik4687765e813b370a279b639761307f3b94f6f384.html', 'Galicia'),
    ('AEAT_2023_resumen_MAD.html', '2023/jrubik83c902f5d9e2063c92626f2dc94fc62b0f673a1.html', 'Comunidad de Madrid'),
    ('AEAT_2023_resumen_MUR.html', '2023/jrubik870a3fe30474e40bb57a44ffb5b6c808c2a015d.html', 'Región de Murcia'),
    ('AEAT_2023_resumen_RIO.html', '2023/jrubik27332944d3734588afaf26bc16d1503c9be95cfd.html', 'Rioja, La'),
    ('AEAT_2023_resumen_VAL.html', '2023/jrubik6a99a8d177c909f52dd2d15729621938da6c567b.html', 'Comunitat Valenciana'),
    ('AEAT_2023_decilas_AND.html', '2023/jrubikf40d5a68108ddff58fb3d0ee4f8ac6ac6e308096f.html', 'Andalucía'),
    ('AEAT_2023_decilas_ARA.html', '2023/jrubik15c9d17780500659c2b483b49a4f5ecbf6fbcb79.html', 'Aragón'),
    ('AEAT_2023_decilas_AST.html', '2023/jrubikf555dbb206af78b13a73793346daaf8f1b43a480d.html', 'Asturias, Principado de'),
    ('AEAT_2023_decilas_BAL.html', '2023/jrubikf7e98a02fd7c44fd889e86712c201d5fe5ffd4b6c.html', 'Balears, Illes'),
    ('AEAT_2023_decilas_CAN.html', '2023/jrubikf347bd88321f80ef67b1ad1f1c1559b323c20a8eb.html', 'Canarias'),
    ('AEAT_2023_decilas_CNT.html', '2023/jrubik4025ccc56a11bb714edd07ef59b5783d56b06933.html', 'Cantabria'),
    ('AEAT_2023_decilas_CLM.html', '2023/jrubikfc9dc99d41f0bb968dd42c536fa5cabac4e63a72.html', 'Castilla - La Mancha'),
    ('AEAT_2023_decilas_CYL.html', '2023/jrubikf3ac82d6ad3bbfdb0bd6fd263e2750db8a09d5789.html', 'Castilla y León'),
    ('AEAT_2023_decilas_CAT.html', '2023/jrubikf5f1bbc1c231158853f2d6f41cc140db899102732.html', 'Cataluña'),
    ('AEAT_2023_decilas_EXT.html', '2023/jrubikf336942c4321a569faea62294b71390bfecba6ad7.html', 'Extremadura'),
    ('AEAT_2023_decilas_GAL.html', '2023/jrubik70d09735b294d49663593b5c2bc92d8247dd1955.html', 'Galicia'),
    ('AEAT_2023_decilas_MAD.html', '2023/jrubikf61ba0e65d492391c1ee041e083fecaeced8336df.html', 'Comunidad de Madrid'),
    ('AEAT_2023_decilas_MUR.html', '2023/jrubik65ea195b899b76aff48ece6b78ebb49b610e023e.html', 'Región de Murcia'),
    ('AEAT_2023_decilas_RIO.html', '2023/jrubikf60bdfb1378fe9e369fa5ff35b1227796c5a90d68.html', 'Rioja, La'),
    ('AEAT_2023_decilas_VAL.html', '2023/jrubikf91f14fdb313f9868ea2331d5e6135654658d378.html', 'Comunitat Valenciana'),
    ('AEAT_2024_resumen_AND.html', '2024/jrubikf26f9d9ef9752b3a47014ccbffa83b0ddf54b266a.html', 'Andalucía'),
    ('AEAT_2024_resumen_ARA.html', '2024/jrubikf5110648700ba89608258fdcbe31d06de5c014ae8.html', 'Aragón'),
    ('AEAT_2024_resumen_AST.html', '2024/jrubik3f5806d2905f674b60480950518ae8f2c6830349.html', 'Asturias, Principado de'),
    ('AEAT_2024_resumen_BAL.html', '2024/jrubikf4e260f7d4705fcf34c7cc5a0f6ceff9235c3657a.html', 'Balears, Illes'),
    ('AEAT_2024_resumen_CAN.html', '2024/jrubikf18effaf033249661b7652f13dc7bc18a6a1f41b.html', 'Canarias'),
    ('AEAT_2024_resumen_CNT.html', '2024/jrubik5d9c79d7e2ad635d82c3fbb4a431133e0a0908e8.html', 'Cantabria'),
    ('AEAT_2024_resumen_CLM.html', '2024/jrubik4578b4c73bee1839c5db879e3c4e35e6d884767f.html', 'Castilla - La Mancha'),
    ('AEAT_2024_resumen_CYL.html', '2024/jrubik107a969ebbe66fcd11725c82303f3e09eb1e4c55.html', 'Castilla y León'),
    ('AEAT_2024_resumen_CAT.html', '2024/jrubik588b6ab4aeafe3a0cc86a4b4f62b0f236034d4a6.html', 'Cataluña'),
    ('AEAT_2024_resumen_EXT.html', '2024/jrubikf40e5e1b4cdf192d8e955d4c61242f19f1bcdea6b.html', 'Extremadura'),
    ('AEAT_2024_resumen_GAL.html', '2024/jrubik1d5754d26d4b9ba315fa875f505dd11287d3d3f1.html', 'Galicia'),
    ('AEAT_2024_resumen_MAD.html', '2024/jrubikfe6e44f623a0876a74101a85fd5570489628142d.html', 'Comunidad de Madrid'),
    ('AEAT_2024_resumen_MUR.html', '2024/jrubikf41fa07520696d01269b7ce7dcf71172489497dae.html', 'Región de Murcia'),
    ('AEAT_2024_resumen_RIO.html', '2024/jrubik4cd6f7a8f4ab6997f24d465da35174d20c76244c.html', 'Rioja, La'),
    ('AEAT_2024_resumen_VAL.html', '2024/jrubik15ac08b71fd85f681bc9ee07cd963b36c763ad2d.html', 'Comunitat Valenciana'),
    ('AEAT_2024_decilas_AND.html', '2024/jrubikfcaf0498906ddcb0eee7aa8875e1babf3442e967.html', 'Andalucía'),
    ('AEAT_2024_decilas_ARA.html', '2024/jrubikf3d95cc8e321252f5de744bebdad3e1c6f7d35e03.html', 'Aragón'),
    ('AEAT_2024_decilas_AST.html', '2024/jrubik661049df37377da55622b0b06363782292f7c576.html', 'Asturias, Principado de'),
    ('AEAT_2024_decilas_BAL.html', '2024/jrubikfbc7768a78cb59100db5c61a5fb4a7f2edcdb5da.html', 'Balears, Illes'),
    ('AEAT_2024_decilas_CAN.html', '2024/jrubikf6416866184a5f6e89116395e448849e49e6a0d05.html', 'Canarias'),
    ('AEAT_2024_decilas_CNT.html', '2024/jrubik8bf43875ee237e5841abbc9a498127d015f6bf7.html', 'Cantabria'),
    ('AEAT_2024_decilas_CLM.html', '2024/jrubikf79af7539e2caaccfa75874715b9c81368e8d8842.html', 'Castilla - La Mancha'),
    ('AEAT_2024_decilas_CYL.html', '2024/jrubik487ad0d4c5484b0a9bed73cf8ab6f8e95ad8d7b3.html', 'Castilla y León'),
    ('AEAT_2024_decilas_CAT.html', '2024/jrubik7afdc5bea0db00d40ca2e785c15a78ce2e0b8dea.html', 'Cataluña'),
    ('AEAT_2024_decilas_EXT.html', '2024/jrubikf10ad5ee263278db57f006d18544aabd30a834a68.html', 'Extremadura'),
    ('AEAT_2024_decilas_GAL.html', '2024/jrubik7a39c1e885dd1b7701df821697eed06e8a5d629a.html', 'Galicia'),
    ('AEAT_2024_decilas_MAD.html', '2024/jrubikf75afc7c1ff8fd00411b15338b0f7a760fffdabe0.html', 'Comunidad de Madrid'),
    ('AEAT_2024_decilas_MUR.html', '2024/jrubik11f9c96d022d89e54e803fdea74fb5e491bd653c.html', 'Región de Murcia'),
    ('AEAT_2024_decilas_RIO.html', '2024/jrubikf34dae48b7ca1a8e2a8251ac19aaf5f13f4e3bebb.html', 'Rioja, La'),
    ('AEAT_2024_decilas_VAL.html', '2024/jrubikf6d18848a1e736c626fe236127ef66c995dc0e22e.html', 'Comunitat Valenciana'),
    ('AEAT_2023_composicion_decilas.html', '2023/jrubikf4669c1e063853d129763758aab2caa79cd663f68.html', None),
    ('AEAT_2023_declarantes_acum_decilas_ccaa.html', '2023/jrubik45984345fb361e563348a4405192f167be227383.html', None),
    ('AEAT_2023_patrimonio_acum_decilas_ccaa.html', '2023/jrubikf64441a9e3a3777058e36dc97ef158d05d57cbffe.html', None),
    ('AEAT_2023_recaudacion_ip_itsgf.html', '2023/jrubikf2407f6da0e5b143a7fd37510a2cfaca014c9e377.html', None),
    ('AEAT_2024_composicion_decilas.html', '2024/jrubikf18cfba93d78fa5d318c44933e420639196e52d73.html', None),
    ('AEAT_2024_declarantes_acum_decilas_ccaa.html', '2024/jrubik42872bf899e677e9db1a8a52bddd0b75f2f783ac.html', None),
    ('AEAT_2024_patrimonio_acum_decilas_ccaa.html', '2024/jrubikf230df4586ef25712bc307e79a423446ef370bc14.html', None),
    ('AEAT_2024_recaudacion_ip_itsgf.html', '2024/jrubikf2407f6da0e5b143a7fd37510a2cfaca014c9e377.html', None),
]


def main():
    RAIZ.mkdir(exist_ok=True)
    fallos = []
    for nombre, ruta, ccaa in PAGINAS:
        destino = RAIZ / nombre
        if destino.exists() and destino.stat().st_size > 5_000:
            print(f"{nombre:<48} ya estaba")
            continue
        try:
            with urllib.request.urlopen(urllib.request.Request(BASE + ruta, headers=UA), timeout=60) as r:
                html = r.read().decode("utf-8", errors="ignore")
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            print(f"{nombre:<48} ERROR {e}")
            fallos.append(nombre)
            continue
        titulo = re.search(r"<title>(.*?)</title>", html, re.S | re.I)
        titulo = re.sub(r"\s+", " ", titulo.group(1)) if titulo else ""
        if ccaa and ccaa.split(",")[0] not in titulo:
            print(f"{nombre:<48} AVISO: la página no es de {ccaa} (título: {titulo[:80]})")
            fallos.append(nombre)
        destino.write_text(html, encoding="utf-8")
        print(f"{nombre:<48} OK  {titulo[:70]}")
        time.sleep(1.0)
    zp = RAIZ.with_suffix(".zip")
    with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(RAIZ.glob("*.html")):
            z.write(f, f.relative_to(RAIZ.parent))
    print(f"\nListo: {zp}  (envíame este zip)")
    if fallos:
        print("Revisar a mano:", ", ".join(fallos))


if __name__ == "__main__":
    main()
