# Fuentes oficiales y bibliografía

`referencias.bib` contiene la bibliografía académica con notas de uso. Las fuentes estadísticas en bruto están en
`../fuentes/`; los ficheros pesados no viajan en el zip y se recuperan con los scripts de `../herramientas/`.

| Fuente | Organismo | Periodo | Dónde está | Cómo recuperarla |
|---|---|---|---|---|
| El Impuesto sobre el Patrimonio. Análisis de los datos estadísticos | Ministerio de Hacienda, DGT | 2011-2022 | `fuentes/estadisticas/libros_ip_excel` (Excel 2011-2017), `libros_ip_pdf` (PDF 2018-2022; no incluidos) y texto en `fuentes/txt` | `descargar_datos_paso3.py`, `descargar_datos_paso3_b.py` |
| Estadística de los declarantes del IP | AEAT | 2023-2024 | `fuentes/estadisticas/aeat_html`, `aeat_ccaa` | `descargar_aeat_ccaa.py` |
| Estadística de los declarantes del IRPF por CCAA y tramos | AEAT | 2011-2024 | `fuentes/estadisticas/irpf_ccaa` | `explorar_aeat_irpf.py`, `descargar_aeat_irpf.py` |
| Recaudación líquida por tributos cedidos | Ministerio de Hacienda | 2012-2023 | `fuentes/estadisticas/recaudacion_pdf` (no incluidos), texto en `fuentes/txt` | `descargar_datos_paso3.py` |
| Tributación Autonómica, capítulo IV | Ministerio de Hacienda | 2011-2026 | `fuentes/pdf` (no incluidos), texto en `fuentes/txt` | hacienda.gob.es, sección de financiación autonómica |
| Defunciones por CCAA, edad y estado civil | INE | 2009-2024 | `fuentes/estadisticas/suc` (no incluido); extracto en `datos/defunciones_ccaa.csv` | `descargar_ine_eff.py` |
| Encuesta Financiera de las Familias 2022, microdatos (cinco imputaciones y `databol`) | Banco de España | 2022 (renta de 2021) | `fuentes/eff_microdatos/` (no se publica: condiciones de uso); resultados agregados en `datos/eff_renta_riqueza.csv` y `datos/eff_base_ip.csv` | registro gratuito en app.bde.es/efs_www, pestaña «Microdatos»; `python -m motor.eff_renta_riqueza`; `python -m motor.eff_patrimonio` |
| Encuesta Financiera de las Familias, cuadro 1.B | Banco de España | 2008-2024 | igual; extracto en `datos/eff_riqueza_edad.csv` | `descargar_ine_eff.py` |
| ITSGF 2022 por comunidad (declarantes y recaudación) | Ministerio de Hacienda, nota de prensa de 20/09/2023 | 2022 | `fuentes/estadisticas/itsgf/hacienda_np_20230920_itsgf.txt`; `datos/itsgf_2022_ccaa.csv` | https://www.hacienda.gob.es/GabineteMinistro/notas%20prensa/2023/s.e.hacienda/20-09-23-np-impuesto-grandes-fortunas.pdf |
| Población residente por fecha, sexo y edad (Estadística Continua de Población, tabla 56940), 1/1/2025 | INE | 2025 | `fuentes/ine_56940.json`; extracto en `datos/poblacion_adulta_ccaa.csv` (18 o más años) | `descargar_ine_poblacion.py` |
| IPC general nacional, índice (serie IPC251852, base 2021), diciembre | INE | 2011-2024 | `fuentes/ine_ipc251852.json`; extracto en `datos/ipc_diciembre.csv` | `descargar_ine_ipc.py` |
| Impost sobre successions: càlcul de la quota final (xaxt-fghh) y composició de les herències (2jqq-fyu8) | Agència Tributària de Catalunya | devengo 2023 | `datos/isd_cat_2023_*.csv` (agregado) | https://analisi.transparenciacatalunya.cat/d/xaxt-fghh |
| Memoria de Beneficios Fiscales 2025 | Comunidad de Madrid | 2025 | verificadas el 15/11/2026 (página 16: 3.645 M€ *mortis causa*, 1.303 M€ *inter vivos*) | El enlace original (comunidad.madrid/sites/default/files/doc/hacienda/2025-presupuesto-libro-05-memoria-beneficios-fiscales.pdf) da 404 desde noviembre de 2026. Copia archivada: https://web.archive.org/web/20251217164345/https://www.comunidad.madrid/sites/default/files/doc/hacienda/2025-presupuesto-libro-05-memoria-beneficios-fiscales.pdf |
| Estadística del ISD (actividad 12.01.16) | Agencia Tributaria de Andalucía | 2005- | pendiente de descargar (BADEA) | https://www.juntadeandalucia.es/sites/default/files/2025-07/MT_12.01.16_ISD.pdf (ficha técnica) |
| Memòries tributàries de l'impost sobre successions (2011, 2013-2014, 2015, 2016), «L'impost sobre successions en xifres» (2023) y liquidación de beneficios fiscales de 2019 y 2023 | Generalitat de Catalunya, Direcció General de Tributs i Joc | 2011-2016, 2019, 2023 | `fuentes/estadisticas/isd_cat/*.pdf` (no incluidos; descargados el 18/11/2026 con un navegador: la web bloquea las descargas sin navegador, salvo los PDF) | https://record.bibliotecadigital.gencat.cat/handle/20.500.14345/392 (2011), /391 (2013-2014), /390 (2015), /389 (2016), /2515 (2023), /1962 (beneficios 2019); /2330 (beneficios 2023, descargado el 18/11/2026 por la tarde) |
| Panorama de la Fiscalidad Autonómica y Foral | REAF | 2019, 2022, 2024, 2026 | casos tipo en `validacion/` | economistas.es |
