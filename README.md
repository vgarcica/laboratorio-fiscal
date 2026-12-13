# fiscal_ccaa — tipos efectivos simulados de IP, ITSGF e ISD por CCAA

**Laboratorio interactivo:** <https://vgarcica.github.io/laboratorio-fiscal/> · **Zenodo (v1.0.0):** <https://doi.org/10.5281/zenodo.25138892> (todas las versiones: <https://doi.org/10.5281/zenodo.25138891>)

Paso 2 del estudio de sensibilidad recaudatoria de la imposición patrimonial autonómica.
Produce, para las 15 CCAA de régimen común y cada ejercicio de devengo, la cuota y el tipo
efectivo de contribuyentes tipo con una distribución fija. Es la variable de tratamiento
exógena (tipo simulado) para el paso 5 y el núcleo de cálculo del laboratorio interactivo.

## Uso rápido (sin instalar nada más que Python 3.10+)

Descomprime el zip, abre una terminal en la carpeta `fiscal_ccaa` y ejecuta:

```
python3 -m motor.calcular ip  --ccaa CAT --anio 2025 --patrimonio 5000000          # un caso IP + ITSGF
python3 -m motor.calcular ip  --ccaa MAD --anio 2025 --patrimonio 20000000 --rendimiento 0.01
python3 -m motor.calcular isd --ccaa AND --anio 2026 --base 800000 --vivienda 200000  # una herencia
python3 -m motor.calcular isd --ccaa AST --anio 2026 --base 800000 --donacion
python3 -m motor.calcular comparar --anio 2025 --patrimonio 5000000                # las 15 CCAA
python3 -m motor.escenario ip  --anio 2025 --factor-tipos 1.10                     # ¿y si +10 % de tipos?
python3 -m motor.escenario isd --anio 2026 --bonif 0 --grupo II                    # ¿y sin bonificación?
python3 -m motor.panel --desde 2011 --hasta 2026                                   # regenera los paneles
```

En Windows usa `python` o `py` en lugar de `python3`. `--help` en cada orden lista las opciones.
Los tests (`python3 -m pytest -q`) necesitan además `pip install pytest`; los cálculos no.

## Paso 3: datos observados y recaudación agregada

```
python3 -m motor.extraer_estadisticas   # fuentes/estadisticas/ -> datos/*.csv (con contrastes internos)
python3 -m motor.ponderar               # validación agregada y sensibilidades mecánicas en M€
```

Datos (`datos/`):
- `ip_ccaa.csv`: declarantes e importes por CCAA y año 2011-2022 (base imponible, mínimo, base liquidable,
  cuota íntegra, ajuste por límite, cuota ajustada, bonificaciones, cuota a ingresar). Fuente: DGT, *El
  Impuesto sobre el Patrimonio en <año>*, anexo de distribución territorial (Excel 2011-2017, PDF 2018-2022).
  El lector de PDF se contrastó con el Excel en 2011-2017: 2.145 de 2.145 celdas coinciden.
- `ip_tramos.csv`: las mismas variables por 20 tramos de base imponible (total nacional).
- `ip_nacional_aeat.csv`: AEAT 2023-2024, total nacional (tramos y decilas).
- 2023-2024 por CCAA (en `ip_ccaa.csv`, fuente AEAT, resumen de cada comunidad) e `ip_itsgf_territorios.csv`
  (IP+ITSGF por territorio; el ITSGF de AND, CAT, GAL y MAD se obtiene restando la cuota del IP).
- `recaudacion_ccaa.csv`: recaudación en caja del IP y del ISD por CCAA 2012-2023 (Inspección General,
  Recaudación definitiva, anexo I; 2012-2013 de *Las Haciendas Autonómicas en cifras*). Contrastada con la
  tabla 3 y con la columna del año anterior de la publicación siguiente. Ojo: la caja del año t corresponde
  sobre todo al devengo t-1 en el IP.
- `erratas_estadisticas.csv`: incoherencias de las fuentes (p. ej., 2011: el número de declarantes de la tabla
  territorial de base imponible no cuadra con el total nacional).

Ponderación (`motor/ponderar.py`): para cada CCAA-año se reponderan los 20 tramos nacionales con dos parámetros
(`w_k ∝ n_k·exp(θ1·x+θ2·x²)`, x = log de la base media del tramo) hasta reproducir la base imponible media y
la cuota íntegra declaradas; el límite conjunto se aplica con la fracción nacional de cuota reducida por tramo,
escalada por CCAA para reproducir la cuota ajustada. Validación fuera de muestra: base liquidable (error
mediano 0,7 %) y cuota a ingresar tras bonificaciones (p90 < 1 %), que contrasta las reglas de bonificación.
Las sensibilidades son mecánicas: la banda inferior supone que el límite absorbe toda subida de los afectados.
2023-2024: se usa la forma por tramos de 2022 (la AEAT no publica los 20 tramos) recalibrada por CCAA. ITSGF:
la fracción de su cuota reducida por el límite conjunto es min(0,8; MU × fracción del IP), con MU calibrado con
el ITSGF de Madrid 2022 (555 M€); Madrid 2023-2024 queda como validación (error de -4 % y -6 %). Limitación:
en AND, GAL y CNT (bonificaciones que dependen del ITSGF o de un umbral) el error es del 25-60 % porque la cola
alta de cada CCAA no queda fijada por dos momentos; mejora prevista: usar las decilas AEAT por CCAA.
Salidas: `validacion_agregada_ip.csv`, `sensibilidad_mecanica_ip.csv` (CCAA y Estado) y
`sensibilidad_estratos_ip.csv` (6 estratos de base imponible).

## Pasos 4-5: comportamiento y movilidad (primera tanda)

`python3 -m motor.comportamiento` → tipo simulado a distribución fija, regresiones con efectos fijos, descomposición
de la recaudación en las reformas y controles sintéticos (Madrid-ITSGF 2022, Andalucía 2022). Resultado
principal y su límite: con datos agregados del IP la obligación de declarar contamina
la base y el número de declarantes; la descomposición de las reformas da una compensación del 23-31 % en el año.

## IRPF, armonización y panel (15/11/2026)

```
python3 -m motor.parsear_irpf_hacienda   # escalas autonómicas del capítulo IV -> params/irpf_autonomico.json
python3 -m motor.irpf --comparar --anio 2024 --general 150000 --ahorro 50000
python3 herramientas/descargar_aeat_irpf_cuotas.py --anio 2024   # base liquidable y cuota íntegra por tramos (AEAT)
python3 -m motor.ahorro_agregado         # agregado del ahorro: calibración y validación
python3 -m motor.armonizacion            # armonización completa del IP
node herramientas/probar_panel.js        # cifras que calcula el panel, sin navegador
```

Cobertura, errores de calibración y lo que queda en gris: `COBERTURA.md`, sección IRPF.

## Estructura

```
params/estado.json          normativa estatal IP, ITSGF y escala del ahorro del IRPF (límite conjunto)
params/estado_isd.json      normativa estatal ISD (tarifa art. 21, reducciones art. 20, coeficientes art. 22)
params/ccaa_ip/<COD>.json   regímenes autonómicos del IP por intervalos de vigencia (ver ESQUEMA.md)
params/ccaa_isd/<COD>.json  regímenes autonómicos del ISD
params/overrides_ip.json    bonificaciones complejas fijadas a mano con su fuente
motor/ip.py                 liquidación IP + ITSGF (límite conjunto, bonificaciones fija/umbral/variable)
motor/isd.py                liquidación ISD (reducciones, tarifa, coeficiente, bonificaciones por tramos)
motor/calcular.py           calculadora de un caso con desglose y comparativa entre CCAA
motor/escenario.py          escenarios contrafactuales (tipos, bonificación, mínimo): efecto CCAA vs Estado
motor/extraer_estadisticas.py  paso 3: libros DGT, AEAT y recaudación -> datos/*.csv
motor/ponderar.py           paso 3: distribución por CCAA, validación agregada y sensibilidades en M€
motor/comportamiento.py     pasos 4-5: tipo simulado fijo, efectos fijos, descomposición y control sintético
motor/movilidad_irpf.py     movilidad con el IRPF por CCAA (>601.000 €) y tipo máximo autonómico
motor/irpf_tipos.py         tipo marginal máximo autonómico del IRPF 2011-2026 (Cap. IV)
motor/sucesiones_agregado.py  ISD agregado: defunciones INE + riqueza EFF -> recaudación simulada y escenarios
motor/sucesiones_plantilla.py ISD v2: herederos de Cataluña 2023 como plantilla (el que usa el laboratorio)
motor/sucesiones_anios.py   ISD v2 con las plantillas de 2013 a 2016: banda por año y validación cruzada
motor/panel.py              rejilla de contribuyentes tipo -> salidas/panel_*.csv
motor/trocear_pdf.py        PDF Hacienda Cap. IV -> texto literal troceado por impuesto y CCAA
motor/consolidar_ip.py      extracciones anuales -> regímenes fusionados
motor/validar_tarifa.py     comprobación de consistencia acumulada de una tarifa transcrita
tests/                      pytest
```

## Convenciones

- Año = devengo (31-dic). El IP de 2008-2010 está suprimido (bonificación estatal del 100 %).
- Tarifas como filas `[base_desde, cuota_publicada, tipo_marginal]`. Toda tarifa se valida integrando
  los tipos y comparando con la cuota publicada en cada umbral (±0,02 €): un error de transcripción
  en un umbral o un tipo rompe la igualdad y se detecta.
- Contribuyente tipo del IP: base imponible B (ya descontadas vivienda habitual hasta 300 k y
  exenciones); renta del ahorro = r·B con r ∈ {sin límite, 1 %, 3 %}; sin elementos no productivos.
  El límite conjunto IRPF+IP(+ITSGF) ≤ 60 % de la base del IRPF, con reducción máxima del 80 %.
- Contribuyente tipo del ISD: heredero de grupo I (18 años), II (30 años) o III (sobrino), patrimonio
  preexistente < 402.678,11 €, herencia sin vivienda habitual, empresa familiar ni discapacidad.
- Reparto de la recaudación: IP → CCAA; ITSGF → Estado.

## Uso

```
python3 -m pytest -q tests/
python3 -m motor.panel --desde 2011 --hasta 2025
```

## Estado de verificación

Ver `_meta` de cada JSON y el campo `provisional` de cada régimen. Un régimen deja de ser
provisional cuando sus parámetros coinciden en dos fuentes independientes (AEAT y Hacienda
Cap. IV) y la liquidación reproduce los ejemplos del Panorama REAF del año.

## Cómo citar

García Carrasco, V. (2026). *Laboratorio fiscal de la tributación del capital* (versión 1.0.0) [Software]. Zenodo.
https://doi.org/10.5281/zenodo.25138892

Ese DOI corresponde a la versión 1.0.0, con la que se obtienen las cifras publicadas hasta ahora. El DOI
https://doi.org/10.5281/zenodo.25138891 lleva siempre a la versión más reciente. Los datos de cita están también en
`CITATION.cff` (botón «Cite this repository» de GitHub).

## Licencia

Código, parámetros y laboratorio: licencia MIT (`LICENSE`). Los datos derivados de fuentes oficiales (AEAT, Ministerio
de Hacienda, INE, Banco de España y demás, ver `biblio/FUENTES.md`) mantienen las condiciones de reutilización de su fuente.
