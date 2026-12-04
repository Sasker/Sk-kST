# Sk-kST: extensión para Karoo

Proyecto Android/Kotlin basado en [karoo-ext](https://github.com/hammerheadnav/karoo-ext) 1.1.9.
Necesita Karoo OS 1.634.2440 o posterior.

| Módulo | Contenido |
|---|---|
| `core` | Kotlin puro, sin Android: geometría, celdas, máquina de estados, delta. Se prueba en el PC. |
| `core-sim` | Ejecutable de consola que pasa una ruta por el motor (lo usa `sk-kst sim`). |
| `app` | La extensión: servicio, campos simples y compuestos (RemoteViews), avisos, POI de inicio y meta en el mapa, y pantalla de ajustes. |

## Configuración validada

Las versiones están alineadas con Barberfish y Headwind, que funcionan en el Karoo de desarrollo.

- Gradle 9.8.0 (wrapper con SHA-256 verificado) y AGP 9.4.1 con Kotlin integrado (2.4.20).
- `compileSdk` 37, `targetSdk` 34, `minSdk` 26, Java 17.
- La versión publicada (release) usa R8 con reglas explícitas para karoo-ext y kotlinx.serialization.
- No usa servicio en primer plano ni pide permisos.

## Requisitos del PC (una sola vez)

- `JAVA_HOME` apuntando a `C:\Program Files\Android\Android Studio\jbr` y `ANDROID_HOME` al SDK.
- Token de GitHub con permiso `read:packages` en `~/.gradle/gradle.properties`:
  ```
  gpr.user=<usuario>
  gpr.key=<token>
  ```
- Clave de firma en `~/.sk-kst/signing/` (`skkst-release.jks` + `signing.properties`).
  **Haz copia de seguridad de esa carpeta.** Si se pierde la clave, las actualizaciones obligarán a
  desinstalar la extensión en el Karoo y se perderán sus datos. Los APK de pruebas y los publicados
  usan la misma clave.

## Compilar e instalar

```powershell
.\gradlew.bat :core:test :app:assembleStableRelease
adb install -r app\build\outputs\apk\stable\release\app-stable-release.apk
# Variante de desarrollo (modo pruebas, extensión "skkstdev", datos aparte):
.\gradlew.bat :app:assembleDevRelease
adb install -r app\build\outputs\apk\dev\release\app-dev-release.apk
```

Tras la primera instalación:

1. Abre **Sk-kST** una vez desde el menú de apps del Karoo.
2. Reinicia el Karoo (apagar y encender).
3. Añade los campos a una página de datos del perfil de ruta.
4. Envía los segmentos desde el PC con `sk-kst karoo sync`.

Los datos de la extensión en el Karoo:

| Qué | Dónde |
|---|---|
| Paquete de segmentos (lo escribe `karoo push`) | `/sdcard/Android/data/io.github.sasker.skkst/files/package` |
| Pasadas pendientes de recoger (`karoo sync` / `karoo pull`) | `/sdcard/Android/data/io.github.sasker.skkst/files/efforts` |
| Actividad en curso (el PC no envía nada mientras exista) | `/sdcard/Android/data/io.github.sasker.skkst/files/riding` |
| Salidas en modo pruebas (el PC no las importa) | `/sdcard/Android/data/io.github.sasker.skkst/files/test_rides.json` |
| Actividades grabadas por el Karoo (el PC solo las lee) | `/sdcard/FitFiles/*.fit` |
| PC emparejados por WiFi (tokens) | preferencias internas de la app (`wifi_sync`) |

**Sincronización por WiFi** (`runtime/WifiSync.kt` + `core/.../sync/SyncServer.kt`, protocolo en
`shared/format/SYNC.md`): mientras no hay actividad, servidor HTTP en el puerto 8767 anunciado por mDNS
como `_skkst._tcp`; se para al empezar a grabar. Permisos: `INTERNET`, `ACCESS_NETWORK_STATE` y
`MANAGE_EXTERNAL_STORAGE` (para leer `/sdcard/FitFiles`, se concede desde la app).
`gradlew :core-sim:installDist` incluye `core-sim serve`, el mismo servidor sobre carpetas del PC, que
usan los tests de `tools/`.
| PR y Media 6 | interno de la app (`records.json`); se borra con `adb shell pm clear io.github.sasker.skkst` |

Para ver los registros de la extensión:

```powershell
adb logcat -s SkKst
```
