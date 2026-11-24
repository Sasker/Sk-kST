# Formato de datos Sk-kST — v1

Contrato entre la herramienta de escritorio (`tools/`, Python) y la extensión del Karoo (`karoo/`).
Cualquier cambio incompatible sube `format` y se documenta aquí.

## Paquete PC → Karoo

```
package/
  index.json              índice de celdas (siempre se descarga entero)
  cells/<geohash5>.json.gz   segmentos cuyo INICIO cae en esa celda
  records.json            récords personales (PR) por segmento
```

### Celdas

- Geohash de precisión 5 (≈ 4,9 km × 4,9 km en latitudes medias).
- Un segmento pertenece a la celda de su punto de inicio. Solo se necesita para detectar la
  entrada; una vez activo, el segmento ya está en memoria y no importa por qué celdas pase.
- El Karoo carga la celda actual y sus 8 vecinas, y no vuelve a leer disco hasta que cambia de
  celda. Así no se pierde un inicio que esté justo al otro lado de la frontera.

### Unidades y convenciones

- Coordenadas en grados WGS84, redondeadas a 6 decimales (≈ 0,1 m).
- Distancias en metros y tiempos en segundos (con decimales).
- Rumbos en grados [0, 360), 0 = norte, sentido horario.
- Fechas en ISO 8601 UTC (`2026-11-24T08:15:00Z`).
- Perfiles muestreados a intervalos fijos de distancia `step_m` a lo largo del segmento. El
  último valor corresponde a `length_m`, aunque el último tramo sea más corto que `step_m`.

### Segmento (dentro de `cells/*.json.gz`)

| Campo | Descripción |
|---|---|
| `id` | Identificador estable (12 hex). No cambia aunque se edite el segmento. |
| `version` | Sube cada vez que cambia la geometría. Un PR solo es válido para su versión. |
| `name` | Nombre visible. |
| `length_m`, `elev_gain_m` | Longitud y desnivel positivo. |
| `polyline` | `[[lat, lon], …]` simplificada (Douglas-Peucker, ~3 m). |
| `start`, `end` | `{lat, lon, bearing}`: punto y rumbo del trazado en ese punto. La línea de salida o meta es la perpendicular al rumbo. |
| `checkpoints` | `[{lat, lon, dist_m}, …]`: hay que pasarlos en orden, dentro del pasillo. |
| `profile` | `{step_m, elev: […]}`: elevación muestreada para el gráfico de perfil. |
| `bbox` | `[min_lat, min_lon, max_lat, max_lon]` para descartar rápido. |
| `cell` | Geohash-5 de la celda del inicio. |

Los parámetros de tolerancia (radio de armado, ancho del pasillo, etc.) **no** van en el paquete:
son ajustes del Karoo.

### Récords (`records.json`)

Hay un PR por segmento y versión. `time_profile.t[i]` es el tiempo transcurrido al llegar a
`i * step_m` metros del segmento. Con eso se calculan el delta en vivo, la proyección y la
posición del fantasma.

## Karoo → PC

```
efforts/<segment_id>_<started_at>.json
```

Se genera un fichero por intento, completado o abortado (con `abort_reason`). El PC los fusiona
con la regla "el mejor tiempo gana" y regenera `records.json`.

## Esquemas

Están en `schemas/` (JSON Schema 2020-12) y hay ejemplos en `examples/`. Los dos lados validan
contra ellos en sus tests.
