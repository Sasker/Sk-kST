# What's new

🇪🇸 [Español](CHANGELOG.md)

What each published version of Sk-kST brings, most recent first. Every version includes the Karoo app
and the PC program; download them from [Releases](https://github.com/Sasker/Sk-kST/releases).

## Unreleased

Nothing yet.

## 0.12.0 · 31 December 2026

- **Karoo, data no longer disappears when you change page or pause:** the last value shows in grey until the new one
  arrives, and grade keeps being worked out even when it is not on screen.
- **PC, remove an activity** (at the end of its panel, in Route): for tests or rides you discarded on the Karoo, which keeps the
  file. Also, syncing now recognises replays of just a few minutes.
- **PC, it opens sooner:** the program waited about 2.5 seconds too long on start.
- **PC, menu in two groups:** your rides on the left (Home, Activities, Tracking) and your segments on the right (My segments,
  Create, Export to Karoo).
- **PC, freshness forecast** (in Tracking): how you will be on each of the next 14 days if you rest or depending on the rides you plan.
  Home tells you from which day you will be fresh.
- **PC, records** (in Tracking): your best ever and of the last 12 months by ride, week and month, of sustained heart rate and on
  climbs. If your last ride has one, it shows in Home. Climbs with a stop no longer count towards your threshold watts.
- **PC, stops inside a segment:** if you stop for 20 seconds or more, the time and the PR stay the same, but the effort is marked
  (“⏸ 1:08 stopped · 15:25 moving”) and does not count for AVG 6, the trend, Progress or Performance. The first time you open
  the program your activities are recalculated on their own (a few minutes if you have hundreds); then sync so that the Karoo gets
  the new averages.
- **PC, Activities:** the list also shows maximum heart rate, load and effort; you can filter by dates, distance, elevation and
  load, with the totals of what is filtered, and export it to **CSV**.
- **PC, repeats:** if you ride a segment several times in the same ride, the route compares them: times, heart rate, rests,
  where you lose time and how they stand against other days.
- **PC, progress of the year and goals** (in Tracking): distance, elevation, time or rides accumulated against other years
  and your goal, and the last 30 days. Goals also show in Home.
- **PC, *Climbs you repeat*** (in Create segments): it finds in your rides the climbs you do again and again that are not a
  segment yet. One click opens them already marked, ready to save.

## 0.11.0 · 30 December 2026

- **Karoo, new *Profile zoom* field:** switches between the whole profile and **what is coming, enlarged** (400 m to
  1.5 km, depending on your speed). It can also stay always zoomed.
- **PC, *Home* screen:** your last ride and **what it changed** on your segments, how you are, the week and how the year is
  going. It is the first thing you see when you open the program, and you can sync from there too.
- **PC, light or dark theme:** a selector at the top, next to the language. On automatic it follows the browser's, as before.
- **PC, when syncing** it tells what has changed (“You beat your PR by 0:12 · AVG 6: 5:13, down 0:14”) instead of only how
  many files it downloaded.
- **PC, *Tracking* tab:** it joins Summary and Fitness. A single table by **years, months and rides** with what you did, how
  and how it went, and three views: totals, average per ride and **versus last year** up to the same date. The athlete
  profile is now a button at the top.

## 0.10.1 · 29 December 2026

- **Grade colours** (Grade, Profile and PC program): they change at 2, 4, 7, 10, 13, 16 and 19%, with a new **maroon**
  step between red and purple. Ramps are easier to tell apart.
- **Karoo, all fields:** data showed up to one second later than it should. Now the last value received is always the
  one drawn.
- **Karoo, Profile:** no more header with grade and elevation, which was hard to read; the drawing gets taller. It is
  also redrawn far less often (from about 48 to about 14 times a minute), to use less battery.
- **PC, tips:** intervals are more flexible (repeats of 4 to 8 minutes) and adapt to **your segments** (“4 × Pine
  Hill”); it says from which day you will be fresh and keeps the other option at hand.
- **PC, detects intervals** from the heart rate (similar efforts and the rest easy) and shows them in the ride's
  analysis. Before, it only looked at the length and how hard it was.

## 0.10.0 · 27 December 2026

The first time you open the PC program it will recalculate your activities: a few minutes if you have hundreds.

### PC: how you train

- **Ride analysis** (in Route, collapsed): style, load, time in each heart-rate zone, your segments and
  the other climbs with their pace and estimated watts (click to zoom in and see their
  heart-rate and estimated power zones), and the heart rate and its zones drawn on the profile.
- **Progress on each segment** (on its page, collapsed): whether you climb faster **at the same heart
  rate**, year by year, with your best year and the estimated W/kg.
- **Compare rides** (button in Route): it finds the ones you did on the same or a very similar route and
  tells where you gained or lost time, only on the stretches in common and without stops.
- **Fitness tab:** performance on your segments at the same heart rate (how fast you are), training, fatigue
  and freshness (how much you train), hours by effort and a yearly summary.
- **Tips** (in Fitness): what to do each week depending on the days you can ride and how loaded you are, and
  one single thing to improve, from your history.
- **Route difficulty:** an index from distance, climbing and ramps, in Route and in Activities, which can now
  be sorted by any column.
- **Athlete profile** (in Summary): weight by period; maximum, threshold and resting heart rate by year,
  estimated from your rides if you do not type them; and zones by Karvonen, by maximum or by threshold.

### PC: everything else

- **Average speed fixed:** in files from some devices (those that do not update the position every second) the
  moving time came out halved and the average speed almost doubled. It was also slightly short on the
  Karoo. When you open the new version, your activities are recalculated once, automatically.
- **Activity type:** ride, indoor ride, walk, weights… detected automatically, and you can change it.
  Activities and Summary can be filtered by type, and activities without GPS are stored too.
- **GPX files with points without position** (indoor rides, watches without signal): they no longer fail to
  import.
- **Syncing after a replay:** if the stable app timed a simulated ride (karoo-ride-replay), its effort could
  get in as a false PR. The PC now discards it.
- **PC from the terminal:** closing with Ctrl+C no longer shows a Python error; it says “Sk-kST closed.”.

### Karoo

- **Ride values:** six new fields, on their own or as a cell of any configurable composite:
  **Heart rate** (your zone's colour), **Grade** (smoothed, coloured), **Speed** (3 s average), **Ascent**,
  **Temperature** (nine colours) and electronic shifting **Gear** (orange on low battery, red when
  critical). Colours and smoothing from [Barberfish](https://github.com/jpweytjens/Barberfish).
- **Segment + HUD:** now with **3, 4 or 6 cells**. The 6-cell one is the former “Segment + panel”:
  it stays on your pages with the cells you chose.
- **Free composites:** **Free 3**, **Free 4** and **Free 6** (3 + 3), always horizontal.
- **Clearer alerts:** each colour means one thing (blue information, green better, grey about the same, red
  worse, gold new PR, purple voided). Finishing without a PR is no longer always grey: the alert says
  whether you beat your average, with two short notes.
- **Profiles in the Grade colours:** the Profile field and the PC program's profiles and maps use the same
  bands (green from −2 to 4%, purple from 20%).
- **Larger numbers:** values use the native fields' narrower typeface and fill the cell better:
  in three columns they grow by 30 to 50%.
- **Page editor samples:** the ghost was drawn the wrong way round (in front when you were faster). During
  rides it was always right.

## 0.9.3 · 12 December 2026

- **More realistic projection:** it now takes your pace into account. It used to assume you would ride
  the rest at the PR's pace; now, if you are 10 % faster than the PR, it assumes you will keep it up
  (respecting where the climbs are). On real efforts the average error drops from 79 s to 65 s, and far
  more when you ride very differently from the PR.
- **My segments:** each effort's splits, in a drop-down with the cumulative time, each sector's time and
  the gap to the PR and to the AVG at each split. The splits table also shows the PR's and the AVG's
  cumulative time at each point.
- **Shorter new-version notices** on the Karoo: a few lines and one screenshot; the details, here.

## 0.9.2 · 7 December 2026

### Splits

A long segment (a climb, say) can have up to **5 splits**: intermediate marks with their split time.
They do not change the segment's version, so the PR, AVG 6 and efforts are kept.

- **PC:** added with a click on the segment's profile, with an optional name (“Hairpins”).
- **PC:** sector table with the PR's time, your best sector (and which day), the AVG 6 one and the
  **Ideal** (the sum of your best sectors). Each effort shows its sector times.
- **PC:** when you create a segment that lies inside another one, it offers to add it as splits of that
  segment.
- **Karoo:** alert and short beep at each split, with your gap to the PR and the AVG 6 in green, grey or
  red.
- **Karoo:** the *kST Profile* field marks the splits with dashed lines.
- **Karoo:** new **kST Split** field: the distance to the first split and, afterwards, your gap to the PR
  at the last split and the distance to the next one.

### Overlapping segments

- When several segments start or finish together, a single alert with all of them (“▶ Climb + Ramp”).
- New setting in the Karoo app: which segment the fields show when you are inside two (**Finish**: the
  first to finish, by default; **Longest**; **Start**). All of them are timed anyway.

### Fixes

- Pairing the Karoo over WiFi from the web always failed with a 422 error (since 0.5.0). It worked from
  the command line.
- If the Karoo changes address on the network, the PC finds it again without pairing again.

### Other

- The PC program can be used with Python (pipx) on Windows, Linux and macOS, without downloading
  executables.

## 0.9.0 · 5 December 2026 · beta

- **“Getting started”** guide in the PC program and in the Karoo app: what is missing to have everything
  ready.
- **My segments:** each effort's gap to the PR and to the AVG 6.
- **Summary:** average and maximum heart rate.
- **Activities:** a click shows the route on a map; each activity can have its own name.
- Fixed the **Route** tab, which did not load in 0.5.1.

## 0.5.1 · 5 December 2026

- **Spanish and English:** the Karoo app follows the Karoo's language; the PC program has an ES / EN
  selector. English manual.
- **PC program without installing Python:** executable for Windows (`Sk-kST.exe`) and Linux; a double
  click opens the web app.
- Notice in the web app when there is a new version.
- New user manual, with screenshots.

## 0.5.0 · 4 December 2026

- **WiFi sync**, no cable: pair once with a 6-digit code from the Karoo app.
- The app asks for file access so the PC can read your rides over WiFi.
- The WiFi service switches off when a ride starts: no battery drain on the road.

## 0.4.1 · 4 December 2026

- First published version, with automatic updates from GitHub.
- New icon: climb profile and finish flag.
- The start and the approach alerts only count in the segment's direction.
- Sync with the PC: the PC computes the PR and AVG 6 from your activities.
