# Cobertura y validación — v0.2 (6-nov-2026)

## IP + ITSGF: 240 de 240 CCAA-año (2011-2026) — COMPLETO

Fuentes: Hacienda, *Tributación Autonómica. Medidas*, Cap. IV de los 16 años (texto literal, tarifas parseadas
automáticamente y validadas por consistencia acumulada; `motor/parsear_ip_hacienda.py`, `motor/construir_ip_final.py`);
AEAT Manual práctico / ayuda Patrimonio 2019-2025 (precedencia en 2023-2025 y cotejo en 2019-2025).
Mínimos y bonificaciones 2011-2018 y 2026 leídos del Cap. IV; bonificaciones generales en `params/overrides_ip.json`.

Cronología resumida de escalas propias: AND 2011-2023 (+10 % 2011, +21 % 2012-2020, +10 % 2021, redondeada 2022-2023);
BAL 2011-; AST 2012-; CAT 2012- (transitoria de 9 tramos 2022-); EXT 2012-; GAL 2013-2018 (x1,2) y 2021-2022 (máx. 2,5 %);
MUR 2013-2024; CNT 2017-; VAL 2016-. Resto: estatal.
Bonificaciones generales: MAD 100 % 2011-2022 y variable 2023-; BAL y VAL 100 % solo 2011; RIO 50 % 2015-2017, 75 % 2018-2019,
variable 2025-; AND 100 % 2022 y variable 2023-; GAL 25 % 2022 y 50 %-ITSGF 2023-; EXT 100 % 2023-; CNT umbral 2024-; MUR variable 2025-.

### Validación REAF IP (2018, 2019, 2021, 2022, 2024, 2026): 305 de 315 al céntimo
Las 10 discrepancias son normas posteriores a la publicación del REAF (febrero-marzo):
- AND 2022 (3): bonificación 100 % por DL 7/2022 de septiembre. La cuota íntegra sí coincide (escala redondeada).
- AND 2024 (2): tarifa estatal por la DT 5ª / Ley 7/2024. Misma carga total; cambia el reparto CCAA/Estado.
- CNT 2024 (2): Ley 3/2024 (efectos 30-12-2024), bonificación variable por encima de 3,7 M.
- VAL 2026 (3): mínimo exento 2 M desde el 11-8-2026 (REAF usa 1 M).
Erratas del Cap. IV detectadas y corregidas: VAL 2016-2017 (columna de cuota estatal con tipos valencianos; cuota
recalculada por integración) y BAL 2015-2017 / 2023 (tercer umbral 340.937,94 en lugar de 340.937,04).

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
- Pendiente: revisar caso a caso los parámetros del grupo III (colaterales) de todas las CCAA.

## Decisiones de modelización
- Límite conjunto del ITSGF con cuota íntegra del IP antes de bonificaciones (modelo 718 casilla 152; DGT V0420-23).
- AND 2023 (opción diferencia/100 %): se modela la diferencia (misma carga total).
- ISD: sin ajuar doméstico (como REAF); grupo II = hijo; bonificaciones del cónyuge no modeladas.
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
- **Estatal general** (art. 63.1 Ley 35/2006), cotejada en el BOE consolidado: 2011, 2016-2020 y 2021-2026.
  **No disponibles 2012-2015**: falta cotejar el gravamen complementario de 2012-2014 (disposición adicional 35.ª)
  y la escala transitoria de 2015 (disposición adicional 31.ª, RDL 9/2015). `motor/irpf.py` lanza
  `EscalaNoDisponible` en esos años.
- **Ahorro** (arts. 66.1 y 76; las comunidades no pueden cambiarla): cotejada en el BOE (2011, 2016-2020, 2021-2022
  y los cuatro primeros tramos de 2023-2024) y en el manual de Renta de la AEAT (2024 completo, estatal y
  autonómica; 2025 estatal). El art. 76 solo se pudo leer para 2011 y 2024: en el resto se toma igual al estatal.
  El cotejo confirma la escala total que `params/estado.json` tenía «pendiente de cotejo» en todos los años
  comprobados; 2012-2015 siguen pendientes allí.
- **No modelado**: reducciones de la base, deducciones, tributación conjunta, mínimos familiares y mínimos propios
  de algunas comunidades (se aplica el mínimo estatal del contribuyente: 5.151 € hasta 2014 y 5.550 € después).

### Agregado del ahorro (2024)
- Datos: AEAT, Estadística de los declarantes del IRPF por tramos de renta y comunidad: base liquidable del ahorro y
  cuota íntegra del ahorro, estatal y autonómica (`herramientas/descargar_aeat_irpf_cuotas.py`; descargado solo
  2024). Extracción en `datos/irpf_cuotas_tramos.csv`.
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

### Agregado del trabajo: en gris
Hay datos de 2024 (base liquidable general y cuota íntegra general por tramos), pero no se ha calibrado ni validado.
Falta además modelizar mínimos familiares, reducciones y deducciones autonómicas.

## Armonización completa del IP (15/11/2026)
`motor/armonizacion.py`: tarifa y mínimo estatales como suelo y sin bonificaciones generales, 2024. Con límite
conjunto, +964 a +973 M€ para las comunidades (915 de las bonificaciones y unos 50 del suelo); sin límite, +4.125 M€.
El modelo simula 2 M€ de ITSGF residual frente a 26 M€ declarados: la pérdida del Estado está infraestimada.

