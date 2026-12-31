# Novedades

🇬🇧 [English](CHANGELOG.en.md)

Qué trae cada versión publicada de Sk-kST, la más reciente arriba. Cada versión incluye la app del
Karoo y el programa del PC; se descargan en [Releases](https://github.com/Sasker/Sk-kST/releases).

## Sin publicar

Nada todavía.

## 0.12.0 · 31 de diciembre de 2026

- **Karoo, los datos ya no desaparecen al cambiar de página ni en pausa:** se ve el último valor en gris hasta que llega el
  nuevo, y la pendiente se sigue calculando aunque no esté a la vista.
- **PC, quitar una actividad** (al final de su ficha, en Ruta): para pruebas o salidas que descartaste en el Karoo, que deja allí el
  fichero. Además, al sincronizar ya reconoce las reproducciones de pocos minutos.
- **PC, abre antes:** el programa esperaba unos 2,5 segundos de más al arrancar.
- **PC, menú en dos grupos:** a la izquierda tus salidas (Inicio, Actividades, Seguimiento) y a la derecha tus segmentos (Mis
  segmentos, Crear, Exportar al Karoo).
- **PC, previsión de frescura** (en Seguimiento): cómo estarás cada uno de los próximos 14 días si descansas o según las salidas que
  pienses hacer. Inicio dice desde qué día estarás fresco.
- **PC, récords** (en Seguimiento): lo mejor de siempre y de los últimos 12 meses por salida, semana y mes, de pulso sostenido y en
  subidas. Si tu última salida tiene alguno, sale en Inicio. Las subidas con una parada ya no cuentan para los vatios de tu umbral.
- **PC, paradas dentro de un segmento:** si te paras 20 segundos o más, el tiempo y el PR siguen igual, pero la pasada sale marcada
  («⏸ 1:08 parado · 15:25 en marcha») y no cuenta para la Media 6, la tendencia, la Evolución ni el Rendimiento. La primera vez
  que abras el programa se recalculan solas tus actividades (unos minutos si tienes cientos); después, sincroniza para que el
  Karoo tenga las medias nuevas.
- **PC, Actividades:** la lista enseña también pulso máximo, carga y esfuerzo; se filtra por fechas, distancia, desnivel y carga,
  con los totales de lo filtrado, y se exporta a **CSV**.
- **PC, repeticiones:** si pasas varias veces por un segmento en la misma salida, la ruta las compara: tiempos, pulso,
  descansos, dónde se te va el tiempo y cómo quedan frente a otros días.
- **PC, progresión del año y objetivos** (en Seguimiento): kilómetros, desnivel, tiempo o salidas acumulados frente a otros
  años y a tu objetivo, y los últimos 30 días. Los objetivos salen también en Inicio.
- **PC, *Subidas que repites*** (en Crear segmentos): encuentra en tus salidas las subidas que haces una y otra vez y aún no
  son segmento. Con un clic se abren ya marcadas para guardarlas.

## 0.11.0 · 30 de diciembre de 2026

- **Karoo, campo nuevo *Perfil zoom*:** alterna el perfil entero con **lo que viene, ampliado** (de 400 m a 1,5 km, según
  tu velocidad). Se puede dejar siempre con zoom.
- **PC, pantalla de *Inicio*:** tu última salida y **qué cambió** en tus segmentos, cómo estás, la semana y cómo va el año.
  Es lo primero que se ve al abrir el programa, y desde ahí también se sincroniza.
- **PC, tema claro u oscuro:** un selector arriba, junto al idioma. En automático sigue al del navegador, como hasta ahora.
- **PC, al sincronizar** dice qué ha cambiado («Mejoras tu PR en 0:12 · Media 6: 5:13, baja 0:14») en lugar de solo
  cuántos ficheros ha bajado.
- **PC, pestaña *Seguimiento*:** une Resumen y Forma. Una sola tabla por **años, meses y salidas** con lo que hiciste, cómo
  y cómo te fue, y tres vistas: totales, media por salida y **frente al año anterior** a la misma fecha. El perfil
  deportivo está ahora en un botón, arriba.

## 0.10.1 · 29 de diciembre de 2026

- **Colores de la pendiente** (Desnivel, Perfil y programa del PC): cambian en 2, 4, 7, 10, 13, 16 y 19 %, con un tramo
  nuevo en **granate** entre el rojo y el lila. Las rampas se distinguen mejor.
- **Karoo, todos los campos:** los datos salían hasta un segundo más tarde de lo debido. Ahora se dibuja siempre el
  último dato recibido.
- **Karoo, Perfil:** sin la cabecera de pendiente y desnivel, que apenas se leía; el dibujo gana altura. Además se
  repinta mucho menos (de unas 48 a unas 14 veces por minuto), para gastar menos batería.
- **PC, consejos:** las series son más flexibles (repeticiones de 4 a 8 minutos) y se adaptan a **tus segmentos**
  («4 × Alto del Pinar»); dice desde qué día llegarás fresco y deja a mano la otra opción.
- **PC, detecta las series** por el pulso (esfuerzos parecidos y el resto suave) y las enseña en el análisis de la
  salida. Antes solo miraba la duración y lo fuerte que fue.

## 0.10.0 · 27 de diciembre de 2026

La primera vez que abras el programa del PC, recalculará tus actividades: unos minutos si tienes cientos.

### PC: análisis de cómo entrenas

- **Análisis de cada salida** (en Ruta, plegado): estilo, carga, tiempo en cada zona de pulso, tus
  segmentos y las demás subidas con su ritmo y vatios estimados (clic para ampliarlas y ver sus
  zonas de pulso y de potencia estimada), y el pulso y sus zonas dibujados en el perfil.
- **Evolución en cada segmento** (en su ficha, plegada): si subes más rápido **con el mismo pulso**, año a
  año, con tu mejor año y los W/kg estimados.
- **Comparar salidas** (botón en Ruta): encuentra las que hiciste por la misma ruta o muy parecida y dice
  dónde ganaste o perdiste tiempo, solo en los tramos en común y sin contar paradas.
- **Pestaña Forma:** rendimiento en tus segmentos con el mismo pulso (lo rápido que vas), entrenamiento,
  fatiga y frescura (cuánto entrenas), horas por esfuerzo y resumen por años.
- **Consejos** (en Forma): qué hacer cada semana según los días que puedas salir y lo cargado que estés, y
  una sola cosa que mejorar, a partir de tu historial.
- **Dificultad de la ruta:** un índice por distancia, desnivel y rampas, en Ruta y en Actividades, que ahora
  se puede ordenar por cualquier columna.
- **Perfil deportivo** (en Resumen): peso por periodos; pulso máximo, umbral y reposo por años,
  estimados con tus salidas si no los escribes; y zonas por Karvonen, por el máximo o por el umbral.

### PC: lo demás

- **Velocidad media corregida:** en los ficheros de algunos aparatos (los que no cambian la posición
  cada segundo) el tiempo en movimiento salía a la mitad y la velocidad media, casi al doble. También era algo
  corto en el Karoo. Al abrir la versión nueva, tus actividades se recalculan solas una vez.
- **Tipo de actividad:** bici, rodillo, caminata, pesas… se detecta solo y se puede cambiar a mano.
  Actividades y Resumen se pueden filtrar por tipo, y se guardan también las que no tienen GPS.
- **GPX con puntos sin posición** (rodillo, relojes sin señal): ya no dan error al importarlos.
- **Sincronizar tras una reproducción:** si la app estable cronometraba una salida simulada
  (karoo-ride-replay), su pasada podía entrar como un PR falso. Ahora el PC la descarta.
- **PC desde la terminal:** cerrar con Ctrl+C ya no muestra un error de Python; dice «Sk-kST cerrado.».

### Karoo

- **Datos de la salida:** seis campos nuevos, sueltos o como casilla de cualquier compuesto
  configurable: **Pulso** (color de tu zona), **Desnivel** (suavizado, con color), **Velocidad** (media
  de 3 s), **Ascenso**, **Temperatura** (nueve colores) y **Marcha** del cambio electrónico (naranja con
  batería baja, rojo si es crítica). Colores y suavizado, de [Barberfish](https://github.com/jpweytjens/Barberfish).
- **Segmento + HUD:** ahora con **3, 4 o 6 casillas**. El de 6 es el antiguo «Segmento + panel»:
  sigue en tus páginas con las casillas que elegiste.
- **Compuestos libres:** **Libre 3**, **Libre 4** y **Libre 6** (3 + 3), siempre en horizontal.
- **Avisos más claros:** cada color significa una sola cosa (azul información, verde mejor, gris casi igual,
  rojo peor, dorado nuevo PR, morado anulado). Al terminar sin PR, el aviso ya no es siempre gris: dice si
  has ido mejor o peor que tu media, y suenan dos notas cortas.
- **Perfiles con los colores del Desnivel:** el campo Perfil y los perfiles y mapas del programa del PC usan
  los mismos tramos (verde de −2 a 4 %, lila desde el 20 %).
- **Números más grandes:** los valores usan la letra de los campos nativos, más estrecha, y llenan
  mejor la casilla: en tres columnas crecen entre un 30 y un 50 %.
- **Ejemplos del editor de páginas:** el fantasma salía al revés (por delante cuando ibas mejor). En ruta
  siempre fue correcto.

## 0.9.3 · 12 de diciembre de 2026

- **Proyección más realista:** ahora tiene en cuenta tu ritmo. Antes suponía que lo que queda lo harías
  al ritmo del PR; ahora, si vas un 10 % más rápido que el PR, supone que seguirás así (respetando dónde
  están las rampas). Con tus pasadas reales, el error medio baja de 79 s a 65 s, y mucho más cuando vas
  muy distinto del PR.
- **Mis segmentos:** los parciales de cada pasada, en un desplegable con el tiempo acumulado, el de cada
  tramo y la diferencia con el PR y con la AVG en cada parcial. La tabla de parciales enseña también
  el acumulado del PR y de la AVG en cada punto.
- **Avisos de versión nueva más cortos** en el Karoo: unas pocas líneas y una captura; el detalle, aquí.

## 0.9.2 · 7 de diciembre de 2026

### Parciales

Un segmento largo (un puerto, por ejemplo) puede tener hasta **5 parciales**: marcas intermedias con su
tiempo de paso. No cambian la versión del segmento, así que el PR, la Media 6 y las pasadas se conservan.

- **PC:** se ponen con un clic en el perfil del segmento, con nombre opcional («Curvas»).
- **PC:** tabla por tramos con el tiempo del PR, tu mejor tramo (y de qué día), el de la Media 6 y el
  **Ideal** (la suma de tus mejores tramos). Cada pasada muestra sus tiempos por tramo.
- **PC:** al crear un segmento que va por dentro de otro, propone añadirlo como parciales de ese.
- **Karoo:** aviso y pitido corto al pasar cada parcial, con la diferencia frente al PR y la Media 6 en
  verde, gris o rojo.
- **Karoo:** el campo *kST Perfil* marca los parciales con líneas discontinuas.
- **Karoo:** campo nuevo **kST Parcial**: lo que falta hasta el primero y, después, tu diferencia con el
  PR en el último parcial y lo que queda hasta el siguiente.

### Segmentos solapados

- Si empiezan o terminan varios segmentos a la vez, un solo aviso con todos («▶ Puerto + Rampa»).
- Ajuste nuevo en la app del Karoo: qué segmento muestran los campos cuando vas dentro de dos
  (**Meta**: el que antes termina, por defecto; **Largo**; **Inicio**). Se cronometran todos igual.

### Correcciones

- Emparejar el Karoo por WiFi desde la web daba siempre error 422 (desde la 0.5.0). Desde la línea de
  comandos sí funcionaba.
- Si el Karoo cambia de dirección en la red, el PC lo vuelve a encontrar sin emparejar otra vez.

### Otros

- El programa del PC se puede usar con Python (pipx) en Windows, Linux y macOS, sin descargar
  ejecutables.

## 0.9.0 · 5 de diciembre de 2026 · beta

- Guía **«Para empezar»** en el programa del PC y en la app del Karoo: qué falta para tenerlo todo listo.
- **Mis segmentos:** diferencia de cada pasada con el PR y con la Media 6.
- **Resumen:** pulso medio y máximo.
- **Actividades:** un clic enseña la ruta en un mapa; cada actividad puede tener nombre propio.
- Corregida la pestaña **Ruta**, que no cargaba en la 0.5.1.

## 0.5.1 · 5 de diciembre de 2026

- **Español e inglés:** la app del Karoo sigue el idioma del Karoo; el programa del PC tiene selector
  ES / EN. Manual en inglés.
- **Programa del PC sin instalar Python:** ejecutable para Windows (`Sk-kST.exe`) y Linux; doble clic
  abre la web.
- Aviso en la web cuando hay una versión nueva.
- Manual de usuario nuevo, con capturas.

## 0.5.0 · 4 de diciembre de 2026

- **Sincronización por WiFi**, sin cable: se empareja una vez con un código de 6 dígitos desde la app
  del Karoo.
- La app pide acceso a los archivos para que el PC pueda leer tus salidas por WiFi.
- El servicio WiFi se apaga al empezar una actividad: sin gasto de batería en ruta.

## 0.4.1 · 4 de diciembre de 2026

- Primera versión publicada, con actualizaciones automáticas desde GitHub.
- Icono nuevo: perfil de subida y bandera de meta.
- La salida y los avisos de aproximación solo cuentan en el sentido del segmento.
- Sincronización con el PC: el PC calcula el PR y la Media 6 a partir de tus actividades.
