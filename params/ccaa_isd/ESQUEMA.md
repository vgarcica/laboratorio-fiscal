# Esquema de parámetros autonómicos del ISD (sucesiones y donaciones)

Un fichero por CCAA: `params/ccaa_isd/<COD>.json`, con regímenes por intervalos de vigencia (año de devengo).
Solo se modela lo que afecta a los contribuyentes tipo (herederos grupos I, II y III sin discapacidad;
herencia con o sin vivienda habitual del causante; donación en metálico sin destino).
Todo lo demás se resume en `notas` con su referencia legal.

```json
{
  "ccaa": "AND",
  "regimenes": [
    {
      "vigencia": [2019, 2025],
      "reducciones_parentesco": {"I": "estatal", "II": "estatal", "III": {"base": 7993.46}, "IV": "estatal"},
      "reducciones_propias": [
        {"grupos": ["I", "II"], "tipo": "complemento_hasta", "importe": 1000000,
         "base_maxima": null, "patrimonio_preexistente_max": null, "edad_max": null}
      ],
      "reduccion_vivienda": {"pct": 0.99, "maximo": 122606.47, "grupos": ["I", "II"]},
      "tarifa": "estatal",
      "coeficientes": "estatal",
      "bonificacion": {"I": {"tipo": "porcentaje", "pct": 0.99}, "II": {"tipo": "porcentaje", "pct": 0.99}},
      "donaciones": {
        "reducciones_propias": [],
        "tarifa": "estatal",
        "bonificacion": {"II": {"tipo": "porcentaje", "pct": 0.99}}
      },
      "fuentes": ["Hacienda Cap. IV 2019 p. 98", "..."],
      "notas": "...",
      "provisional": true
    }
  ]
}
```

Tipos de reducción propia (sobre la base imponible, adicionales a la de parentesco):
- `fija`: importe constante.
- `complemento_hasta`: eleva la reducción por parentesco hasta `importe` (p. ej. "reducción de 1.000.000 € para grupos I y II").
- `decreciente`: `importe` íntegro hasta `base_desde`, lineal a cero en `base_hasta`.
- Requisitos: `base_maxima` (BI máxima para tener derecho), `patrimonio_preexistente_max`, `edad_max`.

Tipos de bonificación en cuota (por grupo):
- `porcentaje` (`pct`, opcional `maximo` en €), `umbral_base` (`umbral`, `debajo`, `encima`),
- `tramos_base_liquidable` (`tramos`: [[desde, pct], ...], el porcentaje se aplica a la cuota de cada tramo).
- `umbral_base_liquidable` (como `umbral_base` pero sobre la BL), `media_ponderada` (`base`, `tramos` de 2 o 3 columnas),
  `tramo_cuota_exceso` (Canarias: `umbral`, `pct_base`, `tramos` de cuota), `tipo_minimo_base` (deducción = cuota − `pct` × base,
  `base` = base_imponible | base_liquidable; Baleares), `secuencia` (`pasos`: lista de bonificaciones aplicadas en cadena), `ninguna`.
- Reducciones adicionales: `complemento_total_hasta` (completa todas las reducciones, vivienda incluida, hasta `importe`),
  `pct_exceso_base_con_maximo` (`pct`, `maximo`); vivienda con `tramos` [[valor_desde, pct], ...] y `maximo` opcional.
- Si nada encaja: `{"tipo": "PENDIENTE"}` y descripción literal en `notas`.

`tarifa`: "estatal", lista de filas, o dict por grupos {"I_II": filas, "III_IV": filas}.
Filas `[base_desde, cuota_en_base_desde, tipo_en_tanto_por_uno]`; validar con `python3 -m motor.validar_tarifa`.
`coeficientes`: "estatal" o {"tramos_patrimonio_preexistente": [0, u1, u2, u3], "I_II": [...], "III": [...], "IV": [...]}.
