# La carpeta de actividades

Cómo guarda el programa del PC tus salidas. Para usarlo no hace falta leer esto: está en el
[manual](es/MANUAL.md).

Es **una carpeta personal** con una copia de todas tus actividades. Se completa con las carpetas que añadas y con
lo que se baja del Karoo, y de ahí salen las pasadas, los PR, la Media 6 y el análisis. Sk-kST no se conecta a
ningún servicio de terceros.

```
%USERPROFILE%\.sk-kst\activities\        (se puede cambiar con SK_KST_ACTIVITIES)
├─ 2026\
│  ├─ 2026-11-20_0805_Salida larga.fit
│  └─ 2026-11-22_0930_Vuelta corta.fit
├─ index.json            qué hay guardado, de dónde vino y qué ficheros se descartaron
├─ metrics.json          pulso de cada actividad, para las zonas y la carga
├─ route_cells.json      por dónde pasa cada una, para encontrar salidas parecidas
├─ climb_efforts.json    esfuerzos en subidas, para los vatios estimados
├─ climb_paths.json.gz   recorrido de cada salida, para encontrar las subidas que repites
└─ climb_suggestions.json  las encontradas y las que has descartado
```

De `metrics.json` en adelante, todo se vuelve a calcular si hace falta; lo único que se perdería al borrarlos son las
subidas descartadas.

## De dónde vienen

| Origen | Cómo |
|---|---|
| **Una carpeta tuya** | Pestaña **Actividades → Añadir**. **Actualizar mis carpetas** lee solo lo nuevo |
| **Ficheros sueltos** | Arrastrándolos a la pestaña **Actividades** |
| **El Karoo** | **⇅ Sincronizar con el Karoo**, por WiFi o cable: baja los FIT originales de `/sdcard/FitFiles`, solo lectura |

Se admiten FIT, GPX y TCX, también comprimidos (`.gz`). Se guarda el fichero original tal cual, como
`AAAA-MM-DD_HHMM_<nombre>.<ext>` y en una carpeta por año.

## Qué no se guarda

- **Duplicados:** misma hora de inicio (±60 s) y distancia (±10 %), o el mismo fichero. Queda una sola copia, con
  preferencia por el FIT.
- **Rutas planificadas**, sin hora en cada punto.
- **Actividades muy cortas:** menos de 200 m con GPS o menos de 5 minutos sin él.
- **Salidas simuladas:** las hechas en modo pruebas y las reproducciones de otra salida.

Los descartes se recuerdan para no volver a leer esos ficheros.
