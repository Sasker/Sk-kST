# Sk-kST
Karoo Segment Tracker

Seguimiento de segmentos propios en el Hammerhead Karoo 3, sin Strava Premium. Defines tus
segmentos a partir de rutas GPX, FIT o TCX en el PC, se envían al Karoo, y unos campos de datos te
muestran en tiempo real:

- el tiempo en el segmento;
- tu PR;
- el delta y la proyección, en colores;
- la distancia restante;
- un perfil de desnivel con tu posición y la del fantasma del PR.

| Carpeta | Contenido | Estado |
|---|---|---|
| [`shared/format`](shared/format) | Contrato de datos PC ↔ Karoo (JSON Schema + ejemplos) | v1 |
| [`tools`](tools) | Herramienta de escritorio en Python: segmentos, PR desde el histórico, paquete | Fase 1 |
| `karoo/` | Extensión karoo-ext (Kotlin) | Pendiente |

## Prioridades de diseño

- **Batería.** Los segmentos se agrupan en celdas geohash de unos 5 km. El Karoo solo mantiene en
  memoria su celda y las 8 vecinas, y espacia las comprobaciones según la distancia al inicio más
  cercano.
- **Antitrampas.** Las líneas de salida y meta son perpendiculares al trazado. Hay checkpoints en
  orden dentro de un pasillo; si alguno se salta, el intento se anula.
- **Sin cables.** La sincronización será por WiFi en la red local (fase 4).
