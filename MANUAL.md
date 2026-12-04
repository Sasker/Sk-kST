# Manual de uso de Sk-kST

Chuleta para no tener que recordar nada: qué herramientas hay, dónde están y cómo se ejecutan.
Todos los comandos son para **PowerShell** en Windows.

## Índice

1. [Mapa del proyecto](#1-mapa-del-proyecto)
2. [Dónde se guarda cada cosa](#2-dónde-se-guarda-cada-cosa)
3. [Herramienta del PC: `sk-kst`](#3-herramienta-del-pc-sk-kst)
4. [Extensión del Karoo](#4-extensión-del-karoo)
5. [Tests](#5-tests)
6. [Flujos habituales](#6-flujos-habituales)
7. [Problemas frecuentes](#7-problemas-frecuentes)
8. [Instalación desde cero (otro PC)](#8-instalación-desde-cero-otro-pc)

---

## 1. Mapa del proyecto

```
E:\Users\Karoo\Sk-kST\
├─ tools\            Herramienta del PC en Python: editor visual, segmentos, PR, paquete
├─ karoo\            Extensión del Karoo (Android/Kotlin)
│  ├─ core\          Motor de segmentos en Kotlin puro (se prueba en el PC)
│  ├─ core-sim\      Ejecuta ese motor en el PC (lo usa `sk-kst sim`)
│  └─ app\           La extensión: servicio, campos de datos y pantalla
├─ shared\format\    Contrato de datos PC ↔ Karoo: esquemas, ejemplos y escenarios de prueba
└─ MANUAL.md         Este documento
```

| Fase | Estado |
|---|---|
| 1. Contrato de datos y herramienta del PC (con editor visual) | Hecha |
| 2. Motor en Kotlin, probado igual que el de Python, con simulador | Hecha |
| 3. Campos reales en el Karoo, ajustes, avisos y POI en el mapa | Hecha y probada en una salida real (2026-11-28) |
| — Importar actividades (Strava, Karoo) | Propuesta en [docs/ACTIVIDADES.md](docs/ACTIVIDADES.md), pendiente de decisiones |
| 4. Sincronización por WiFi | Pendiente |
| 5. Publicación en GitHub con actualizaciones automáticas | Pendiente |

## 2. Dónde se guarda cada cosa

| Qué | Dónde | Notas |
|---|---|---|
| Tus segmentos y PR | `%USERPROFILE%\.sk-kst\library\` | `segments\`, `records.json`, `sources\` (copia de las rutas abiertas) y `package\` |
| Clave de firma de la extensión | `%USERPROFILE%\.sk-kst\signing\` | **Copia de seguridad hecha.** Si se pierde, hay que desinstalar la extensión del Karoo para poder actualizarla |
| Token de GitHub (para descargar karoo-ext) | `%USERPROFILE%\.gradle\gradle.properties` | Líneas `gpr.user` y `gpr.key`. Caduca: renuévalo en github.com/settings/tokens |
| Java y SDK de Android | `C:\Program Files\Android\Android Studio\jbr` y `E:\Android\Sdk` | Variables `JAVA_HOME` y `ANDROID_HOME` |
| `adb` | `E:\Android\Sdk\platform-tools\adb.exe` | Está en el `PATH`, basta con escribir `adb` |
| APK compilado | `karoo\app\build\outputs\apk\stable\release\app-stable-release.apk` (Sk-kST) y `karoo\app\build\outputs\apk\dev\release\app-dev-release.apk` (Sk-kST Dev) | Se regeneran en cada compilación |

> Para usar otra carpeta de biblioteca: opción `--library <carpeta>` o variable `SK_KST_LIBRARY`.

---

## 3. Herramienta del PC: `sk-kst`

### Abrirla (siempre igual)

```powershell
cd E:\Users\Karoo\Sk-kST\tools
```
```powershell
.\.venv\Scripts\Activate.ps1
```

El prompt cambia a `(.venv)`. A partir de ahí basta con escribir `sk-kst ...`. Si no quieres activar
el entorno, puedes llamar directamente a `.\.venv\Scripts\sk-kst.exe ...`.

### 3.1 Editor visual (lo normal)

```powershell
sk-kst ui
```

Se abre el navegador en `http://127.0.0.1:8765`. Para cerrarlo, pulsa **Ctrl+C** en la terminal.

El editor tiene seis pestañas (Ruta aparece al abrir una salida):

| Pestaña | Para qué |
|---|---|
| **Crear segmentos** | **1 · Abrir una ruta**: GPX, TCX o FIT, también comprimidos (`.gpx.gz`, `.tcx.gz`, `.fit.gz`, como los del archivo de Strava). Se dibuja con su perfil debajo. **2 · Nuevo segmento**: clic en la ruta para marcar el inicio y luego el final, o arrastrar sobre el perfil; ponle nombre y **Guardar**. Mientras editas uno existente, **＋ Nuevo segmento** empieza otro sobre la misma ruta. **3 · Editar uno existente**: clic en un segmento de la lista (o del mapa) para cambiarlo |
| **Mis segmentos** | Todos los segmentos en el mapa. Al elegir uno se ve **solo ese tramo**, coloreado por pendiente, con flechas del sentido y hasta 250 m de la ruta antes y después (línea discontinua). A la derecha: datos, **PR**, **Media 6** y **todas las pasadas**, las más recientes arriba, con su fecha, la diferencia con el PR y la marca **AVG** en las 6 que forman la Media 6. **Ver ruta** abre la salida completa de esa pasada. **Buscar pasadas** lo busca de nuevo en todas tus actividades. Arriba de la lista, **↻ Buscar pasadas en todas mis actividades** repasa todos los segmentos de una vez, con progreso. En el perfil, la **leyenda** de colores de pendiente y, al pasar el ratón, distancia, altitud y pendiente (`1,23 km · 300 m · 4,6 %`). Bajo el AVG, la **tendencia**: la media de las 6 últimas pasadas frente a la de las 10 últimas (`↓ mejorando 0:06 (1,8 %)`; hacen falta al menos 7 pasadas) |
| **Actividades** | **Mis carpetas**: escribe la ruta de la carpeta donde guardas tus salidas y pulsa **Añadir**; se recuerda, y cuando tengas salidas nuevas basta con **Actualizar mis carpetas**. También puedes elegir ficheros sueltos. Arriba se ve el progreso (fichero N de M, tiempo que queda, nuevas, ya guardadas, repetidas y errores). Debajo, la lista de todas las actividades con distancia, duración, desnivel y cuántas pasadas tienen, con filtro por nombre o fecha (`2026-11`). La lista incluye velocidad media en movimiento y pulso medio. «Pasadas» cuenta solo la versión actual de cada segmento |
| **Ruta** | Aparece al abrir una salida (desde una pasada o desde Actividades): mapa, perfil completo, datos y los segmentos por los que pasa, resaltados en mapa y perfil. Doble clic en un segmento abre su ficha. **✂ Crear un segmento en esta ruta** la abre en Crear segmentos para marcar uno nuevo sobre ella. El perfil va coloreado por pendiente, con leyenda y pendiente al pasar el ratón; los segmentos se marcan con una barra fina bajo el perfil. Datos: duración total, tiempo en movimiento, velocidad media (en movimiento) y pulso medio y máximo |
| **Resumen** | Totales y medias de tus actividades por **años** (plegados) y **meses** (clic en el año): nº de actividades, distancia, tiempo y desnivel totales, distancia, tiempo y desnivel medios y distancia máxima |
| **Exportar al Karoo** | **⇅ Sincronizar con el Karoo** (lo mismo que `sk-kst karoo sync`, lo normal), **Enviar al Karoo sin bajar actividades** (`karoo push`), **Solo generar el paquete** o **Descargar .zip** |

**Carpeta de actividades** (`%USERPROFILE%\.sk-kst\activities`):

- Al añadir actividades se guarda una **copia** de cada salida grabada, en carpetas por año y con
  nombre `AAAA-MM-DD_HHMM_nombre.fit`. Así siempre puedes volver a abrir la ruta de una pasada,
  aunque borres el fichero original.
- **Actualizar es rápido**: los ficheros ya vistos se reconocen por su huella sin volver a leerlos,
  así que solo se procesan los nuevos. Con 600 salidas, la primera vez tarda unos minutos; después,
  segundos.
- La importación sigue en segundo plano aunque cambies de pestaña o recargues la página.
- **Sin duplicados**: la misma salida (igual fichero, o misma hora de inicio ±1 min y distancia
  parecida) se guarda una sola vez. Si llega como GPX y luego como FIT, se queda el FIT.
- Las rutas planificadas (sin hora en cada punto) no se guardan.
- Al guardar un segmento nuevo o modificado se buscan sus pasadas en **todas** las actividades
  guardadas. Solo se leen las que pasan cerca de su inicio. El segmento se guarda al momento y debajo
  del botón se ve el progreso de esa búsqueda («Buscando pasadas: N de M») y, al acabar, un resumen
  con las pasadas encontradas, el PR y la Media 6.
- Si creas el segmento desde una actividad grabada, esa actividad también se guarda en la carpeta.

Detalles que conviene recordar:

- **Checkpoints automáticos**: cada 100 m si el segmento mide menos de 1,4 km, cada 200 m entre 1,4 y 3 km, y cada 300 m por encima de 3 km (que es también el mínimo a esa distancia).
- Si cambias el inicio, el final o los checkpoints de un segmento ya guardado, se crea una **versión nueva**: el PR y la Media 6 anteriores dejan de contar.
- **Media 6**: la media de tus **últimas 6 pasadas completadas, por fecha** (no las 6 mejores).
  - Si creas el segmento desde una **actividad grabada**, esa pasada es el PR inicial y la primera de la Media 6.
  - Volver a añadir la misma carpeta no duplica actividades ni pasadas.
  - Las pasadas anuladas no cuentan.
- Las **rutas planificadas** (sin hora en cada punto) sirven para crear segmentos, pero no para sacar tiempos.
- Opciones: `sk-kst ui --port 8800` usa otro puerto y `sk-kst ui --no-browser` no abre el navegador.

### 3.2 Línea de comandos

Hace lo mismo que el editor visual, sin interfaz. Todos los comandos que leen rutas o actividades
aceptan GPX, TCX y FIT, también comprimidos con gzip (`.gpx.gz`, `.tcx.gz`, `.fit.gz`):

| Comando | Qué hace |
|---|---|
| `sk-kst inspect ruta.gpx --markers 1` | Resumen de la ruta y coordenadas cada 1 km |
| `sk-kst segment add ruta.gpx --name "Alto" --start-km 12.3 --end-km 15.5` | Crear un segmento por kilómetros |
| `sk-kst segment add ruta.gpx --name "Alto" --start 40.41,-3.70 --end 40.43,-3.69` | Crear un segmento por coordenadas (se ajustan a la traza) |
| `sk-kst segment list` | Listar segmentos con su PR y su Media 6 (con el nº de pasadas) |
| `sk-kst segment remove <id>` | Borrar un segmento (vale con el principio del id) |
| `sk-kst history scan D:\Actividades -v` | Buscar tus tiempos en una carpeta (incluye subcarpetas): PR y Media 6 |
| `sk-kst build --out out\package` | Generar el paquete para el Karoo |
| `sk-kst validate out\package` | Comprobar que el paquete cumple el formato |

Opciones de `segment add`:

- `--checkpoint-every 200`: fija el intervalo de checkpoints en lugar de usar el automático.
- `--force`: permite segmentos de menos de 300 m.

> `sk-kst build` deja el paquete donde le indiques con `--out`. El botón **Generar paquete** del
> editor lo deja en `%USERPROFILE%\.sk-kst\library\package\`.

### 3.3 Simulador: qué haría el Karoo con una ruta

Pasa una ruta por **el mismo motor que lleva el Karoo**, con tus segmentos, PR y Media 6, y
muestra lo que verías en los campos:

- cuándo empieza cada segmento;
- el tiempo y lo que queda;
- el **Δ PR**, el **Δ Media 6** y la proyección;
- si el intento se completa o se anula, y cómo quedan el PR y la Media 6.

```powershell
sk-kst sim D:\Actividades\salida.fit
```

- Una **actividad grabada** se simula con sus tiempos reales.
- Una **ruta planificada** (sin tiempos) se cronometra sola a 25 km/h, más despacio en subida y más
  rápido en bajada.

| Opción | Para qué |
|---|---|
| `--speed 30` | Cronometrar a 30 km/h (también en actividades grabadas, ignorando sus tiempos) |
| `--flat` | Velocidad constante, sin frenar en subidas |
| `--noise 5` | Añadir 5 m de ruido GPS |
| `--every 10` | Una línea de estado cada 10 s durante un segmento (por defecto 30) |
| `--reference average` | Proyección calculada con la Media 6 en lugar del PR (como el ajuste del Karoo) |
| `--fit salida.fit` | Guardar además la ruta simulada como FIT |
| `--json` | Salida cruda del motor (para depurar) |

**Escenarios de prueba** (con su propio segmento, sin tocar tu biblioteca):
`sk-kst sim escenario:two_laps`. Disponibles: `perfect`, `noisy`, `sparse`, `shortcut`, `detour`,
`wrong_direction`, `two_laps`, `ride_stops` y `zigzag_noisy`.

Al final se muestra el **coste del motor** (posiciones, lecturas de disco, comprobaciones), que sirve
para vigilar el consumo de batería. La simulación **no modifica** tus PR.

> La primera vez compila el motor (~30 s). Necesita Java (`JAVA_HOME`). Si cambias el código de
> `karoo\core`, recompílalo con `.\gradlew.bat :core-sim:installDist` en `karoo\`.

### 3.4 Convertir una ruta en actividad FIT (para probar en el Karoo)

```powershell
sk-kst fit D:\Rutas\subida.gpx --speed 22 -o subida.fit
```

Admite las mismas opciones de tiempo que `sim` (`--speed`, `--flat`, `--noise`) y también
`escenario:<nombre>`. El FIT resultante se puede reproducir en el Karoo con **karoo-ride-replay**
(simula el GPS como si estuvieras pedaleando). La copia al Karoo se explica en la sección 4.

### 3.5 Escenarios de paridad (solo si se toca el algoritmo)

```powershell
python -m sk_kst.fixtures
```

Regenera `shared\format\fixtures\tracker\*.json`. Son los escenarios que el motor de Kotlin debe
reproducir exactamente igual que el de Python. **Ejecútalo si cambias `matcher.py`**; si no lo haces,
los tests te avisarán.

---

## 4. Extensión del Karoo

### Compilar

```powershell
cd E:\Users\Karoo\Sk-kST\karoo
```
```powershell
.\gradlew.bat :core:test :app:assembleStableRelease
```

La primera compilación tarda unos minutos; después, unos 20–30 s. El APK queda en
`app\build\outputs\apk\stable\release\app-stable-release.apk`.

Hay **dos variantes** (pueden convivir en el Karoo, cada una con sus datos):

| Variante | Compilar | Para |
|---|---|---|
| **Sk-kST** | `:app:assembleStableRelease` | Uso normal. Es la que se publica |
| **Sk-kST Dev** | `:app:assembleDevRelease` | Desarrollo: tiene el **modo pruebas** y sus campos salen como «Sk-kST Dev» en el editor de páginas |

Para hablar con la variante Dev desde el PC: `sk-kst --dev karoo sync` (o `SK_KST_KAROO=dev`).
La versión está en `VERSION` (raíz), la misma para la app y el PC. Publicar en GitHub: [docs/PUBLICAR.md](docs/PUBLICAR.md).

### Instalar en el Karoo por cable

1. Conecta el Karoo por USB, con la pantalla encendida.
2. Comprueba que lo ve. Debe aparecer `<número de serie>  device`:
   ```powershell
   adb devices
   ```
3. Instala o actualiza la extensión:
   ```powershell
   adb install -r app\build\outputs\apk\stable\release\app-stable-release.apk
   ```

**Solo la primera vez** que se instala en un Karoo: abre **Sk-kST** desde el menú de apps,
**reinicia el Karoo** y añade los campos a una página de datos del perfil.

### Sincronizar con el Karoo (lo normal)

Por **WiFi** (sin cable) o por **cable**, desde `tools\` con el entorno activado, o con el botón
**⇅ Sincronizar con el Karoo** de la pestaña Exportar. Si hay cable lo usa; si no, la WiFi:

```powershell
sk-kst karoo sync
```

El PC es la **fuente de verdad**:

1. Baja las salidas nuevas de `/sdcard/FitFiles` a tu carpeta de actividades. Solo lee el Karoo; las
   ya bajadas no se vuelven a bajar.
2. Descarta las **salidas simuladas**: las que la extensión apuntó en modo pruebas y las reproducciones
   de karoo-ride-replay (mismas coordenadas exactas que otra salida anterior). También las de menos
   de 200 m (actividades empezadas y paradas al momento).
3. Calcula en el PC las pasadas, el PR y la Media 6 a partir de los FIT.
4. Compara con las pasadas que midió el Karoo en ruta y avisa si alguna no cuadra. Las que el PC no
   encuentre (si faltara el FIT) se añaden tal cual, para no perderlas.
5. Envía un paquete **forzado**: al empezar la próxima actividad, el Karoo **sustituye** sus PR y Media 6
   por los del PC (en vez de mezclarlos). Así un PR falso que se colara en el Karoo desaparece.

Si hay una actividad en curso en el Karoo, no hace nada. Con `--no-push` baja y calcula, pero no envía.

La primera vez baja todas las actividades del Karoo (con ~150, unos 3 minutos); después, segundos.
`--wifi` o `--cable` fuerzan uno de los dos.

#### Preparar la WiFi (una sola vez)

1. El Karoo y el PC en la **misma WiFi**. Por WiFi solo se sincroniza mientras el Karoo **no tiene una
   actividad en curso** (al empezar a grabar se apaga, sin gastar batería en ruta).
2. En el Karoo, app **Sk-kST** → sección **Sincronizar con el PC por WiFi**:
   - **Permitir acceso a los archivos (FIT)**: abre el ajuste de Android; activa Sk-kST y vuelve. Sin
     esto el PC no puede leer tus salidas por WiFi.
   - **Emparejar con un PC**: aparece un código de 6 dígitos (vale 5 minutos).
3. En el PC, escribe el código en **Exportar al Karoo → Emparejar por WiFi**, o:
   ```powershell
   sk-kst karoo pair 123456
   ```
   El PC encuentra el Karoo solo en la red. Si no lo encuentra, añade la IP que muestra la app:
   `--host 192.168.1.50`.

La app del Karoo muestra si está disponible (`Disponible en 192.168.1.50:8767`), cuántos PC están
emparejados y si tiene acceso a los archivos. **Olvidar los PC emparejados** (en el Karoo) o
`sk-kst karoo forget` (en el PC) deshacen el emparejamiento. Si el ajuste de acceso a los archivos no
apareciera, se puede conceder por cable:
`adb shell appops set --uid io.github.sasker.skkst MANAGE_EXTERNAL_STORAGE allow`.

Protocolo y seguridad: [shared/format/SYNC.md](shared/format/SYNC.md) (red local, token por PC
emparejado).

Otros comandos, para casos concretos:

```powershell
sk-kst karoo push    # envía segmentos y récords sin bajar nada; el Karoo los MEZCLA con los suyos
sk-kst karoo pull    # recoge solo las pasadas que midió el Karoo (sin los FIT); --keep no las borra
```

> Flujo habitual: después de salir en bici, `pull`; después de crear o editar segmentos, `push`.
> El Karoo también guarda sus propios PR y Media 6, así que funciona aunque no hagas `pull` cada día.

### Campos en las páginas de datos

En el Karoo: **Perfiles → (tu perfil) → Páginas → editar una página → añadir campo → Sk-kST**.
En el editor de páginas los campos muestran ejemplos que van cambiando (todos a la vez), para ver
cada estado y color. El detalle de cada campo está en [docs/CAMPOS.md](docs/CAMPOS.md).

| Tipo | Campos |
|---|---|
| Simples | Segmento, Tiempo, PR, Δ PR, Proyección, Restante, Media 6, Δ Media 6 y Perfil |
| Dobles | PR \| AVG y Δ PR \| Δ AVG: apilados en media fila, lado a lado en fila completa |
| Compuestos configurables | Triple (1×3), HUD (1×4), HUD referencias (1×4) y Panel (2×3) |
| Especiales | Segmento + progreso (con barra) y **Segmento + panel**, pensado para páginas de 2 filas junto al Perfil |

- **Distancias**: en km con 2 decimales y sin unidad (`0,25` son 250 m), para dejar sitio a los
  números. En los textos ("quedan 1,50 km") sí se muestra la unidad.
- **Tamaño del espacio**: lo decide el Karoo según la página, y una extensión no puede pedir más.
  Los campos ajustan el texto al hueco que reciben.

### Ajustes (app Sk-kST del menú del Karoo)

| Ajuste | Opciones (por defecto en negrita) |
|---|---|
| Refresco de los campos | **1 s**, 2, 3, 5 s |
| Umbral de color (gris si la diferencia es menor) | 2, 3, **5**, 8, 10, 15 s |
| Referencia de proyección y fantasma | **PR**, AVG (Media 6) |
| Mostrar el resultado tras terminar | 15 s, **30 s**, 1 min, 2 min |
| Radio de aproximación | 125 m, **250 m**, 500 m |
| Pitidos · avisos en pantalla · inicio y meta en el mapa | **sí** / no |
| Modo pruebas (no guarda pasadas ni PR) | sí / **no** |
| Campos compuestos | Un recuadro por campo con sus casillas, nombradas por posición ("Arriba · izquierda"…) |

### Avisos y mapa durante la ruta

| Momento | Aviso |
|---|---|
| A **100 m** del inicio | Aviso flotante `En 100 m: Alto del Pinar` con PR y AVG. Solo si vas **hacia** el inicio: no avisa si te queda detrás ni si vas por el segmento en sentido contrario (la vuelta de una ida y vuelta). Sí avisa si llegas por una calle lateral a un inicio en un cruce |
| Tras cruzar la salida | Pitido y aviso `▶ Alto del Pinar · PR 5:31 · AVG 5:43` en cuanto llevas **20 m por el segmento** (2–4 s). El tiempo cuenta desde la línea. Si cruzas la línea de lado o al revés y no sigues por el segmento, no pasa nada: ni aviso ni intento anulado. Ocupa el mismo hueco que el de los 100 m y lo sustituye |
| Al terminar | `Alto del Pinar: 5:48 · +0:17 PR · +0:05 AVG`; con PR nuevo, melodía y `¡NUEVO PR!` en verde |
| Si se anula | Pitido grave y `Anulado: fuera del trazado` / `checkpoint saltado` |

En el **mapa** aparecen dos marcas por cada segmento cercano: `kST inicio · nombre` en la salida y
`kST meta · nombre` en la llegada.

### Ver qué hace la extensión (registros)

```powershell
adb logcat -s SkKst
```

Ctrl+C para salir.

### Captura de pantalla del Karoo

```powershell
adb exec-out screencap -p > karoo.png
```

> En PowerShell, la redirección `>` puede estropear las imágenes. Si `karoo.png` no se abre, usa:
> `cmd /c "adb exec-out screencap -p > karoo.png"`

### Probar un segmento sin salir de casa (salida simulada)

Se usa **karoo-ride-replay** (github.com/lgangitano/karoo-ride-replay), que reproduce un FIT como GPS
simulado. Preparación, una sola vez:

- Instálala.
- Elígela en *Opciones de desarrollador → Seleccionar app de ubicación simulada*.

> Copia los FIT de prueba a `Download`, **no a `FitFiles`**, que es donde el Karoo guarda tus salidas
> reales.

1. **Prepara un recorte** de una actividad que pase por el segmento (unos minutos antes y después):
   ```powershell
   sk-kst fit D:\Actividades\salida.gpx -o prueba.fit
   ```
   ```powershell
   adb push prueba.fit /sdcard/Download/
   ```
2. **Activa el modo pruebas** en la app Sk-kST del Karoo (sección *Pruebas*). Es imprescindible:
   a 2× los tiempos salen **a la mitad** porque el reloj es real, y sin modo pruebas el Karoo
   guardaría un PR falso.
3. En **karoo-ride-replay**, elige el fichero y pulsa Play (velocidad 1× o 2×).
4. **Empieza una actividad** y mira la página de Sk-kST: aproximación, inicio, deltas, fantasma,
   resultado, avisos y pitidos.
5. Al terminar, **descarta la actividad**, para que no acabe en tu historial ni en Strava.
6. **Desactiva el modo pruebas** antes de salir en bici de verdad.

Durante la reproducción, karoo-ride-replay pone el reloj del Karoo en la fecha del FIT. Al terminar
lo devuelve a la hora real; si no lo hace, corrígelo en Ajustes.

> Si alguna vez se cuela un PR falso, borra los datos de la extensión y vuelve a copiar los
> segmentos del PC. Se pierden los ajustes y lo que el Karoo no haya recogido con `pull`:
> ```powershell
> adb shell pm clear io.github.sasker.skkst
> ```
> ```powershell
> sk-kst karoo push
> ```

### Desinstalar

```powershell
adb uninstall io.github.sasker.skkst
```

Ojo: se borran también sus datos (PR guardados en el Karoo).

---

## 5. Tests

| Qué | Comando | Desde |
|---|---|---|
| Herramienta del PC (Python) | `.\.venv\Scripts\python -m pytest` | `tools\` |
| Motor del Karoo (Kotlin) | `.\gradlew.bat :core:test` | `karoo\` |

Los tests de Kotlin incluyen la **paridad con Python**: los 9 escenarios (recorrido perfecto, ruido,
atajo, desvío, dos vueltas…) deben dar exactamente los mismos tiempos en los dos lenguajes.
También comprueban lo que muestran los campos en cada momento (textos, colores, distancias como
`0,25`). Los tests de Python incluyen dos que ejecutan el simulador real; se saltan si `core-sim` no
está compilado.

---

## 6. Flujos habituales

### Crear segmentos nuevos y llevarlos al Karoo

1. `sk-kst ui`. La primera vez, en **Actividades** escribe la ruta de la carpeta con tus salidas y
   pulsa **Añadir**, para tener PR y Media 6 desde el principio.
2. En **Crear segmentos**, abre la ruta, marca el segmento y guárdalo. Sus pasadas se buscan solas en
   tus actividades.
3. Revisa el resultado en **Mis segmentos**.
4. Con el Karoo conectado: **Exportar al Karoo → Enviar al Karoo por cable** (o `sk-kst karoo push`).
   Hasta la fase 4 (WiFi) será por cable.

### Después de una salida

1. Con el Karoo encendido en casa (WiFi) o conectado por USB.
2. `sk-kst karoo sync` (o **Exportar al Karoo → ⇅ Sincronizar con el Karoo**). Baja la salida, calcula
   tus tiempos y deja el Karoo con los mismos PR y Media 6 que el PC.

Si tus salidas te llegan por otro camino (Strava), cópialas a tu carpeta de actividades y pulsa
**Actividades → Actualizar mis carpetas**: la misma salida del Karoo y de Strava se guarda una sola vez.

### Probar un cambio en la extensión

1. `.\gradlew.bat :core:test :app:assembleDevRelease` (en `karoo\`).
2. `adb install -r app\build\outputs\apk\dev\release\app-dev-release.apk`, y en el PC `sk-kst --dev karoo sync`.
3. `adb logcat -s SkKst` mientras pruebas en el Karoo.

### Guardar el trabajo en GitHub

```powershell
cd E:\Users\Karoo\Sk-kST
```
```powershell
git status
```

Normalmente se lo pides a Claude ("haz commit y push"). Por tu cuenta sería:

```powershell
git add -A
```
```powershell
git commit -m "Descripción del cambio"
```
```powershell
git push
```

---

## 7. Problemas frecuentes

| Síntoma | Causa y solución |
|---|---|
| `adb devices` no muestra nada | El Karoo se ha dormido o el cable se ha soltado. Enciende la pantalla y reconecta. Si sale `unauthorized`, acepta el aviso en el Karoo |
| Gradle falla con `401` / `Could not resolve io.hammerhead:karoo-ext` | El token de GitHub falta o ha caducado. Revisa `%USERPROFILE%\.gradle\gradle.properties` |
| `Falta la clave de firma` al compilar | No encuentra `%USERPROFILE%\.sk-kst\signing\signing.properties`. Restaura la copia de seguridad |
| `INSTALL_FAILED_UPDATE_INCOMPATIBLE` al instalar | El APK está firmado con otra clave. No pasa mientras uses la misma clave; si ocurre, desinstala primero (se pierden los datos del Karoo) |
| `java` o `adb` no se reconocen | Cierra y abre la terminal. Si sigue igual, revisa `JAVA_HOME`, `ANDROID_HOME` y el `PATH` (sección 8) |
| `Activate.ps1 no se puede cargar` | Usa `.\.venv\Scripts\sk-kst.exe` directamente, o ejecuta antes `Set-ExecutionPolicy -Scope Process Bypass` |
| Un test de Python dice que las *fixtures* están desactualizadas | Ejecuta `python -m sk_kst.fixtures` en `tools\` |
| `sk-kst sim` dice que no encuentra Java | Revisa `JAVA_HOME` (sección 8) y abre una terminal nueva |
| `sk-kst sim` da resultados de una versión antigua del motor | Recompila: `.\gradlew.bat :core-sim:installDist` en `karoo\` |
| Los campos de Sk-kST no aparecen en el Karoo | Abre la app una vez desde el menú y reinicia el Karoo |
| Los campos dicen "Sin segmentos cerca" | No hay segmentos en 5–10 km a la redonda, o falta `sk-kst karoo push` (la app muestra cuántos segmentos tiene) |
| Los campos solo muestran "--" con la actividad en marcha | Aún no hay GPS (en interior puede no llegar nunca). Para probar en casa, usa una salida simulada |
| Tiempos a la mitad o PR imposible tras una prueba | Reproducción a 2× sin modo pruebas. `sk-kst karoo sync` lo arregla: descarta la reproducción (mismas coordenadas que la salida original) y el paquete forzado sustituye el PR falso del Karoo |
| Un campo compuesto sale en blanco en el editor | Sal del editor de páginas y vuelve a entrar. Si sigue igual, mira `adb logcat` buscando `Error in view` |
| No sale el aviso de los 100 m | Revisa que *Avisos en pantalla* esté activo. Si vas a más de unos 40 km/h, puede saltar directamente el de inicio |
| `sk-kst karoo push` dice que la extensión no está instalada | Instálala antes con `adb install -r ...app-stable-release.apk` (sección 4). Con `--dev` busca la variante Sk-kST Dev |

---

## 8. Instalación desde cero (otro PC)

Solo hace falta si cambias de ordenador.

1. **Python 3.11 o superior**, y luego:
   ```powershell
   cd <repo>\tools
   ```
   ```powershell
   python -m venv .venv
   ```
   ```powershell
   .\.venv\Scripts\python -m pip install -e ".[dev]"
   ```
2. **Android Studio**: https://developer.android.com/studio. En el asistente elige *Custom* y pon el SDK en `E:\Android\Sdk`.
3. **Variables de entorno** (una vez; luego reinicia la terminal):
   ```powershell
   [Environment]::SetEnvironmentVariable("JAVA_HOME", "C:\Program Files\Android\Android Studio\jbr", "User")
   ```
   ```powershell
   [Environment]::SetEnvironmentVariable("ANDROID_HOME", "E:\Android\Sdk", "User")
   ```
   ```powershell
   [Environment]::SetEnvironmentVariable("Path", [Environment]::GetEnvironmentVariable("Path","User") + ";E:\Android\Sdk\platform-tools;C:\Program Files\Android\Android Studio\jbr\bin", "User")
   ```
4. **Token de GitHub** (classic, solo con permiso `read:packages`) en `C:\Users\<usuario>\.gradle\gradle.properties`:
   ```
   gpr.user=<tu-usuario-de-GitHub>
   gpr.key=ghp_...
   ```
5. **Clave de firma**: restaura la copia de seguridad en `C:\Users\<usuario>\.sk-kst\signing\`.
6. **Karoo en modo desarrollador**: Ajustes → Acerca de → pulsa 7 veces *Build number* → Opciones de
   desarrollador → activa *Depuración USB*.
