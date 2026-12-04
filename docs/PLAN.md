# Plan: fases 4, 5 y 6

Estado a 2026-11-29.

**Decidido (2026-11-29):** sync por WiFi completo, con el permiso «Acceso a todos los archivos»
(opción A); la sincronización por WiFi se lanza **solo con el botón** (nada automático); el
repositorio será **público**; se empieza por la **fase 5**.
 Fases 1–3 hechas y probadas en salida real. La importación de actividades queda
como está: carpetas que se actualizan solas (incluido el export manual de Strava) y `karoo sync` por
cable. **Sin API de Strava.**

## Fase 4: sincronización PC ↔ Karoo por WiFi

**Estado:** hecha y probada con tu Karoo (2026-12-04, versión 0.5.0): emparejamiento, descubrimiento
por mDNS, sync completo por WiFi y FIT idénticos a los del cable.

Objetivo: hacer lo mismo que `sk-kst karoo sync`, pero sin cable, cuando el Karoo y el PC están en la
misma WiFi de casa.

### Arquitectura propuesta: el Karoo ofrece, el PC manda

El PC ya es la fuente de verdad y ya tiene toda la lógica de `sync`. Lo más sencillo y robusto es que
el **Karoo exponga sus ficheros** por WiFi y que el **PC haga lo mismo que hoy por adb**, cambiando
solo el transporte.

| Lado | Qué hace |
|---|---|
| Karoo (extensión) | Mientras **no** hay actividad y hay WiFi, abre un pequeño servidor HTTP en la red local y se anuncia por mDNS (`_skkst._tcp`). Ofrece: estado (¿grabando?), lista y descarga de FIT, lista/descarga/borrado de pasadas, salidas de prueba, y recepción del paquete. Al empezar una actividad lo cierra (cero coste en ruta). |
| PC (`sk-kst`) | Busca el Karoo en la red, y `sync` usa HTTP en vez de adb (mismo flujo: bajar FIT → calcular → comparar → paquete forzado). Si hay cable y WiFi, da igual cuál use. |
| Emparejamiento | Una vez: la app Sk-kST del Karoo muestra un código de 6 dígitos; se escribe en el PC y ambos guardan un token. Sin token el Karoo no responde. Solo red local. |
| Cuándo | Solo con el botón **Sincronizar** de la web o `sk-kst karoo sync` (usa WiFi o cable, el que haya). Nada automático. |

Alternativa descartada: PC como servidor y Karoo como cliente que sincroniza al terminar la salida.
Obliga a tener el PC escuchando siempre, duplica lógica en el Karoo y el PC deja de ser quien decide.

### Acceso a los FIT por WiFi

El Karoo tiene **Android 12**. Leer `/sdcard/FitFiles` desde la app exige el permiso especial
**«Acceso a todos los archivos»** (`MANAGE_EXTERNAL_STORAGE`). Opciones:

- **A (recomendada)**: concederlo una vez. La app lo pide con un botón que abre el ajuste de Android;
  si el Karoo no muestra esa pantalla, se concede con un comando adb (una sola vez). Con él, el sync
  por WiFi es completo.
- **B**: sin permiso. Por WiFi solo viajan las pasadas medidas por el Karoo y el paquete; los FIT
  llegan por cable o por tu carpeta de Strava, y el PC recalcula cuando lleguen.

### Pasos

1. Karoo: servidor HTTP mínimo (solo red local, token), mDNS, arranque/parada según estado de la
   actividad y la WiFi. Pantalla de emparejamiento en la app.
2. PC: descubrimiento (zeroconf), emparejamiento, transporte HTTP para `sync` (adb sigue igual).
3. Web: estado del Karoo (cable / WiFi / no visible) junto al botón Sincronizar.
4. Pruebas: tests con un Karoo simulado por HTTP, y prueba real en casa.

## Fase 5: publicación y actualización automática desde GitHub

**Estado:** hecha en el código (variantes, manifiestos, GitHub Action). Falta que hagas los pasos de
[PUBLICAR.md](PUBLICAR.md) (repositorio público y secrets) y publicar la primera versión `v0.4.0`.

### Dos variantes de la app

| | **Sk-kST** (release) | **Sk-kST Dev** (debug) |
|---|---|---|
| Para | Uso normal y usuarios externos | Desarrollo y pruebas |
| Paquete Android | `io.github.sasker.skkst` | `io.github.sasker.skkst.dev` |
| Id de la extensión | `skkst` | `skkstdev` (campos «kST Dev …» en el editor de páginas) |
| Modo pruebas, registros detallados | No | Sí |
| Actualizaciones | Releases normales (`vX.Y.Z`) | Pre-release `dev` que se renueva en cada compilación |
| Datos | Propios | Propios (no se mezclan) |

Se pueden instalar **las dos a la vez** porque son apps distintas, pero cada una añade sus campos;
lo práctico es tener solo una en el Karoo de uso diario. El PC debe saber con cuál hablar
(`--app dev`).

### Actualización automática

El Karoo consulta el `manifest.json` que declara la app (`io.hammerhead.karooext.MANIFEST_URL`, ya
puesto). Formato, como el de las extensiones publicadas (Headwind):

```json
{
  "label": "Sk-kST", "packageName": "io.github.sasker.skkst",
  "iconUrl": ".../releases/latest/download/sk-kst.png",
  "latestApkUrl": ".../releases/latest/download/app-release.apk",
  "latestVersion": "0.4.0", "latestVersionCode": 400,
  "developer": "github.com/Sasker", "description": "...", "releaseNotes": "* ...",
  "screenshotUrls": ["..."], "tags": ["segments"]
}
```

- **GitHub Actions**: al subir una etiqueta `v0.4.0`, compila y prueba, firma con la clave de los
  *secrets* del repositorio, y publica la release con el APK, el `manifest.json`, el icono y capturas.
  La variante Dev se publica en una pre-release `dev` con su propio manifiesto.
- **Versión**: `versionCode` sale de la etiqueta (`v0.4.0` → 400), no del número de compilación.
- **Firma**: la misma clave que ya usas (si cambiara, habría que desinstalar). Tú subes la clave y sus
  contraseñas como *secrets* de GitHub; yo no las veo ni las manejo.
- **Requisito**: el repositorio debe ser **público** para que el Karoo pueda descargar las releases.
- **Primera instalación** para otros usuarios: el enlace del APK de la última release (desde la app
  Companion de Hammerhead o por adb). Después se actualiza sola.

## Fase 6 (más adelante): distribución para usuarios finales

Separar lo que necesita un usuario de lo que necesita quien desarrolla: instalador o paquete de la
herramienta del PC (sin entorno Python a mano), manual de usuario breve y claro (instalar, emparejar,
crear segmentos, sincronizar) separado de la documentación técnica, y release conjunta app + PC.
Se planificará al terminar la fase 5.

## Orden propuesto

1. Fase 5 primero (es más corta y deja montado el canal de actualizaciones: los cambios de la fase 4
   llegarán al Karoo solos).
2. Fase 4 después.
