# Sk-kST
Karoo Segment Tracker

Seguimiento de segmentos propios en el Hammerhead Karoo 3, sin Strava Premium. Defines tus
segmentos a partir de rutas GPX, FIT o TCX en el PC, se envían al Karoo, y unos campos de datos te
muestran en tiempo real:

- el tiempo en el segmento;
- tu PR;
- el delta y la proyección, en colores;
- la distancia restante;
- tu **Media 6** (AVG: la media de tus últimas 6 pasadas) y el delta frente a ella;
- un perfil de desnivel con tu posición y la del fantasma del PR;
- avisos a 100 m del inicio, al empezar y al terminar, y el inicio y la meta marcados en el mapa.

📘 **[Manual de uso](MANUAL.md)**: qué herramientas hay y cómo ejecutarlas.
📐 **[Campos de datos](docs/CAMPOS.md)**: especificación de los campos simples y compuestos del Karoo, avisos y ajustes.

| Carpeta | Contenido | Estado |
|---|---|---|
| [`shared/format`](shared/format) | Contrato de datos PC ↔ Karoo (JSON Schema, ejemplos y escenarios de paridad) | v1 |
| [`tools`](tools) | Herramienta del PC en Python: editor visual, segmentos, PR del histórico, paquete | Hecha |
| [`karoo`](karoo) | Extensión karoo-ext (Kotlin): motor de segmentos, simulador y campos de datos | Campos, avisos, ajustes y POI hechos y probados con salida simulada (fase 3) |

## Prioridades de diseño

- **Batería.** Los segmentos se agrupan en celdas geohash de unos 5 km. El Karoo solo mantiene en
  memoria su celda y las 8 vecinas, y espacia las comprobaciones según la distancia al inicio más
  cercano.
- **Antitrampas.** Las líneas de salida y meta son perpendiculares al trazado. Hay checkpoints en
  orden dentro de un pasillo; si alguno se salta, el intento se anula.
- **Sin cables.** La sincronización será por WiFi en la red local (fase 4).
