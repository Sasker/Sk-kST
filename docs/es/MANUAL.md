# Manual de Sk-kST

<sub>🇬🇧 [English version](../en/MANUAL.md) · Las capturas de este manual usan datos de demostración.</sub>

**Sk-kST** (Karoo Segment Tracker) te deja crear **tus propios segmentos** y seguirlos en el
**Hammerhead Karoo** en tiempo real: tiempo, PR, tu media reciente, diferencia en cada punto,
proyección del tiempo final y un perfil con tu posición y la de tu «fantasma». Sin suscripciones:
todo se queda en tu Karoo y en tu PC.

Tiene dos partes que trabajan juntas:

| Parte | Para qué |
|---|---|
| **Extensión del Karoo** | Campos de datos, avisos y marcas en el mapa durante la ruta |
| **Programa del PC** (Windows o Linux) | Crear los segmentos sobre tus rutas, guardar tus actividades, calcular PR y medias, y sincronizar con el Karoo por WiFi |

## Índice

1. [Qué necesitas](#1-qué-necesitas)
2. [Instalar en el Karoo](#2-instalar-en-el-karoo)
3. [Instalar en el PC](#3-instalar-en-el-pc)
4. [Primeros pasos](#4-primeros-pasos)
5. [Después de cada salida](#5-después-de-cada-salida)
6. [El programa del PC](#6-el-programa-del-pc)
7. [En el Karoo](#7-en-el-karoo)
8. [Cómo funciona](#8-cómo-funciona)
9. [Idioma](#9-idioma)
10. [Actualizaciones](#10-actualizaciones)
11. [Problemas frecuentes](#11-problemas-frecuentes)
12. [Tus datos](#12-tus-datos)
13. [Desinstalar](#13-desinstalar)

---

## 1. Qué necesitas

- Un **Hammerhead Karoo** con un sistema reciente (Karoo OS 1.634 o posterior). Probado en el Karoo 3.
- Un **PC con Windows o Linux**.
- El Karoo y el PC en la **misma red WiFi** (la de casa) para sincronizar sin cable. Opcional: cable USB.
- Tus salidas en ficheros **FIT, GPX o TCX** (las del propio Karoo valen; también las que
  descargues de otros servicios o aparatos).

## 2. Instalar en el Karoo

1. Instala la extensión con la app **Hammerhead Companion** del móvil, usando el enlace de la
   última versión:
   `https://github.com/Sasker/Sk-kST/releases/latest/download/skkst.apk`
   (en Companion, la opción para instalar una app a partir de un enlace).
2. En el Karoo, abre **Sk-kST** una vez desde el menú de apps.
3. **Reinicia el Karoo** (apagar y encender).
4. Añade los campos a una página de datos: **Perfiles → (tu perfil) → Páginas → editar una página →
   añadir campo → Sk-kST**. Ver [7. En el Karoo](#7-en-el-karoo).

Las siguientes versiones se instalan solas: el Karoo te las ofrece como cualquier otra app.

## 3. Instalar en el PC

**Lo normal, sin instalar nada más:** en la
[última versión](https://github.com/Sasker/Sk-kST/releases/latest) descarga

- **Windows:** `Sk-kST-windows.zip`. Descomprímelo y abre **Sk-kST.exe**.
- **Linux:** `sk-kst-linux.tar.gz`. Descomprímelo y abre **sk-kst**.

Se abre una ventana de texto (déjala abierta mientras lo uses) y el programa aparece en tu
navegador. Para cerrarlo, botón **Salir** arriba a la derecha.

> Windows puede avisar de que el programa no es conocido («Windows protegió su PC»): pulsa **Más
> información → Ejecutar de todas formas**. Pasa con los programas que no están firmados por una
> empresa.

**Si prefieres Python** (3.11 o posterior), con [pipx](https://pipx.pypa.io):

```
pipx install "git+https://github.com/Sasker/Sk-kST.git@v0.12.0#subdirectory=tools"
sk-kst
```

(Cambia `v0.12.0` por la última versión.)

## 4. Primeros pasos

### 4.1 Añade tus actividades

![Actividades](../img/web-actividades.png)

En la pestaña **Actividades**, escribe la ruta de la carpeta donde guardas tus salidas (por ejemplo
`D:\Actividades`, o la carpeta donde descomprimiste tu historial descargado de otro servicio) y pulsa **Añadir**.

- Se guarda una **copia** de cada salida en tu carpeta de Sk-kST, sin duplicados: la misma salida
  llegada por dos caminos (del Karoo y de otra copia) se guarda una vez.
- La primera vez tarda unos minutos si tienes cientos de salidas; verás el progreso. Después,
  **Actualizar mis carpetas** solo lee las nuevas.
- Las rutas planificadas (sin hora en cada punto) no se guardan como actividades.
- Las actividades **sin GPS** (pesas, rodillo…) también se guardan, con su duración y su pulso, si duran
  al menos 5 minutos.

### 4.2 Empareja el Karoo (una sola vez)

1. En el Karoo, app **Sk-kST** → **Sincronizar con el PC por WiFi**:
   - pulsa **Permitir acceso a los archivos (FIT)**, activa Sk-kST en la pantalla que se abre y
     vuelve (así el PC puede leer tus salidas por WiFi);
   - pulsa **Emparejar con un PC**: aparece un código de 6 dígitos.
2. En el PC, pestaña **Exportar al Karoo → Emparejar por WiFi**, escribe el código y pulsa
   **Emparejar**. El PC encuentra el Karoo solo; si no, escribe también la IP que muestra la app del
   Karoo.

### 4.3 Crea tu primer segmento

![Crear segmentos](../img/web-crear.png)

1. Pestaña **Crear segmentos → Abrir una ruta**: elige un FIT, GPX o TCX que pase por la subida o el
   tramo que quieras (o, desde **Actividades**, abre una salida y pulsa **✂ Crear un segmento en esta
   ruta**).
2. Haz clic en la ruta para marcar el **inicio** y después el **final** (o arrastra sobre el perfil).
   Puedes mover los marcadores.
3. Ponle **nombre** y pulsa **Guardar segmento**. Debajo verás cómo busca tus pasadas en todas tus
   actividades y, al acabar, tu PR y tu media.

**¿No sabes por cuál empezar?** Despliega **Subidas que repites**, en la misma pestaña, y pulsa **Buscar subidas**.
Encuentra las que has hecho al menos 3 días y aún no son segmento, primero las más repetidas y con más desnivel.
Haz clic en una y se abre con el inicio y el final puestos: ajústalos si quieres, ponle nombre y guarda.

- Cuenta las salidas que recorren **ese mismo camino, entero y en el mismo sentido**.
- La primera vez lee todas tus salidas y puede tardar unos minutos si tienes cientos. Después solo lee las nuevas.
- **Si la partes**, y guardas solo el principio o el final, te propone **lo que queda** para hacer la otra parte.
- Con la **✕** dejas de ver una; abajo puedes recuperarlas. Las que contienen un segmento tuyo por en medio salen al
  final.

### 4.4 Sincroniza

![Exportar al Karoo](../img/web-exportar.png)

Pestaña **Exportar al Karoo → ⇅ Sincronizar con el Karoo** (el Karoo encendido, en casa y sin
actividad en curso). En la próxima salida verás tus segmentos en el Karoo.

## 5. Después de cada salida

1. En casa, con el Karoo encendido (WiFi) o conectado por cable.
2. En el PC, **⇅ Sincronizar con el Karoo** (en **Inicio** o en **Exportar al Karoo**). Baja la salida, calcula tus
   tiempos y deja en el Karoo tus PR y medias al día.
3. Al acabar verás **qué ha cambiado**: en cada segmento, tu tiempo, si es PR, qué puesto ocupa y cuánto baja o sube
   tu Media 6. Los datos técnicos quedan en *Detalles de la sincronización*.

Si además guardas salidas de otros aparatos en una carpeta, **Actividades → Actualizar mis carpetas**:
no se duplican.

## 6. El programa del PC

El menú tiene dos grupos: a la izquierda, **tus salidas** (Inicio, Actividades y Seguimiento; Ruta y Comparar aparecen al abrir una);
a la derecha, **tus segmentos** (Mis segmentos, Crear segmentos y Exportar al Karoo).

| Pestaña | Qué tiene |
|---|---|
| **Inicio** | Tu última salida y **qué cambió** en tus segmentos (PR, puesto entre todas tus pasadas y Media 6), cómo estás, la semana, y el mes y el año frente a los del año pasado a la misma fecha. Desde aquí también se sincroniza |
| **Actividades** | Tus carpetas de salidas y la lista de todas tus actividades (distancia, tiempo, velocidad media, pulso, desnivel, carga, esfuerzo, dificultad y pasadas por segmentos). Un clic muestra su ruta en el mapa de abajo, para reconocerla; doble clic o **Ver** la abre en **Ruta** |
| **Seguimiento** | Cómo estás hoy, tus totales y tu rendimiento por **años, meses y salidas**, los consejos de la semana, las gráficas y el **perfil deportivo** |
| **Ruta** | Una salida completa: mapa, perfil coloreado por pendiente, datos y los segmentos por los que pasa. Puedes ponerle un **nombre o descripción** propios (los de los ficheros suelen ser «Salida» o el del aparato) |
| **Mis segmentos** | Todos tus segmentos en el mapa. Al elegir uno: solo ese tramo, coloreado por pendiente, con el sentido marcado; su perfil; **PR**, **AVG** (Media 6) y la **tendencia**; sus **parciales**; y **todas tus pasadas**, las más recientes arriba, con su diferencia frente al PR y a la AVG, sus tiempos por tramo y **Ver ruta** |
| **Crear segmentos** | Abrir una ruta, marcar inicio y final, nombrar y guardar. **＋ Nuevo segmento** empieza otro sobre la misma ruta; la lista de abajo sirve para editar uno existente |
| **Exportar al Karoo** | Sincronizar, emparejar por WiFi y estado del Karoo (cable / WiFi) |

Arriba a la derecha eliges el **tema**: claro, oscuro o automático (el de tu navegador). Se recuerda.

![Inicio: la última salida, cómo estás, la semana y el año](../img/web-inicio.png)

![Mis segmentos](../img/web-segmentos.png)

![Ruta](../img/web-ruta.png)

**Tipo de actividad.** Cada una se clasifica sola (bici, rodillo, caminata o senderismo, correr, natación,
pesas, entrenamiento) con lo que dice el fichero o, si no dice nada, por la velocidad. Si se equivoca,
cámbialo en el desplegable que sale al elegirla en **Actividades** o en **Ruta**; **Automático** vuelve al
detectado. Las pasadas por los segmentos solo cuentan en bici: si marcas una salida como caminata, sus
pasadas se quitan, y vuelven si la cambias a bici.

**Quitar una actividad.** Si descartas una salida en el Karoo, el fichero se queda en él y el programa no puede saber que la
descartaste. Ábrela en **Ruta** y, al final de la ficha, pulsa **Quitar esta actividad**: se quitan también sus pasadas, se rehacen
el PR y la Media 6, y no se vuelve a importar. El fichero se aparta en la carpeta `quitadas`, dentro de la de actividades.

**Dificultad.** Cada salida en bici lleva un índice, en **Actividades** y en **Ruta**: sus kilómetros más lo que
cuesta subir (100 m de desnivel cuentan como 3,5 km, y más en rampas de más del 8 %). Hasta 30 es fácil; hasta
50, moderada; hasta 75, exigente; hasta 110, dura; más, muy dura. Mide la **ruta**, no cómo de fuerte fuiste, y
no sabe si el terreno es técnico.

**Buscar y exportar actividades.** En **Actividades**:

- **Filtra** por nombre (también el que les pongas), tipo y fechas; en **Más filtros**, por distancia, desnivel, carga o solo
  las que pasan por tus segmentos. Encima de la lista salen los totales de lo filtrado.
- **Ordena** con un clic en una cabecera; otro clic, al revés. *Esfuerzo* se ordena por la parte fuerte.
- El **tiempo** es en movimiento; pasa el ratón por él para verlo con paradas.
- **⭳ Exportar a CSV** guarda las actividades de la lista, en ese orden, para abrirlas en una hoja de cálculo. Usa el formato
  del idioma del programa: en español, «;» entre columnas y coma decimal.

**Perfil deportivo** (botón **⚙ Perfil deportivo**, arriba en **Seguimiento**). De aquí salen las zonas, la carga y los vatios
del **Análisis**; si cambias algo, se nota al momento, también en las salidas antiguas:

- **Peso:** una fila cada vez que cambie. Vale desde ese mes hasta el siguiente.
- **Pulso por años:** máximo, umbral y reposo. En gris sale lo estimado con tus salidas: el
  máximo es lo más alto que has mantenido ese año o los dos anteriores, así que el real puede ser algo mayor
  (el reposo no se puede estimar: se supone 60). Escribe solo lo que conozcas mejor.
  Al empezar un año no hay que hacer nada: se usan los valores del anterior hasta que haya salidas.
- **Zonas:** por Karvonen (máximo y reposo), por porcentaje del máximo o por porcentaje del umbral. Debajo
  ves cómo quedan. Para que el campo *Pulso* del Karoo use los mismos colores, pon esos límites en tu
  perfil del Karoo.

**Análisis de una salida.** En **Ruta**, al final del panel, despliega **Análisis**:

- **Estilo:** recuperación, suave, fondo, ritmo o intensa, según los puntos por hora, o **series** si el pulso
  las delata (esfuerzos parecidos y el resto suave; te dice cuántas y de cuánto). También
  es intensa si pasas más de 70 minutos en Z4 o Z5, aunque las bajadas rebajen la media.
- **Carga:** cuánto te exigió. **100 puntos equivalen a una hora a tu umbral**, así que se puede comparar
  una salida larga y suave con una corta e intensa.
- **Zonas de pulso:** el tiempo en cada una, y si quieres, el **pulso dibujado sobre el perfil**. Bajo el
  perfil, una banda muestra la zona de cada tramo, debajo de la de tus segmentos.
- **Subidas y segmentos:** tus segmentos y las demás subidas de más de 30 m y un 3 %, en orden, con su
  tiempo, metros por hora, pulso y vatios estimados. Si una subida es casi igual que un segmento, sale solo
  el segmento; si es más amplia o más corta, salen los dos. Haz clic en una para ampliarla en el mapa y en
  el perfil; **Ver toda la ruta** vuelve atrás. Los vatios se calculan por lo que subes (a partir del 4 %, de
  3 minutos y sin toboganes): sirven para compararte contigo, no con un potenciómetro.
- **Zonas de un tramo:** al elegir una subida o un segmento, las zonas y la carga pasan a ser **solo las de ese
  tramo**, y aparecen también sus **zonas de potencia** estimadas (Z1 a Z6), respecto a un umbral calculado con
  tus mejores subidas de 8 minutos o más. En llano y en bajada no se estiman: dependen del firme, del viento y
  de la postura, y el error sería enorme.

![Análisis: zonas de pulso y de potencia de un segmento, con el mapa y el perfil ampliados](../img/web-analisis.png)

**Repeticiones.** Si en una salida pasas dos veces o más por el mismo segmento, en **Ruta** sale una tarjeta que las compara:

- El tiempo de cada una frente a la mejor, el pulso medio y máximo, lo que descansaste antes y hasta dónde bajó el pulso.
- Si fuiste **regular**, de menos a más o te fuiste apagando. Una caída de hasta un 8 % es el cansancio normal de unas
  series; con dos pasadas solo dice la diferencia.
- Una gráfica con **dónde se te va el tiempo** a lo largo del segmento, frente a la mejor de ese día.
- **Otros días aquí:** la media de esa salida frente a la de otros días en que lo repetiste.

En la ficha de cada segmento tienes la lista **Días con repeticiones**.

**Evolución en un segmento.** En **Mis segmentos**, despliega **Evolución** en la ficha. El tiempo de un día
depende de lo fuerte que fuiste; para ver tu **forma**, cada pasada se convierte al tiempo que habrías hecho
**con tu pulso habitual ahí** (por ejemplo, «5:50 a 160 ppm»). Si ese tiempo baja, subes más rápido con el
mismo esfuerzo.

- Arriba, los últimos 12 meses frente a los 12 anteriores, y tu mejor año.
- La gráfica tiene un punto por pasada y la mediana de cada año. Clic en un punto abre esa salida.
- En la tabla, por año: mejor tiempo, lo normal (mediana) y, en subidas claras, los W/kg estimados con tu
  peso de entonces.

Un día suelto dice poco (calor, cansancio): fíjate en los años con varias pasadas. Las que tienen una parada no cuentan.

![Evolución de un segmento: tiempo al mismo pulso, por pasadas y por años](../img/web-evolucion.png)

**Comparar dos salidas.** En **Ruta**, pulsa **Comparar**. Busca tus otras salidas por la misma ruta o muy
parecida y empieza por la anterior más reciente casi igual; elige otra en la lista. No hace falta que sean
idénticas: solo cuentan los **tramos en común**, en el mismo sentido y sin contar paradas, así que un rodeo u
otra vuelta a casa no estropean la comparación.

- Cuánto más rápida o más lenta fuiste, y si fue por **forma** o por **esfuerzo**, según el pulso.
- Cada subida y segmento, con los dos tiempos. Clic para ampliarla.
- En el mapa y bajo el perfil, en **verde** donde ganaste tiempo, en **rojo** donde lo perdiste y en gris
  donde fuiste igual. La otra ruta, en línea discontinua.
- La línea sobre el perfil es tu ventaja acumulada: por encima de la línea de puntos, vas por delante.

![Comparar: dónde ganaste (verde) y perdiste (rojo) tiempo frente a otra salida](../img/web-comparar.png)

**La pestaña Seguimiento.** Arriba, cómo estás hoy; debajo, la tabla **Año a año**, los consejos y las gráficas.
Responde a dos preguntas distintas:

- **Rendimiento, ¿cómo de rápido vas?** Tu velocidad **con el mismo pulso** en tus segmentos, juntando todos.
  100 es tu media de siempre. Arriba, el de los últimos 3 meses y qué porcentaje es de tu mejor trimestre. Es
  lo más parecido a «estar en forma», y no depende de cuánto entrenas.
- **Entrenamiento, ¿cuánto entrenas?** La carga media de unas 6 semanas, contando también pesas y caminatas.
  Sube despacio con constancia y baja si paras, aunque sigas yendo rápido. Otros programas lo llaman «forma».
- **Fatiga:** la carga de la última semana.
- **Frescura:** entrenamiento menos fatiga. Negativa, estás cargando más de lo habitual; positiva, has descansado.
- **Horas por semana o por mes**, repartidas en esfuerzo suave, medio y fuerte.

**La tabla Año a año.** Haz clic en un año para ver sus meses, en un mes para ver sus salidas y en una salida para
abrirla. Cada fila se lee en tres bloques: **lo que hiciste** (salidas, km, tiempo en movimiento y desnivel), **cómo lo
hiciste** (pulso medio y máximo, esfuerzo y carga) y **cómo te fue** (entrenamiento medio y máximo, y rendimiento).

- Tres vistas: **Totales**, **Media por salida** y **Frente al año anterior**. Esta última compara el año y el mes en
  curso hasta la misma fecha.
- Un **guion en Rendimiento** quiere decir que ese periodo tiene pocas pasadas con pulso por tus segmentos (hacen falta
  3 en un mes y 5 en un año); al pasar el ratón dice cuántas hay. Si creas segmentos en rutas antiguas, se rellena solo:
  busca candidatas en **Crear segmentos → Subidas que repites**.
- El filtro por **tipo** cambia los dos primeros bloques; el entrenamiento cuenta siempre todas tus actividades.

**Progresión del año.** Debajo de la tabla, lo que llevas acumulado día a día, con cada año en una línea: el actual en
naranja y el anterior en azul. Elige kilómetros, desnivel, tiempo o salidas; pasa el ratón para comparar una fecha.

- **Objetivo:** escribe cuánto quieres hacer este año o el que viene. Sale como una recta, y arriba te dice si vas por
  delante o por detrás, cuánto te falta por semana y dónde acabarías con lo que haces ahora. Puedes tener uno por medida
  y por tipo de actividad (el del filtro de la tabla). Déjalo vacío para quitarlo.
- **Últimos 30 días:** si estás subiendo o bajando el volumen, sin empezar de cero cada enero.

Tus objetivos salen también en **Inicio**, con una marca donde tocaría ir hoy.

![Progresión del año: kilómetros acumulados, cada año una línea, y el objetivo](../img/web-progresion.png)

**Récords.** Lo mejor de siempre y de los últimos 12 meses, con la salida en que lo hiciste. Clic en una fila para ver los
cinco mejores. El filtro por **tipo** de la tabla de arriba vale también aquí.

- **En una salida:** la más larga, con más desnivel, más tiempo, más rápida (de 20 km o más), más difícil y con más carga.
- **Por semanas y meses:** los de más kilómetros y desnivel, y tu racha de semanas seguidas saliendo.
- **Pulso medio más alto** durante 5, 10, 20, 30 y 60 minutos seguidos.
- **Subidas:** los mejores W/kg estimados según lo que dura la subida. Las que tienen una parada de 20 segundos o más no cuentan.

Si tu última salida tiene algún récord, sale con una ★ en **Inicio**.

![Récords: lo mejor de siempre y de los últimos 12 meses](../img/web-records.png)

- **Consejos:** qué hacer **esta semana** con los días que tengas. Una salida es siempre **libre**, la de siempre;
  la segunda es de **series** si descansando llegarías fresco al jueves o antes (te dice desde qué día), y **suave**
  si no, o si vuelves de un parón. La otra manera queda debajo, por si la prefieres.
  - **Series:** unos 20 minutos de esfuerzo en repeticiones de 4 a 8, y el resto de la salida suave. Si tienes
    segmentos en subida de 3,5 a 9 minutos, te los propone («4 × Alto del Pinar»).
  - **Se marcan solas:** el programa reconoce unas series por el pulso: tres o más esfuerzos de duración parecida y,
    fuera de ellos, al menos el 85 % del tiempo suave. En **Ruta → Análisis** verás cuáles ha encontrado.

  Encima, **una sola cosa que mejorar**, con el dato que lo
  dice. Elige cuántos días puedes salir (si no, usa lo que sueles) y por dónde. Si no quieres mejorar, pulsa
  **No me interesa** y desaparece.

**Previsión de frescura.** Los próximos 14 días, cada uno con la frescura con la que saldrías ese día. Sin tocar nada, supone que
descansas y te dice desde cuándo estarás fresco (también en **Inicio**). Elige en qué días piensas salir y si será suave, normal o
fuerte, y verás cómo llegas a cada salida: sirve para decidir qué hacer antes de un día importante.

- **Suave** es una hora y cuarto tranquila; **normal** y **fuerte** se calculan con tus salidas en bici del último año.
- Solo mira la carga. Lo que elijas se guarda en el navegador y no cambia nada más.

![Previsión de frescura con tres salidas planeadas](../img/web-prevision.png)

![Seguimiento: estado de hoy, tabla por años y meses, y consejos](../img/web-seguimiento.png)

En **Gráficas**, elige de 3 meses a todo el historial. Pasa el ratón para ver cada día y haz clic para abrir su salida.
Es una orientación, no un consejo médico: si te encuentras mal, descansa aunque la gráfica diga otra cosa.

El **umbral** es el pulso más alto que podrías aguantar alrededor de una hora.

Al pasar el ratón por un perfil verás distancia, altitud y pendiente (`1,23 km · 300 m · 4,6 %`).
Arriba aparece un aviso cuando hay una versión nueva del programa.

### Parciales

Un segmento largo (un puerto de 8 km) puede tener hasta **5 parciales**: marcas intermedias con su
tiempo de paso. En **Mis segmentos**, elige el segmento y pulsa **Añadir parciales**; haz clic en el
perfil donde quieras cada marca, ponle un nombre si quieres («Curvas») y guarda. Tienen que quedar a
más de 100 m de la salida y de la meta, y a 200 m entre ellas.

- **No cambian la versión**: el PR, la Media 6 y las pasadas se conservan, y los tiempos por tramo de
  tus pasadas anteriores aparecen al momento.
- La tabla **Parciales** muestra cada tramo con el tiempo del PR, tu **mejor** tramo (y de qué día) y el
  de la Media 6. **Ideal** es la suma de tus mejores tramos: lo que harías juntando tus mejores días.
- Cada pasada tiene un desplegable **▸ parciales** con su tiempo acumulado en cada parcial, el de cada tramo
  (en verde, los que son tu mejor tramo) y su diferencia con el PR y con la AVG en cada punto.
- En la tabla, debajo del tiempo de cada tramo del PR y de la AVG, el acumulado desde la salida (`Σ`).
- Si alguna pasada antigua no tiene tiempos de paso, **Buscar pasadas** los completa.
- Al crear un segmento que va **por dentro** de otro (el último km de un puerto, por ejemplo), el
  programa te propone añadirlo como parciales de ese segmento, en lugar de tener dos segmentos
  solapados.

Los parciales llegan al Karoo en la siguiente sincronización.

## 7. En el Karoo

### 7.1 Campos de datos

En el editor de páginas, los campos de Sk-kST muestran ejemplos que van cambiando, para que veas cada
estado y sus colores.

| Campo | Muestra |
|---|---|
| **Segmento** | Nombre del próximo segmento o del actual, y el resultado al terminar |
| **Tiempo** | Tiempo dentro del segmento |
| **PR** · **Media 6** | Tu mejor tiempo · la media de tus 6 últimas pasadas sin paradas |
| **Δ PR** · **Δ Media 6** | Diferencia con el PR · con tu media, **en el mismo punto** del segmento (![verde](../img/color/aviso-verde.svg) vas mejor; ![rojo](../img/color/aviso-rojo.svg) peor; ![gris](../img/color/aviso-gris.svg) casi igual) |
| **Proyección** | Tiempo final estimado si sigues a tu ritmo: lo que le queda al PR, más rápido o más lento según cómo vayas frente a él |
| **Restante** | Distancia hasta la meta (antes de empezar, hasta el inicio). En km: `0,25` son 250 m |
| **Perfil** | Perfil del segmento coloreado por pendiente, con tu posición (blanco) y la de tu fantasma (azul). Los parciales, como líneas discontinuas |
| **Perfil zoom** | Alterna el perfil entero con **lo que viene ampliado**: lo que recorres en unos 3 minutos (de 400 m a 1,5 km). Una flecha azul indica si tu fantasma va fuera de ese trozo. En la app eliges el reparto: 10 / 10 s, 12 / 6 s o siempre zoom |
| **Parcial** | Antes del primer parcial, lo que falta hasta él. Después, tu diferencia con el PR **en el último parcial** (con color), fija hasta el siguiente, y lo que falta para el próximo |
| **Pulso** | Tu pulso, con el color de tu zona (según las zonas configuradas en el Karoo). Con 5 zonas: ![verde](../img/color/verde.svg) ![lima](../img/color/lima.svg) ![amarillo](../img/color/amarillo.svg) ![naranja](../img/color/naranja.svg) ![rojo](../img/color/rojo.svg) |
| **Desnivel** | Pendiente actual suavizada, con los colores de aquí abajo. En gris si estás parado |
| **Velocidad** · **Ascenso** | Velocidad suavizada (media de 3 s) · ascenso acumulado de la salida |
| **Temperatura** | Con color, de −5 °C o menos a más de 35 °C: ![lila](../img/color/lila.svg) ![azul](../img/color/azul.svg) ![celeste](../img/color/celeste.svg) ![verde](../img/color/verde.svg) ![lima](../img/color/lima.svg) ![amarillo](../img/color/amarillo.svg) ![naranja](../img/color/naranja.svg) ![naranja oscuro](../img/color/naranja-oscuro.svg) ![rojo](../img/color/rojo.svg) |
| **Marcha** | Marcha del cambio electrónico. Fondo ![naranja](../img/color/naranja.svg) naranja con batería baja y ![rojo](../img/color/rojo.svg) rojo si es crítica |
| **Compuestos** | Varios datos en un hueco: PR \| AVG, Δ PR \| Δ AVG, Triple, HUD, Panel, **Libre 3, 4 y 6**, Segmento + progreso y **Segmento + HUD3, HUD4 y HUD6** (progreso arriba y casillas debajo). En los configurables eliges el dato de cada casilla en la app Sk-kST |

Un dato de la salida **en gris** es el último que hubo, no uno de ahora: pasa en pausa y un instante al volver a la
página. Si en marcha un sensor deja de mandar datos, a los 10 segundos sale `--`.

Colores de la pendiente, los mismos en **Desnivel**, en **Perfil** y en los perfiles del programa del PC:

![Colores según la pendiente y perfil de ejemplo](../img/pendiente-colores.svg)

Las páginas se montan a tu gusto, mezclando datos del segmento y de la salida. Dos ideas: varios campos
con todo a la vista (*Segmento + HUD3*, *Panel* y *Perfil*, en las capturas de abajo) o pocos campos y el
perfil en grande (*Segmento + HUD6* y *Perfil*). La marcha, en naranja, avisa de batería baja:

<img src="../img/karoo-perfil-grande.png" width="180">

### 7.2 Durante la ruta

| Aproximación | Vas mejor | Vas peor | Nuevo PR | Anulado |
|---|---|---|---|---|
| <img src="../img/karoo-aproximacion.png" width="150"> | <img src="../img/karoo-mejor.png" width="150"> | <img src="../img/karoo-peor.png" width="150"> | <img src="../img/karoo-nuevo-pr.png" width="150"> | <img src="../img/karoo-anulado.png" width="150"> |

La bolita blanca eres tú y la azul, tu fantasma: si va detrás, le estás ganando.

| Momento | Qué pasa |
|---|---|
| Te acercas a un inicio | Los campos muestran el segmento que viene y, a **100 m**, un aviso con tu PR y tu media. Solo si vas **hacia** el inicio y en su sentido |
| Cruzas la salida | Pitido y aviso «▶ nombre» en cuanto llevas unos metros por el segmento. El tiempo cuenta desde la línea |
| Pasas un parcial | Pitido corto y aviso «P1 · 6:32» con tu diferencia frente al PR y a la media, en verde, gris o rojo |
| Terminas | Dos notas cortas, tu tiempo y si vas mejor o peor que **tu media** (verde, gris o rojo); si es PR, melodía y «★ ¡NUEVO PR!» en dorado |
| Te sales del trazado o te saltas un tramo | El intento se anula (pitido grave y aviso morado) |

Los colores significan siempre lo mismo, en los avisos y en los campos:

| Color | Significado |
|---|---|
| ![azul](../img/color/aviso-azul.svg) Azul | Información: se acerca, empieza o es tu primera pasada |
| ![verde](../img/color/aviso-verde.svg) Verde | Mejor |
| ![gris](../img/color/aviso-gris.svg) Gris | Casi igual |
| ![rojo](../img/color/aviso-rojo.svg) Rojo | Peor |
| ![dorado](../img/color/aviso-dorado.svg) Dorado | Nuevo PR |
| ![morado](../img/color/aviso-morado.svg) Morado | Anulado, o fuera del trazado |

![Avisos: a 100 m del inicio, parcial, nuevo PR, final mejor y peor que tu media, y anulado](../img/karoo-avisos.png)

En el **mapa** verás dos marcas por segmento cercano: «kST inicio» y «kST meta».

**Segmentos solapados** (uno dentro de otro, o que comparten un tramo): se cronometran todos, cada uno
con su PR y su media. Los campos muestran uno, el que elijas en los ajustes (por defecto, el que antes
termina). Si empiezan o terminan a la vez, un solo aviso los junta: «▶ Puerto + Rampa».

### 7.3 Ajustes (app Sk-kST)

Refresco de los campos, umbral de color (cuántos segundos se consideran «igual»), referencia de la
proyección y del fantasma (PR o media), qué segmento muestran los campos si hay varios solapados, cuánto
tiempo enseña el *Perfil zoom* cada vista, cuánto se muestra el resultado, distancia a la que
empieza la aproximación, pitidos, avisos, marcas en el mapa, las casillas de los campos compuestos y la
sincronización por WiFi.

## 8. Cómo funciona

- **PR**: tu mejor tiempo en el segmento.
- **Paradas**: si dentro del segmento estás parado 20 segundos o más seguidos, **el tiempo, el PR y el puesto no cambian**:
  parar también cuenta. Pero la pasada sale marcada («⏸ 1:08 parado · 15:25 en marcha») y no se usa para comparar: ni en la
  Media 6, ni en la tendencia, la Evolución, el Rendimiento o las repeticiones. Lo calcula el PC: tras una pasada con parada,
  la Media 6 del Karoo puede ser otra hasta que sincronices.
- **Media 6 (AVG)**: la media de tus **6 últimas pasadas** sin paradas, por fecha (no las 6 mejores). Si no llegas a tres sin
  paradas, cuentan todas.
  Dice cómo vas *últimamente*.
- **Tendencia**: compara la media de las 6 últimas con la de las 10 últimas: «↓ mejorando» o
  «↑ empeorando» y cuánto.
- **Checkpoints**: puntos de control a lo largo del segmento. Hay que pasar por todos, en orden, sin
  salirse del trazado; así no valen los atajos.
- **Sentido**: un segmento tiene sentido. Pasar por él al revés no cuenta ni avisa.
- **Editar un segmento**: si cambias su inicio, su final o sus checkpoints, es un segmento nuevo a
  efectos de tiempos: el PR y la media empiezan de cero (las pasadas antiguas se conservan en el
  historial).
- **Quién manda**: el PC. Al sincronizar, el PC calcula tus tiempos a partir de tus salidas y el Karoo
  se queda con lo mismo. Las salidas de prueba o simuladas se detectan y no cuentan.

## 9. Idioma

Sk-kST está en español y en inglés:

- **Karoo**: sigue el idioma del Karoo (español si está en español; si no, inglés). En inglés los
  decimales van con punto (`0.25`) y en español con coma (`0,25`).
- **Programa del PC**: selector **ES / EN** arriba a la derecha de la página. La primera vez usa el
  idioma del navegador.
- **Línea de comandos** (`sk-kst`): el idioma del sistema. Para forzar uno, la variable
  `SK_KST_LANG=es` (o `en`).

## 10. Actualizaciones

- **Karoo**: te ofrece las versiones nuevas como cualquier otra app.
- **PC**: el programa avisa arriba cuando hay una versión nueva; descárgala de la misma página.
  Tus datos se conservan.

## 11. Problemas frecuentes

| Síntoma | Qué hacer |
|---|---|
| Los campos de Sk-kST no aparecen en el Karoo | Abre la app Sk-kST una vez y reinicia el Karoo |
| Los campos dicen «Sin segmentos cerca» | No hay segmentos en unos 5–10 km, o aún no has sincronizado (la app muestra cuántos segmentos tiene) |
| Los campos solo muestran «--» con la actividad en marcha | Aún no hay GPS |
| El PC no encuentra el Karoo por WiFi | Karoo encendido, en la misma WiFi y **sin actividad en curso** (durante la ruta la WiFi de Sk-kST se apaga). Si sigue sin encontrarlo, escribe la IP que muestra la app del Karoo al emparejar |
| «El Karoo no reconoce este PC» | Vuelve a emparejar (código nuevo en la app del Karoo) |
| «El Karoo no deja leer sus actividades» | En la app Sk-kST del Karoo, **Permitir acceso a los archivos** |
| No sale el aviso de los 100 m | Revisa que los avisos estén activados. Muy rápido, puede saltar directamente el de inicio |
| Windows no deja abrir Sk-kST.exe | **Más información → Ejecutar de todas formas** |

## 12. Tus datos

- Todo se queda en tu PC y en tu Karoo; Sk-kST no envía tus datos a ningún sitio. Solo consulta en
  GitHub si hay una versión nueva.
- En el PC, en la carpeta `.sk-kst` de tu usuario (`%USERPROFILE%\.sk-kst` en Windows,
  `~/.sk-kst` en Linux): `library` (segmentos, PR, medias, pasadas) y `activities` (copias de tus
  salidas). Haz copia de seguridad de esa carpeta.
- La sincronización por WiFi solo funciona en tu red local y con el PC emparejado.

## 13. Desinstalar

- **Karoo**: desinstala Sk-kST como cualquier app (se borran sus datos en el Karoo; los del PC se
  quedan).
- **PC**: borra el programa. Si quieres borrar también tus datos, borra la carpeta `.sk-kst` de tu
  usuario.

---

Más detalles: [especificación de los campos](../CAMPOS.md) · [desarrollo](../DESARROLLO.md) ·
licencia [MIT](../../LICENSE).
