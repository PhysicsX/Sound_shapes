# Sound Shapes

Sound-reactive geometric visuals for techno. Live from your audio interface or from a
recorded file. Shows on screen and can be saved as an MP4 video with the sound.

## Install (once)

```
pip install -r requirements.txt
```

## Run

| What | Command |
|---|---|
| Live from default input | `python sound_shapes.py` |
| List audio devices | `python sound_shapes.py --list-devices` |
| Live from a specific input | `python sound_shapes.py --device 3` (or set `device` in config.toml) |
| Play a file and show visuals | `python sound_shapes.py --file set.wav` |
| Record while playing (live or file) | add `--record out.mp4`, or press **V** to start/stop |
| Render a file to video (frame-perfect) | `python sound_shapes.py --file set.wav --render out.mp4` |
| Render only part of a file | `... --render out.mp4 --start 60 --duration 30` |
| Render without a window (faster) | add `--hidden` |
| Same random result every render | add `--seed 7` (any number) |
| Use another settings file | `--config mysetup.toml` |
| Only some scenes, in your order | `--scenes kaleido,sacred,hypno` (switched-off scenes work too) |
| List all scenes (on/off) | `--list-scenes` |
| File size / quality | `--bitrate 6M` (default; `4M` smaller, `10M` better) or `--crf 20` (constant quality) |
| Frames per second | `--fps 30` (half the frames: faster render, smaller file) |
| Any size | add `--size WxH`, e.g. `--size 300x300`, `--size 1080x1920` (Shorts), `--size 1080x1350` (Instagram portrait). Videos need even numbers, so odd sizes are trimmed by 1 pixel (301x177 -> 300x176). |

`--render` steps through the file frame by frame, so the video is perfectly in sync
even if your computer can't draw it in real time. `--record` / **V** captures what's on
screen in real time, together with the incoming sound.

## The sacred-geometry journey (genesis)

One continuous piece instead of separate scenes - every stage grows out of the one before:

point → circle → Vesica Piscis → Seed of Life → Flower of Life → Fruit of Life → Metatron's Cube
→ the cube rises out of Metatron's lines in 3D → star tetrahedron → octahedron →
icosahedron + dodecahedron → everything folds back into the point (in the next palette) → again.

```
python sound_shapes.py --config journey.toml --file song.wav --render journey.mp4
```

Timing follows the beat: each stage lasts a number of beats (`[layers.genesis] beats`), one full
cycle is 172 beats (~1:20 at 130 BPM). `speed = 0.5` makes the journey twice as slow (good for
long sets), `palettes` sets the colour of each cycle, `camera` starts close on the point and pulls
back as the figure grows. In config.toml it is also available as the scene "genesis" (switched off).

## Scenes, layers and the look

The look changes automatically every 32 kicks (8 bars). Each **scene** sets its own
palette, layers, shapes, mirror/kaleidoscope, feedback and glow. Enabled by default:

| Scene | What you see |
|---|---|
| prism | 3D crystal solids seen through an 8-slice kaleidoscope |
| spirograph | morphing spirograph curves, slowly spiralling |
| kaleido | four-way mirror spiralling inwards |
| sacred | Flower of Life + Metatron's Cube, rings light up with the bands |
| whirl | fractal pursuit spirals flying towards you |
| crystal | particle streams folded into a 6-slice kaleidoscope |
| polyhedra | nested 3D wireframe solids turning with the bands |
| rosette | spirographs and fractals in a 12-slice kaleidoscope |
| mandala | rotating rosettes breathing with each band, waveform ring |
| warp | infinite zoom tunnel with particles rushing past |
| spectral | spectrum ring and waveform sinking away |

Switched off (set `enabled = true` to use them): the hypnotic scenes **hypno, vortex, moire,
abyss, lotus, hypnoprism** and the simple-shape scenes nebula, embers, circuit.

**Hypnotic motion** (in `[post]`, off by default, per scene too): `breathe` (smooth zoom locked
to the beat), `swirl` (vortex warp), `kick_zoom`, and `[scenes] crossfade_s` for dissolves.

**Layers** (combine any in a scene): `spiral` (hypnotic spiral), `rings` (endless rings +
moire), `solids` (3D polyhedra), `spiro` (spirographs),
`sacred` (Flower of Life / Metatron), `fractal` (whirl spirals), `mandala`, `particles`,
`constellation`, `waveform`, `tunnel`, `spectrum`, `grid`, `shapes`, `glitch`.

**Colours:** scenes use natural, cinematic palettes (gold_leaf, silver, copper, ocean, moss,
ember, film, ink, aurora) and film-style grading in `[post]`: `saturation`, `filmic`
(soft highlights), `contrast`, `exposure`, and `shadows_tint` / `highlights_tint` (cool
shadows + warm highlights). For the earlier neon look use the palettes deep, gold, ice,
acid, violet, fire, mono and set `saturation = 1`, `filmic = 0`, `tint_strength = 0`.

**Kaleidoscope:** `mirror = "kaleido"` with `kaleido_slices` (6, 8, 12 ...) works on any scene.

**The look** is set in `[post]` and can be changed per scene:
glow, feedback (zoom / rotate / drift of the previous frames - tunnels, spirals, smoke),
colour fringing on kicks, vignette, film grain, gradient backgrounds, fine anti-aliased
lines (`style = "thin"`) or bold flat shapes (`style = "bold"`).

Edit, add or remove scenes and palettes in config.toml. Press **N** for the next scene,
**B** to switch automatic changes off and stay on the current one.

## Video quality and file size

Set in `[output]` in config.toml or on the command line (`--bitrate`, `--crf`, `--fps`):

| bitrate | size per hour |
|---|---|
| 4M | ~1.8 GB |
| 6M (default) | ~2.7 GB |
| 10M | ~4.5 GB |

`preset = "medium"` gives good quality per MB; `"veryfast"` renders ~20% quicker but looks a
bit worse at the same bitrate. Live recording always uses `live_preset` so it keeps up.

## Speed

The artistic effects cost CPU. At 1280x720 a scene draws in about 25-35 ms (30-40 fps live).
At 1080x1920 it's about 50-65 ms, so for **live** vertical use set `render_scale = 0.66` in
`[window]`. `--render` to a file is always smooth at any size, it just takes longer.

## Settings

Everything is in **config.toml**: window, audio, colours, trails, mirror, where shapes
appear, how they move, the kick effects, and the list of frequency bands. Each band has
its own frequency range, shapes (or `["random"]`), colours, size, rate, lifetime,
fill, spin, drift, growth and hit burst. Add or remove bands as you like.

**Save the file while the app is running and it updates instantly.** A mistake in the
file shows an error on screen and keeps the last good settings.

Make several files (e.g. `dark.toml`, `peak.toml`) and switch with `--config`.

## Keys

| Key | Action |
|---|---|
| N | next scene |
| B | automatic scene changes on/off |
| F | fullscreen |
| H | show/hide level bars and text (never recorded) |
| T | trails on/off |
| R | random shapes on/off (all bands) |
| M | mirror: none → horizontal → vertical → quad → kaleido |
| P | spawn position: random → center → grid → radial |
| K | kick effects on/off |
| 1–9 | switch band 1–9 on/off |
| + / − | sensitivity |
| C | clear screen |
| Space | freeze shapes |
| V | start/stop recording |
| L | reload config |
| Esc / Q | quit |

## Tips for techno

* Set `[kick] low/high` around your kick's body (40–120 Hz is typical) and adjust
  `threshold` until the red dot next to BPM blinks on every kick.
* `zoom_pulse = 0.08` and `background_kick = "#200010"` give a strong pump.
* `mirror = "quad"` + `spawn_position = "radial"` + `motion = "outward"` gives a tunnel feel.
* A drum that's hidden behind a loud kick: find its band and raise `gain_db` (e.g. 8–12),
  lower `hit_threshold` / `hit_min` so each hit counts.
* Arps, melodies, chords: use `hit_mode = "flux"` on their band. It reacts to new notes
  even when the volume stays flat. `pitch_position = "x"` places shapes by pitch, so the
  melody becomes visible. The default lowmid/mid bands are already set up this way.
* If the highs don't show, raise `range_db` (e.g. 45) or `tilt_db_per_octave`.
* `flash` is a white strobe on each kick. Flashing light can trigger photosensitive
  epilepsy; keep it at 0 when showing to an audience.
