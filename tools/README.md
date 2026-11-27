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

## Editor visual (recomendado)

```powershell
sk-kst ui
```

El editor se abre en el navegador (`http://127.0.0.1:8765`) y solo es accesible desde tu PC.

1. **Ruta.** Abre o arrastra un GPX, TCX o FIT. Se dibuja en el mapa con su perfil debajo.
2. **Segmento.** Haz clic en la ruta para marcar el inicio y el final, o arrastra sobre el perfil
   para seleccionar un tramo. Los marcadores se pueden mover y se ajustan a la traza. Verás el
   tramo coloreado por pendiente, los checkpoints y las estadísticas. Ponle nombre y guárdalo.
3. **Mis segmentos.** Lista con el PR de cada uno. Al hacer clic se edita. Si cambias el inicio,
   el final o los checkpoints, se crea una versión nueva y el PR anterior deja de contar.
4. **Buscar mis tiempos.** Elige una carpeta o varios ficheros de actividades grabadas (con hora en
   cada punto). Calcula tus tiempos en cada segmento y guarda el mejor como PR.
5. **Exportar.** Genera el paquete para el Karoo o descárgalo en `.zip`.

La herramienta guarda una copia de cada ruta abierta en `<biblioteca>/sources`, para poder
editar el segmento más adelante.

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

# Enviar segmentos y récords al Karoo por cable (adb) y recoger las pasadas nuevas
sk-kst karoo push
sk-kst karoo pull          # --keep para no borrarlas del Karoo

# Probar sin bici: simular una ruta con el motor del Karoo, o convertirla en FIT para karoo-ride-replay
sk-kst sim ruta.gpx --speed 25
sk-kst fit ruta.gpx --speed 25 -o prueba.fit
```

> Tras una salida simulada a 2× **no hagas `karoo pull`**: los tiempos salen a la mitad. Usa el
> modo pruebas del Karoo, que no guarda las pasadas. Más detalles en el [manual](../MANUAL.md).

La biblioteca se guarda en `~/.sk-kst/library`. Se puede cambiar con `--library` o con la
variable de entorno `SK_KST_LIBRARY`.

## Tests

```powershell
pytest
```
