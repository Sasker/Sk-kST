# Desarrollo de Sk-kST

Todo lo técnico: estructura, compilar, probar, la línea de comandos completa y publicar. El uso normal
está en el [manual de usuario](es/MANUAL.md). Los comandos son para **PowerShell** en Windows (en
Linux, lo equivalente).

## Índice

1. [Estructura](#1-estructura)
2. [Dónde se guarda cada cosa](#2-dónde-se-guarda-cada-cosa)
3. [Herramienta del PC](#3-herramienta-del-pc)
4. [Extensión del Karoo](#4-extensión-del-karoo)
5. [Sincronización](#5-sincronización)
6. [Probar sin salir de casa](#6-probar-sin-salir-de-casa)
7. [Tests](#7-tests)
8. [Publicar](#8-publicar)
9. [Problemas frecuentes](#9-problemas-frecuentes)
10. [Preparar un PC desde cero](#10-preparar-un-pc-desde-cero)

---

## 1. Estructura

```
<repo>\
├─ VERSION           Versión única (app del Karoo y herramienta del PC)
├─ tools\            Herramienta del PC (Python): web, segmentos, actividades, sync, ejecutable
│  └─ packaging\     build_exe.py (PyInstaller)
├─ karoo\            Extensión del Karoo (Android/Kotlin)
│  ├─ core\          Motor de segmentos, presentación y servidor WiFi, en Kotlin puro (se prueba en el PC)
│  ├─ core-sim\      Ejecuta ese motor en el PC (sk-kst sim) y el servidor WiFi (core-sim serve)
│  ├─ app\           La extensión: servicio, campos (RemoteViews), avisos, mapa, WiFi y pantalla
│  └─ release\       Icono (make_icon.py) para la app, el manifiesto y el ejecutable
├─ shared\format\    Contrato PC ↔ Karoo: esquemas JSON, ejemplos, escenarios de paridad y SYNC.md
├─ docs\             Manual de usuario (es/), campos, actividades, plan y publicación
└─ .github\workflows Publicación (release.yml)
```

Historia y decisiones de cada fase: [PLAN.md](PLAN.md). Especificación de los campos:
[CAMPOS.md](CAMPOS.md). Carpeta de actividades: [ACTIVIDADES.md](ACTIVIDADES.md).

## 2. Dónde se guarda cada cosa

| Qué | Dónde | Notas |
|---|---|---|
| Biblioteca (segmentos, PR, pasadas) | `%USERPROFILE%\.sk-kst\library\` | `segments\`, `records.json`, `passes.json`, `sources\` (rutas abiertas), `package\`. Otra carpeta: `--library` o `SK_KST_LIBRARY` |
| Actividades | `%USERPROFILE%\.sk-kst\activities\` | Copias por año, `index.json`, `fingerprints.json`. Otra carpeta: `SK_KST_ACTIVITIES` |
| Karoo emparejado por WiFi | `%USERPROFILE%\.sk-kst\karoo.json` | Host, puerto y token. Otro fichero: `SK_KST_KAROO_FILE` |
| Clave de firma | `%USERPROFILE%\.sk-kst\signing\` | **Copia de seguridad obligatoria.** Si se pierde, actualizar obliga a desinstalar en el Karoo |
| Token de GitHub (karoo-ext) | `%USERPROFILE%\.gradle\gradle.properties` | `gpr.user` y `gpr.key` (`read:packages`). Caduca |
| Java y SDK de Android | `JAVA_HOME` (JBR de Android Studio) y `ANDROID_HOME` | `adb` en `platform-tools` |
| APK | `karoo\app\build\outputs\apk\{stable,dev}\release\` | `app-stable-release.apk` (Sk-kST) y `app-dev-release.apk` (Sk-kST Dev) |
| En el Karoo | `/sdcard/Android/data/<app>/files/` | `package/`, `efforts/`, `riding`, `test_rides.json`; PR internos en `records.json` de la app. Ver [karoo/README.md](../karoo/README.md) |

## 3. Herramienta del PC

### Entorno

```powershell
cd <repo>\tools
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"          # añade ",build" para crear el ejecutable
```

`sk-kst` sin argumentos abre la web (`sk-kst ui`; `--port`, `--no-browser`). La descripción de la web
está en el [manual de usuario](es/MANUAL.md#6-el-programa-del-pc).

### Línea de comandos

Todo lo que lee rutas o actividades acepta GPX, TCX y FIT, también `.gz`.

| Comando | Qué hace |
|---|---|
| `sk-kst inspect ruta.gpx --markers 1` | Resumen de la ruta y coordenadas cada km |
| `sk-kst segment add ruta.gpx --name "Alto" --start-km 12.3 --end-km 15.5` | Crear un segmento por kilómetros (`--checkpoint-every 200`, `--force` para menos de 300 m) |
| `sk-kst segment add ruta.gpx --name "Alto" --start 40.41,-3.70 --end 40.43,-3.69` | Crear un segmento por coordenadas |
| `sk-kst segment list` · `segment remove <id>` | Listar · borrar (vale el principio del id) |
| `sk-kst history scan <carpeta> -v` | Buscar pasadas en una carpeta sin copiarla a la de actividades |
| `sk-kst build --out out\package` · `validate out\package` | Generar · validar el paquete |
| `sk-kst karoo sync` | Sincronizar (cable si lo hay, si no WiFi; `--wifi`, `--cable`, `--no-push`) |
| `sk-kst karoo pair 123456` · `karoo forget` | Emparejar por WiFi (`--host IP[:puerto]`) · olvidar |
| `sk-kst karoo push` · `karoo pull` | Enviar sin bajar nada (el Karoo **mezcla**) · recoger solo las pasadas del Karoo |
| `sk-kst sim <ruta>` | Simulador (abajo) |
| `sk-kst fit <ruta> -o salida.fit` | Convertir una ruta en actividad FIT (para karoo-ride-replay) |
| `sk-kst --dev …` | Hablar con la variante Sk-kST Dev (o `SK_KST_KAROO=dev`); `sk-kst --dev` a secas abre la web |
| `SK_KST_LANG=es` / `en` | Idioma de los mensajes de la línea de comandos (por defecto, el del sistema). En la web, el selector ES / EN; en el Karoo, el idioma del Karoo. Textos: `t()` en `web/static/i18n.js`, `tr()` en `sk_kst/i18n.py`, `Texts.kt` en `core` y `values` / `values-es` en la app |

### Simulador

Pasa una ruta por **el mismo motor que lleva el Karoo** con tus segmentos, PR y Media 6: cuándo
empieza cada segmento, tiempo, Δ PR, Δ Media 6, proyección, si se completa o se anula, y el coste del
motor (posiciones, lecturas de disco, comprobaciones). No modifica tus PR.

```powershell
sk-kst sim D:\Actividades\salida.fit
```

| Opción | Para qué |
|---|---|
| `--speed 30` | Cronometrar a 30 km/h (las rutas sin tiempos van a 25 km/h, más lento en subida) |
| `--flat` | Velocidad constante |
| `--noise 5` | 5 m de ruido GPS |
| `--every 10` | Una línea de estado cada 10 s en un segmento |
| `--reference average` | Proyección con la Media 6 |
| `--fit salida.fit` · `--json` | Guardar la ruta simulada como FIT · salida cruda del motor |

Escenarios (con su propio segmento): `sk-kst sim escenario:two_laps`. Disponibles: `perfect`, `noisy`,
`sparse`, `shortcut`, `detour`, `wrong_direction`, `two_laps`, `ride_stops`, `zigzag_noisy`.

Necesita Java. La primera vez compila `core-sim`; tras cambiar `karoo\core`,
`.\gradlew.bat :core-sim:installDist` en `karoo\`.

### Escenarios de paridad

`python -m sk_kst.fixtures` regenera `shared\format\fixtures\tracker\*.json`, que el motor Kotlin debe
reproducir exactamente. **Hazlo si cambias `matcher.py`**; si no, los tests avisan.

### Ejecutable

```powershell
pip install -e ".[build]"
python packaging\build_exe.py     # → tools\dist\Sk-kST.exe (Linux: tools/dist/sk-kst)
```

Un fichero con todo dentro. Sin argumentos abre la web; con argumentos funciona como `sk-kst`.

## 4. Extensión del Karoo

### Compilar

```powershell
cd <repo>\karoo
.\gradlew.bat :core:test :app:assembleStableRelease
```

| Variante | Tarea | Paquete | Para |
|---|---|---|---|
| **Sk-kST** | `:app:assembleStableRelease` | `io.github.sasker.skkst` | La que se publica |
| **Sk-kST Dev** | `:app:assembleDevRelease` | `io.github.sasker.skkst.dev` | Desarrollo: **modo pruebas**, extensión `skkstdev` («Sk-kST Dev» en el editor de páginas), datos aparte |

Pueden convivir en el Karoo. Configuración de compilación: [karoo/README.md](../karoo/README.md).

### Instalar por cable

1. Karoo en modo desarrollador con depuración USB, conectado y con la pantalla encendida.
2. `adb devices` debe mostrar `<número de serie>  device` (si sale `unauthorized`, acepta el aviso).
3. `adb install -r app\build\outputs\apk\stable\release\app-stable-release.apk`

La primera vez en un Karoo: abrir Sk-kST desde el menú y reiniciar.

### Registros, captura y desinstalar

```powershell
adb logcat -s SkKst
cmd /c "adb exec-out screencap -p > karoo.png"
adb uninstall io.github.sasker.skkst      # borra también sus datos en el Karoo
```

## 5. Sincronización

`sk-kst karoo sync` (o el botón de la web). El PC es la **fuente de verdad**:

1. Baja las salidas nuevas de `/sdcard/FitFiles` (solo lectura; recuerda las ya bajadas).
2. Descarta las salidas simuladas (las apuntadas en modo pruebas y las reproducciones de
   karoo-ride-replay: mismas coordenadas exactas que otra anterior) y las de menos de 200 m.
3. Calcula pasadas, PR y Media 6 en el PC.
4. Compara con las pasadas medidas por el Karoo; las que el PC no encuentre se añaden tal cual, salvo
   las de una salida simulada (la estable no tiene modo pruebas y también las cronometra), que se
   descartan. Se reconocen por sus tiempos de paso cada 25 m (guardados en `activities/index.json`), no
   por la hora: karoo-ride-replay cambia el reloj del Karoo, pero el FIT lleva la hora de verdad.
5. Envía un paquete **forzado** (`index.json` con `authoritative`): el Karoo sustituye sus récords al
   empezar la próxima actividad.

No hace nada con una actividad en curso (fichero `riding`). Transporte: cable (adb) o WiFi. WiFi:
servidor de la extensión mientras no hay actividad, anunciado por mDNS (`_skkst._tcp`, puerto 8767; la Dev, 8768),
emparejado con código de 6 dígitos y token por PC; leer los FIT exige «Acceso a todos los archivos»
(por cable: `adb shell appops set --uid io.github.sasker.skkst MANAGE_EXTERNAL_STORAGE allow`).
Protocolo: [shared/format/SYNC.md](../shared/format/SYNC.md).

## 6. Probar sin salir de casa

Con **karoo-ride-replay** (github.com/lgangitano/karoo-ride-replay), que reproduce un FIT como GPS
simulado. Una vez: instalarla y elegirla en *Opciones de desarrollador → Seleccionar app de ubicación
simulada*. Usa la variante **Sk-kST Dev** (la publicada no tiene modo pruebas).

1. Recorte que pase por el segmento: `sk-kst fit D:\Actividades\salida.gpx -o prueba.fit` y
   `adb push prueba.fit /sdcard/Download/` (a `Download`, **no** a `FitFiles`).
2. **Modo pruebas** en la app Sk-kST Dev: viene **activado**. A 2× los tiempos salen a la mitad (el reloj
   es real) y no deben guardarse.
3. En karoo-ride-replay, el fichero y Play; empieza una actividad y mira la página de Sk-kST.
4. Al terminar, **descarta** la actividad. Si vas a hacer una salida real y sincronizarla con `--dev`, desactiva
   antes el modo pruebas: el PC no importa las salidas hechas con él.

Si la estable también está instalada, cronometra y avisa a la vez: sus avisos pueden tapar los de la Dev
(desactívalos en sus ajustes durante la prueba). Su PR falso se corrige al sincronizarla.

karoo-ride-replay pone el reloj del Karoo en la fecha del FIT mientras reproduce. Aunque una
reproducción acabe en `FitFiles`, `karoo sync` la descarta.

Para probar el servicio WiFi frente a la grabación: con el servicio respondiendo
(`curl http://<ip>:8767/v1/hello`, o :8768 la Dev), empezar una actividad (deja de responder y aparece `riding`),
pararla y descartarla (vuelve).

## 7. Tests

| Qué | Comando | Desde |
|---|---|---|
| Herramienta del PC | `.\.venv\Scripts\python -m pytest` | `tools\` |
| Motor, presentación y servidor WiFi (Kotlin) | `.\gradlew.bat :core:test` | `karoo\` |
| Ritmo de refresco de los campos (Kotlin) | `.\gradlew.bat :app:testStableDebugUnitTest` | `karoo\` |

- Kotlin: paridad con Python (los mismos tiempos en los escenarios), textos y colores de los campos,
  sentido de la marcha, fusión y sustitución de récords, y el servidor WiFi por HTTP.
- Python: incluye pruebas contra el motor real (`sk-kst sim`) y contra el servidor WiFi real
  (`core-sim serve`); se saltan si `core-sim` no está compilado.
- Un test comprueba que `VERSION` y `tools/src/sk_kst/__init__.py` coinciden.

## 8. Publicar

Etiqueta `vX.Y.Z` → GitHub Actions compila, prueba, firma y publica el APK, el manifiesto de
actualizaciones y los ejecutables del PC (Windows y Linux). La variante Dev se publica a mano.
Pasos y *secrets*: [PUBLICAR.md](PUBLICAR.md).

## 9. Problemas frecuentes

| Síntoma | Causa y solución |
|---|---|
| `adb devices` no muestra nada | Karoo dormido o cable suelto; si sale `unauthorized`, acepta el aviso en el Karoo |
| Gradle: `401` / `Could not resolve io.hammerhead:karoo-ext` | Token de GitHub ausente o caducado (`gradle.properties`) |
| `Falta la clave de firma` | No encuentra `.sk-kst\signing\signing.properties`: restaura la copia |
| `INSTALL_FAILED_UPDATE_INCOMPATIBLE` | APK firmado con otra clave: desinstalar primero (se pierden los datos del Karoo) |
| `java` o `adb` no se reconocen | Revisa `JAVA_HOME`, `ANDROID_HOME` y el `PATH`; abre una terminal nueva |
| `Activate.ps1 no se puede cargar` | `.\.venv\Scripts\sk-kst.exe` directamente, o `Set-ExecutionPolicy -Scope Process Bypass` |
| Las *fixtures* están desactualizadas | `python -m sk_kst.fixtures` en `tools\` |
| `sk-kst sim` usa una versión antigua del motor | `.\gradlew.bat :core-sim:installDist` en `karoo\` |
| Un campo compuesto sale en blanco en el editor | Salir y volver a entrar; si no, `adb logcat` buscando `Error in view` |
| PR imposible tras una prueba a 2× sin modo pruebas | `sk-kst karoo sync` lo corrige (descarta la reproducción y el paquete forzado sustituye el PR) |

## 10. Preparar un PC desde cero

1. **Python 3.11+** y el entorno de `tools\` (sección 3).
2. **Android Studio** (https://developer.android.com/studio), con el SDK donde quieras.
3. **Variables de entorno** (una vez; reinicia la terminal):
   ```powershell
   [Environment]::SetEnvironmentVariable("JAVA_HOME", "C:\Program Files\Android\Android Studio\jbr", "User")
   [Environment]::SetEnvironmentVariable("ANDROID_HOME", "<ruta del SDK>", "User")
   [Environment]::SetEnvironmentVariable("Path", [Environment]::GetEnvironmentVariable("Path","User") + ";<ruta del SDK>\platform-tools;C:\Program Files\Android\Android Studio\jbr\bin", "User")
   ```
4. **Token de GitHub** (classic, solo `read:packages`) en `%USERPROFILE%\.gradle\gradle.properties`:
   ```
   gpr.user=<tu-usuario-de-GitHub>
   gpr.key=ghp_...
   ```
5. **Clave de firma** en `%USERPROFILE%\.sk-kst\signing\` (la copia de seguridad).
6. **Karoo en modo desarrollador**: Ajustes → Acerca de → 7 toques en *Build number* → Opciones de
   desarrollador → *Depuración USB*.
