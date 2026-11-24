# Campos de datos de Sk-kST: especificación

Referencia para implementar la fase 3. Acordada con el usuario el 2026-11-24.

## Criterios comunes

- **Estilo nativo**: cabecera en mayúsculas con icono, como los campos del Karoo, y valor grande.
  Todos aparecen en el editor de páginas dentro del grupo **Sk-kST**.
- **Unidades**: las preferidas en el Karoo (`UserProfile.preferredUnit`), métricas o imperiales.
- **Tiempos**: `m:ss`, y `h:mm:ss` a partir de una hora. Deltas con signo: `-0:12`, `+0:05`, `0:00`.
- **Distancias**: `1,26 km`; por debajo de 1 km, `850 m`.
- **Colores de delta y proyección** (umbral configurable, por defecto 5 s):

  | Color | Cuándo |
  |---|---|
  | Verde | Vas más de 5 s por delante |
  | Gris | Dentro de ±5 s |
  | Rojo | Vas más de 5 s por detrás |

- **Refresco**: el configurado (1, 2, 3 o 5 s), y nunca a menos de 950 ms entre actualizaciones (límite del SDK).
- **Ahorro**: solo se dibuja si el campo está en la página visible y hay una actividad grabándose.
- **Editor de páginas**: valores de ejemplo que van cambiando cada 2 s, para que se vean todos los colores y estados.

### Momentos de cada campo

| Momento | Cuándo |
|---|---|
| **Lejos** | No hay ningún segmento activo y ningún inicio a menos de 1 km |
| **Aproximación** | El inicio de un segmento está a menos de 1 km. Los campos muestran ya sus datos (objetivo) |
| **Dentro** | Has cruzado la línea de salida y el segmento está activo |
| **Resultado** | Tras terminar o anular, se mantiene el resultado final durante el tiempo configurado (30 s por defecto) |

Si hay varios segmentos activos a la vez (solapados), los campos muestran el que antes termina.

### Duración del resultado y vuelta a buscar

**La detección de segmentos no se detiene nunca.** Al terminar un intento, el motor vuelve a vigilar
los inicios cercanos desde la posición GPS siguiente. Mostrar el resultado solo afecta a lo que se
ve, no a la detección.

| Situación mientras se muestra el resultado | Qué hacen los campos |
|---|---|
| Nada nuevo | Mantienen el resultado hasta que se cumple la duración y vuelven a **Lejos** |
| Te acercas a otro segmento (menos del radio de aproximación) | Mantienen el resultado hasta que se cumple la duración y pasan a **Aproximación** |
| **Empieza otro segmento** | **Cambian al nuevo al instante**, cortando el resultado anterior |

Aunque se corte, el resultado no se pierde: aparece en el aviso emergente al terminar y queda
guardado en el historial (PR y Media 6).

## Referencias: PR y Media 6

- **PR**: el mejor tiempo de la versión actual del segmento.
- **Media 6**: la media de las **últimas 6 pasadas completadas en orden cronológico**, no las 6 mejores.
  - **Valor inicial**: al crear el segmento desde una actividad grabada, esa pasada es la primera de la
    Media 6 y también el PR inicial. Si se crea desde una ruta planificada sin tiempos, empieza vacía.
  - **Qué cuenta**: solo pasadas completadas. Las anuladas no entran.
  - **Cálculo**: media **punto a punto** del perfil temporal (cada 25 m) y media del tiempo total.
    El delta en vivo compara con el ritmo medio en cada tramo.
  - **Ventana**: al entrar la 7.ª pasada sale la más antigua.
  - **Fuentes**: las pasadas del Karoo y las que encuentre "Buscar mis tiempos" en el PC. Al
    sincronizar se juntan por fecha de inicio sin duplicar.
  - **Versión**: si se edita la geometría del segmento, el historial se reinicia, igual que el PR.
- **Referencia de proyección y fantasma**: ajuste **PR** (por defecto) o **Media 6**. Afecta a
  *kST Proyección* y a la bolita azul de *kST Perfil*. Los campos Δ PR y Δ Media 6 son siempre fijos.

## Los 9 campos

### 1. kST Segmento: nombre y estado
| Momento | Muestra |
|---|---|
| Lejos | `Próximo: Togores v1 · 3,4 km`, o `Sin segmentos cerca` |
| Aproximación | `Togores v1 · en 450 m` |
| Dentro | `Togores v1`, y debajo `0,94 km · +58 m` |
| Fuera del trazado | `⚠ Vuelve al trazado` durante los 15 s de gracia |
| Resultado | `✔ 5:48 · +0:17 PR` (`✔ ¡NUEVO PR! 5:24` si lo es) o `✖ Anulado: fuera del trazado` |

### 2. kST Tiempo
| Momento | Muestra |
|---|---|
| Lejos y aproximación | `--` |
| Dentro | Tiempo transcurrido en el segmento |
| Resultado | Tiempo final |

### 3. kST PR
| Momento | Muestra |
|---|---|
| Lejos | `--` |
| Aproximación y dentro | PR del segmento, o `sin PR` |
| Resultado | PR vigente; si se acaba de batir, el nuevo valor resaltado |

### 4. kST Δ PR (con color)
| Momento | Muestra |
|---|---|
| Lejos y aproximación | `--` |
| Dentro | Tiempo actual menos tiempo del PR **en el mismo punto**. Sin PR, `--` |
| Resultado | Delta final (tiempo final menos PR anterior) |

### 5. kST Proyección (con color)
| Momento | Muestra |
|---|---|
| Lejos | `--` |
| Aproximación | Tiempo de la referencia (PR o Media 6) |
| Dentro | Tiempo actual + lo que le faltaba a la referencia desde este punto. Color según el delta con la referencia |
| Resultado | Tiempo final |

### 6. kST Restante
| Momento | Muestra |
|---|---|
| Lejos | `--` |
| Aproximación | Distancia **hasta el inicio**, con la etiqueta "AL INICIO" |
| Dentro | Distancia hasta la meta |
| Resultado | `0 m` |

### 7. kST Perfil (gráfico)
- Perfil de elevación del segmento coloreado por pendiente con las bandas **Turbo** de Barberfish:

  | Pendiente | Color |
  |---|---|
  | ≥15 % | `#8E1201` |
  | ≥12 % | `#BC2900` |
  | ≥9 % | `#DD4700` |
  | ≥6 % | `#FE932C` |
  | ≥3 % | `#F1D749` |
  | ≥0 % | `#B0F94D` |
  | ≥−3 % | `#30F0A9` |
  | ≥−6 % | `#2BC7F0` |
  | ≥−9 % | `#5783E9` |
  | por debajo | `#401C4C` |

- **Bolita blanca**: tu posición. **Bolita azul**: el fantasma de la referencia (PR o Media 6).
- **Cabecera**: pendiente actual y desnivel que queda.
- **Aproximación**: dibuja ya el perfil del segmento que viene, sin bolitas.
- **Lejos**: `Sin segmento`.
- **Ahorro**: el perfil coloreado se dibuja una sola vez por segmento y se guarda; en cada refresco solo se pintan las bolitas.

### 8. kST Media 6 ⭐
| Momento | Muestra |
|---|---|
| Lejos | `--` |
| Aproximación y dentro | Media de las últimas pasadas y cuántas hay: `5:52 (6)`. Sin pasadas, `sin datos` |
| Resultado | Media actualizada con la pasada recién terminada |

### 9. kST Δ Media 6 ⭐ (con color)
| Momento | Muestra |
|---|---|
| Lejos y aproximación | `--` |
| Dentro | Tiempo actual menos tiempo medio **en el mismo punto**. Sin pasadas, `--` |
| Resultado | Delta final (tiempo final menos la media anterior) |

## Avisos

Todos se pueden desactivar en los ajustes.

| Evento | Pitido | Aviso en pantalla (`InRideAlert`) |
|---|---|---|
| Empieza un segmento | Corto | `Togores v1 · PR 5:31 · Media 5:52` |
| Termina | — | `5:48 · +0:17 PR · -0:04 Media` |
| Nuevo PR | Especial (melodía corta) | `¡NUEVO PR! 5:24 (-0:07)` con fondo verde |
| Anulado | Grave | `Anulado: fuera del trazado` / `checkpoint saltado` |

## Ajustes (pantalla de la app)

| Ajuste | Valores | Por defecto |
|---|---|---|
| Refresco de los campos | 1, 2, 3, 5 s | 1 s |
| Umbral de color | 2–15 s | 5 s |
| Referencia de proyección y fantasma | PR, Media 6 | PR |
| Duración del resultado tras terminar | 15, 30, 60, 120 s | 30 s |
| Pitidos | sí/no (empezar, PR, anulado) | sí |
| Avisos en pantalla | sí/no | sí |
| POI de inicios en el mapa | sí/no | sí |
| Radio de aproximación | 0,5–2 km | 1 km |

## Página recomendada

Un ejemplo de los 7 campos más el perfil que caben en una página:

- **Segmento** (ancho completo)
- **Tiempo** · **Δ PR**
- **Δ Media 6** · **Restante**
- **PR** · **Media 6**
- **Perfil** (ancho completo, abajo)

## Cambios en el contrato de datos

- `records.json` (o un fichero hermano): por segmento, además del PR, la lista de las **6 últimas
  pasadas** con `{time_s, achieved_at, source, time_profile}`.
- Al crear un segmento desde una actividad grabada, se calcula su pasada de referencia.
- Las pasadas del Karoo vuelven al PC para fusionarse por fecha, sin duplicar.
