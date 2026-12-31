# Sk-kST · Karoo Segment Tracker

<sub>🇬🇧 [English](README.en.md)</sub>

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

![Mis segmentos: el tramo en el mapa, su perfil por pendiente, PR, media, tendencia y todas las pasadas](docs/img/web-segmentos.png)

El programa del PC también **analiza cómo entrenas**, solo con tu pulso y sin suscripciones: estilo, carga y zonas
de cada salida, subidas con vatios estimados, si subes más rápido con el mismo pulso, comparación con otras
veces que hiciste la misma ruta, y consejos para la semana según los días que puedas salir.

![Seguimiento: estado de hoy, tabla por años y meses, y consejos](docs/img/web-seguimiento.png)

En el Karoo, los mismos campos en cada momento del segmento. La bolita blanca eres tú y la azul, tu
«fantasma» (*Segmento + HUD3*, *Panel* y *Perfil*):

| Aproximación | Vas mejor | Vas peor | Nuevo PR | Anulado |
|---|---|---|---|---|
| <img src="docs/img/karoo-aproximacion.png" width="150"> | <img src="docs/img/karoo-mejor.png" width="150"> | <img src="docs/img/karoo-peor.png" width="150"> | <img src="docs/img/karoo-nuevo-pr.png" width="150"> | <img src="docs/img/karoo-anulado.png" width="150"> |

Cada página se monta a tu gusto, mezclando datos del segmento y de la salida (pulso, desnivel, marcha,
temperatura…). Por ejemplo, solo con *Segmento + HUD6* y el *Perfil* en grande:

<img src="docs/img/karoo-perfil-grande.png" width="180">

<sub>Capturas con datos de demostración.</sub>

## Descargar

En la **[última versión](https://github.com/Sasker/Sk-kST/releases/latest)**:

| Para | Fichero |
|---|---|
| Karoo | `skkst.apk` (instalar con la app Hammerhead Companion; luego se actualiza solo) |
| PC con Windows | `Sk-kST-windows.zip` → `Sk-kST.exe` |
| PC con Linux | `sk-kst-linux.tar.gz` → `sk-kst` |

**Sin descargar ejecutables:** el programa del PC (la aplicación web) también funciona directamente con
Python 3.11 o posterior en **Windows, Linux y macOS**. Con [pipx](https://pipx.pypa.io):

```
pipx install "git+https://github.com/Sasker/Sk-kST.git@v0.12.0#subdirectory=tools"
sk-kst
```

`sk-kst` abre la web en el navegador. Cambia `v0.12.0` por la última versión; para actualizar, repite la
orden con `--force`.

## Documentación

- 🆕 **[Novedades](CHANGELOG.md)**: qué trae cada versión.
- 📘 **[Manual de usuario](docs/es/MANUAL.md)** (🇬🇧 [en inglés](docs/en/MANUAL.md)): instalar, primeros pasos, sincronizar, los campos y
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
- **Bilingüe**: español e inglés en el Karoo, la web y la línea de comandos.
- **El PC manda**: calcula los tiempos a partir de tus salidas y deja el Karoo igual; las salidas
  simuladas se detectan y no cuentan.

## Licencia

[MIT](LICENSE). Incluye código y colores adaptados de Barberfish (Apache 2.0):
[avisos de terceros](karoo/app/src/main/assets/THIRD_PARTY_NOTICES.txt).

## Agradecimientos

Sk-kST ha aprendido mucho de otros proyectos abiertos, casi todos extensiones de la comunidad del Karoo:

- [Barberfish](https://github.com/jpweytjens/Barberfish): los colores de zonas y pendiente y el suavizado del
  desnivel, que usamos adaptados.
- [KDoubleType](https://github.com/lockevod/Karoo-KDoubleType) y VinHKE: la idea de juntar varios datos en un mismo
  campo.
- [Headwind](https://github.com/timklge/karoo-headwind): ejemplo de cómo dibujar solo lo que está a la vista y de cómo
  publicar una extensión con actualizaciones.
- [Elevate](https://github.com/thomaschampagne/elevate): la idea de la progresión del año frente a otros años y a un
  objetivo, en el programa del PC.
- [karoo-ride-replay](https://github.com/lgangitano/karoo-ride-replay): con ella probamos los segmentos sin salir de casa.

Son proyectos independientes: no tienen relación con Sk-kST ni lo respaldan.
