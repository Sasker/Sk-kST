# Plan: fases 4, 5 y 6

Estado a 2026-11-29.

**Decidido (2026-11-29):** sync por WiFi completo, con el permiso «Acceso a todos los archivos»
(opción A); la sincronización por WiFi se lanza **solo con el botón** (nada automático); el
repositorio será **público**; se empieza por la **fase 5**.
 Fases 1–3 hechas y probadas en salida real. La importación de actividades queda
como está: carpetas que se actualizan solas y `karoo sync` por cable. **Sin conectarse a servicios de terceros.**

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
  llegan por cable o por tu carpeta de actividades, y el PC recalcula cuando lleguen.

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

## Fase 6: distribución para usuarios finales

Objetivo: que alguien que no es desarrollador pueda instalar Sk-kST en su Karoo y en su PC, entender
cómo se usa y mantenerlo al día, sin Python a mano, sin adb y sin leer la documentación técnica.

**Decidido (2026-12-04):** herramienta del PC como **ejecutable** (Windows y Linux) **y** con Python
(pipx); **todo bilingüe** español/inglés (app del Karoo, web, mensajes y manuales); licencia **MIT**;
sistemas **Windows y Linux**.

Punto de partida: con la WiFi, un usuario **ya no necesita adb ni cable**, y Java solo lo usa el
simulador (desarrollo).

### 6.1 Base para publicar

- Licencia **MIT** (`LICENSE` en la raíz).
- **Una sola versión** para todo (app del Karoo y herramienta del PC): `VERSION` pasa a la raíz y la
  leen Gradle y Python (hoy el PC va por la 0.1.0 y la app por la 0.5.0).
- **Aviso de versión nueva** en la web del PC (consulta la última release de GitHub; el Karoo ya se
  actualiza solo).
- Quitar de la documentación lo personal: rutas `C:\Users\…`, número de serie del Karoo, usuario de
  GitHub en ejemplos.

### 6.2 Programa del PC instalable

**Estado:** hecho (ejecutable probado en Windows: web, una sola instancia, Salir, WiFi y FIT;
pipx comprobado). La compilación en GitHub (Windows y Linux) se verá en la próxima versión.

- **Ejecutable** con PyInstaller, compilado por GitHub Actions en la misma release que el APK:
  `Sk-kST-windows.zip` (con `Sk-kST.exe`) y `sk-kst-linux` (binario). Doble clic: arranca y abre la
  web en el navegador. Incluye la web y todo lo necesario.
- **Con Python**: `pipx install "git+https://github.com/Sasker/Sk-kST.git@vX.Y.Z#subdirectory=tools"`.
- Botón **Salir** en la web (hoy hay que cerrar la terminal con Ctrl+C).
- El cable (adb) queda opcional y documentado aparte; el simulador fuera del uso normal.

### 6.3 Bilingüe (español / inglés)

**Estado:** hecha (v0.5.1): Karoo, web, línea de comandos y manuales.

Idioma según el del sistema, con opción de cambiarlo.

| Pieza | Cómo |
|---|---|
| App del Karoo (ajustes, nombres de los campos, avisos en ruta) | Recursos de Android `values` (inglés) y `values-es` (español) |
| Textos de los campos (`AL INICIO`, `Próximo`, resultados…, en `core`) | Tabla de textos por idioma que recibe el motor de presentación; tests en los dos idiomas |
| Web del PC | Diccionario es/en en el JavaScript, selector de idioma |
| Mensajes de la herramienta del PC (sync, emparejar, errores) | Diccionario es/en en Python |
| Manuales | Manual de usuario en español e inglés |

Es la parte más larga: conviene hacerla por piezas (primero la infraestructura y un trozo, revisar, y
después el resto).

### 6.4 Documentación para usuarios vs. desarrollo

**Estado:** hecha en español (README, docs/es/MANUAL.md, docs/DESARROLLO.md; MANUAL.md queda como índice). Faltan las capturas y la versión en inglés (6.3).

| Documento | Para | Contenido |
|---|---|---|
| `README.md` (+ `README.en.md`) | Todos | Qué es, capturas, descargas, enlace al manual |
| `docs/es/MANUAL.md`, `docs/en/MANUAL.md` | Usuarios | Instalar en el Karoo (enlace del APK o app Companion), instalar en el PC, emparejar por WiFi, crear segmentos, añadir actividades, sincronizar, los campos y avisos, preguntas frecuentes |
| `docs/DESARROLLO.md` | Desarrollo | Lo técnico del MANUAL actual: compilar, firmar, adb, karoo-ride-replay, variante Dev, tests, publicar |
| `docs/CAMPOS.md`, `shared/format/*` | Desarrollo | Especificaciones (se quedan) |

Con **capturas** de la web y del Karoo, y las mismas en el `manifest.json` (`screenshotUrls`).

### 6.5 Primera vez

**Estado:** hecha (guía de 3 pasos en la web y lista «Para empezar» en la app del Karoo).

- Web: si no hay actividades ni segmentos, una guía de 3 pasos (añadir la carpeta de actividades,
  crear un segmento, emparejar el Karoo) en lugar de pantallas vacías.
- App del Karoo: estado claro de lo que falta (sin paquete del PC, sin emparejar, sin permiso).

### 6.6 Publicación

- Release conjunta: APK + manifiesto + ejecutables del PC + notas, en español e inglés.
- **Decidido (2026-12-05):** antes de la 1.0.0, una **v0.9.0** para marcar la fase beta (incluye la 6.5 y
  mejoras de la web: delta frente a la AVG, pulso en el resumen, mapa en Actividades y nombre propio de
  las actividades). La **v1.0.0**, más adelante.
- **v0.9.2 (2026-12-06):** parciales dentro de un segmento (PC: editarlos en el perfil, tabla por tramos,
  tiempo ideal y propuesta al crear un segmento contenido en otro; Karoo: aviso al pasar cada parcial,
  marcas en el perfil y campo *kST Parcial*) y segmentos solapados (avisos agrupados y ajuste de qué
  segmento muestran los campos). Los subsegmentos con ficha propia quedan descartados. Además: emparejar
  desde la web (fallaba con 422 desde la 0.5.0) y puerto fijo 8768 para la variante Dev.
- **v0.9.3 (2026-12-12):** proyección a tu ritmo frente a la referencia; en Mis segmentos, parciales de
  cada pasada plegables y acumulados; avisos de versión nueva cortos (notas breves y una captura).
- **v0.10.0 (2026-12-27):** Karoo: datos de la salida en los campos, Segmento + HUD 3/4/6, compuestos libres y
  avisos con un significado por color. PC: análisis deportivo con el pulso (cada salida, evolución en segmentos,
  comparar salidas, pestaña Forma con consejos, dificultad), tipo de actividad y perfil deportivo.
- **v0.10.1 (2026-12-29):** Karoo: los campos dibujan siempre el último dato (iban un segundo tarde) y el Perfil, sin
  cabecera, se repinta mucho menos. Colores de la pendiente en 2, 4, 7, 10, 13, 16 y 19 %, con granate. PC: series más
  flexibles y detectadas por el pulso.
- **v0.11.0 (2026-12-30):** Karoo: campo *Perfil zoom* (alterna el perfil entero con los próximos metros, ampliados). PC:
  pantalla de Inicio, *Seguimiento* (Resumen y Forma en una tabla por años, meses y salidas), qué ha cambiado al
  sincronizar y tema claro u oscuro. Ideas para después: comparar repeticiones, más datos en Actividades, objetivos del
  año, récords personales, proponer segmentos en subidas repetidas y menú en dos grupos.
- **v0.12.0 (2026-12-31):** Karoo: el último valor de cada dato, en gris, al cambiar de página y en pausa. PC: subidas que
  repites, progresión del año y objetivos, repeticiones, filtros y CSV en Actividades, paradas dentro de un segmento,
  récords, previsión de frescura y menú en dos grupos.

### Orden propuesto

1. 6.1 Base (licencia, versión única, limpieza): corto.
2. 6.2 Ejecutable y pipx: permite probar pronto la instalación de un usuario.
3. 6.4 Estructura de la documentación (en español), con capturas.
4. 6.3 Bilingüe, por piezas.
5. 6.5 Primera vez.
6. 6.6 Release v1.0.0.
