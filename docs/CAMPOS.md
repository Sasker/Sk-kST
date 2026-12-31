# Campos de datos de Sk-kST: especificación

Especificación de los campos, avisos y ajustes de la extensión. Acordada el 2026-11-24 y
actualizada con los cambios probados en el Karoo (2026-11-27).

## Criterios comunes

- **Estilo nativo**: cabecera en mayúsculas con icono, como los campos del Karoo, y valor grande.
  Todos aparecen en el editor de páginas dentro del grupo **Sk-kST**.
- **Unidades**: las preferidas en el Karoo (`UserProfile.preferredUnit`), métricas o imperiales.
- **Tiempos**: `m:ss`, y `h:mm:ss` a partir de una hora. Deltas con signo: `-0:12`, `+0:05`, `0:00`.
- **Distancias**: siempre en km con 2 decimales. En el valor grande, **sin unidad** (`0,25` son 250 m;
  `1,26`), para dejar sitio al número. En textos y líneas secundarias, con unidad (`en 0,45 km`).
- **Colores de delta y proyección** (umbral configurable, por defecto 5 s):

  | Color | Cuándo |
  |---|---|
  | ![verde](img/color/aviso-verde.svg) Verde | Vas más de 5 s por delante |
  | ![gris](img/color/aviso-gris.svg) Gris | Dentro de ±5 s |
  | ![rojo](img/color/aviso-rojo.svg) Rojo | Vas más de 5 s por detrás |

- **Refresco**: el configurado (1, 2, 3 o 5 s), y nunca a menos de 950 ms entre actualizaciones (límite del SDK).
  Se dibuja siempre **el último dato** recibido.
- **Ahorro**: solo se dibuja si el campo está en la página visible y hay una actividad grabándose.
- **Editor de páginas**: valores de ejemplo que van cambiando cada 2 s, para que se vean todos los colores y estados.

### Momentos de cada campo

| Momento | Cuándo |
|---|---|
| **Lejos** | No hay ningún segmento activo y ningún inicio dentro del radio de aproximación (250 m por defecto) |
| **Aproximación** | El inicio de un segmento está dentro del radio de aproximación (125, 250 o 500 m) **y vas hacia él**. Los campos muestran ya sus datos (objetivo) |
| **Dentro** | Has cruzado la línea de salida y llevas al menos 20 m por el segmento (salida confirmada) |
| **Resultado** | Tras terminar o anular, se mantiene el resultado final durante el tiempo configurado (30 s por defecto) |

Si hay varios segmentos activos a la vez (solapados), todos se cronometran. Los campos muestran uno, según el
ajuste **Segmentos solapados**: el que antes termina (por defecto), el más largo o el que empezó antes.

### Sentido de la marcha (desde la salida real del 2026-11-28)

- **Aproximación**: el rumbo se mide sobre los últimos ~15 m. No hay aproximación (ni aviso de 100 m)
  si el inicio te queda detrás (más de 100° respecto a tu rumbo) o si vas por el propio segmento en
  sentido contrario (pasados sus primeros 30 m y a menos de 35 m del trazado). En los últimos 30 m
  antes del inicio se mantiene la decisión anterior, porque ahí el rumbo hacia el inicio no es fiable.
  Llegar por una calle lateral a un inicio en un cruce sí cuenta.
- **Salida**: se cruza la línea en el sentido del segmento (semiancho 30 m) y se confirma tras avanzar
  20 m por él. Un intento que se anula antes de esos 20 m se descarta sin evento: era un cruce de lado
  (por ejemplo, girar por una calle paralela a la línea) o al revés. Igual en el Karoo y en el PC
  (`start_confirm_m` / `startConfirmM`). No se exige un rumbo fijo al llegar, porque muchos inicios están
  en un cruce y se llega girando.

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

## Los campos simples

### 1. kST Segmento: nombre y estado
| Momento | Muestra |
|---|---|
| Lejos | `Alto del Pinar` y debajo `próximo · 3,40 km`, o `Sin segmentos cerca` |
| Aproximación | `Alto del Pinar` y debajo `en 0,18 km` |
| Dentro | `Alto del Pinar`, y debajo `0,94 km · +58 m` |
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
| Dentro | Tiempo actual + lo que le faltaba a la referencia desde este punto, **a tu ritmo**: si en lo recorrido llevas un 10 % menos de tiempo que la referencia, lo que queda también se supone un 10 % más rápido (el reparto por terreno sale del perfil de la referencia). En los primeros 300 m el ritmo pesa poco y se va fiando de él poco a poco. Color según la diferencia con el tiempo total de la referencia |
| Resultado | Tiempo final |

### 6. kST Restante
| Momento | Muestra |
|---|---|
| Lejos | `--` |
| Aproximación | Distancia **hasta el inicio**, con la etiqueta "AL INICIO" (`0,18`) |
| Dentro | Distancia hasta la meta (`0,94`) |
| Resultado | `0,00` |

### 7. kST Perfil (gráfico)
- Perfil de elevación del segmento coloreado por pendiente, con los **mismos tramos que *kST Desnivel*** (y que los
  perfiles del programa del PC). Colores de Barberfish más un granate, con tramos propios:

  ![Tramos de pendiente y perfil de ejemplo](img/pendiente-colores.svg)

  | Pendiente | Color |
  |---|---|
  | 19 % o más | ![lila](img/color/lila.svg) Lila |
  | 16 a 19 % | ![granate](img/color/granate.svg) Granate |
  | 13 a 16 % | ![rojo](img/color/rojo.svg) Rojo |
  | 10 a 13 % | ![naranja oscuro](img/color/naranja-oscuro.svg) Naranja oscuro |
  | 7 a 10 % | ![naranja](img/color/naranja.svg) Naranja |
  | 4 a 7 % | ![amarillo](img/color/amarillo.svg) Amarillo |
  | 2 a 4 % | ![lima](img/color/lima.svg) Lima |
  | −2 a 2 % | ![verde](img/color/verde.svg) Verde |
  | −6 a −2 % | ![celeste](img/color/celeste.svg) Celeste |
  | −10 a −6 % | ![azul](img/color/azul.svg) Azul |
  | menos de −10 % | ![azul oscuro](img/color/azul-oscuro.svg) Azul oscuro |

  Cada tramo incluye su límite inferior: un 4,0 % ya es amarillo.

- **Bolita blanca**: tu posición. **Bolita azul**: el fantasma de la referencia (PR o Media 6).
- **Sin textos encima**: la pendiente y lo que queda están en *kST Desnivel*, *kST Restante* y *kST Segmento + progreso*.
- **Aproximación**: dibuja ya el perfil del segmento que viene, sin bolitas.
- **Lejos**: `Sin segmento`.
- **Parciales**: una línea vertical discontinua (blanca con borde negro) en cada parcial.
- **Ahorro**: el perfil coloreado se dibuja una sola vez por segmento y se guarda. Solo se vuelve
  a enviar la imagen cuando una bolita se ha movido 3 píxeles, no cada segundo.

### 7 bis. kST Perfil zoom (gráfico)
Alterna el **perfil entero**, idéntico a *kST Perfil*, con **lo que viene ampliado**.

- **Qué trozo**: 100 m por detrás de ti y, por delante, lo que recorres en unos **3 minutos** a tu velocidad de los
  últimos 30 s: de 400 m a 1,5 km, de 100 en 100. La escala solo cambia si la diferencia pasa del 35 %, para que no
  baile. Al principio y al final del segmento, el trozo se queda quieto y eres tú quien avanza.
- **Sin textos encima**: la pendiente la dice el color.
- **Bolita azul**: si el fantasma queda fuera del trozo, una **flecha azul** en el borde dice por qué lado va.
- **Reparto** (ajuste): 10 s de zoom y 10 s entero, 12 y 6, o siempre zoom.
- **Siempre entero** en la aproximación, en el resultado y en segmentos de menos de unos 750 m, donde ampliar no aporta.
- **Detalle real**: el de los datos del segmento, un punto cada 25 m.
- **Ahorro**: con zoom, la imagen avanza a saltos de 25 m. Con pasadas reales, unos 17 envíos por minuto alternando y 10
  siempre con zoom.
- **Editor de páginas**: los ejemplos alternan una vista y la otra.

### 8. kST Media 6 ⭐
| Momento | Muestra |
|---|---|
| Lejos | `--` |
| Aproximación y dentro | Media de las últimas pasadas en grande (`5:52`) y debajo cuántas hay (`6 pasadas`). Sin pasadas, `sin datos` |
| Resultado | Media actualizada con la pasada recién terminada |

### 9. kST Δ Media 6 ⭐ (con color)
| Momento | Muestra |
|---|---|
| Lejos y aproximación | `--` |
| Dentro | Tiempo actual menos tiempo medio **en el mismo punto**. Sin pasadas, `--` |
| Resultado | Delta final (tiempo final menos la media anterior) |

### 10. kST Parcial (con color)

Para segmentos con **parciales** (marcas intermedias que se ponen en el programa del PC).

| Momento | Muestra |
|---|---|
| Lejos | `--` |
| Aproximación | `--` y debajo cuántos parciales tiene (`3 parciales`) o `sin parciales` |
| Dentro, antes del primero | Cabecera `PARCIAL`, lo que falta hasta él (`0,45`) y debajo `hasta P1` |
| Dentro, tras pasar uno | Cabecera `P1 · Δ PR`, la diferencia con el PR **en ese parcial** (`-0:08`, con color), fija hasta el siguiente, y debajo `P2 en 0,45 km` o `meta en 0,45 km`. Sin PR, frente a la Media 6 (`P1 · Δ AVG`) |
| Segmento sin parciales | `--` y debajo `sin parciales` |
| Resultado | `--` |

En inglés los parciales son `S1`, `S2`… (*split*). También se puede elegir en las casillas de los
campos compuestos configurables.

## Datos de la salida

Seis datos de los sensores del Karoo, que no dependen del segmento. Se pueden usar sueltos o en las
casillas de los compuestos configurables. Sin dato, `--`. El texto va en negro o en blanco según el fondo.

**Último valor, en gris.** Si durante la actividad no hay un dato actual, se enseña el último en gris:
en pausa, mientras dure; al volver a la página, hasta que llega el nuevo; y en marcha, 10 s (después, `--`:
el sensor se ha perdido). La marcha con batería baja o crítica conserva su color de aviso. No se arrastra
nada de una actividad a la siguiente.

| Campo | Muestra | Color de fondo |
|---|---|---|
| **kST Pulso** | Pulso actual (`152`) | Zona de pulso, según las zonas del perfil del Karoo |
| **kST Desnivel** | Pendiente suavizada (`6,2%`) | Por pendiente; gris si estás parado |
| **kST Velocidad** | Media de 3 s del Karoo (`24,6`) | — |
| **kST Ascenso** | Ascenso acumulado (`842`) | — |
| **kST Temperatura** | Temperatura (`18°`) | Nueve tramos |
| **kST Marcha** | Piñón (`9`), o plato y piñón con más de un plato (`2-9`) | Ninguno con la batería bien, ![naranja](img/color/naranja.svg) naranja si es baja, ![rojo](img/color/rojo.svg) rojo si es crítica |

**Zonas de pulso** (paleta Barberfish). El color depende de cuántas zonas tengas:

| Zonas | Colores, de la primera a la última |
|---|---|
| 5 | ![verde](img/color/verde.svg) ![lima](img/color/lima.svg) ![amarillo](img/color/amarillo.svg) ![naranja](img/color/naranja.svg) ![rojo](img/color/rojo.svg) |
| 6 | ![verde](img/color/verde.svg) ![lima](img/color/lima.svg) ![amarillo](img/color/amarillo.svg) ![naranja](img/color/naranja.svg) ![rojo](img/color/rojo.svg) ![lila](img/color/lila.svg) |
| 7 | ![verde](img/color/verde.svg) ![lima](img/color/lima.svg) ![amarillo](img/color/amarillo.svg) ![naranja](img/color/naranja.svg) ![naranja oscuro](img/color/naranja-oscuro.svg) ![rojo](img/color/rojo.svg) ![lila](img/color/lila.svg) |
| 8 | ![celeste](img/color/celeste.svg) ![verde](img/color/verde.svg) ![lima](img/color/lima.svg) ![amarillo](img/color/amarillo.svg) ![naranja](img/color/naranja.svg) ![naranja oscuro](img/color/naranja-oscuro.svg) ![rojo](img/color/rojo.svg) ![lila](img/color/lila.svg) |
| 9 | ![azul](img/color/azul.svg) ![celeste](img/color/celeste.svg) ![verde](img/color/verde.svg) ![lima](img/color/lima.svg) ![amarillo](img/color/amarillo.svg) ![naranja](img/color/naranja.svg) ![naranja oscuro](img/color/naranja-oscuro.svg) ![rojo](img/color/rojo.svg) ![lila](img/color/lila.svg) |

**Desnivel**. Recta de mínimos cuadrados sobre los últimos 30 m: hasta recorrerlos no hay valor. Una vez a la vista, se sigue calculando toda la actividad aunque cambies de página, así que al volver ya está al día.

Tramos y colores: los de *kST Perfil* (ver la gráfica y la tabla de ese campo).

**Temperatura** (°C, límite superior incluido):

| Hasta | −5 | 2 | 9 | 14 | 20 | 25 | 30 | 35 | más |
|---|---|---|---|---|---|---|---|---|---|
| Color | ![lila](img/color/lila.svg) | ![azul](img/color/azul.svg) | ![celeste](img/color/celeste.svg) | ![verde](img/color/verde.svg) | ![lima](img/color/lima.svg) | ![amarillo](img/color/amarillo.svg) | ![naranja](img/color/naranja.svg) | ![naranja oscuro](img/color/naranja-oscuro.svg) | ![rojo](img/color/rojo.svg) |

**Batería del cambio.** El Karoo da un estado, no un porcentaje: 0 nueva, 1 buena, 2 ok, 3 baja, 4 crítica
(orden de `BatteryStatus` en karoo-ext, como en su ejemplo oficial). Con dos cambios cuenta el peor. El
valor recibido se escribe en el registro (`Batería del cambio: …`).

**Ahorro**: cada sensor se escucha solo mientras un campo de la página visible lo usa, y una sola vez
aunque lo usen varios. La excepción es el desnivel, que sigue escuchando (sin dibujar) hasta el final de la actividad.

## Campos compuestos

Varios datos en un mismo hueco, al estilo de KDoubleType, Barberfish y VinHKE. Cada casilla muestra
un campo simple (con sus mismos estados y textos) y lleva **su propio color**: puedes ir en verde
frente a tu media y en rojo frente al PR a la vez.

**Disposición fija por campo** (acordada para la bici): una para hueco ancho, que es una fila
completa (relación ancho/alto ≥ 2,2), y otra para hueco estrecho (media fila).

| Campo | Casillas | Composición por defecto | Fila completa | Media fila | ¿Configurable? |
|---|---|---|---|---|---|
| **kST PR \| AVG** | 2 | PR · AVG | lado a lado | apilado | No |
| **kST Δ PR \| Δ AVG** | 2 | Δ PR · Δ AVG | lado a lado | apilado | No |
| **kST Triple** | 3 | Tiempo · Restante · Proyección | 1×3 | apilado | Sí |
| **kST HUD** | 4 | Tiempo · Restante · Δ PR · Δ AVG | 1×4 | 2×2 | Sí |
| **kST HUD referencias** | 4 | PR · AVG · Δ PR · Δ AVG | 1×4 | 2×2 | Sí |
| **kST Panel** | 6 | Tiempo · Restante · Proyección · PR · Δ PR · Δ AVG | 2×3 | 3×2 | Sí |
| **kST Libre 3** | 3 | Pulso · Desnivel · Velocidad | 1×3 | 1×3 | Sí |
| **kST Libre 4** | 4 | Pulso · Desnivel · Velocidad · Marcha | 1×4 | 1×4 | Sí |
| **kST Libre 6** | 6 | Pulso · Desnivel · Temperatura · Velocidad · Ascenso · Marcha | 2×3 | 2×3 | Sí |
| **kST Segmento + HUD3** | 3 + progreso | Δ PR · Pulso · Desnivel | 1×3 | 1×3 | Sí |
| **kST Segmento + HUD4** | 4 + progreso | Δ PR · Restante · Pulso · Desnivel | 1×4 | 2×2 | Sí |
| **kST Segmento + HUD6** | 6 + progreso | Igual que el Panel | 2×3 | 3×2 | Sí |

Los **Segmento + HUD** llevan encima la franja de Segmento + progreso. El HUD6 es el antiguo «Segmento +
panel»: conserva su identificador (`segment-panel`), así que no se pierde de las páginas ya montadas.

**kST Segmento + HUD6** está pensado para **páginas de 2 filas**, junto al Perfil. El Karoo decide
cuánto alto da a cada campo: en una página con este campo y el Perfil le dio 1/3 frente a 2/3. Una
extensión no puede pedir más espacio, así que el campo se adapta a lo que recibe:

- **Hueco alto** (≥ 160 dp): 40 % para el progreso, con el nombre en grande, y 60 % para el panel.
- **Hueco bajo**: franja compacta, con el nombre y el % en la cabecera (`Alto del Pinar · 53 %`) y la
  barra debajo. Todo el resto del alto queda para el panel.

**Celdas.**
- **Etiquetas cortas**: RESTA, PROY., AVG (Media 6), Δ AVG. No hay línea secundaria (ni nº de
  pasadas ni "antes 7:00"): todo el sitio es para el número.
- **Celdas altas**: como los campos nativos, etiqueta arriba a la izquierda y número abajo a la
  derecha, compartiendo alto.
- **Celdas anchas y bajas**: etiqueta a la izquierda del número.
- **Tamaño de letra**: cada casilla usa la más grande que le cabe, así un valor largo ("2,05 km")
  no encoge a los demás.
- **Color**: las casillas con color (deltas) pueden verse algo más pequeñas, porque el color ya
  transmite lo esencial.

**Configuración**: en la app Sk-kST del Karoo, sección *Campos compuestos*, eliges el dato de cada
casilla entre los del segmento (Tiempo, Restante, Proyección, PR, Media 6, Δ PR, Δ Media 6 y Parcial) y
los de la salida (Pulso, Desnivel, Velocidad, Ascenso, Temperatura y Marcha). El nombre del segmento no
se ofrece porque no cabe en una celda. Los cambios se aplican al momento, sin reiniciar.

### kST Segmento + progreso (fila completa)

Sustituye a Segmento + Restante en una sola fila.

| Momento | Muestra |
|---|---|
| Lejos | `PRÓXIMO` con `3,40 km` y el nombre del próximo segmento |
| Aproximación | `EN 0,18 KM`, el nombre, longitud y desnivel, y la barra vacía |
| Dentro | `SEGMENTO · 70 %`, el nombre, `quedan 0,95 km · +45 m` y la barra recorrida con tu posición (blanca) y la del fantasma (azul) |
| Fuera del trazado | Fondo morado y `⚠ Vuelve al trazado` |
| Resultado | El mismo texto que el campo Segmento (`✔ ¡NUEVO PR! 6:45`…) con su color |

La barra solo se redibuja si se mueve al menos un 0,5 %.

### Tamaño del texto

El valor se dibuja con la **letra más grande que cabe** en el hueco real del campo, que el Karoo
indica en píxeles. Se mide el texto antes de dibujarlo, así que nunca se corta ni se sale, sea cual
sea la página (8 o 10 casillas, campos anchos o estrechos).

- **Valores**: como máximo, el tamaño de un número nativo de ese hueco. El nombre del segmento, un
  70 % de ese tamaño.
- **Cabeceras** (icono + etiqueta): pequeñas, 11 sp. En ruta importan poco.
- **Línea secundaria** ("6 pasadas", "antes 7:00", distancia y desnivel del segmento): solo aparece si
  deja sitio para un valor legible.
- **Tipo de letra**: los números, con la de los campos nativos (`relative`, más estrecha); los valores con
  letras (nombres, «Anulado»), con la normal, porque a la nativa le faltan las tildes.
- **Campos compuestos**: cada casilla con la letra más grande que le cabe (ver arriba).

## Avisos

Todos se pueden desactivar en los ajustes.

Cada color significa **una sola cosa**, la misma en avisos y campos:

| Color | Significado |
|---|---|
| ![azul](img/color/aviso-azul.svg) Azul | Información: se acerca, empieza o es tu primera pasada |
| ![verde](img/color/aviso-verde.svg) Verde | Mejor |
| ![gris](img/color/aviso-gris.svg) Gris | Casi igual (dentro del umbral de color de los ajustes) |
| ![rojo](img/color/aviso-rojo.svg) Rojo | Peor |
| ![dorado](img/color/aviso-dorado.svg) Dorado | Nuevo PR |
| ![morado](img/color/aviso-morado.svg) Morado | Anulado, o fuera del trazado y a punto de anularse |

| Evento | Pitido | Aviso en pantalla (`InRideAlert`) | Color |
|---|---|---|---|
| A 100 m del inicio | — | `En 90 m: Alto del Pinar` y debajo `PR 5:31` / `AVG 5:52` (o `Primera pasada`), 5 s | Azul |
| Empieza un segmento | Corto | `▶ Alto del Pinar` y debajo lo mismo, 6 s | Azul |
| Pasas un parcial | Muy corto | `P1 · 6:32 Curvas` y debajo `-0:08 PR` / `+0:03 Media`, 6 s | Verde, gris o rojo **frente al PR** (a la Media 6 si no hay PR) |
| Nuevo PR | Melodía corta | `★ ¡NUEVO PR! 5:24` y debajo `-0:07 PR` / `Alto del Pinar`, 10 s | Dorado |
| Terminas sin PR | Dos notas cortas | `5:40 Alto del Pinar` y debajo `Mejor: -0:12 Media` / `+0:09 PR` (o `Igual`, `Peor`), 10 s | Verde, gris o rojo **frente a tu Media 6** |
| Terminas tu primera pasada | Dos notas cortas | `5:48 Alto del Pinar` y debajo `Primera pasada guardada`, 10 s | Azul |
| Anulado | Grave | `✖ Anulado` y debajo el motivo (`fuera del trazado`, `checkpoint saltado`, `tiempo máximo`, `actividad detenida`) / el nombre, 8 s | Morado |

El Karoo escribe el título pequeño, en una línea, y debajo caben dos líneas de unos 18 caracteres: cada
dato va en la suya («/» en la tabla) y lo que no quepa se corta con «…». Por eso el tiempo va siempre
delante del nombre.

El final sin PR se compara con la media porque frente al PR casi siempre saldría rojo.

**Segmentos solapados.** Si empiezan (o terminan) varios segmentos con menos de 8 s de diferencia, sale
un solo aviso con todos: `▶ Puerto + Rampa`, o al terminar `34:44 Puerto` / `★ 6:10 Rampa` (★ = nuevo PR),
en lugar de que el segundo tape al primero. Los pitidos de inicio y de final suenan una vez. El final
conjunto va en dorado si hay algún PR y en azul si no.

**Aviso de los 100 m y altas velocidades.** El aviso previo y el de inicio usan el mismo hueco de
aviso, así que el de inicio **sustituye** al previo en cuanto cruzas la salida: nunca queda debajo ni
detrás. Si la primera posición dentro del radio ya está a menos de 40 m del inicio (vas muy rápido),
no se muestra el previo y sale directamente el de inicio. Solo se avisa una vez por aproximación.

## Ajustes (pantalla de la app)

| Ajuste | Valores | Por defecto |
|---|---|---|
| Refresco de los campos | 1, 2, 3, 5 s | 1 s |
| Umbral de color | 2, 3, 5, 8, 10, 15 s | 5 s |
| Referencia de proyección y fantasma | PR, AVG (Media 6) | PR |
| Duración del resultado tras terminar | 15, 30, 60, 120 s | 30 s |
| Radio de aproximación | 125, 250, 500 m | 250 m |
| Segmentos solapados: qué muestran los campos | Meta (el que antes termina), Largo (el más largo), Inicio (el que empezó antes) | Meta |
| Perfil zoom: segundos de zoom y de perfil entero | 10 / 10, 12 / 6, siempre zoom | 10 / 10 |
| Pitidos | sí/no (empezar, parcial, PR, anulado) | sí |
| Avisos en pantalla (incluido el de 100 m) | sí/no | sí |
| Inicio y meta de los segmentos en el mapa | sí/no | sí |
| Modo pruebas, solo en la Dev (no guarda pasadas ni PR; para salidas simuladas) | sí/no | sí |
| Datos de cada casilla de los compuestos configurables | 14 datos posibles | ver «Campos compuestos» |

En la pantalla, cada campo compuesto aparece en su **propio recuadro** con el título, el número de
casillas y su disposición en fila completa (p. ej. `6 casillas · 2×3 en fila completa`). Las casillas
se nombran por su posición (`Arriba · izquierda`, `Abajo · centro`…), separadas por líneas.

## Mapa

Por cada segmento cargado alrededor (celda actual y vecinas) se ponen dos POI: `kST inicio · nombre`
(tipo control) en la salida y `kST meta · nombre` en la llegada. Se actualizan al cambiar de celda.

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
- Segmento: `splits` opcional (`[{dist_m, name?}]`, parciales). No cambia la versión; el tiempo de paso
  sale de `time_profile`. En el PC, `passes.json` guarda también el `time_profile` de cada pasada.
