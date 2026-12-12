# Publicar la extensión y actualizaciones automáticas

Las releases las compila, firma y publica GitHub Actions (`.github/workflows/release.yml`). El Karoo
consulta el `manifest.json` de su variante y se actualiza solo.

| Variante | Se publica al… | Release | Ficheros |
|---|---|---|---|
| **Sk-kST** | subir una etiqueta `vX.Y.Z` | la última (*latest*) | `skkst.apk`, `manifest.json`, `skkst.png` y la herramienta del PC: `Sk-kST-windows.zip`, `sk-kst-linux.tar.gz` |
| **Sk-kST Dev** | lanzarla **a mano**: Actions → Release → *Run workflow* (rama `main`) | pre-release `dev` (se renueva) | `skkst-dev.apk`, `manifest-dev.json`, `skkst.png` |

Los commits normales **no publican nada**: ni la estable (necesita etiqueta) ni la Dev (necesita lanzarla).

## Preparación (una sola vez, la haces tú)

1. **Repositorio público**: GitHub → Settings → General → *Danger Zone* → *Change visibility*. Sin esto
   el Karoo no puede descargar las releases.
2. **Secrets de la clave de firma**: GitHub → Settings → Secrets and variables → Actions → *New
   repository secret*. Cuatro secrets:

   | Nombre | Valor |
   |---|---|
   | `KEYSTORE_BASE64` | el fichero `skkst-release.jks` en base64 (ver abajo) |
   | `KEYSTORE_PASSWORD` | `signing.store.password` de tu `signing.properties` |
   | `KEY_ALIAS` | `signing.key.alias` |
   | `KEY_PASSWORD` | `signing.key.password` |

   Para copiar la clave en base64 al portapapeles (no se muestra en pantalla):
   ```powershell
   [Convert]::ToBase64String([IO.File]::ReadAllBytes("$HOME\.sk-kst\signing\skkst-release.jks")) | Set-Clipboard
   ```
   Es **la misma clave** que usas al compilar en tu PC: así las actualizaciones nunca obligan a
   desinstalar. Las contraseñas cópialas tú de `signing.properties`; no las pegues en ningún chat.

## Publicar una versión

1. Sube el número en `VERSION` (raíz del repositorio) **y** en `tools/src/sk_kst/__init__.py` (p. ej. `0.5.0` → `0.5.1`).
   En [CHANGELOG.md](../CHANGELOG.md) y [CHANGELOG.en.md](../CHANGELOG.en.md), lo de «Sin publicar» / «Unreleased» pasa
   a una sección con el número y la fecha (y «Sin publicar» se queda en «Nada todavía»). Haz commit. Un test
   comprueba que las versiones coinciden.
2. Crea la etiqueta con notas (aparecen en el Karoo como novedades) y súbela. Que sean **cortas**: 2 o 3
   líneas de lo más visible (cada una «español / English») y el enlace a las novedades completas, porque el
   Karoo las enseña enteras al avisar de la versión nueva:
   ```powershell
   git tag -a v0.4.1 -m "* Lo que cambia"
   git push origin main v0.4.1
   ```
3. En la pestaña **Actions** de GitHub verás la compilación. Si la etiqueta no coincide con
   `VERSION` (o el PC lleva otra versión), falla a propósito.

El `versionCode` sale de la versión (`0.4.1` → 401), así que siempre crece. La variante Dev usa
1000000 + nº de compilación.

## Instalar por primera vez en otro Karoo

- Con la app **Hammerhead Companion** del móvil: compartir el enlace del APK,
  `https://github.com/Sasker/Sk-kST/releases/latest/download/skkst.apk`.
- O por cable: `adb install skkst.apk`.

Después, abrir **Sk-kST** una vez desde el menú de apps y reiniciar el Karoo. Las siguientes versiones
llegan solas.

## Icono

`karoo/release/skkst.png` se genera desde las formas del icono de la app:
`python karoo/release/make_icon.py`.
