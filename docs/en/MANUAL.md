# Sk-kST manual

<sub>🇪🇸 [Versión en español](../es/MANUAL.md) · The screenshots use demo data and show the Spanish
interface; in English the same screens appear with English texts.</sub>

**Sk-kST** (Karoo Segment Tracker) lets you create **your own segments** and follow them on the
**Hammerhead Karoo** in real time: time, PR, your recent average, the gap at every point, the
projected finish time and a profile with your position and your “ghost”. No subscriptions:
everything stays on your Karoo and your PC.

It has two parts that work together:

| Part | What for |
|---|---|
| **Karoo extension** | Data fields, alerts and map markers during the ride |
| **PC program** (Windows or Linux) | Create segments on your routes, keep your activities, compute PRs and averages, and sync with the Karoo over WiFi |

## Contents

1. [What you need](#1-what-you-need)
2. [Install on the Karoo](#2-install-on-the-karoo)
3. [Install on the PC](#3-install-on-the-pc)
4. [First steps](#4-first-steps)
5. [After every ride](#5-after-every-ride)
6. [The PC program](#6-the-pc-program)
7. [On the Karoo](#7-on-the-karoo)
8. [How it works](#8-how-it-works)
9. [Language](#9-language)
10. [Updates](#10-updates)
11. [Troubleshooting](#11-troubleshooting)
12. [Your data](#12-your-data)
13. [Uninstall](#13-uninstall)

---

## 1. What you need

- A **Hammerhead Karoo** with a recent system (Karoo OS 1.634 or later). Tested on the Karoo 3.
- A **PC with Windows or Linux**.
- The Karoo and the PC on the **same WiFi network** (your home one) to sync without a cable.
  Optional: a USB cable.
- Your rides as **FIT, GPX or TCX** files (the Karoo's own ones work; so do those you
  download from other services or devices).

## 2. Install on the Karoo

1. Install the extension with the **Hammerhead Companion** phone app, using the link to the latest
   version:
   `https://github.com/Sasker/Sk-kST/releases/latest/download/skkst.apk`
   (in Companion, the option to install an app from a link).
2. On the Karoo, open **Sk-kST** once from the apps menu.
3. **Restart the Karoo** (turn it off and on).
4. Add the fields to a data page: **Profiles → (your profile) → Pages → edit a page → add field →
   Sk-kST**. See [7. On the Karoo](#7-on-the-karoo).

Later versions install themselves: the Karoo offers them like any other app.

## 3. Install on the PC

**The usual way, nothing else to install:** from the
[latest release](https://github.com/Sasker/Sk-kST/releases/latest) download

- **Windows:** `Sk-kST-windows.zip`. Unzip it and open **Sk-kST.exe**.
- **Linux:** `sk-kst-linux.tar.gz`. Unpack it and open **sk-kst**.

A text window opens (leave it open while you use the program) and the program appears in your
browser. To close it, use the **Quit** button at the top right.

> Windows may warn that the program is not recognised (“Windows protected your PC”): press **More
> info → Run anyway**. It happens with programs that are not signed by a company.

**If you prefer Python** (3.11 or later), with [pipx](https://pipx.pypa.io):

```
pipx install "git+https://github.com/Sasker/Sk-kST.git@v0.12.0#subdirectory=tools"
sk-kst
```

(Replace `v0.12.0` with the latest version.)

## 4. First steps

### 4.1 Add your activities

![Activities](../img/web-actividades.png)

In the **Activities** tab, type the path of the folder where you keep your rides (for example
`D:\Activities`, or the folder where you unzipped your history from another service) and press **Add**.

- A **copy** of every ride is kept in your Sk-kST folder, without duplicates: the same ride arriving
  two ways (from the Karoo and from another copy) is stored once.
- The first time takes a few minutes if you have hundreds of rides; you will see the progress. After
  that, **Update my folders** only reads the new ones.
- Planned routes (without a time on every point) are not stored as activities.
- Activities **without GPS** (weights, indoor rides…) are stored too, with their duration and heart rate,
  if they last at least 5 minutes.

### 4.2 Pair the Karoo (only once)

1. On the Karoo, **Sk-kST** app → **Sync with the PC over WiFi**:
   - press **Allow file access (FIT)**, enable Sk-kST on the screen that opens and come back (so the
     PC can read your rides over WiFi);
   - press **Pair with a PC**: a 6-digit code appears.
2. On the PC, **Export to Karoo → Pair over WiFi** tab, type the code and press **Pair**. The PC
   finds the Karoo by itself; if not, also type the IP shown by the Karoo app.

### 4.3 Create your first segment

![Create segments](../img/web-crear.png)

1. **Create segments → Open a route** tab: choose a FIT, GPX or TCX that goes through the climb or
   stretch you want (or, from **Activities**, open a ride and press **✂ Create a segment on this
   route**).
2. Click on the route to mark the **start** and then the **finish** (or drag over the profile). You
   can move the markers.
3. Give it a **name** and press **Save segment**. Below you will see it looking for your efforts in
   all your activities and, when done, your PR and your average.

**Not sure where to start?** Open **Climbs you repeat**, on the same tab, and press **Find climbs**. It finds the ones
you have done on at least 3 days that are not a segment yet, the most repeated and with most elevation first. Click one
and it opens with the start and finish already set: adjust them if you like, name it and save.

- It counts the rides that go over **that same path, whole and in the same direction**.
- The first time it reads all your rides, which can take a few minutes if you have hundreds. After that, only the new ones.
- **If you split it** and save only the beginning or the end, it suggests **what is left** so you can make the other part.
- With **✕** you stop seeing one; you can bring them back below. Those with one of your segments in the middle come last.

### 4.4 Sync

![Export to Karoo](../img/web-exportar.png)

**Export to Karoo → ⇅ Sync with the Karoo** tab (the Karoo on, at home and with no ride in
progress). On your next ride you will see your segments on the Karoo.

## 5. After every ride

1. At home, with the Karoo on (WiFi) or connected by cable.
2. On the PC, **⇅ Sync with the Karoo** (in **Home** or **Export to Karoo**). It downloads the ride, computes your
   times and leaves your PRs and averages up to date on the Karoo.
3. When it finishes you will see **what has changed**: on each segment, your time, whether it is a PR, its rank and how much
   your AVG 6 goes down or up. The technical figures are in *Sync details*.

If you also keep rides from other devices in a folder, **Activities → Update my folders**: they
are not duplicated.

## 6. The PC program

The menu has two groups: on the left, **your rides** (Home, Activities and Tracking; Route and Compare show up when you open one);
on the right, **your segments** (My segments, Create segments and Export to Karoo).

| Tab | What it has |
|---|---|
| **Home** | Your last ride and **what it changed** on your segments (PR, rank among all your efforts and AVG 6), how you are, the week, and the month and year against last year's up to the same date. You can sync from here too |
| **Activities** | Your ride folders and the list of all your activities (distance, time, average speed, heart rate, elevation, load, effort, difficulty and efforts on segments). One click shows its route on the map below so you can recognise it; double-click or **View** opens it in **Route** |
| **Tracking** | How you are today, your totals and performance by **years, months and rides**, the tips for the week, the charts and the **athlete profile** |
| **Route** | A whole ride: map, profile coloured by grade, figures and the segments it goes through. You can give it your own **name or description** (file names are usually “Ride” or the device's) |
| **My segments** | All your segments on the map. When you pick one: only that stretch, coloured by grade, with its direction marked; its profile; **PR**, **AVG** (last 6) and the **trend**; its **splits**; and **all your efforts**, most recent on top, with their gap to the PR and to the AVG, their sector times and **View route** |
| **Create segments** | Open a route, mark start and finish, name and save. **＋ New segment** starts another one on the same route; the list below lets you edit an existing one |
| **Export to Karoo** | Sync, pair over WiFi and Karoo status (USB / WiFi) |

At the top right you choose the **theme**: light, dark or automatic (your browser's). It is remembered.

![Home: the last ride, how you are, the week and the year](../img/web-inicio.png)

![My segments](../img/web-segmentos.png)

![Route](../img/web-ruta.png)

**Activity type.** Each one is classified automatically (ride, indoor ride, walk or hike, run, swim,
weights, workout) from what the file says or, if it says nothing, by speed. If it is wrong, change it in
the drop-down shown when you pick it in **Activities** or in **Route**; **Automatic** goes back to the
detected one. Efforts on segments only count on rides: mark an activity as a walk and its efforts are
removed, and they come back if you change it to a ride.

**Remove an activity.** If you discard a ride on the Karoo, its file stays there and the program cannot know you discarded it. Open
it in **Route** and, at the end of the panel, press **Remove this activity**: its efforts are removed too, the PR and AVG 6 are worked
out again, and it is not imported again. The file is moved to the `quitadas` folder, inside the activities one.

**Difficulty.** Every ride has an index, in **Activities** and in **Route**: its kilometres plus the cost of
climbing (100 m of ascent count as 3.5 km, and more on ramps over 8%). Up to 30 is easy; up to 50, moderate; up
to 75, demanding; up to 110, hard; above, very hard. It measures the **route**, not how hard you went, and it
does not know whether the terrain is technical.

**Searching and exporting activities.** In **Activities**:

- **Filter** by name (also the one you give them), type and dates; in **More filters**, by distance, elevation, load or only
  the ones that go through your segments. The totals of what is filtered show above the list.
- **Sort** by clicking a column header; click again to reverse. *Effort* sorts by the hard part.
- **Time** is moving time; hover it to see it with stops.
- **⭳ Export to CSV** saves the activities on the list, in that order, to open them in a spreadsheet. It uses the format of the
  program's language: in English, commas between columns and a decimal point.

**Athlete profile** (**⚙ Athlete profile** button, at the top of **Tracking**). The zones, load and watts of the **Analysis**
come from here; if you change something you see it at once, also in old rides:

- **Weight:** one row each time it changes. It holds from that month until the next one.
- **Heart rate by year:** maximum, threshold and resting. In grey, what is estimated from your rides: the
  maximum is the highest you have held that year or the two before, so the real one may be somewhat higher
  (resting cannot be estimated: 60 is assumed). Type only what you know better.
  When a year starts there is nothing to do: the previous values are used until there are rides.
- **Zones:** by Karvonen (maximum and resting), by percentage of maximum or by percentage of threshold. You
  see the result below. For the Karoo's *Heart rate* field to use the same colours, set those limits in your
  Karoo profile.

**Ride analysis.** In **Route**, at the end of the panel, open **Analysis**:

- **Style:** recovery, easy, endurance, tempo or hard, from the points per hour, or **intervals** if the heart
  rate gives them away (similar efforts and the rest easy; it says how many and how long). It is also hard
  if you spend over 70 minutes in Z4 or Z5, even if the descents lower the average.
- **Load:** how demanding it was. **100 points equal one hour at your threshold**, so a long easy ride can be
  compared with a short hard one.
- **Heart-rate zones:** the time in each one and, if you like, the **heart rate drawn over the profile**. Under
  the profile, a band shows the zone of each stretch, below the one of your segments.
- **Climbs and segments:** your segments and the other climbs over 30 m and 3%, in order, with their time,
  metres per hour, heart rate and estimated watts. If a climb is almost the same as a segment, only the
  segment is listed; if it is longer or shorter, both are. Click one to zoom in on the map and the profile;
  **Show the whole route** goes back. Watts come from your climbing speed (from 4%, 3 minutes and without
  dips): use them to compare with yourself, not with a power meter.
- **Zones of a stretch:** when you pick a climb or a segment, the zones and the load become **those of that
  stretch only**, and its estimated **power zones** (Z1 to Z6) appear too, against a threshold worked out from
  your best climbs of 8 minutes or more. They are not estimated on the flat or downhill: they depend on the
  surface, the wind and your position, and the error would be huge.

![Analysis: heart-rate and power zones of a segment, with the map and the profile zoomed in](../img/web-analisis.png)

**Repeats.** If you ride the same segment twice or more in one ride, **Route** shows a card that compares them:

- The time of each one against the best, average and maximum heart rate, how long you rested before it and how low your heart
  rate went.
- Whether you were **even**, built up or faded. A fade of up to 8 % is the normal fatigue of intervals; with two efforts it
  only tells the difference.
- A chart of **where you lose time** along the segment, against the best one of that day.
- **Other days here:** the average of that ride against other days you repeated it.

Each segment's page has the list **Days with repeats**.

**Progress on a segment.** In **My segments**, open **Progress** on its page. One day's time depends on how
hard you went; to see your **fitness**, each effort is converted to the time you would have done **at your
usual heart rate there** (for example, “5:50 at 160 bpm”). If that time drops, you climb faster with the same
effort.

- On top, the last 12 months against the 12 before, and your best year.
- The chart has one dot per effort and the median of each year. Click a dot to open that ride.
- In the table, by year: best time, the typical one (median) and, on clear climbs, the W/kg estimated with
  your weight at the time.

A single day says little (heat, tiredness, a stop): look at the years with several efforts.

![Progress on a segment: time at the same heart rate, by effort and by year](../img/web-evolucion.png)

**Comparing two rides.** In **Route**, press **Compare**. It looks for your other rides on the same or a very
similar route and starts with the latest earlier one that is almost the same; pick another from the list. They
do not have to be identical: only the **stretches in common** count, in the same direction and without stops,
so a detour or another way home does not spoil the comparison.

- How much faster or slower you were, and whether it was **fitness** or **effort**, from the heart rate.
- Every climb and segment, with both times. Click to zoom in.
- On the map and under the profile, **green** where you gained time, **red** where you lost it and grey where
  you were level. The other route, as a dashed line.
- The line over the profile is your cumulative lead: above the dashed line, you are ahead.

![Compare: where you gained (green) and lost (red) time against another ride](../img/web-comparar.png)

**The Tracking tab.** On top, how you are today; below, the **Year by year** table, the tips and the charts. It answers
two different questions:

- **Performance, how fast are you?** Your speed **at the same heart rate** on your segments, all together. 100
  is your all-time average. On top, that of the last 3 months and what percentage it is of your best quarter.
  It is the closest thing to “being fit”, and it does not depend on how much you train.
- **Training, how much do you train?** The average load of about 6 weeks, weights and walks included. It rises
  slowly with consistency and drops if you stop, even if you are still fast. Other programs call it “fitness”.
- **Fatigue:** the load of the last week.
- **Freshness:** training minus fatigue. Negative, you are loading more than usual; positive, you have rested.
- **Hours per week or month**, split into easy, medium and hard effort.

**The Year by year table.** Click a year for its months, a month for its rides and a ride to open it. Each row reads in
three blocks: **what you did** (rides, km, moving time and elevation), **how you did it** (average and maximum heart
rate, effort and load) and **how it went** (average and top training, and performance).

- Three views: **Totals**, **Average per ride** and **Versus last year**. The last one compares the current year and month
  up to the same date.
- A **dash in Performance** means that period has few efforts with heart rate on your segments (3 are needed in a month
  and 5 in a year); hover over it to see how many. If you create segments on old routes, it fills in by itself:
  find candidates in **Create segments → Climbs you repeat**.
- The **type** filter changes the first two blocks; training always counts all your activities.

**Progress of the year.** Below the table, what you have accumulated day by day, one line per year: the current one in
orange and the previous one in blue. Choose distance, elevation, time or rides; hover to compare a date.

- **Goal:** type how much you want to do this year or the next. It shows as a straight line, and above it tells you whether
  you are ahead or behind, how much you need per week and where you would end at your current pace. You can have one per
  measure and per activity type (the table's filter). Leave it empty to remove it.
- **Last 30 days:** whether your volume is going up or down, without starting from zero every January.

Your goals also show in **Home**, with a mark where you should be today.

![Progress of the year: accumulated distance, one line per year, and the goal](../img/web-progresion.png)

**Records.** Your best ever and of the last 12 months, with the ride where you did it. Click a row for the best five. The
**type** filter of the table above applies here too.

- **In one ride:** the longest, with most elevation, longest in time, fastest (20 km or more), most difficult and highest load.
- **By weeks and months:** the ones with most distance and elevation, and your streak of weeks in a row with a ride.
- **Highest average heart rate** for 5, 10, 20, 30 and 60 minutes in a row.
- **Climbs:** your best estimated W/kg by how long the climb takes. Climbs with a stop of 20 seconds or more do not count.

If your last ride has a record, it shows with a ★ in **Home**.

![Records: your best ever and of the last 12 months](../img/web-records.png)

- **Tips:** what to do **this week** with the days you have. One ride is always **free**, your usual one; the
  second one is **intervals** if, resting, you would be fresh by Thursday or earlier (it says from which day), and
  **easy** otherwise, or if you are back from a break. The other way stays below, in case you prefer it.
  - **Intervals:** about 20 minutes of effort in repeats of 4 to 8, and the rest of the ride easy. If you have uphill
    segments of 3.5 to 9 minutes, it suggests them (“4 × Pine Hill”).
  - **They are ticked off by themselves:** the program recognises intervals from the heart rate: three or more
    efforts of similar length and, outside them, at least 85% of the time easy. **Route → Analysis** shows what it
    found.

  Above, **one single thing to improve**, with
  the figure behind it. Choose how many days you can ride (otherwise, your usual) and where. If you do not want
  to improve, press **Not interested** and it goes away.

**Freshness forecast.** The next 14 days, each with the freshness you would start that day with. If you touch nothing, it assumes you
rest and tells you from when you will be fresh (also in **Home**). Pick the days you plan to ride and whether they will be easy, usual
or hard, and you will see how you reach each ride: useful to decide what to do before an important day.

- **Easy** is a relaxed hour and a quarter; **usual** and **hard** are worked out from your bike rides of the last year.
- It only looks at load. What you pick is kept in the browser and changes nothing else.

![Freshness forecast with three planned rides](../img/web-prevision.png)

![Tracking: today's status, table by years and months, and tips](../img/web-seguimiento.png)

Choose from 3 months to your whole history at the top. Hover to see each day and click to open its ride. It is
a guide, not medical advice: if you feel unwell, rest even if the chart says otherwise.

The **threshold** is the highest heart rate you could hold for about one hour.

Hovering over a profile shows distance, altitude and grade (`1.23 km · 300 m · 4.6 %`). A notice
appears at the top when there is a new version of the program.

### Splits

A long segment (an 8 km climb) can have up to **5 splits**: intermediate marks with their split time.
In **My segments**, pick the segment and press **Add splits**; click on the profile wherever you want
each mark, give it a name if you like (“Hairpins”) and save. They must be more than 100 m from the
start and the finish, and 200 m apart.

- **They do not change the version**: the PR, AVG 6 and efforts are kept, and the sector times of your
  earlier efforts show up straight away.
- The **Splits** table shows each sector with the PR's time, your **best** sector (and which day) and
  the AVG 6 one. **Ideal** is the sum of your best sectors: what you would do by joining your best days.
- Each effort has a **▸ splits** drop-down with its cumulative time at each split, each sector's time (the
  green ones are your best sector) and its gap to the PR and to the AVG at each point.
- In the table, under each sector time of the PR and the AVG, the cumulative time from the start (`Σ`).
- If an old effort has no split times, **Find efforts** fills them in.
- When you create a segment that lies **inside** another one (the last km of a climb, say), the program
  offers to add it as splits of that segment instead of keeping two overlapping segments.

Splits reach the Karoo on the next sync.

## 7. On the Karoo

### 7.1 Data fields

In the page editor, the Sk-kST fields show changing examples so you can see every state and its
colours.

| Field | Shows |
|---|---|
| **Segment** | Name of the next or current segment, and the result when you finish |
| **Time** | Time inside the segment |
| **PR** · **AVG 6** | Your best time · the average of your last 6 efforts without stops |
| **Δ PR** · **Δ AVG 6** | Gap to your PR · to your average, **at the same point** of the segment (![green](../img/color/aviso-verde.svg) faster; ![red](../img/color/aviso-rojo.svg) slower; ![grey](../img/color/aviso-gris.svg) about the same) |
| **Projection** | Estimated finish time if you keep your pace: what the PR has left, faster or slower depending on how you are doing against it |
| **Remaining** | Distance to the finish (before starting, to the start). In km: `0.25` is 250 m |
| **Profile** | Segment profile coloured by grade, with your position (white) and your ghost's (blue). Splits are dashed lines |
| **Profile zoom** | Switches between the whole profile and **what is coming, enlarged**: what you cover in about 3 minutes (400 m to 1.5 km). A blue arrow tells if your ghost is outside that stretch. In the app you choose the split: 10 / 10 s, 12 / 6 s or always zoom |
| **Split** | Before the first split, the distance to it. Afterwards, your gap to the PR **at the last split** (coloured), held until the next one, and the distance to the next |
| **Heart rate** | Your heart rate, in your zone's colour (using the zones set up on the Karoo). With 5 zones: ![green](../img/color/verde.svg) ![lime](../img/color/lima.svg) ![yellow](../img/color/amarillo.svg) ![orange](../img/color/naranja.svg) ![red](../img/color/rojo.svg) |
| **Grade** | Smoothed current grade, in the colours shown below. Grey when stopped |
| **Speed** · **Ascent** | Smoothed speed (3 s average) · total ascent of the ride |
| **Temperature** | Coloured, from −5 °C or below to above 35 °C: ![purple](../img/color/lila.svg) ![blue](../img/color/azul.svg) ![light blue](../img/color/celeste.svg) ![green](../img/color/verde.svg) ![lime](../img/color/lima.svg) ![yellow](../img/color/amarillo.svg) ![orange](../img/color/naranja.svg) ![dark orange](../img/color/naranja-oscuro.svg) ![red](../img/color/rojo.svg) |
| **Gear** | Electronic shifting gear. ![orange](../img/color/naranja.svg) orange background on low battery, ![red](../img/color/rojo.svg) red when critical |
| **Composite** | Several values in one slot: PR \| AVG 6, Δ PR \| Δ AVG 6, Triple, HUD, Panel, **Free 3, 4 and 6**, Segment + progress and **Segment + HUD3, HUD4 and HUD6** (progress on top, cells below). In the configurable ones you choose the value of each cell in the Sk-kST app |

Ride data **in grey** is the last value there was, not a current one: it happens when paused and for a moment when you
return to the page. If a sensor stops sending data while riding, `--` shows after 10 seconds.

Grade colours, the same in **Grade**, in **Profile** and in the PC program's profiles:

![Colours by grade and sample profile](../img/pendiente-colores.svg)

Pages are laid out as you like, mixing segment and ride values. Two ideas: several fields with everything
in view (*Segment + HUD3*, *Panel* and *Profile*, in the screenshots below) or few fields and a large
profile (*Segment + HUD6* and *Profile*). The gear, in orange, warns of a low battery:

<img src="../img/karoo-perfil-grande.png" width="180">

### 7.2 During the ride

| Approach | Faster | Slower | New PR | Voided |
|---|---|---|---|---|
| <img src="../img/karoo-aproximacion.png" width="150"> | <img src="../img/karoo-mejor.png" width="150"> | <img src="../img/karoo-peor.png" width="150"> | <img src="../img/karoo-nuevo-pr.png" width="150"> | <img src="../img/karoo-anulado.png" width="150"> |

The white dot is you and the blue one, your ghost: if it is behind, you are beating it.

| Moment | What happens |
|---|---|
| You approach a start | The fields show the coming segment and, at **100 m**, an alert with your PR and your average. Only if you are heading **towards** the start and in its direction |
| You cross the start | A beep and an “▶ name” alert once you are a few metres into the segment. Time counts from the line |
| You pass a split | A short beep and an “S1 · 6:32” alert with your gap to the PR and the average, in green, grey or red |
| You finish | Two short notes, your time and whether you beat **your average** (green, grey or red); if it is a PR, a tune and “★ NEW PR!” in gold |
| You leave the course or skip a stretch | The attempt is voided (low beep and purple alert) |

Colours always mean the same, in alerts and fields:

| Colour | Meaning |
|---|---|
| ![blue](../img/color/aviso-azul.svg) Blue | Information: coming up, starting or your first effort |
| ![green](../img/color/aviso-verde.svg) Green | Better |
| ![grey](../img/color/aviso-gris.svg) Grey | About the same |
| ![red](../img/color/aviso-rojo.svg) Red | Worse |
| ![gold](../img/color/aviso-dorado.svg) Gold | New PR |
| ![purple](../img/color/aviso-morado.svg) Purple | Voided, or off the course |

![Alerts: 100 m before the start, split, new PR, finish better and worse than your average, and voided](../img/karoo-avisos.png)

On the **map** you will see two markers per nearby segment: “kST start” and “kST finish”.

**Overlapping segments** (one inside another, or sharing a stretch): all of them are timed, each with
its own PR and average. The fields show one, the one you choose in the settings (by default, the first
to finish). If they start or finish together, a single alert joins them: “▶ Climb + Ramp”.

### 7.3 Settings (Sk-kST app)

Field refresh, colour threshold (how many seconds count as “the same”), projection and ghost
reference (PR or average), which segment the fields show when several overlap, how long *Profile zoom* shows each view, how long the result is
shown, the distance at which the approach starts,
beeps, alerts, map markers, the cells of the composite fields and WiFi sync.

## 8. How it works

- **PR**: your best time on the segment.
- **Stops**: if you are stopped for 20 seconds or more in a row inside the segment, **the time, the PR and the rank do not
  change**: stopping counts too. But the effort is marked (“⏸ 1:08 stopped · 15:25 moving”) and is not used to compare: not in
  AVG 6, nor in the trend, Progress, Performance or repeats. The PC works it out: after an effort with a stop, the Karoo's AVG 6
  may differ until you sync.
- **AVG 6**: the average of your **last 6 efforts without stops**, by date (not the 6 best). With fewer than three without
  stops, all of them count. It tells you
  how you are doing *lately*.
- **Trend**: compares the average of the last 6 with that of the last 10: “↓ improving” or
  “↑ getting slower” and by how much.
- **Checkpoints**: control points along the segment. You must pass all of them, in order, without
  leaving the course; that way shortcuts do not count.
- **Direction**: a segment has a direction. Riding it the other way neither counts nor alerts.
- **Editing a segment**: if you change its start, finish or checkpoints, it is a new segment as far
  as times go: the PR and the average start from zero (old efforts are kept in the history).
- **Who is in charge**: the PC. When syncing, the PC computes your times from your rides and the
  Karoo ends up with the same. Test or simulated rides are detected and do not count.

## 9. Language

Sk-kST speaks Spanish and English:

- **Karoo**: follows the Karoo's language (Spanish if it is set to Spanish, English otherwise).
  English uses a decimal point (`0.25`) and Spanish a comma (`0,25`).
- **PC program**: the **ES / EN** selector at the top right of the page. The first time it uses your
  browser's language.
- **Command line** (`sk-kst`): the system language. To force one, set the variable
  `SK_KST_LANG=en` (or `es`).

## 10. Updates

- **Karoo**: it offers new versions like any other app.
- **PC**: the program shows a notice at the top when there is a new version; download it from the
  same page. Your data is kept.

## 11. Troubleshooting

| Symptom | What to do |
|---|---|
| The Sk-kST fields do not appear on the Karoo | Open the Sk-kST app once and restart the Karoo |
| The fields say “No segments nearby” | There are no segments within about 5–10 km, or you have not synced yet (the app shows how many segments it has) |
| The fields only show “--” with the ride running | No GPS yet |
| The PC does not find the Karoo over WiFi | Karoo on, on the same WiFi and **with no ride in progress** (Sk-kST's WiFi turns off during the ride). If it still does not find it, type the IP the Karoo app shows when pairing |
| “The Karoo does not recognise this PC” | Pair again (new code in the Karoo app) |
| “The Karoo does not allow reading its activities” | In the Sk-kST app on the Karoo, **Allow file access** |
| The 100 m alert does not show | Check that alerts are on. When very fast, the start alert may come straight away |
| Windows will not open Sk-kST.exe | **More info → Run anyway** |

## 12. Your data

- Everything stays on your PC and your Karoo; Sk-kST does not send your data anywhere. It only checks
  GitHub for a new version.
- On the PC, in the `.sk-kst` folder of your user (`%USERPROFILE%\.sk-kst` on Windows, `~/.sk-kst`
  on Linux): `library` (segments, PRs, averages, efforts) and `activities` (copies of your rides).
  Back up that folder.
- WiFi sync only works on your local network and with a paired PC.

## 13. Uninstall

- **Karoo**: uninstall Sk-kST like any app (its data on the Karoo is deleted; the PC's stays).
- **PC**: delete the program. If you also want to delete your data, delete the `.sk-kst` folder of
  your user.

---

More details (in Spanish): [field specification](../CAMPOS.md) · [development](../DESARROLLO.md) ·
[MIT](../../LICENSE) licence.
