# Sk-kST · Karoo Segment Tracker

<img src="karoo/release/skkst.png" alt="Sk-kST" width="96" align="right">

**Tus propios segmentos en el Hammerhead Karoo**, en tiempo real y sin suscripciones. Los creas en el
PC sobre tus rutas, se sincronizan con el Karoo por WiFi y, al pasar por ellos, ves:

- el tiempo en el segmento, tu **PR** y tu **media reciente** (Media 6);
- la **diferencia** con ambos en cada punto, en colores, y la **proyección** del tiempo final;
- la distancia que queda y un **perfil** coloreado por pendiente con tu posición y la de tu fantasma;
- avisos al acercarte, al empezar y al terminar, y el inicio y la meta marcados en el mapa.

En el PC además guardas todas tus salidas (sin duplicados), ves el historial de pasadas de cada
segmento, la tendencia de tus tiempos y un resumen por años y meses. Todo se queda en tu PC y en tu
Karoo.

## Descargar

En la **[última versión](https://github.com/Sasker/Sk-kST/releases/latest)**:

| Para | Fichero |
|---|---|
| Karoo | `skkst.apk` (instalar con la app Hammerhead Companion; luego se actualiza solo) |
| PC con Windows | `Sk-kST-windows.zip` → `Sk-kST.exe` |
| PC con Linux | `sk-kst-linux.tar.gz` → `sk-kst` |

## Documentación

- 📘 **[Manual de usuario](docs/es/MANUAL.md)**: instalar, primeros pasos, sincronizar, los campos y
  preguntas frecuentes.
- 📐 [Campos de datos](docs/CAMPOS.md): especificación detallada de campos, avisos y ajustes.
- 🛠️ [Desarrollo](docs/DESARROLLO.md): compilar, probar, línea de comandos y publicar.

## Cómo está hecho

| Parte | Contenido |
|---|---|
| [`karoo`](karoo) | Extensión [karoo-ext](https://github.com/hammerheadnav/karoo-ext) en Kotlin: motor de segmentos, campos, avisos, mapa y sincronización WiFi |
| [`tools`](tools) | Programa del PC en Python: web local, segmentos, actividades, cálculo de PR y medias, sincronización |
| [`shared/format`](shared/format) | Contrato de datos PC ↔ Karoo (esquemas, ejemplos, escenarios de paridad y protocolo WiFi) |

- **Batería**: el Karoo solo vigila los segmentos de su zona (celdas de ~5 km) y espacia las
  comprobaciones según la distancia al inicio más cercano; la WiFi de Sk-kST se apaga durante la ruta.
- **Antitrampas**: líneas de salida y meta perpendiculares al trazado, checkpoints en orden y sentido
  de la marcha.
- **El PC manda**: calcula los tiempos a partir de tus salidas y deja el Karoo igual; las salidas
  simuladas se detectan y no cuentan.

## Licencia

[MIT](LICENSE).
