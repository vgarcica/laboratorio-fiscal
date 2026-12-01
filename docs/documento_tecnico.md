---
title: "Laboratorio fiscal de la tributación del capital"
subtitle: "Documento técnico: fuentes, modelo, validación y limitaciones"
author: "Víctor García (Universitat Politècnica de Catalunya, Departamento de Estadística e Investigación Operativa)"
date: "Versión de 1 de diciembre de 2026"
lang: es
---

# 1. Qué es y para qué sirve

El laboratorio calcula cuánto cambiaría la recaudación de los impuestos sobre el capital si cambiaran sus normas: el
Impuesto sobre el Patrimonio (IP), el Impuesto Temporal de Solidaridad de las Grandes Fortunas (ITSGF), el Impuesto
sobre Sucesiones (ISD) y el IRPF. Cubre las 15 comunidades autónomas de régimen común y los ejercicios de 2011 a
2026. País Vasco y Navarra quedan fuera: tienen sus propias normas y su propia estadística, y desde 2023 también
exigen el ITSGF a sus residentes (Leyes 8/2023 y 9/2023).

Tiene tres piezas:

- una **calculadora**, que liquida el impuesto de un patrimonio o de una herencia en las 15 comunidades;
- un **configurador**, que estima el efecto de una reforma sobre la recaudación de cada comunidad y del Estado;
- unos **contribuyentes tipo**, que muestran a quién afecta cada reforma.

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
| INE, defunciones; Banco de España, Encuesta Financiera de las Familias | Fallecidos por edad y estado civil; riqueza por edad | 2009–2024 |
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

**Limitaciones.** La plantilla supone que las demás comunidades tienen la composición de herederos y el peso de la
vivienda y de la empresa familiar de Cataluña. Baleares (recaudación 2,0 veces la simulada) y Canarias (0,6 veces) son
las que peor ajustan. Las cifras de Sucesiones son órdenes de magnitud.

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
para el mismo grupo (sin límite conjunto, se multiplica por unos 4). El IRPF por persona sale del modelo agregado (0,34 %
del patrimonio por encima de 100 M€): la AEAT publica la cuota del IRPF de los declarantes del IP de cada comunidad
(11.414 M€ en las 15 en 2024), pero no por tramo, y se reparte en proporción al patrimonio o por igual entre
declarantes, con la media como cifra central. La tasa nacional se reparte entre comunidades según su patrimonio por
encima del umbral en el modelo agregado. Con el límite vigente, el 2 % desde 100 M€ daría unos **2.870 M€** (de 2.270 a 3.470 según el
reparto del IRPF) y el 3 %, unos 4.780 M€; sin límite conjunto, unos 2.020 y 3.930 M€.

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

**Sucesiones.** Un mínimo estatal: cada heredero paga al menos lo que le correspondería con la escala del
configurador (de partida, la tarifa estatal), con las reducciones y los coeficientes estatales. Al 100 % de la tarifa
estatal, los beneficios autonómicos cuestan unos 9.000 M€.

**IRPF del capital.** Puntos uniformes sobre la base del ahorro, o una escala nueva sobre la distribución calibrada. La
escala del ahorro la fija la ley estatal en dos mitades iguales; un cambio de la escala se reparte por mitad entre el
Estado y las comunidades.

**IRPF y Patrimonio juntos.** Los cambios del IRPF no se suman sin más a los del Patrimonio. Una parte la pagan los
declarantes del Patrimonio, y quien está en el tope del límite conjunto paga entonces menos Patrimonio (y Grandes
Fortunas) en la misma cuantía, hasta la rebaja máxima; si el IRPF baja, paga más. La tasa Zucman descuenta también ese
IRPF. No se publica qué parte de cada distribución del IRPF son declarantes del Patrimonio: el panel calcula el cambio
de cuota de los contribuyentes de mayor base del ahorro y de la base general (tantos como declarantes del Patrimonio
tiene la comunidad) y lo reescala para que su base sume la que declaran (AEAT 2024; los de mayor base doblan o triplican
la de los declarantes del Patrimonio). Se reparte entre tramos como su IRPF, y la parte de cada tramo que está en el
tope es su fracción reducida por el límite sobre la rebaja máxima. Ejemplo: 2 puntos más en la base del ahorro aportan
1.187 M€ de IRPF; unos 325 M€ los pagan los declarantes del Patrimonio, y el límite conjunto rebaja su Patrimonio en unos
40 M€.

**IRPF del trabajo.** Una escala general estatal nueva y, opcionalmente, esa misma escala como suelo de la autonómica
(con la escala estatal vigente, las comunidades ganarían 2.346 M€, sobre todo Madrid).

**Contribuyentes tipo.** Supuestos ilustrativos: patrimonio sujeto por entero y renta declarada en dos partes, del
trabajo y del capital. La renta normal es el 3 % del patrimonio; el patrimonio alto añade 40.000 € de salario, y el gran
patrimonio (30 M€), 100.000 €. La carga sobre el patrimonio es la suma de IRPF, IP e ITSGF dividida por el patrimonio.

**Histórico.** No es una palanca: muestra, para un contribuyente fijo, el tipo medio que resulta de la norma de cada
comunidad y año entre 2011 y 2026, con el mismo motor de liquidación. En Patrimonio, un patrimonio sujeto de 1, 3, 10
o 100 M€, con renta alta (el límite conjunto no actúa) o con una renta del 1 % del patrimonio; la cuota autonómica
sola, que es lo que decide la comunidad, o sumando el ITSGF desde 2022; una línea vertical marca el primer año del
ITSGF (devengo de 2022). En Sucesiones, un hijo de 30 años que hereda
una base imponible de 200.000 € a 2 M€, sin reducciones por vivienda ni empresa familiar. A diferencia de la
recaudación, el tipo simulado no depende de cuánta riqueza haya ni del ciclo. Cada año se dibuja como un escalón que
empieza el 1 de enero (en Patrimonio vale la norma vigente el 31 de diciembre). Cuando un gobierno entrante aprobó la
norma a mitad de año, el escalón empieza en la fecha de la norma, para que caiga en la franja de quien la aprobó: son
nueve casos, con la norma, la fecha y la fuente en `datos/normas_historico.json` (Hacienda, *Tributación Autonómica*,
capítulo IV, y el boletín oficial). Las franjas llegan hasta 2025. Los periodos de gobierno que se
superponen están recopilados a mano y pendientes de cotejar con fuente oficial; coincidir en el tiempo no prueba causa.

**Quien hoy no declara el Patrimonio.** La estadística del impuesto solo recoge a los obligados a declarar, de modo que una reforma que baje el mínimo exento o el primer tramo estatal alcanzaría a personas que no están en los datos. El laboratorio las añade por debajo de 700.000 € de base (el primer tramo de la distribución) con la Encuesta Financiera de las Familias de 2022 (`motor/eff_patrimonio.py`, `datos/eff_base_ip.csv`). La base del impuesto se aproxima como la riqueza neta menos la vivienda principal neta de su deuda (exenta hasta 300.000 € por adulto), los planes de pensiones y el negocio propio, repartida entre los adultos del hogar. La encuesta valora los inmuebles a precio de mercado y es de 2022: un factor (0,39) lleva su base a la del impuesto de 2024 igualando los adultos de 0,7 a 1 M€ a los declarantes de esos tramos, y con él la encuesta da 65.900 adultos de 1 a 2 M€, frente a 71.500 declarantes. Se reparten entre comunidades como sus declarantes de 0,7 a 1 M€; en cada una solo cuentan por debajo de su mínimo exento vigente (por encima ya declaran) y se descuentan los declarantes del primer tramo. Con la norma vigente no pagan; si una reforma les alcanza, pagan sin límite conjunto activo. Bajar el mínimo exento 300.000 € en todas las comunidades aportaría unos 483 M€, de los que 112 M€ de quienes hoy no declaran, y el 9 % siguiente al 1 % más rico pagaría 47 M€. Es una aproximación: la encuesta no da la comunidad ni la base del impuesto. El panel lo indica con una nota cuando la reforma llega por debajo del mínimo vigente.

**Quién lo paga.** Reparte el cambio de recaudación de cada impuesto entre grupos de riqueza de los adultos: el 0,01 %, el 0,09 % y el 0,9 % siguientes, el 9 %, el 40 % y el 50 % más pobre (o el 1 %, 9 %, 40 % y 50 %, o deciles). Los grupos se definen sobre los 40,0 millones de residentes de 18 o más años de las 15 comunidades a 1 de enero de 2025 (INE, Estadística Continua de Población, tabla 56940), la fecha de devengo del Patrimonio de 2024. *Patrimonio y Grandes Fortunas*: los 216.645 declarantes (el 0,54 % de los adultos), ordenados por su base imponible, ocupan los primeros puestos; se supone que quien declara es más rico que quien no declara. El cambio de cada tramo de base se reparte entre los grupos en proporción a los puestos del tramo que caen en cada uno. Con interpolación lineal dentro del tramo y una cola de Pareto en el último, el 0,01 % empieza en unos 17,6 M€ de base imponible y el 0,1 %, en unos 2,6 M€. La tasa Zucman con microdatos se reparte en proporción al patrimonio por encima de cada puesto (cola de Pareto entre los dos puntos publicados). Como la base imponible excluye los bienes exentos, algunos titulares de empresas familiares estarían en un grupo más alto con su patrimonio total. *IRPF* (aproximación, solo en el panel): no se publican a la vez la renta y el patrimonio de cada persona. Una cópula gaussiana entre el puesto en renta y el puesto en riqueza da, para cada nivel de base, la probabilidad de estar en cada grupo de riqueza, con una correlación para la base general (0,66) y otra para la del ahorro (0,72). La Encuesta Financiera de las Familias de 2022 del Banco de España (microdatos, cinco imputaciones; renta de 2021 y riqueza neta repartidas por igual entre los adultos del hogar; `motor/eff_renta_riqueza.py`) da la parte de cada renta que recibe el 10 % de adultos más rico: el 20 % de la que va a la base general (trabajo, pensiones, actividades y alquileres) y el 52 % de la que va a la del ahorro (intereses, dividendos y plusvalías). Calibradas solo con la encuesta, las correlaciones serían 0,35 y 0,45, y los declarantes del Patrimonio tendrían 16.522 M€ de base del IRPF, frente a los 44.218 M€ que publica la AEAT para ellos (casilla 030 por comunidad más la parte de las ganancias del ahorro, casilla 032, en la proporción nacional): la encuesta recoge mal la cúspide. Por eso de la EFF se toma solo la diferencia entre las dos bases (en la escala z de Fisher) y el nivel se fija con el dato fiscal. Es la parte más incierta: en una subida de 2 puntos del ahorro, el 1 % más rico pagaría el 44 % con esta regla y el 16 % con las correlaciones de la encuesta sola. Con los microdatos del Panel de Hogares (AEAT, IEF e INE) se podría medir directamente. *Sucesiones* (aproximación): cada heredero cuenta en el grupo al que llegaría solo con su herencia (base imponible); con los datos públicos solo se conocen los umbrales del 0,01 % y del 0,1 %, de la distribución del Patrimonio, y el resto del cambio queda sin asignar. Con la escala estatal como mínimo al 100 %, unas cuatro quintas partes quedan sin asignar.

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
| Patrimonio exacto de quien hoy no declara (en el panel, estimado con la EFF) | La distribución por comunidad y en base imponible del impuesto. La EFF la da para España y a precio de mercado; el Panel de Hogares, con los inmuebles a valor catastral y los activos financieros de cada hogar, permitiría medirla |
| Tasa Zucman exacta (en el panel, estimada) | El IRPF y el patrimonio de cada contribuyente a la vez, incluidos los bienes exentos; la AEAT solo publica totales. Está en los microdatos de la AEAT, no en las estadísticas publicadas |
| Traspasos entre fondos de inversión | Las plusvalías latentes y el volumen traspasado por los grandes patrimonios (hoy solo se conoce que los declarantes de IP tenían 153.000 M€ en fondos en 2024) |
| SOCIMI | Beneficios, dividendos y tributación de sus socios; es sobre todo Impuesto sobre Sociedades |
| IVA y Sociedades | En preparación |

# 8. Figuras de los resultados

Son las del artículo, generadas con `herramientas/figuras_articulo.py` a partir de los mismos datos que el laboratorio.

![Patrimonio y Grandes Fortunas, 2021–2024: a) recaudación de las 15 comunidades y la esperada (efecto mecánico de las normas de cada año más el crecimiento común); b) Madrid, donde los ingresos del ITSGF de 2022 pasan a ser de Patrimonio desde 2023.](figuras/fig_itsgf_agregado.png){width=100%}

![Margen recaudatorio en 2024: recaudación con la norma vigente y efecto mecánico de suprimir las bonificaciones, de la armonización completa, de un impuesto mínimo del 2 % desde 100 M€ (con el patrimonio de los microdatos de la AEAT), de suprimir el límite conjunto y de combinar medidas. El impuesto mínimo y la supresión del límite no se suman: sin límite se paga más Patrimonio y el mínimo recauda menos.](figuras/fig_margen.png){width=100%}

![Quién lo paga, 2024: a) supresión del límite conjunto por grupos de riqueza de los adultos (M€); b) parte de la recaudación adicional de cada medida que paga cada grupo. El 99 % restante no paga ninguna de estas medidas.](figuras/fig_quien_paga.png)

![Reformas autonómicas del Patrimonio, 2013–2024: efecto mecánico frente a variación observada de la recaudación, neta del crecimiento común; a) todas; b) ampliación.](figuras/fig3_reformas_v2.png){width=100%}

# 9. Reproducibilidad

Todo el cálculo está en código abierto (Python, sin servicios externos): motor, parámetros con su fuente normativa,
datos derivados y 707 pruebas automáticas. Una de ellas ejecuta el código del panel y comprueba que da las mismas
cifras que el motor. El repositorio público y su DOI se añadirán aquí cuando estén disponibles.

# Referencias

Alcázar, M., Cantó, O. y García-Rodríguez, F. (2026), *Un tope a la riqueza para España: evidencia sobre su potencial
impacto*, informe de investigación, the Wealth Cap Project, París, septiembre.

Agrawal, D. R., Foremny, D. y Martínez-Toledano, C. (2025), “Wealth Tax Mobility and Tax Coordination”, *American
Economic Journal: Applied Economics*, 17(1): 402-430.

Brülhart, M., Gruber, J., Krapf, M. y Schmidheiny, K. (2022), “Behavioral Responses to Wealth Taxes: Evidence from
Switzerland”, *American Economic Journal: Economic Policy*, 14(4): 111-150.

Durán-Cabré, J. M., Esteller-Moré, A. y Mas-Montserrat, M. (2019), “Behavioural responses to the (re)introduction of
wealth taxes. Evidence from Spain”, IEB Working Paper 2019/04.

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
