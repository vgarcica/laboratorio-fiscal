# Cobertura y validación — v0.3 (1-dic-2026)

## IP + ITSGF: 240 de 240 CCAA-año (2011-2026) — COMPLETO

Fuentes: Hacienda, *Tributación Autonómica. Medidas*, Cap. IV de los 16 años (texto literal, tarifas parseadas
automáticamente y validadas por consistencia acumulada; `motor/parsear_ip_hacienda.py`, `motor/construir_ip_final.py`);
AEAT Manual práctico / ayuda Patrimonio 2019-2025 (precedencia en 2023-2025 y cotejo en 2019-2025).
Mínimos y bonificaciones 2011-2018 y 2026 leídos del Cap. IV; bonificaciones generales en `params/overrides_ip.json`.

Cronología resumida de escalas propias: AND 2011-2023 (+10 % 2011, +21 % 2012-2020, +10 % 2021, redondeada 2022-2023);
BAL 2011-; AST 2012-; CAT 2012- (transitoria de 9 tramos 2022-); EXT 2012-; GAL 2013-2018 (x1,2) y 2021-2022 (máx. 2,5 %);
MUR 2013-2024; CNT 2017-; VAL 2016-. Resto: estatal.
Bonificaciones generales: MAD 100 % 2011-2022 y variable 2023-; BAL y VAL 100 % solo 2011; RIO 50 % 2015-2017, 75 % 2018-2019,
variable 2025-; AND 100 % 2022 y variable 2023-; GAL 25 % 2022 y 50 %-ITSGF a pagar 2023-; EXT 100 % 2023-; CNT umbral 2024-; MUR variable 2025-.

### Validación REAF IP (2018, 2019, 2021, 2022, 2024, 2026) y microdatos IEF (2016-2023)
- **REAF (315 casos tipo):** 299 de 315 al céntimo; 10 discrepancias por normas posteriores al cierre editorial del REAF:
  - AND 2022 (3): bonificación 100 % por DL 7/2022 de septiembre. La cuota íntegra sí coincide (escala redondeada).
  - AND 2024 (2): tarifa estatal por la DT 5ª / Ley 7/2024. Misma carga total; cambia el reparto CCAA/Estado.
  - CNT 2024 (2): Ley 3/2024 (efectos 30-12-2024), bonificación variable por encima de 3,7 M.
  - VAL 2026 (3): mínimo exento 2 M desde el 11-8-2026 (REAF usa 1 M).
- **Discrepancia del REAF en Galicia ≥ 4 M€ (6 casos: 2024 y 2026, BI = 4, 15 y 40 M€):** el Panorama REAF descuenta el ITSGF *bruto* de la bonificación del 50 %, pero la DT 3ª.Dos de la Ley 10/2023 ordena minorar el 50 % en el importe *a pagar* del ITSGF (tras aplicar ese 50 %), es decir `max(0, min(0,5 × IP_tl, IP_tl − ITSGF))`. Contrastado el 1/12/2026 sobre 1.747 declaraciones reales del Modelo 714 de Galicia 2023 en el Panel de Hogares IEF–AEAT–INE: el motor v2 acierta el 93,7 % de las declaraciones individuales y cuadra la recaudación gallega con −0,79 % (84,9 frente a 85,6 M€).
- **Art. 31.Uno LIP (bienes improductivos):** corregido el 1/12/2026 en `motor/ip.py` para excluir la cuota de bienes improductivos (`frac_no_productiva`) tanto de `suma_cuotas` como de la base reducible del IP y del ITSGF; contrastado sobre las 284.760 declaraciones reales del Modelo 714 (2016–2023) del Panel de Hogares IEF–AEAT–INE.
- Erratas del Cap. IV detectadas y corregidas: VAL 2016-2017 (columna de cuota estatal con tipos valencianos; cuota recalculada por integración) y BAL 2015-2017 / 2023 (tercer umbral 340.937,94 en lugar de 340.937,04).

## ISD: 240 de 240 CCAA-año (las 15 CCAA de régimen común, 2011-2026)

Validación contra REAF 2018, 2019, 2021, 2022 y 2026 (herencia de 800.000 € con vivienda de 200.000 € y donación de
800.000 € en metálico a hijo de 30 años): 147 de 150 casos cuadran al céntimo. Las 3 diferencias son normas aprobadas
después de la fecha de cierre del Panorama REAF (se modela la norma vigente a 31-12):
- AND 2019 donación: DL 1/2019 (vigor 11-4-2019), bonificación 99 % inter vivos I-II.
- ARA 2018 herencia: Ley 10/2018 (vigor 1-11-2018), reducción propia hasta 500.000 €.
- CYL 2021 herencia: Ley 3/2021 (vigor 9-5-2021), bonificación 99 % mortis causa I-II.

Tipos de regla añadidos al motor: media ponderada por tramos (con % medio publicado, Cataluña), umbral sobre base
liquidable (La Rioja), reducción adicional sobre el exceso con máximo (Cataluña 2011-2013), complemento del total de
reducciones hasta un importe (Aragón, Castilla y León), vivienda por tramos de valor (Andalucía, Asturias), bonificación
por tramos de cuota con exceso (Canarias), deducción que limita la cuota a un % de la base y bonificaciones encadenadas
(Baleares: 1 % de la BI en sucesiones 2011-2015, 7 % de la BL en donaciones 2011-2024).
Requisitos no comprobables con el contribuyente tipo (patrimonio preexistente del donatario, escritura pública, origen
de fondos, valor de referencia) se suponen cumplidos; cada fichero lo indica en `notas`.

## Paso 3: datos observados (IP 2011-2024 por CCAA; recaudación IP e ISD 2012-2023)

- Libros DGT del IP 2011-2022: 12 años × 15 CCAA × 8 variables, más 20 tramos nacionales. Lector de PDF
  validado contra el Excel 2011-2017 (2.145/2.145 celdas).
- 2023-2024 por CCAA: AEAT, resumen de cada comunidad (68 páginas) e IP+ITSGF por territorio.
- Recaudación IP e ISD por CCAA 2012-2023 completa (16 filas por año e impuesto, suma = total).
- Erratas de fuente: 2011, número de declarantes de la tabla territorial de base imponible (59.990 frente a
  129.400 del total nacional; se usa el de base liquidable); 2016, filas de bonificaciones ausentes en
  ARA/AST/BAL/VAL (3 M€ de diferencia con el total).
- ISD: no hay estadística oficial por tramos; la ponderación del ISD queda pendiente (defunciones INE + EFF).

## ISD agregado (10/11/2026)
- Defunciones INE 2009-2024 y EFF 2008-2024 incorporadas; `motor/sucesiones_agregado.py`.
- Corrección: AND 2018-2021, la reducción hasta 250.000 € de los grupos III-IV es solo para discapacidad.
- Grupo III cotejado con el cap. IV en las 15 CCAA (23/11/2026): subgrupos hermanos, sobrinos y tíos, afines (`Heredero.subgrupo`); reparto de Cataluña 2016. Sin casos tipo del REAF para el grupo III. Sin modelar: bonificaciones condicionadas de Valencia 2026 y las de La Palma y Lorca.

## Decisiones de modelización
- Límite conjunto del ITSGF con cuota íntegra del IP antes de bonificaciones (modelo 718 casilla 152; DGT V0420-23).
- AND 2023 (opción diferencia/100 %): se modela la diferencia (misma carga total).
- ISD: sin ajuar doméstico (como REAF); el grupo II de los casos tipo es un hijo. El cónyuge (`Heredero.conyuge`) tributa
  como un hijo salvo en Cataluña (bonificación del 99 % desde 2014; reducción de 500.000 € en 2011-2013) y Canarias
  (reducción de 40.400 € desde 2012), revisado con el capítulo IV de 2023; sin modelar, la mejora de la vivienda del
  cónyuge en Galicia y el aumento por hijos menores en Aragón. Reducción catalana de 75 años o más (275.000 €):
  todos los grupos en 2011-2013 y grupo II desde 2014.
- Distribución fija nominal en el panel; la versión real (deflactada) queda como decisión para el paso 3.

## IRPF (15/11/2026)

### Escalas
- **Autonómicas de la base general: 240 de 240 comunidades-año (2011-2026).** `motor/parsear_irpf_hacienda.py` las
  extrae del capítulo IV y las autoverifica como en el IP (la integración de tipos debe dar la cuota publicada en
  cada umbral, ±0,02 €, y la columna «resto» debe casar con los umbrales). 237 cuadran tal cual. Tres llevan una
  cifra del texto corregida por la integración: CLM 2014 (cuota 7.083,79 → 7.863,79), CNT 2014 (10.983,29 →
  10.938,29) y MUR 2022 (el texto da 8.716,67 € de cuota en 60.000 €; la tabla integra 8.625,83). Las dos primeras
  son transposiciones de dígitos. **La de Murcia es dudosa**: puede ser errata del capítulo o de la propia ley;
  conviene cotejarla con la Ley de Murcia (afecta en 90,84 € a las cuotas de más de 60.000 €).
  El tipo máximo coincide en los 240 casos con la extracción independiente de `motor/irpf_tipos.py`.
- **Estatal general** (art. 63.1 Ley 35/2006), cotejada en el BOE: los 16 ejercicios. 2011, 2016-2020 y 2021-2026, en
  el texto consolidado por fechas; 2012-2014, con el gravamen complementario de la disposición adicional 35.ª (RDL
  20/2011, tablas leídas el 16/11/2026), que el motor suma a la escala; 2015, con la escala transitoria de la
  disposición adicional 31.ª (RDL 9/2015).
- **Ahorro** (arts. 66.1 y 76; las comunidades no pueden cambiarla): cotejada en el BOE y en el manual de Renta de la
  AEAT. En 2012-2014 la parte estatal lleva el gravamen complementario (2, 4 y 6 puntos); en 2015 la estatal es 9,5 /
  10,5 / 11,5 % y la autonómica 10 / 11 / 12 % (la tabla estatal de 2015 no aparece en el HTML del BOE y se obtiene por
  diferencia con la suma, que sí aparece). El art. 76 solo se pudo leer para 2011, 2015 y 2024: en el resto se toma
  igual al estatal. **Corrección del 16/11/2026**: `params/estado.json` tenía para 2015 la escala previa al RDL 9/2015
  (20/22/24 %); es 19,5/21,5/23,5 %. Solo afecta a los contribuyentes tipo con rendimiento en 2015.
- **No modelado**: reducciones de la base, deducciones, tributación conjunta, mínimos familiares y mínimos propios
  de algunas comunidades (se aplica el mínimo estatal del contribuyente: 5.151 € hasta 2014 y 5.550 € después).

### Agregado del ahorro (2024)
- Datos: AEAT, Estadística de los declarantes del IRPF por tramos de renta y comunidad: base liquidable del ahorro y
  cuota íntegra del ahorro, estatal y autonómica (`herramientas/descargar_aeat_irpf_cuotas.py`; descargados
  2011-2024). Extracción de 2024 en `datos/irpf_cuotas_tramos.csv`.
- Método (`motor/ahorro_agregado.py`): lognormal dentro de cada tramo de renta, con la dispersión calibrada para
  reproducir la cuota declarada; donde la cuota declarada es menor que la de la base media (el mínimo personal cubre
  parte de la base), un factor fijo.
- **Error de calibración.** Dentro de muestra, cero por construcción (13.226 M€ de cuota en las 15 comunidades).
  Fuera de muestra, con la dispersión calibrada solo con el total nacional: error absoluto por comunidad del 0,3 %
  en mediana y del 1,0 % como máximo (Cantabria). Sin dispersión (escala sobre la base media): 1,3 % y 4,3 %.
- Secreto estadístico: en seis comunidades (ARA, AST, BAL, CNT, CLM, CYL) la AEAT no publica la cuota del tramo de más
  de 601.000 €. Se obtiene por diferencia con el total de la comunidad (543 M€, el 4,1 % de la cuota).
- Límites: efecto mecánico; un punto más en todos los tramos da 576 M€. No hay respuesta de comportamiento, que en
  las ganancias patrimoniales es grande. La distribución dentro de cada tramo es un supuesto: los escenarios con
  umbrales muy altos (por encima de 1 M€) dependen de la cola de la lognormal, que no se puede contrastar.

### Secreto estadístico
La AEAT oculta celdas con pocas declaraciones («SE»): casi siempre el tramo de más de 601.000 € de las comunidades
pequeñas y, para que no se pueda deducir, otro tramo. `ahorro_agregado.fusionar` funde los tramos altos ocultos en
uno y le asigna el resto hasta el total publicado del territorio, de modo que base y cuota se refieren a los mismos
declarantes. En 2024 afecta a la cuota del ahorro de seis comunidades (543 M€, el 4,1 %).

### Agregado del trabajo (base general, 2024)
- Datos: base liquidable general y cuota íntegra general, parte estatal y parte autonómica, por tramos de renta y
  comunidad (misma descarga).
- Método (`motor/trabajo_agregado.py`): lognormal dentro de cada tramo con la dispersión que da su anchura (la del
  tramo abierto se calibra) y un mínimo personal y familiar medio por tramo y comunidad, calibrado para reproducir la
  cuota íntegra **estatal** declarada (63.095 M€ en las 15 comunidades).
- **Error de calibración.** La cuota **autonómica** no se usa: se predice con la escala propia de cada comunidad y se
  compara con la declarada. Error absoluto por comunidad en 2024: 0,26 % en mediana y 1,57 % como máximo (Comunitat
  Valenciana; le siguen Madrid, Andalucía y Galicia, que tienen mínimos autonómicos propios que el modelo no recoge).
  Sin dispersión en los tramos cerrados: 0,43 % y 1,24 %; con el doble: 0,41 % y 2,74 %.
- Escenarios: un punto más en todos los tramos estatales da 4.299 M€, igual al 1 % de la base menos los mínimos. **Un
  punto solo en el último tramo (más de 300.000 €) da 94 M€, entre 90 y 127 según la dispersión supuesta**: los cambios
  que solo afectan a rentas de más de 150.000 € no se pueden acotar mejor con estos datos.
- No modelado: deducciones, reducciones, tributación conjunta, comportamiento.

### Validación por ejercicios (2011-2024)
`python -m motor.irpf_validacion` repite las dos validaciones fuera de muestra en los 14 ejercicios
(`datos/irpf_validacion_anios.csv`). Error mediano por comunidad: del 0,14 % al 0,74 % en el ahorro (máximo 2,29 %,
Murcia 2012) y del 0,05 % al 0,26 % en la base general (máximo 1,97 %, Comunitat Valenciana 2022). Como la prueba de
la base general usa cada año la escala autonómica de cada comunidad, valida de paso las 210 escalas de
`params/irpf_autonomico.json` de 2011 a 2024 y las estatales de 2012-2015.

## Armonización completa del IP (actualizado 01/12/2026, motor v2)
`motor/armonizacion.py`: tarifa y mínimo estatales como suelo y sin bonificaciones generales, 2024. Con límite
conjunto, +1.024 a +1.033 M€ para las comunidades (975 de las bonificaciones y unos 50–58 del suelo); sin límite, +4.184 M€.
El modelo simula 2 M€ de ITSGF residual frente a 26 M€ declarados: la pérdida del Estado está infraestimada.

## Fase 1.3: datos distributivos del Panel de Hogares IEF 2023 en el laboratorio (03/12/2026)
- Extracción en flujo del Módulo Inmobiliario 2023 (`herramientas/ief/extraer_inmobiliario.py` → `vivhab_2023.parquet` y `inm_pr_2023.parquet`, 57 MB en `C:\data\ief_microdatos\parquet\inmobiliario\`).
- 5 CSV agregados en `datos/` (`herramientas/ief/fase13_quien_paga_ief.py`), todos verificados con el protocolo de divulgación del IEF (`N >= 20`, solo 3 celdas en `20-49` y ninguna `< 20`; `tests/test_divulgacion_ief.py`):
  - `datos/ief_renta_riqueza_matriz.csv` y `ief_renta_riqueza_resumen.csv`: matriz empírica no paramétrica renta × riqueza sobre 37,7 M de adultos (2,81 M en muestra, 15 CCAA); sustituye la cópula gaussiana en «Quién lo paga» por defecto (`G.dist = 'ief'`).
  - `datos/ief_pat_no_declarantes.csv` y `ief_pat_no_declarantes_meta.csv`: 15 CCAA × 14 franjas de 50.000 € (`min(N)=73`) con exención individual de vivienda habitual (300.000 €, art. 4.Nueve LIP), exclusión de planes de pensiones (art. 4.Cinco), pasivos proporcionales (art. 25) y multiplicador fiscal/catastral calibrado por CCAA (`1,08×–1,67×`).
  - `datos/ief_irpf_tramos_ip.csv`: perfil observado de cuota IRPF de declarantes M714 por 11 tramos de base imponible (`min(N)=420`) y 4 umbrales Zucman (`10–100 M€`, `min(N)=324`: `IRPF/W = 0,237 %` desde 100 M€).
- Modo `Legacy (EFF + cópula)` conservado en vivo en el conmutador `#g-dist` y copia v2 congelada en `laboratorio/legacy.html`.


