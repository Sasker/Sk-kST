# sk-kst — herramienta de escritorio

Crea segmentos a partir de tus rutas (GPX, FIT o TCX), calcula tus PR a partir del histórico de
actividades y genera el paquete que se envía al Karoo.

## Instalación (Windows / Linux)

```powershell
cd tools
python -m venv .venv
.\.venv\Scripts\Activate.ps1      # Linux: source .venv/bin/activate
pip install -e ".[dev]"
```

## Uso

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
```

La biblioteca se guarda en `~/.sk-kst/library`. Se puede cambiar con `--library` o con la
variable de entorno `SK_KST_LIBRARY`.

## Tests

```powershell
pytest
```
