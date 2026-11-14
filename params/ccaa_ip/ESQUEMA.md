# Esquema de parámetros autonómicos del Impuesto sobre el Patrimonio

Un fichero por CCAA: `params/ccaa_ip/<COD>.json`. Códigos: AND ARA AST BAL CAN CNT CLM CYL CAT EXT GAL MAD MUR RIO VAL.
El año es el de devengo (31-dic). Un "régimen" es un intervalo de años con normativa idéntica.

```json
{
  "ccaa": "CAT",
  "regimenes": [
    {
      "vigencia": [2015, 2021],
      "minimo_exento": 500000,
      "tarifa": [[0, 0, 0.0021], [167129.45, 350.97, 0.00315], "..."],
      "bonificacion": {"tipo": "ninguna"},
      "fuentes": ["URL o 'Hacienda Cap. IV 2016 p. 54' ...", "..."],
      "provisional": true,
      "notas": "texto libre: deducciones menores no modeladas, condiciones, discapacidad..."
    }
  ]
}
```

- `minimo_exento`: null = estatal (700.000). Solo el general (sin discapacidad).
- `tarifa`: "estatal" o lista de filas `[base_desde, cuota_en_base_desde, tipo_en_tanto_por_uno]`.
  La tabla publicada "Base liquidable hasta | Cuota íntegra | Resto hasta | Tipo %" se transcribe fila a fila
  como `[base_hasta, cuota, tipo/100]`. Validar SIEMPRE con `python3 -m motor.validar_tarifa '<json>'`.
- `bonificacion` (sobre la cuota tras el límite conjunto):
  - `{"tipo": "ninguna"}`
  - `{"tipo": "porcentaje", "pct": 0.5}`
  - `{"tipo": "diferencia_itsgf"}`: bonificación = cuota IP tras límite − cuota ITSGF tras límite (Madrid 2023-...)
  - `{"tipo": "umbral", "umbral": 3000000, "debajo": {...}, "encima": {...}}` (umbral sobre base imponible;
    anotar en `notas` si la norma usa patrimonio neto u otra magnitud)
  - `{"tipo": "porcentaje_menos_itsgf", "pct": 0.5}`
  - Si nada encaja, describir literalmente en `notas` y marcar `"tipo": "PENDIENTE"`.
- `fuentes`: obligatorio. Ningún número sin fuente.
