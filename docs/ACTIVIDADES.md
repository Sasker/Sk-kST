# Importar actividades: propuesta

Estado: **en parte hecho** (2026-11-27). Ya existe la **carpeta de actividades** con copias sin
duplicados, la pestaña **Actividades** del editor (añadir carpeta o ficheros) y el historial completo
de pasadas. También `sk-kst karoo sync` (2026-11-28), que baja las salidas del Karoo por cable (apartado 2a).
Falta importar el archivo de Strava (`activities.csv`) y la API de Strava.

Decidido:

- Carpeta: `~/.sk-kst/activities` (copia de cada salida; se puede cambiar con `SK_KST_ACTIVITIES`).
- Duplicados: misma hora de inicio (±60 s) y distancia (±10 %), o el mismo fichero. Gana el FIT.
- Las pasadas anuladas no se guardan en el historial.

## Objetivo

Tener **una carpeta personal de actividades** con todas tus salidas, desde la primera, y que se
vaya completando sola con las nuevas. Así **Buscar mis tiempos** (PR y Media 6) siempre trabaja
con el historial completo.

```
C:\Users\Sasker\.sk-kst\activities\        (o la carpeta que elijas, p. ej. D:\Actividades)
├─ 2021\
│  └─ 2021-04-11_0912_Primera salida.fit
├─ 2026\
│  ├─ 2026-11-20_0805_Castellar.fit
│  └─ 2026-11-22_0930_Medio Bomberos.fit
└─ index.json      registro de lo importado (origen, id, fecha, huella) para no duplicar
```

**Nombre de cada fichero**: `AAAA-MM-DD_HHMM_<nombre>.<ext>`, en carpetas por año. Se ordena solo por
fecha y se lee bien en el explorador. El formato original (FIT, GPX o TCX) se conserva tal cual.

**Sin duplicados**: la misma salida puede llegar de Strava y del Karoo. Se reconoce por la **hora de
inicio** (con ±60 s de margen) y la distancia, y se guarda una sola copia, la más completa, con
preferencia por el FIT original.

## 1. Importación inicial: archivo de Strava (una sola vez)

Strava genera un `.zip` con todo tu historial (Ajustes → Mi cuenta → *Descargar o eliminar tu
cuenta* → *Solicitar tu archivo*). Dentro hay:

- `activities.csv`: una fila por actividad, con id, fecha, nombre, tipo y nombre del fichero.
- `activities\`: los ficheros originales, muchos comprimidos (`.fit.gz`, `.gpx.gz`, `.tcx.gz`, `.gpx`).

Comando propuesto:

```powershell
sk-kst activities import D:\Descargas\export_12345678.zip
```

Qué hará:

1. Leer `activities.csv` y quedarse solo con las salidas de **ciclismo**
   (`Ride`, `GravelRide`, `MountainBikeRide`, `EBikeRide`). Las virtuales (`VirtualRide`) se excluyen
   por defecto, porque no tienen GPS real.
2. Descomprimir los `.gz` al vuelo.
3. Guardar cada actividad con el nombre y la carpeta de arriba. Las que ya estén importadas se saltan.
4. Al terminar, ejecutar **Buscar mis tiempos** solo sobre las actividades nuevas.

Opciones: `--all-types` (todas las actividades) y `--dry-run` (enseñar qué haría sin copiar nada).

En el editor visual: un botón **Importar archivo de Strava** en la pestaña Actividades.

> Los ficheros `.gz` ya se leen directamente (desde el 2026-11-25), igual que los TCX de Strava con
> espacios antes de la cabecera XML.

## 2. Mantenerla al día: dos fuentes

### 2a. Desde el Karoo por cable (lo más fiable)

El Karoo guarda cada salida como FIT original en `/sdcard/FitFiles/` (**comprobado** en tu Karoo el
2026-11-26: 148 ficheros). Esa carpeta es solo de lectura para Sk-kST: los FIT de prueba para
karoo-ride-replay van a `Download`.

```powershell
sk-kst karoo sync    # hecho: baja, calcula y envía el paquete forzado
```

1. `adb` lista los FIT del Karoo y descarga solo los que no estén ya en la carpeta.
2. Los renombra con el formato estándar.
3. Ejecuta Buscar mis tiempos sobre las actividades nuevas.

Es el FIT original de mayor calidad, sin depender de internet ni de Strava.

### 2b. Desde Strava por internet (sin cable)

Strava ofrece una API gratuita, también para cuentas sin suscripción.

- **Preparación una vez**: creas tu propia "aplicación" en strava.com/settings/api (2 minutos; obtienes
  un *client id* y un *secret*) y autorizas el acceso a tus actividades.
- **Uso**:
  ```powershell
  sk-kst activities strava
  ```
  Descarga las actividades posteriores a la última sincronización.

Limitaciones:

- La API **no entrega el fichero original**, sino los datos (posición, tiempo, altitud). La herramienta
  los guarda como FIT, y para segmentos y tiempos es suficiente.
- Hay límite de peticiones (unas 100 cada 15 min y 1000 al día). Basta para el día a día; para el
  histórico completo está el archivo de Strava del punto 1.
- Las credenciales se guardan solo en tu PC (`~/.sk-kst/strava.json`, fuera del repositorio).

Si el Karoo sube automáticamente a Strava, con esta opción basta: cada salida llega sola.

### 2c. Automático con la sincronización WiFi (fase 4)

Cuando exista la sincronización por WiFi, el Karoo enviará **sus pasadas por segmentos** (no las
actividades completas). La extensión no puede leer los FIT del Karoo sin pedir acceso a todo el
almacenamiento, y no queremos pedir ese permiso. Para tener las actividades completas se usarán 2a
o 2b.

## Flujo recomendado

| Cuándo | Qué hacer |
|---|---|
| Una vez | `sk-kst activities import <zip de Strava>`: todo tu historial, PR y Media 6 calculados |
| Tras cada salida (o cada pocos días) | `sk-kst activities strava` si quieres sin cable, o `sk-kst activities karoo` con el Karoo conectado |
| En el editor | Botón **Actualizar actividades** que hace lo anterior y recalcula tiempos |

## Decisiones pendientes

1. Carpeta: `~/.sk-kst/activities` o una tuya (p. ej. `D:\Actividades`).
2. ¿Excluir las salidas virtuales? (propuesta: sí, salvo con `--all-types`).
3. Para el día a día, ¿Strava (sin cable, requiere crear la app de API) o Karoo por cable, o ambos?
