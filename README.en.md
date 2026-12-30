# Sk-kST · Karoo Segment Tracker

<sub>🇪🇸 [Español](README.md)</sub>

<img src="karoo/release/skkst.png" alt="Sk-kST" width="96" align="right">

**Your own segments on the Hammerhead Karoo**, in real time and with no subscriptions. You create
them on the PC on your routes, they sync with the Karoo over WiFi and, when you ride through them,
you see:

- the time on the segment, your **PR** and your **recent average** (AVG 6);
- the **gap** to both at every point, in colour, and the **projected** finish time;
- the distance left and a **profile** coloured by grade with your position and your ghost's;
- alerts when approaching, starting and finishing, and the start and finish marked on the map.

On the PC you also keep all your rides (without duplicates) and see the effort history of every
segment, the trend of your times and a summary by year and month. Everything stays on your PC and
your Karoo.

![My segments: the stretch on the map, its profile by grade, PR, average, trend and every effort](docs/img/web-segmentos.png)

The PC program also **analyses how you train**, with just your heart rate and no subscriptions: style, load and
zones of each ride, climbs with estimated watts, whether you climb faster at the same heart rate, comparison
with other times you rode the same route, and tips for the week depending on the days you can ride.

![Tracking: today's status, table by years and months, and tips](docs/img/web-seguimiento.png)

On the Karoo, the same fields at each moment of the segment. The white dot is you and the blue one, your
“ghost” (*Segment + HUD3*, *Panel* and *Profile*):

| Approach | Faster | Slower | New PR | Voided |
|---|---|---|---|---|
| <img src="docs/img/karoo-aproximacion.png" width="150"> | <img src="docs/img/karoo-mejor.png" width="150"> | <img src="docs/img/karoo-peor.png" width="150"> | <img src="docs/img/karoo-nuevo-pr.png" width="150"> | <img src="docs/img/karoo-anulado.png" width="150"> |

Each page is laid out as you like, mixing segment and ride values (heart rate, grade, gear,
temperature…). For example, with just *Segment + HUD6* and a large *Profile*:

<img src="docs/img/karoo-perfil-grande.png" width="180">

<sub>Screenshots with demo data, showing the Spanish interface (in English the same screens appear
with English texts).</sub>

## Download

From the **[latest release](https://github.com/Sasker/Sk-kST/releases/latest)**:

| For | File |
|---|---|
| Karoo | `skkst.apk` (install it with the Hammerhead Companion app; it then updates itself) |
| Windows PC | `Sk-kST-windows.zip` → `Sk-kST.exe` |
| Linux PC | `sk-kst-linux.tar.gz` → `sk-kst` |

**Without downloading executables:** the PC program (the web app) also runs directly with Python 3.11 or
later on **Windows, Linux and macOS**. With [pipx](https://pipx.pypa.io):

```
pipx install "git+https://github.com/Sasker/Sk-kST.git@v0.11.0#subdirectory=tools"
sk-kst
```

`sk-kst` opens the web app in your browser. Replace `v0.11.0` with the latest release; to update, run the
command again with `--force`.

## Documentation

- 🆕 **[What's new](CHANGELOG.en.md)**: what each version brings.
- 📘 **[User manual](docs/en/MANUAL.md)**: install, first steps, sync, the fields and
  troubleshooting.
- 📐 [Data fields](docs/CAMPOS.md) (Spanish): detailed specification of fields, alerts and settings.
- 🛠️ [Development](docs/DESARROLLO.md) (Spanish): build, test, command line and release.

## How it is built

| Part | Contents |
|---|---|
| [`karoo`](karoo) | [karoo-ext](https://github.com/hammerheadnav/karoo-ext) extension in Kotlin: segment engine, fields, alerts, map and WiFi sync |
| [`tools`](tools) | PC program in Python: local web app, segments, activities, PR and average computation, sync |
| [`shared/format`](shared/format) | PC ↔ Karoo data contract (schemas, examples, parity scenarios and WiFi protocol) |

- **Battery**: the Karoo only watches the segments in its area (cells of ~5 km) and spaces out the
  checks according to the distance to the nearest start; Sk-kST's WiFi turns off during the ride.
- **Anti-cheating**: start and finish lines perpendicular to the course, checkpoints in order and
  direction of travel.
- **Bilingual**: Spanish and English on the Karoo, the web app and the command line.
- **The PC is in charge**: it computes the times from your rides and leaves the Karoo the same;
  simulated rides are detected and do not count.

## Licence

[MIT](LICENSE). It includes code and colours adapted from Barberfish (Apache 2.0):
[third-party notices](karoo/app/src/main/assets/THIRD_PARTY_NOTICES.txt).

## Acknowledgements

Sk-kST has learned a lot from other open projects, most of them extensions from the Karoo community:

- [Barberfish](https://github.com/jpweytjens/Barberfish): the zone and grade colours and the grade smoothing, which
  we use adapted.
- [KDoubleType](https://github.com/lockevod/Karoo-KDoubleType) and VinHKE: the idea of putting several values in one
  field.
- [Headwind](https://github.com/timklge/karoo-headwind): an example of how to draw only what is on screen and how to
  publish an extension with updates.
- [Elevate](https://github.com/thomaschampagne/elevate): the idea of the year's progress against other years and a goal, in
  the PC program.
- [karoo-ride-replay](https://github.com/lgangitano/karoo-ride-replay): we use it to test the segments without leaving home.

They are independent projects: they are not related to Sk-kST and do not endorse it.
