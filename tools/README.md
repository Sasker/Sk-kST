# sk-kst — herramienta de escritorio

Crea segmentos a partir de tus rutas (GPX, FIT o TCX), calcula tus PR a partir del histórico de
actividades y genera el paquete que se envía al Karoo.

## Instalación

**Sin Python (lo normal):** en la [última versión](https://github.com/Sasker/Sk-kST/releases/latest)
descarga `Sk-kST-windows.zip` (Windows) o `sk-kst-linux.tar.gz` (Linux), descomprímelo y abre
`Sk-kST.exe` / `sk-kst`. Se abre la web en el navegador; para cerrarlo, botón **Salir**. Con argumentos
funciona como la orden `sk-kst` (p. ej. `Sk-kST.exe karoo sync`).

**Con Python** (3.11 o posterior), con [pipx](https://pipx.pypa.io):

```powershell
pipx install "git+https://github.com/Sasker/Sk-kST.git@v0.5.1#subdirectory=tools"
```

Después, `sk-kst` (sin nada) abre la web. Para actualizar, el mismo comando con la versión nueva.

**Para desarrollar:**

```powershell
cd tools
python -m venv .venv
.\.venv\Scripts\Activate.ps1      # Linux: source .venv/bin/activate
pip install -e ".[dev]"
```

Crear el ejecutable en tu PC: `pip install -e ".[build]"` y `python packaging/build_exe.py`
(queda en `tools/dist/`). La web avisa cuando hay una versión nueva en GitHub.

## Editor visual (recomendado)

```powershell
sk-kst ui
```

El editor se abre en el navegador (`http://127.0.0.1:8765`) y solo es accesible desde tu PC.

| Pestaña | Para qué |
|---|---|
| **Crear segmentos** | Abrir una ruta, marcar inicio y final (en el mapa o arrastrando sobre el perfil), nombrar y guardar. **＋ Nuevo segmento** empieza otro; la lista de abajo sirve para editar uno existente. Si cambias el inicio, el final o los checkpoints, se crea una versión nueva y el PR anterior deja de contar |
| **Mis segmentos** | Todos en el mapa. Al elegir uno: solo ese tramo (con 250 m de contexto antes y después), su perfil, PR, Media 6 y todas sus pasadas (las más recientes arriba), cada una con **Ver ruta**. **↻ Buscar pasadas en todas mis actividades** recalcula todos los segmentos |
| **Actividades** | Añadir la carpeta de tus salidas (se recuerda: **Actualizar** solo procesa los ficheros nuevos) o ficheros sueltos, con progreso en vivo. Se copian sin duplicados y se buscan las pasadas por todos los segmentos |
| **Ruta** | La salida completa de una pasada: mapa, perfil y segmentos por los que pasa. **✂ Crear un segmento en esta ruta** la abre en Crear segmentos |
| **Exportar al Karoo** | Enviar por cable, generar el paquete o descargarlo en `.zip` |

Dónde guarda las cosas:

| Qué | Dónde |
|---|---|
| Segmentos, PR y Media 6 | `~/.sk-kst/library` (`segments/`, `records.json`) |
| Historial completo de pasadas | `~/.sk-kst/library/passes.json` (no va al Karoo) |
| Rutas abiertas, para poder editar el segmento más tarde | `~/.sk-kst/library/sources` |
| Copias de las actividades | `~/.sk-kst/activities/AAAA/AAAA-MM-DD_HHMM_nombre.fit` e `index.json` (otra carpeta con la variable `SK_KST_ACTIVITIES`) |

## Línea de comandos

```powershell
# Ver una ruta y sus coordenadas cada km, para elegir inicio y fin
sk-kst inspect ruta.gpx --markers 1

# Crear un segmento por kilómetros...
sk-kst segment add ruta.gpx --name "Alto del Pinar" --start-km 12.3 --end-km 15.5
# ...o por coordenadas (se ajustan a la traza)
sk-kst segment add ruta.fit --name "Alto del Pinar" --start 40.4168,-3.7038 --end 40.4301,-3.6950

sk-kst segment list

# Calcular PR a partir de actividades antiguas (carpeta con .fit/.gpx/.tcx, recursivo)
sk-kst history scan D:\Actividades -v

# Generar y validar el paquete para el Karoo
sk-kst build --out out/package
sk-kst validate out/package

# Sincronizar con el Karoo por cable (adb): bajar salidas nuevas, calcularlo todo en el PC y
# enviar el paquete forzado (los récords del Karoo quedan iguales a los del PC)
sk-kst karoo sync          # por cable si lo hay, si no por WiFi; --wifi / --cable; --no-push
sk-kst karoo pair 123456   # emparejar por WiFi (código que muestra la app Sk-kST del Karoo)
sk-kst karoo forget        # olvidar el Karoo emparejado

# Casos concretos: enviar sin bajar nada (el Karoo mezcla) o recoger solo sus pasadas
sk-kst karoo push
sk-kst karoo pull          # --keep para no borrarlas del Karoo

# Probar sin bici: simular una ruta con el motor del Karoo, o convertirla en FIT para karoo-ride-replay
sk-kst sim ruta.gpx --speed 25
sk-kst fit ruta.gpx --speed 25 -o prueba.fit
```

> `karoo sync` descarta las salidas simuladas (modo pruebas y reproducciones de karoo-ride-replay).
> Con `karoo pull` no hay ese filtro: tras una prueba a 2× sin modo pruebas, los tiempos salen a la
> mitad. Más detalles en [desarrollo](../docs/DESARROLLO.md).

La biblioteca se guarda en `~/.sk-kst/library`. Se puede cambiar con `--library` o con la
variable de entorno `SK_KST_LIBRARY`.

## Tests

```powershell
pytest
```
