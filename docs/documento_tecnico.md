---
title: "Laboratorio fiscal de la tributación del capital"
subtitle: "Documento técnico: fuentes, modelo, validación y limitaciones"
author: "Víctor García (Universitat Politècnica de Catalunya, Departamento de Estadística e Investigación Operativa)"
date: "Versión de 15 de diciembre de 2026"
lang: es
---

# 1. Qué es y para qué sirve

El laboratorio calcula cuánto cambiaría la recaudación de los impuestos sobre el capital si cambiaran sus normas: el
Impuesto sobre el Patrimonio (IP), el Impuesto Temporal de Solidaridad de las Grandes Fortunas (ITSGF), el Impuesto
sobre Sucesiones (ISD) y el IRPF. Cubre las 15 comunidades autónomas de régimen común y los ejercicios de 2011 a
2026. País Vasco y Navarra quedan fuera: tienen sus propias normas y su propia estadística, y desde 2023 también
exigen el ITSGF a sus residentes (Leyes 8/2023 y 9/2023).

Tiene cuatro piezas:

- una **calculadora**, que liquida el impuesto de un patrimonio o de una herencia en las 15 comunidades;
- un **configurador**, que estima el efecto de una reforma sobre la recaudación de cada comunidad y del Estado, y quién la paga por grupos de riqueza (con conmutador en vivo entre **Microdatos IEF 2023** y **Legacy · EFF + cópula**);
- unos **contribuyentes tipo**, que muestran a quién afecta cada reforma;
- un **histórico (2011–2026)**, que traza la evolución del tipo medio simulado en cada comunidad junto con los periodos de gobierno.

Este documento explica de dónde salen las cifras. Regla de trabajo: ninguna cifra se inventa. Lo que no se puede
medir con los datos disponibles aparece desactivado («en gris») con el dato que falta.

# 2. Fuentes

| Fuente | Contenido | Periodo |
|---|---|---|
| Ministerio de Hacienda, *Tributación Autonómica. Medidas*, capítulo IV | Normativa autonómica del IP, del ISD y del IRPF | 2011–2026 |
| Ley 19/1991 (IP), Ley 38/2022 (ITSGF), Ley 29/1987 (ISD), Ley 35/2006 (IRPF), en el BOE | Normativa estatal | 2011–2026 |
| Dirección General de Tributos, *El Impuesto sobre el Patrimonio* | Declarantes, bases y cuotas por comunidad y por 20 tramos | 2011–2022 |
| Agencia Tributaria (AEAT), Estadística de los declarantes del IP | Lo mismo, con el ITSGF y la composición del patrimonio | 2023–2024 |
| AEAT, Estadística de los declarantes del IRPF | Bases y cuotas por tramos de renta y comunidad | 2011–2024 |
| Ministerio de Hacienda, recaudación de tributos cedidos | Caja del IP y del ISD por comunidad | 2012–2023 |
| INE, defunciones; Banco de España, Encuesta Financiera de las Familias | Fallecidos por edad y estado civil; riqueza por edad (y modo Legacy) | 2009–2024 |
| INE, Estadística Continua de Población (tabla 56940) | Población adulta (18 o más años) por comunidad autónoma | 1/1/2025 |
| IEF, AEAT e INE, *Panel de Hogares* y *Módulo Inmobiliario* | Validación individual del IP (284.760 decl.), matriz conjunta renta × riqueza, vivienda habitual de no declarantes y perfil IRPF de declarantes de IP (agregados `N ≥ 20`) | 2016–2023 |
| REAF, *Panorama de la Fiscalidad Autonómica y Foral* | Casos tipo para validar el motor | 2018–2026 |

Contrastes externos: datos abiertos de la Agència Tributària de Catalunya (herencias devengadas en 2023) y Memoria de
Beneficios Fiscales de la Comunidad de Madrid para 2025.

# 3. El motor de liquidación

## 3.1. Patrimonio y Grandes Fortunas

Cada comunidad y año se describe con un fichero de parámetros: mínimo exento, tarifa y bonificaciones (240
regímenes). El motor sigue el orden legal:

1. base liquidable = patrimonio sujeto − mínimo exento;
2. cuota íntegra = tarifa de la comunidad (o la estatal, si no tiene propia);
3. **límite conjunto con el IRPF** (art. 31 de la Ley 19/1991): la cuota íntegra del IRPF más la del IP (excluida la parte correspondiente a elementos improductivos no susceptibles de generar rendimientos en IRPF, art. 31.Uno LIP) no pueden superar el 60 % de la base imponible del IRPF (sin las ganancias de elementos con más de un año). Si la superan, se rebaja la cuota del IP, pero nunca más del 80 %: siempre se paga al menos el 20 %. El motor admite una fracción improductiva explícita (`frac_no_productiva`), aunque en la calculadora y los contribuyentes tipo se supone 0 por simplificación (mientras que en la recaudación agregada del configurador su efecto medio ya viene absorbido en la cuota tras el límite publicada por la AEAT);
4. bonificaciones autonómicas (porcentaje fijo, por umbral o ligadas al ITSGF; en Galicia desde 2023, DT 3.ª de la Ley 10/2023, la bonificación del 50 % se minora en el ITSGF *a pagar* tras ese 50 %, verificado sobre las 1.747 declaraciones reales gallegas de 2023 en el Panel de Hogares IEF–AEAT–INE);
5. **ITSGF**: tarifa estatal sobre el patrimonio que supera 3 M€ de base liquidable (con 700.000 € de mínimo exento),
   con su propio límite conjunto (IRPF + IP + ITSGF ≤ 60 % de la base del IRPF, rebaja máxima del 80 %; la cuota del IP
   que entra es la íntegra tras su propio límite y antes de bonificaciones, según las consultas de la DGT V0420-23 y
   V0424-23). Se descuenta lo pagado por IP. Lo recauda el Estado.

**Validación.** El motor reproduce al céntimo 299 de los 315 casos tipo del REAF. Diez diferencias corresponden a
normas aprobadas después del cierre de cada edición del REAF (porque el motor aplica la norma vigente a 31 de diciembre)
y las otras seis a Galicia desde 4 M€ en 2024 y 2026, donde el REAF resta el ITSGF bruto mientras que la DT 3.ª de la
Ley 10/2023 y las 1.747 declaraciones reales gallegas de 2023 descuentan solo el ITSGF *a pagar* tras el 50 %. Además,
el motor se ha validado persona a persona sobre 284.760 declaraciones reales del Modelo 714 (2016–2023) en el Panel de
Hogares IEF–AEAT–INE.

## 3.2. Sucesiones

Mismo esquema: reducciones estatales y autonómicas, tarifa, coeficiente por patrimonio preexistente y bonificaciones.
Reproduce 147 de los 150 casos tipo del REAF (herencia y donación a un hijo). El cónyuge tributa como un hijo salvo
en las normas que le dan reglas propias (Cataluña: bonificación del 99 % desde 2014 y reducción de 500.000 € en
2011–2013; Canarias: reducción de 40.400 €); también se aplica la reducción catalana de 275.000 € para herederos de 75 o
más años. **Limitación**: los casos tipo solo cubren a los hijos; las reglas de hermanos y sobrinos no están
contrastadas en todas las comunidades.

## 3.3. IRPF

- **Escalas autonómicas** de la base general: extraídas del capítulo IV para las 15 comunidades y los 16 años (240 de
  240). Cada escala se autoverifica: la integración de los tipos debe dar la cuota publicada en cada umbral (±0,02 €).
  En tres casos una cifra del texto no cuadraba y se corrigió por integración (Castilla-La Mancha y Cantabria en 2014,
  Región de Murcia en 2022).
- **Escalas estatales** (general y del ahorro) y mínimo del contribuyente: cotejados en el BOE y en el manual de Renta
  de la AEAT para todos los años, incluidos el gravamen complementario de 2012–2014 y las escalas transitorias de 2015.
- **No modela**: deducciones, reducciones, tributación conjunta ni mínimos familiares. Sirve para calcular la cuota
  íntegra de una base dada, no para liquidar una declaración real.

# 4. De los contribuyentes tipo a la recaudación

El motor liquida a un contribuyente. Para pasar a millones de euros hace falta saber cuántos contribuyentes hay de
cada tamaño en cada comunidad. Las estadísticas solo dan totales por comunidad y, como mucho, distribuciones
nacionales por tramos. Este paso es el que más supuestos lleva.

## 4.1. Patrimonio (2011–2024)

La distribución nacional por 20 tramos de base se adapta a cada comunidad y año con dos parámetros:

$$w_k \propto n_k \exp(\theta_1 x_k + \theta_2 x_k^2)$$

donde $n_k$ es el número de declarantes del tramo $k$ y $x_k$ el logaritmo de su base media. Los dos parámetros se
eligen para reproducir la base media y la cuota íntegra declaradas de la comunidad. Después:

- la parte de la cuota que absorbe el límite conjunto en cada tramo es la nacional, escalada por comunidad para
  reproducir la cuota tras el límite declarada;
- para el ITSGF, esa fracción es min(0,8; MU × la del IP), con MU = 1,361 calibrado con la recaudación de Madrid en 2022
  (555 M€).

**Validación fuera de muestra.** La base liquidable no se usa para calibrar: el error mediano es del 0,7 % en
2011–2022. **Limitación**: en 2023–2024 la AEAT no publica los 20 tramos y se usa la forma de 2022; el ajuste es malo en
Andalucía, Galicia y Cantabria, cuyas bonificaciones dependen del ITSGF o de un umbral.

## 4.2. Sucesiones (2012–2023)

No hay estadística estatal de herencias. La única comunidad que publica sus autoliquidaciones con detalle es
Cataluña, y sus herederos de 2023 sirven de plantilla (`motor/sucesiones_plantilla.py`): 115.369 herederos de 52.178
herencias, por grupo de parentesco (descendientes menores de 21 años, cónyuges, resto del grupo II, grupos III y IV) y
tramo de base imponible.

- **Dentro de cada celda**, dos herederos con la dispersión que reproduce la cuota íntegra publicada de la celda; en
  el tramo de más de 2 M€, una cola de Pareto con el índice que da la media del tramo.
- **Otras reducciones** (vivienda, empresa familiar, seguros, discapacidad): la parte de la base que reducen se deduce
  de cada celda, restando de la base imponible la liquidable y la reducción por parentesco, y se mantiene igual en
  todas las comunidades y en la norma estatal.
- **Cónyuges**: el 59 % tiene 75 o más años (memoria catalana de 2016).
- **Patrimonio preexistente**: una fracción de los herederos de los grupos I y II tiene 1 M€; la fracción reproduce el
  cociente entre cuota tributaria y cuota íntegra de Cataluña.
- **Otras comunidades y años**: el número de herederos sigue a los fallecidos de la clase que corresponde a cada grupo
  (casados para los cónyuges, solteros para los grupos III y IV; INE). La base sigue a la renta media relativa de la
  comunidad por la riqueza media de los hogares de 65 o más años (EFF). En las herencias de más de 1 M€, la base total
  sigue al patrimonio de más de 2 M€ declarado en el Impuesto sobre el Patrimonio (distribución de la sección 4.1).

No hay factor de escala. El modelo anterior (dos hijos por fallecido, vivienda del 40 %, lognormal de la EFF) se
conserva en `motor/sucesiones_agregado.py` para comparar.

**Validación.**

- **Cataluña, fuera de muestra** (memorias de 2013 a 2016): la cuota se desvía entre el −8 % y el +5 %. Esto incluye
  2013, con la bonificación del 99 %, y 2014, el primer año de la Ley 2/2014. La base imponible queda entre un 8 % y
  un 19 % por encima.
- **Las 15 comunidades, 2012–2023**: la recaudación del impuesto (con donaciones) es 1,13 veces la caja simulada de
  las herencias; el modelo anterior simulaba 2,5 veces lo recaudado. La correlación temporal mediana es de 0,82 (más
  de 0,5 en 11 de 15 comunidades).
- **Coste de los beneficios autonómicos de 2023** frente a las cifras oficiales: 1.741 M€ en Cataluña, frente a los
  1.572 de la liquidación de beneficios fiscales (+11 %); 2.785 M€ en Madrid, frente a los 3.645 de la Memoria de
  2025 (−24 %).

**Por qué solo 2023, y qué pasa con otros años** (`motor/sucesiones_anios.py`). Los datos abiertos de Cataluña solo
tienen las herencias devengadas en 2023. Las memorias en PDF de la Generalitat publican el mismo cuadro, por grupo y
tramo, para 2013 a 2016. No se ha encontrado ninguna de 2012 ni de 2017 a 2022, y la de 2011 sigue el año de
presentación. El laboratorio usa 2023 porque es el año que simula, el más reciente y el que llega a tramos más altos. Los
otros años sirven para medir cuánto depende el resultado de esa elección:

| Cifra de 2023, M€ | Plantilla 2023 (la del laboratorio) | 2014 | 2015 | 2016 | Media de los cuatro años |
|:--|--:|--:|--:|--:|--:|
| Coste de los beneficios autonómicos, 15 comunidades | 8.951 | 8.159 | 8.747 | 9.137 | 8.749 |
| Coste en Madrid | 2.785 | 2.512 | 2.604 | 2.797 | 2.675 |
| Coste en Cataluña | 1.741 | 1.533 | 1.673 | 1.753 | 1.675 |
| Mínimo estatal del 100 % desde 1 M€ | 3.011 | 3.024 | 2.934 | 3.279 | 3.062 |

- **La forma del reparto es estable.** Las bases de 1 M€ o más (en euros de 2023, con el IPC) suman entre el 26,7 % y el
  27,6 % de la base en 2014–2016 y el 26,8 % en 2023. Las plantillas de 2014 a 2016 predicen la cuota catalana de 2023
  con un error de entre el +2 % y el +8 %.
- **El nivel no lo es**, y por eso no se promedia. Con esas plantillas la base de 2023 queda entre un 13 % y un 16 % por
  debajo de la declarada: hoy se presentan más autoliquidaciones por fallecido, y los inmuebles se valoran desde la Ley
  11/2021 con el valor de referencia del Catastro. Una media daría tres cuartas partes del peso a herencias de hace casi
  una década.
- **2013 no se puede usar.** Con reducciones de hasta 500.000 € y una bonificación del 99 %, las demás reducciones no se
  observan en la mayor parte de la base de los grupos I y II. Su plantilla se equivoca entre un +48 % y un +70 % al predecir los demás años.

Cuatro años de una sola comunidad no dan un margen de error formal: la tabla es una comprobación de robustez. Las
memorias, además, agrupan todas las bases de más de 800.000 €. Ese corte cuesta poco: si en 2023 se agrupan las de más
de 500.000 €, el coste total baja un 0,8 % y el mínimo desde 1 M€ sube un 2,6 %.

**Limitaciones y contraste con el Panel de Hogares IEF–AEAT–INE (Fase 1.2).** La plantilla supone que las demás comunidades tienen la composición de herederos y el peso de la
vivienda y de la empresa familiar de Cataluña. Baleares (recaudación 2,0 veces la simulada) y Canarias (0,6 veces) son
las que peor ajustan. Los microdatos del Panel de Hogares (tablas `Causantes` y `Herederos` 2022–2024, agregados en
`datos/ief_sucesiones_ccaa.csv` con todas las celdas publicadas por encima de 160 observaciones) confirman diferencias
regionales relevantes —por ejemplo, 2,19 herederos por causante en Cataluña y 2,24 en Baleares frente a 3,12 en Madrid y
3,43 en Andalucía, y un patrimonio medio del causante 1,73 veces superior en Baleares—. Sin embargo, al validar un modelo
alternativo de recaudación directa sobre `Causantes` frente a los datos oficiales de Cataluña (2023), Madrid (2025),
Andalucía (BADEA) y la recaudación de caja de las 15 comunidades, el ajuste empeora en 12 de las 15 comunidades por dos
límites estructurales del fichero `Causantes`: Aragón y Asturias dejan sin informar el grupo de parentesco en más del
98 % de los registros (suprimidos en el CSV) y la valoración patrimonial previa al fallecimiento en `5_Patrimonio`
(catastral reescalado) diverge del valor de referencia del ISD fuera de Cataluña, Baleares y Galicia. Siguiendo el
criterio de no degradar la validación empírica, los totales de recaudación de Sucesiones mantienen la plantilla
calibrada de Cataluña (léanse como órdenes de magnitud), mientras que el Panel se utiliza donde sí aporta ganancia neta
verificada: la distribución real de **«Quién lo paga»** por grupos de riqueza (apartado 5).

## 4.3. IRPF del ahorro (2024)

La AEAT publica, por comunidad y tramo de renta, el número de declarantes con base del ahorro, la base total y la
cuota del ahorro. No dice cómo se reparte la base dentro de cada tramo. Se supone una lognormal con la media observada
y se calibra su dispersión para que la escala vigente reproduzca la cuota declarada (13.226 M€ en las 15 comunidades).

**Validación fuera de muestra**: con la dispersión calibrada solo con el total nacional, el error por comunidad es del
0,27 % en mediana y del 1,04 % como máximo en 2024; de 2011 a 2024, el error mediano va del 0,14 % al 0,74 %.

**Secreto estadístico**: en las comunidades pequeñas la AEAT oculta el tramo de más de 601.000 €. Se recupera por
diferencia con el total publicado de la comunidad (543 M€, el 4,1 % de la cuota de 2024).

## 4.4. IRPF del trabajo (2024)

Igual que el ahorro, pero con la base general. Se calibra un mínimo personal medio por tramo y comunidad para
reproducir la cuota íntegra **estatal** (63.095 M€). La cuota **autonómica** no se usa: se predice con la escala de cada
comunidad. Error por comunidad: 0,26 % en mediana y 1,57 % como máximo; de 2011 a 2024, el error mediano no pasa del
0,26 %. **Limitación**: los cambios que solo afectan a rentas de más de 150.000 € dependen del reparto supuesto dentro
del tramo (un punto más en el tramo de más de 300.000 € da 94 M€, entre 90 y 127 según la dispersión).

# 5. Qué calcula cada palanca del configurador

Todos los escenarios usan los datos de 2024 (Sucesiones, de 2023) y comparan con la norma vigente.

**Impuesto estatal armonizado sobre el patrimonio.** Funciona como el ITSGF: cada contribuyente paga la mayor de dos
cuotas, la de su comunidad o la estatal, y el Estado cobra la diferencia. De partida, tramos y tipos son los del ITSGF.
Al aumentar el número de tramos, los tres vigentes no cambian y los nuevos se añaden por debajo, con umbrales desde
1 M€ y tipos menores que el primero; al reducirlo, se quitan los de abajo. Los tramos se pueden editar uno a uno.

**Normas autonómicas.** Tarifas, mínimo exento y bonificaciones de cada comunidad. Con el límite conjunto vigente se
da un intervalo: el valor alto supone que el límite absorbe la misma fracción de la cuota que hoy; el bajo, que absorbe
toda la subida de quienes ya lo tienen activo. Ejemplo: subir un 10 % todas las tarifas aporta entre 106 y 130 M€.

**Armonización completa.** Suprime las bonificaciones y pone como suelo la tarifa y el mínimo estatales del IP. Con
el límite vigente aporta entre 1.024 y 1.033 M€ a las comunidades, de los que 975 vienen de las bonificaciones.

**Límite conjunto.** Suprimirlo aporta 3.448 M€ según el modelo. Sin pasar por el modelo, con la cuota íntegra, el
número de declarantes, la recaudación de cada comunidad y el tope legal del 80 %, el efecto queda entre 2.902 y 3.633
M€: en las diez comunidades sin bonificación general es un dato (981 M€), y en las cinco que ligan la bonificación al
ITSGF se acota por arriba y por abajo.

**Límite parcial.** La barra fija la rebaja máxima (hoy, el 80 %). Como no se sabe cuántos contribuyentes de cada tramo
están en el tope, se dan dos cotas: la alta supone que la rebaja de todos baja en proporción; la baja, que solo baja la
de quienes superan el nuevo tope. El panel muestra el punto medio. Con una rebaja máxima del 40 %, el efecto mecánico va
de 1.468 a 1.719 M€. Por encima del 80 %, la rebaja adicional no puede pasar del exceso declarado que hoy el tope no
deja absorber (278 M€ en 2024).

**Tasa Zucman.** Impuesto mínimo estatal sobre los grandes patrimonios, en la línea de Zucman (2024): quien tenga un
patrimonio total igual o superior al umbral (10, 30, 50 o 100 M€; por defecto, 100 M€) y pague entre IRPF, IP e
ITSGF menos de un porcentaje de todo su patrimonio (1, 2, 3 o 4 %; por defecto, sin tasa) abona la diferencia al
Estado. A quien ya paga ese porcentaje o más, la tasa no le afecta. Se puede combinar con el límite conjunto vigente o
con su supresión, y no se suma sin más a ella: lo que ya se paga se descuenta, así que si se suprime el límite se paga
más Patrimonio y la tasa baja. En los contribuyentes tipo el cálculo es exacto; en la recaudación es una
**estimación**. Es efecto mecánico: el modo «con elusión» no la rebaja, porque ninguna reforma observada permite
estimar cómo se eludiría.

*Patrimonio de las grandes fortunas: microdatos (por defecto).* Alcázar, Cantó y García-Rodríguez (2026) usan los
microdatos del Panel de Hogares de la AEAT de 2023, con el patrimonio total declarado en el IP (base imponible más
exentos, a valores fiscales). Publican dos puntos de la cola: 14.902 personas con más de 10 M€, que suman 506.600 M€, y
538 con más de 100 M€, que suman 190.700 M€, y lo que pagan hoy de IP e ITSGF: el 0,20 % y el 0,15 % de su patrimonio.
El panel toma de ahí el número de personas y su patrimonio (30 y 50 M€, con una cola de Pareto entre los dos puntos) y lo
que ya pagan de IP e ITSGF. En cada escenario, eso que pagan cambia en la misma proporción que en el modelo agregado
para el mismo grupo (sin límite conjunto, se multiplica por unos 4). En el modo por defecto (**Microdatos IEF 2023**),
el IRPF sobre el patrimonio total de los grandes patrimonios se mide directamente en el cruce de `6_M714` y `2_Renta`
del Panel de Hogares IEF–AEAT–INE de 2023 (`datos/ief_irpf_tramos_ip.csv`, todas las celdas con más de 320 observaciones
muestrales): **0,67 %** desde 10 M€, **0,44 %** desde 30 M€, **0,37 %** desde 50 M€ y **0,24 %** desde 100 M€. Con ese
IRPF observado y el límite conjunto vigente, el 2 % desde 100 M€ aporta unos **3.076 M€** (y unos 2.119 M€ sin límite
conjunto; 5.019 M€ a precios de mercado de Forbes). En el modo **Legacy (EFF + cópula)** se conserva el cálculo
anterior, donde el IRPF por persona sale del modelo agregado (0,34 % del patrimonio por encima de 100 M€ como media
entre reparto proporcional y por declarante, con un resultado de **2.871 M€**, entre 2.270 y 3.470). La tasa nacional se
reparte entre comunidades según su patrimonio por encima del umbral en el modelo agregado.

*Estadística agregada (cota baja).* El mismo cálculo con la distribución del IP por tramos y los exentos de cada uno de
los 20 tramos de base imponible: cuadro 5 del libro de la DGT de 2022 (las celdas en secreto estadístico se recuperan
por diferencia con el total y con el texto del libro), con el nivel de 2024 de los cinco tramos de la AEAT. Los exentos
son del 60 % al 68 % de la base entre 0,7 y 50 M€, el 85 % y el 73 % entre 50 y 100 M€ y el 141 % por encima de 100 M€, y
se concentran en quienes tienen participaciones no cotizadas exentas (en el tramo de más de 100 M€, 75 de 123
declarantes). Con el límite vigente, el 2 % desde 100 M€ daría unos 1.060 M€. Es una cota baja porque el patrimonio
exento se reparte por igual dentro de cada tramo: por encima de 10 M€ el modelo agregado reproduce el número de
personas de los microdatos (15.094 frente a 14.902) pero no su patrimonio (401.000 frente a 507.000 M€), y por encima
de 100 M€ capta 333 de 538 personas y 86.000 de 191.000 M€.

*Otras estimaciones.* Con los mismos microdatos, Alcázar et al. (2026) estiman 2.700 M€ para un 2 % aplicado solo a la
parte del patrimonio que excede de 100 M€ (136.900 M€), sin descontar lo que ya se paga. El Observatorio Fiscal de la UE
(Parrinello, Varaschin y Zucman, 2025) estima 5.200 M€ al 2 % y 9.300 M€ al 3 % desde 100 M€, sobre todo el patrimonio,
con la lista de milmillonarios de Forbes a precios de mercado (27 en España, 185.700 M€), un multiplicador de 1,55 para
pasar a los de más de 100 M€ y un tipo efectivo actual supuesto del 0,2 % del patrimonio, igual en todos los países; el
informe de FÖS (Leutner y Pampel, 2026) repite esa cifra. Las diferencias están en la valoración (fiscal o de mercado), en si se grava
todo el patrimonio o solo el exceso y en si se descuenta lo que ya se paga.

**Sucesiones.** Un mínimo estatal: cada heredero paga la mayor de dos cuotas, la vigente en su comunidad o la que
resultaría con la escala del configurador (de partida, la tarifa estatal del art. 21 de la Ley 29/1987, sin actualizar
desde la Ley 54/1999 de PGE 2000), con las reducciones y coeficientes estatales y manteniendo el peso observado de
vivienda habitual (95 % hasta 500.000 € en la plantilla catalana) y empresa familiar. Al 100 % de la tarifa estatal nominal, los beneficios autonómicos cuestan unos 8.948 M€. El configurador permite además añadir un **mínimo exento
estatal adicional** (de 0 € por defecto hasta 1 M€, que no se suma a los mínimos autonómicos sino que actúa sobre el
suelo estatal: con 200.000 € el mínimo estatal recauda 3.333 M€ y el 1 % más rico paga el 65,7 %; con 1 M€, 1.291 M€ y
el 86,8 %) y activar la **deflactación de tramos y reducciones estatales por parentesco al IPC acumulado entre diciembre
de 1999 y diciembre de 2023** (×1,7337, INE, series enlazadas `IPC206449` e `IPC251852`: los tramos del art. 21 y las
reducciones del art. 20.2.a —de 15.957 a 27.664 € en grupo II, de 47.859 a 82.972 € en grupo I y de 7.993 a 13.858 € en
grupo III—; la reducción por vivienda habitual no se deflacta porque la plantilla catalana ya aplica el límite vigente
de 2023 de 500.000 €), que rebaja el suelo del 100 % de 8.948 a 6.950 M€ (−1.998 M€ de progresividad en frío: −1.428 M€
por tramos y −570 M€ por parentesco) manteniendo editables todos los tramos.

**IRPF del capital.** Puntos uniformes sobre la base del ahorro, o una escala nueva sobre la distribución calibrada. La
escala del ahorro la fija la ley estatal en dos mitades iguales; un cambio de la escala se reparte por mitad entre el
Estado y las comunidades.

**IRPF y Patrimonio juntos.** Los cambios del IRPF no se suman sin más a los del Patrimonio. Una parte la pagan los
declarantes del Patrimonio, y quien está en el tope del límite conjunto paga entonces menos Patrimonio (y Grandes
Fortunas) en la misma cuantía, hasta la rebaja máxima; si el IRPF baja, paga más. La tasa Zucman descuenta también ese
IRPF. En el modo por defecto (**Microdatos IEF 2023**), cada tramo de renta se pondera por la proporción real de
declarantes del Modelo 714 observada en el Panel de Hogares, ajustada a la base del IRPF que declara ese colectivo en
cada comunidad (AEAT 2024), y se reparte entre tramos de patrimonio con la curva empírica de IRPF del Panel: 2 puntos
más en la base del ahorro aportan 1.187 M€ de IRPF, unos **366 M€** los pagan los declarantes del Patrimonio y el límite
conjunto rebaja su Patrimonio en unos **58 M€**. En el modo **Legacy (EFF + cópula)** se conserva la aproximación
anterior (los contribuyentes de mayor base de cada comunidad reescalados a la base del IRPF de los declarantes del IP:
unos 325 M€ y −40 M€ de rebaja en Patrimonio).

**IRPF del trabajo.** Una escala general estatal nueva y, opcionalmente, esa misma escala como suelo de la autonómica
(con la escala estatal vigente, las comunidades ganarían 2.346 M€, sobre todo Madrid).

**Contribuyentes tipo.** Supuestos ilustrativos: patrimonio sujeto por entero y renta declarada en dos partes, del
trabajo y del capital. La renta normal es el 3 % del patrimonio; el patrimonio alto añade 40.000 € de salario, y el gran
patrimonio (30 M€), 100.000 €. La carga sobre el patrimonio es la suma de IRPF, IP e ITSGF dividida por el patrimonio.

**Histórico.** No es una palanca: muestra, para un contribuyente fijo, el tipo medio que resulta de la norma de cada
comunidad y año entre 2011 y 2026, con el mismo motor de liquidación. En Patrimonio, un patrimonio sujeto de 1, 3, 10
o 100 M€, con renta alta (el límite conjunto no actúa) o con una renta del 1 % del patrimonio; la cuota autonómica
sola, que es lo que decide la comunidad, o sumando el ITSGF; una línea vertical marca su entrada en vigor, el 29 de
diciembre de 2022 (Ley 38/2022), dos días antes de su primer devengo, y solo se suma desde esa fecha. En Sucesiones, un hijo de 30 años que hereda
una base imponible de 200.000 € a 2 M€, sin reducciones por vivienda ni empresa familiar. A diferencia de la
recaudación, el tipo simulado no depende de cuánta riqueza haya ni del ciclo. Cada año se dibuja como un escalón que
empieza el 1 de enero (en Patrimonio vale la norma vigente el 31 de diciembre). Cuando la norma empezó a regir con el
año ya comenzado, el escalón empieza en la fecha de entrada en vigor o de efectos, o en la de publicación si se aplica a
hechos anteriores (así, la ley valenciana de noviembre de 2023, con efectos desde el 28 de mayo). Son 43 casos, con la
norma, la fecha y la fuente en `datos/normas_historico.json` (Hacienda, *Tributación Autonómica*, capítulo IV, y el
boletín oficial). Las franjas llegan hasta 2025. Los periodos de gobierno que se
superponen están recopilados a mano y pendientes de cotejar con fuente oficial; coincidir en el tiempo no prueba causa.

**Quien hoy no declara el Patrimonio.** La estadística del impuesto solo recoge a los obligados a declarar, de modo que una reforma que baje el mínimo exento o el primer tramo estatal alcanzaría a personas que no están en los datos. En el modo por defecto (**Microdatos IEF 2023**), las franjas de 50.000 € por debajo de 700.000 € se miden directamente por comunidad autónoma sobre los 2,81 millones de adultos muestrales del Panel de Hogares IEF–AEAT–INE de 2023 y su Módulo Inmobiliario (`herramientas/ief/fase13_quien_paga_ief.py`, `datos/ief_pat_no_declarantes.csv`, todas las 210 celdas con al menos 73 observaciones muestrales): se identifica la vivienda habitual por referencia catastral anonimizada (`VIVHAB2023` + `INM_PR2023`) para aplicar la exención individual de hasta 300.000 € (art. 4.Nueve LIP), se excluyen los planes de pensiones (art. 4.Cinco LIP), se deducen pasivos proporcionales a activos no exentos (art. 25 LIP) y se valoran los inmuebles con el multiplicador fiscal/catastral observado en los declarantes del Modelo 714 con base inferior a 2 M€ de cada comunidad (de 1,08× en Extremadura a 1,67× en Baleares). Validada en las ocho comunidades sin bonificación general, la base estimada reproduce los declarantes de 1 a 2 M€ con una ratio de 1,23 sin factor de ajuste arbitrario. Bajar el mínimo exento 300.000 € en todas las comunidades aporta unos **523 M€**, de los que **153 M€** proceden de quienes hoy no declaran (y el 9 % siguiente al 1 % más rico paga 134 M€). El modo **Legacy (EFF + cópula)** conserva la estimación previa con la Encuesta Financiera de las Familias de 2022 (`motor/eff_patrimonio.py`, factor `k = 0,39`: 482 M€, 112 M€ de no declarantes), y `laboratorio/legacy.html` conserva congelada la versión v2 completa.

**Quién lo paga.** Reparte el cambio de recaudación de cada impuesto entre grupos de riqueza de los adultos: el 0,01 %, el 0,09 % y el 0,9 % siguientes, el 9 %, el 40 % y el 50 % más pobre (o el 1 %, 9 %, 40 % y 50 %, o deciles). Los grupos se definen sobre los 40,0 millones de residentes de 18 o más años de las 15 comunidades a 1 de enero de 2025 (INE, tabla 56940). *Patrimonio y Grandes Fortunas*: los 216.645 declarantes (el 0,54 % de los adultos), ordenados por su base imponible, ocupan los primeros puestos; quien no declara entra por debajo según el Panel IEF 2023 (o la EFF en modo Legacy). La tasa Zucman con microdatos se reparte en proporción al patrimonio por encima de cada puesto (cola de Pareto entre 10 y 100 M€). *IRPF — modo Microdatos IEF 2023 (por defecto)*: una matriz empírica no paramétrica (`datos/ief_renta_riqueza_matriz.csv`, construida sobre los 37,7 millones de adultos ponderados del Panel IEF 2023 y verificada con la regla de divulgación del IEF de al menos 20 observaciones por celda) asigna a cada tramo cuantílico de la base general y de la base del ahorro su reparto observado entre los grupos de riqueza, sin cópula gaussiana. El 1 % más rico concentra el **5,2 %** de la base general y el **43,8 %** de la base del ahorro; el 10 % más rico, el **24,3 %** y el **73,4 %**; y el 50 % más rico, el **70,3 %** y el **93,8 %**. En una subida de 1 punto en la base general estatal (4.299 M€), la mitad más pobre en riqueza paga el **25,9 %** frente al 14,1 % que asignaba la cópula gaussiana (que sobrestimaba la correlación renta-riqueza en la parte media y baja); en una subida de 2 puntos del ahorro (1.187 M€), el 1 % más rico paga el **42,6 %** (frente al 43,6 % con la cópula) y el 0,1 % más rico, el **21,4 %** (frente al 18,5 %). El modo **Legacy (EFF + cópula)** sigue disponible en el conmutador superior para comparar en vivo con la aproximación anterior (cópula gaussiana calibrada con EFF 2022 y base IRPF de los declarantes de IP: correlaciones 0,66 y 0,72). *Sucesiones — modo Microdatos IEF 2023 (por defecto)*: una matriz empírica no paramétrica (`datos/ief_sucesiones_quien_paga.csv` y `datos/ief_sucesiones_resumen.csv`, construida por `herramientas/ief/fase12_sucesiones_ief.py` sobre **58.851 pares reales causante–heredero** de 2019–2023 cruzados con el rango de riqueza adulta de 2023; todas las celdas cumplen N ≥ 50) asigna cada tramo de herencia a los grupos de riqueza del heredero (correlación de rangos herencia–riqueza **0,49**; el 1 % más rico recibe el **31,4 %** de la masa heredada y el 10 % más rico el **61,5 %**). Con ello desaparece por completo la barra **«Sin asignar»** (`0 M€`): en un mínimo estatal del 100 % de la tarifa estatal (+8.947 M€), el 1 % más rico paga el **34,5 %** (3.083 M€), el 9 % siguiente el **33,6 %** (3.006 M€; entre ambos, el **68,1 %** recae sobre el 10 % más rico), el 40 % siguiente el **26,9 %** (2.404 M€) y el 50 % más pobre el **5,1 %** (455 M€). En el modo **Legacy (EFF + cópula)** se conserva la aproximación anterior (solo se asignan los herederos que por sí solos superan los umbrales del 0,01 % y 0,1 % del Patrimonio, dejando 7.385 M€, el 82,5 %, «Sin asignar»).

# 6. Respuesta de los contribuyentes

Por defecto el panel muestra el efecto **«Con elusión»** en el Patrimonio; el resto de impuestos es mecánico.

**Lo que se incorpora.**

- *Compensación observada.* En las diez subidas autonómicas del IP de 2013 a 2024, la recaudación del primer año quedó
  un 23,5 % por debajo del efecto mecánico, una vez descontado el crecimiento común de las comunidades sin reforma
  (intervalo del 90 % remuestreando las reformas: del 13 % al 31 %). En las nueve bajadas, la caída fue un 30,8 % menor
  (del 11 % al 57 %). El panel usa ese intervalo como rango del modo «con elusión». Se
  excluyen Andalucía 2022 y Galicia 2022–2023, cuya bonificación ligada al ITSGF la ponderación reproduce mal.
- *Límite conjunto.* Según Mas-Montserrat, Durán-Cabré y Esteller-Moré (2025), con las declaraciones de Cataluña, el
  92,6 % del efecto recaudatorio de la elusión llega por cambios en la composición de activos y rentas para aprovechar
  el límite. Si se suprime, la compensación se reduce en esa proporción; con un tope intermedio, en parte (con un tope
  del 40 %, a la mitad). El rango llega hasta la compensación completa, por si la elusión se desplaza a otras vías.

**Lo que no se incorpora.**

- *Empresa familiar y otros activos exentos.* En 2024 los declarantes tenían 398.000 M€ en acciones exentas, el 40 %
  de su patrimonio. Es la otra gran vía de elusión, pero falta su reparto por tramos y comunidades.
- *Movilidad entre comunidades.* Está dentro de la compensación observada. En una reforma común a todas (como la
  armonización) sería menor, así que en esos casos la respuesta está sobrestimada.
- *Salida al extranjero.* Limitada, porque los bienes situados en España siguen tributando y existe la tributación de
  salida; no hay una estimación española fiable.
- *Sucesiones e IRPF.* Sin estimación española verificada con estos datos.

La compensación es la del primer año de reformas pequeñas y autonómicas. Aplicarla a reformas grandes o comunes a
todas las comunidades es una extrapolación.

# 7. Lo que está en gris y por qué

| Medida | Dato que falta |
|---|---|
| Patrimonio de quien no declara, perfil IRPF de la tasa Zucman e incidencia distributiva de Sucesiones | **Incorporados en modo Microdatos IEF (2023)** (Panel de Hogares + Módulo Inmobiliario + pares causante–heredero, `datos/ief_*.csv`); pendiente valoración a precios de mercado de participaciones no cotizadas y estadísticas autonómicas homogéneas de liquidación del ISD |
| Traspasos entre fondos de inversión | Las plusvalías latentes y el volumen traspasado por los grandes patrimonios (hoy solo se conoce que los declarantes de IP tenían 153.000 M€ en fondos en 2024) |
| SOCIMI | Beneficios, dividendos y tributación de sus socios; es sobre todo Impuesto sobre Sociedades |
| IVA y Sociedades | En preparación (IVA e impuestos especiales requerirán la EPF del INE) |

# 8. Figuras de los resultados

Generadas con `herramientas/figuras_articulo.py`: las de evolución y reformas proceden de las series agregadas del
Patrimonio y Grandes Fortunas, mientras que las de margen recaudatorio y reparto por riqueza (`--modelo ief`) usan ya
el perfil de IRPF observado en el Panel de Hogares IEF 2023 (coherente con el modo por defecto del laboratorio).

![Patrimonio y Grandes Fortunas, 2021–2024: a) recaudación de las 15 comunidades y la esperada (efecto mecánico de las normas de cada año más el crecimiento común); b) Madrid, donde los ingresos del ITSGF de 2022 pasan a ser de Patrimonio desde 2023.](figuras/fig_itsgf_agregado.png){width=100%}

![Margen recaudatorio en 2024 (modo Microdatos IEF 2023): recaudación con la norma vigente y efecto mecánico de suprimir las bonificaciones, de la armonización completa, de un impuesto mínimo del 2 % desde 100 M€ (patrimonio de microdatos AEAT e IRPF observado del Panel IEF 2023), de suprimir el límite conjunto y de combinar medidas. El impuesto mínimo y la supresión del límite no se suman: sin límite se paga más Patrimonio y el mínimo recauda menos.](figuras/fig_ip_margen_ief.png){width=100%}

![Quién lo paga, 2024 (modo Microdatos IEF 2023): a) supresión del límite conjunto por grupos de riqueza (M€); b) parte de la recaudación adicional de cada medida que paga cada grupo. El 99 % restante no paga ninguna de estas medidas.](figuras/fig_ip_quien_paga_ief.png)

![Quién recibe los beneficios autonómicos del Impuesto sobre Sucesiones, 2023 (modo Microdatos IEF): porcentaje de herederos y porcentaje del coste recaudatorio de los beneficios autonómicos (8.948 M€ en las 15 comunidades de régimen común) por grupo de riqueza del heredero, proyectados mediante los 58.851 pares causante–heredero del Panel de Hogares IEF–AEAT–INE (2019–2023); encima de cada barra se muestra el ahorro medio por heredero respecto a la tarifa estatal supletoria. El 10 % más rico concentra el 68,0 % del coste fiscal (y el 1 % más rico, el 34,4 %), mientras que el 50 % más pobre absorbe el 5,1 %.](figuras/fig_isd_quien_recibe_ief.png){width=100%}

![Reformas autonómicas del Patrimonio, 2013–2024: efecto mecánico frente a variación observada de la recaudación, neta del crecimiento común; a) todas; b) ampliación.](figuras/fig3_reformas_v2.png){width=100%}

# 9. Reproducibilidad

Todo el cálculo está en código abierto (Python, sin servicios externos): motor, parámetros con su fuente normativa,
datos derivados agregados y **746 pruebas automáticas** (incluyendo la ejecución del código del panel con Node frente al
motor en ambos modos, **Microdatos IEF 2023** y **Legacy**, y la verificación automática del protocolo de divulgación del
IEF de un mínimo de 20 observaciones sin ponderar por celda publicada). La compilación previa a la incorporación de los
microdatos del IEF se conserva congelada en `laboratorio/legacy.html` para comparación directa. El laboratorio
interactivo está publicado en <https://vgarcica.github.io/laboratorio-fiscal/>, el código en
<https://github.com/vgarcica/laboratorio-fiscal> y la versión 1.0.0 archivada en Zenodo (García Carrasco, 2026):
<https://doi.org/10.5281/zenodo.25138892> (DOI de todas las versiones: <https://doi.org/10.5281/zenodo.25138891>).

# Referencias

Alcázar, M., Cantó, O. y García-Rodríguez, F. (2026), *Un tope a la riqueza para España: evidencia sobre su potencial
impacto*, informe de investigación, the Wealth Cap Project, París, septiembre.

Agrawal, D. R., Foremny, D. y Martínez-Toledano, C. (2025), “Wealth Tax Mobility and Tax Coordination”, *American
Economic Journal: Applied Economics*, 17(1): 402-430.

Brülhart, M., Gruber, J., Krapf, M. y Schmidheiny, K. (2022), “Behavioral Responses to Wealth Taxes: Evidence from
Switzerland”, *American Economic Journal: Economic Policy*, 14(4): 111-150.

Durán-Cabré, J. M., Esteller-Moré, A. y Mas-Montserrat, M. (2019), “Behavioural responses to the (re)introduction of
wealth taxes. Evidence from Spain”, IEB Working Paper 2019/04.

García Carrasco, V. (2026), *Laboratorio fiscal de la tributación del capital*, versión 1.0.0 [software], Zenodo,
<https://doi.org/10.5281/zenodo.25138892>.

Jakobsen, K., Jakobsen, K., Kleven, H. y Zucman, G. (2020), “Wealth Taxation and Wealth Accumulation: Theory and
Evidence from Denmark”, *The Quarterly Journal of Economics*, 135(1): 329-388.

Leutner, J. y Pampel, F. (2026), *Under the Surface: The Hidden Climate Debt of Extreme Wealth in the European Union*,
Forum Ökologisch-Soziale Marktwirtschaft (FÖS), para Greenpeace Europa Central y del Este.

Mas-Montserrat, M., Durán-Cabré, J. M. y Esteller-Moré, A. (2025), “Avoidance Responses to the Wealth Tax”, *Journal of
Public Economics*, 246: 105351.

Parrinello, Q., Varaschin, G. y Zucman, G. (2025), “Resources for a Safe and Resilient Europe: The Case for Minimum
Taxation of Ultra-High-Net-Worth Individuals in the EU”, nota, EU Tax Observatory, marzo.

Zucman, G. (2024), “A blueprint for a coordinated minimum effective taxation standard for ultra-high-net-worth
individuals”, informe para la presidencia brasileña del G20, EU Tax Observatory.

Normativa: Ley 19/1991 (IP); Ley 29/1987 (ISD); Ley 35/2006 (IRPF); Ley 38/2022 (ITSGF); Real Decreto-ley 20/2011 y
Real Decreto-ley 9/2015 (escalas del IRPF); Leyes 8/2023 y 9/2023 (Convenio con Navarra y Concierto con el País Vasco).
