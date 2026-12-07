# Sincronización PC ↔ Karoo por WiFi (v1)

El **Karoo ofrece** sus ficheros en la red local y el **PC manda**: hace por HTTP lo mismo que
`sk-kst karoo sync` hace por cable (adb). Implementación: Karoo `core/.../sync/SyncServer.kt`,
PC `tools/src/sk_kst/karoo.py` (`WifiTransport`).

## Cuándo está disponible

- Solo mientras **no hay actividad** en curso (al empezar a grabar se cierra; cero coste en ruta).
- Se anuncia por mDNS/DNS-SD como `_skkst._tcp` con el atributo `app` = paquete Android
  (`io.github.sasker.skkst` o `io.github.sasker.skkst.dev`). Puerto preferido 8767 (la variante Dev, 8768, para no chocar si están las dos); si está ocupado, otro libre, y el PC lo vuelve a buscar por mDNS.

## Seguridad

- Todas las rutas salvo `hello` y `pair` exigen la cabecera `X-SkKst-Token: <token>`.
- El token se obtiene emparejando: la app Sk-kST del Karoo muestra un **código de 6 dígitos** (válido
  5 minutos); el PC lo envía a `pair` y recibe un token aleatorio que ambos guardan. Cinco intentos
  fallidos anulan el código. En la app se pueden olvidar los PC emparejados.
- Solo HTTP en la red local: pensado para la WiFi de casa.

## Rutas

Base `http://<ip>:<puerto>/v1`. Respuestas JSON (UTF-8) salvo las descargas de ficheros.

| Método y ruta | Respuesta |
|---|---|
| `GET /hello` (sin token) | `{"app", "version", "name", "paired": false}` (`paired`: si el token enviado es válido) |
| `POST /pair` `{"code", "pc"}` | `{"token"}` · 403 código incorrecto o caducado · 429 demasiados intentos |
| `GET /status` | `{"riding", "fits_access", "package_generated_at", "pending_efforts"}` |
| `GET /fits` | `[{"name", "size", "mtime"}]` (`mtime` epoch s) · 403 `{"error": "no_access"}` sin permiso de archivos |
| `GET /fits/<nombre>` | el FIT (`application/octet-stream`) |
| `GET /efforts` | `["<nombre>.json", ...]` pasadas medidas por el Karoo |
| `GET /efforts/<nombre>` | la pasada (formato `effort.schema.json`) |
| `DELETE /efforts/<nombre>` | `{"ok": true}` |
| `GET /test-rides` | `[{"start", "end"?}]` salidas en modo pruebas (variante Dev) |
| `PUT /package` (cuerpo: zip) | `{"ok": true, "segment_count"}` · 409 si hay actividad en curso · 400 paquete no válido |

- Los nombres solo pueden tener letras, números, `.`, `_` y `-` (sin rutas).
- `PUT /package`: el zip contiene `index.json`, `records.json` y `cells/*.json.gz`. El Karoo lo
  descomprime aparte, comprueba `index.json` y lo cambia por el anterior de golpe.
- Errores: `{"error": "<código>"}` con 400, 401 (sin token o token no válido), 403, 404, 409, 429.
