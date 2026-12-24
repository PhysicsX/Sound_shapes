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

## Strands (tendrils) - like the BOHM visuals

Hundreds of long, wavy white strands shooting out of a shape on every hit, then settling back to a
calmer, dimmer state until the next one. Each kick picks a new seed shape (24 of them: rings, knots, cubes, galaxies, DNA...), throws the camera to a new angle, and the strands grow outwards along a flowing 3D field.
The bass sets how far they reach and how bright they are.

```
python sound_shapes.py --scenes strands --file song.wav --render out.mp4 --size 1080x1130 --fps 30
```

Scenes: `strands` (white), `strands_gold`, `strands_kaleido`. Tune it in `[layers.tendrils]`:
- `gate` - 1 = dark between hits, 0 = always lit; `gate_release` - how fast it fades after a hit
- `rest_reach` - how long strands stay between hits (0 = pull right in, 1 = full length); `hold` - how slowly they pull back
- `formations` - seed shapes, 24 of them: core shell ring line column cross spiral torus helix rose knot
  atom saturn cube star wave lissajous cone twin galaxy petals grid dna seed. Every shape is used once
  (in random order) before any repeats, and each gets new random proportions every time it appears.
  List one twice to see it more; `change_every_kicks`
- `links`, `link_dist` - threads joining each dot to its nearest dots; `bridge`, `bridge_s` - threads
  joining the old shape's dots to the new shape's on each kick
- `reach` (length), `curl` (how wavy), `count`, `size`, `brightness`, `exposure`

## Cards

`--scenes cards`: playing cards drawn by the strands - the same glowing dots, threads and strands -
filling the whole picture. Every kick deals a new random card (any of the 52: ace to king in all four
suits, never the same twice in a row): its rounded outline, the pips laid out like a real deck (lower
half upside down), a big letter in a frame for J, Q and K, and the corner marks, with dots and threads
spread over the whole card face. On each kick the dots glide quickly to the new card. In a breakdown the
card stays. Tune it on the scene's `tendrils = { ... }` line: `card_fill` (share of dots over the card
face), `card_fill_brightness` (how faint they are), `card_symbol_brightness` (how bright the pips, letters
and marks are), `count` (dots), `fine_dots` (small sharp dots), `links` / `link_dist` (threads), `size`, `card_morph_s`, `card_transition` ("glide": the dots glide to the new card; "fade": the new card fades
in while the old one fades out), `card_fade_s`, `card_flip`.

## Heart

`--scenes heart`: a heart of glowing dots - along its outline and on smaller hearts inside it -
joined by thin threads, with strands growing out of them. It thumps on every kick and swings
120 degrees left and right instead of spinning round. Tune it on the scene's `tendrils = { ... }`
line: `beat` (how hard it thumps), `swing` (degrees), `swing_s` (seconds per swing, or
`swing_bars` to follow the tempo), `links` / `link_dist` (threads between the dots).

There is also a solid 3D version: set `formations = ["heart3d"]` and add `dots = 5000` (dots
filling it) and `outline = 160` (bright dots along its edge).

## Balls

`--scenes balls`: every kick drops in a new small metallic ball (chrome, gold, copper...). They bounce off the walls and off each
other, and on every kick all of them pop bigger and shrink back, and get a little shove. Up to 50
balls; after that, on each kick the oldest bursts into shards as the new one grows in. Tune it in `[layers.balls]`: `max_balls`, `size`, `pop`
(how big the pop is), `pop_release`, `gravity` (0 = float), `bounce`, `kick_push`, `collide`, colours.

`--scenes balls_techno`: the darker club version. Chrome and gunmetal balls (with the odd red one)
float in space instead of bouncing around; every kick fires a shockwave from the middle that pushes
them all outwards (harder with more bass) and they drift back in between kicks, like breathing, new balls are born in the centre, nearby balls are joined
by thin lines into a moving network, the hats make them flicker, and each kick gives a short strobe.
Its settings are on the scene's `balls = { ... }` line: `shock`, `center_pull`, `links`, `flicker`, `strobe`, `spawn`.

## Signal

`--scenes signal`: a multi-band oscilloscope. The sound is split into six frequency bands - sub, kick,
bass, mids, presence, hats - and each is drawn as its own waveform in its own colour, lows at the
bottom and highs at the top. Each lane shows a few cycles of its own frequencies (the sub as slow wide
waves, the hats as fast tight ones) and is triggered like a real scope so it stands still. The wave
heights are scaled to the height of the video, so it fills the frame at any size. Lanes light up when
their band is busy, and lines thicken on each kick. Tune it in `[layers.signal]`: `bands` (ranges,
colours, `window_ms`, optional `gain`), `mode` ("stack" or "overlay"), `fill`, `width`, `labels`.

`--scenes signal_techno`: the frequency-domain version. The spectrum goes once around a ring: lows at
the top, clockwise through the mids to the highs and back to the top, coloured red (sub) to purple
(hats). Peaks point outwards (and a little inwards), jump up at once and fall back smoothly; on each
kick the ring pulses bigger and flashes. Sizes scale with the video. Tune it in `[layers.ridges]`:
`radius`, `circle_height`, `inward`, `spin`, `fall`, `fill`, `range_db`, `contrast`, `tilt`, `strobe`,
colours. Other looks, on the scene's `ridges = { ... }` line: `mirror = true` (both halves of the
ring the same), `mode = "flat"` (one 2D line), `mode = "landscape"` (3D, older lines scroll back).

## Black hole

`--scenes blackhole`: a real black hole, ray traced with general relativity (a non-spinning,
Schwarzschild black hole). Every pixel follows its light ray through curved space-time, so you get
the real image: the black shadow, the far side of the accretion disk bent up over the top and down
under the bottom, the thin photon ring, the side of the disk coming towards you brighter and bluer
(Doppler beaming), gravitational redshift, and background stars lensed around it. Hot spots of gas orbit in
the disk at the real orbital speed for their radius (inner ones much faster), are bent over the top
and under the bottom when they pass behind the hole, and flare as they swing towards you and dim as
they move away (Doppler beaming). The disk itself shows the music in its own
fire colours: the frequencies are rings across the disk (lows near the hole, hats at the edge) and
each ring glows brighter as its band plays - bent by gravity like the rest of the disk
(`spectrum_color = 1` paints the rings in rainbow colours instead). The black hole's inner circle - the edge of the shadow and the
photon ring - moves with the frequencies: around the circle each direction follows one band (lows at
the top, clockwise to the highs) and the edge bulges where that band is loud, pulsing on each kick.
The bass heats the disk, every kick flares it, the hats make it sparkle. The light paths are
worked out once for each video size (about a second), then every frame is quick. Tune it in
`[layers.blackhole]`: `inclination` (viewing angle), `view` (zoom), `r_out` (disk size), `direction`,
`flow`, `clumps`, `spot_brightness`, `bass_heat`, `kick_flare`, `sparkle`, `exposure`, `res` (sharpness), and for the colours
`spectrum`, `edge` / `edge_amount` / `edge_kick` / `edge_width` (the moving inner circle), `ring` /
`ring_width` (the glowing rim on it), `spectrum_map`
("angle" or "radius"), `spectrum_color`, `spectrum_gain`, `colors`.

## Arcade

`--scenes arcade`: a retro neon maze-chase that plays itself to the music. A glowing spark runs the
maze eating pellets; four drones chase it, each moving with its own band (kick, bass, mids, hats), so
a drone only hunts while its part of the track is playing. Each drone hunts in its own way (one chases, one cuts
the spark off, one guards its corner, one roams), every 8 kicks they scatter to their corners for a
few kicks, and the spark plans safe routes around them. Clear the maze and a new level starts. On every kick the whole game hops and the walls blink, and every 16
kicks the walls change colour. When the kick stops for a while (a break) and then comes back,
the spark gets a shield and hunts the drones down - but only once the kick is really back: it waits
for 4 kicks in a row, evenly spaced, so a single hit or a fill doesn't set it off (`break_s`,
`confirm_kicks`, `steady`, `shield_beats`). Tune it in `[layers.maze]`: `jump`, `hop`, `blink` (beat effects),
`hero_speed`, `drone_speed`, `drone_bands`, `cols` (maze size), colours, `hud`, `orbs` (power orbs in
the corners, off by default). Every run is
different: new mazes (`seed = 0`) and new chases. To repeat a run exactly, render with `--seed N`
(it also prints the maze seed it used).

## Collatz threads

`--scenes collatz`: hundreds of coloured threads bundling into one glowing point, like the Collatz
tree. Every thread is the path of a number down to 1: from the point outwards each step bends one way
if the number is even and the other way if it is odd. Because all threads follow the same rule, they
swing and curl together: on every kick the two bend angles change (the whole bundle moves to a new
shape), and every 4th change it curls the other way - the tree unfurls and turns over. Glowing dots
flow along the threads into the point; each colour group of threads listens to one frequency band
(bass, mids, hats...), and all dots rush in on a kick. Tune it in `[layers.converge]`:
- `even_angle`, `odd_angle` (the bends), `variation` (how much they change per kick),
  `change_every_kicks`, `flip_every_kicks`, `rotate`, `morph_s` (how fast it swings)
- `paths`, `max_n`, `max_steps`, `seed` (which numbers - a different tree)
- `sway` (slow wave through the threads with the bass), `vibrate` (each colour shimmers with its band)
- `dots`, `dot_speed`, `dot_boost` (frequency), `kick_boost`, `dot_brightness`
- `colors` (gradient along the bundle), `root_color`, `root_glow`, `line_brightness`

## Particle swarm (filaments)

Thousands of particles swirling through a flowing field and snapping into shapes on the beat
(nebula, sphere, ring, helix, knot, vortex...). Scene: `strands_shapes`. Tune it in
`[layers.filaments]`.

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

Switched off by default, so they don't come up in the automatic rotation. Pick them with
`--scenes name` (e.g. `--scenes heart` or `--scenes arcade,collatz`), or set `enabled = true`:

| Scene | What you see |
|---|---|
| strands | long white strands shooting out of 24 changing shapes on every kick, joined by threads |
| strands_gold | the same in gold |
| strands_kaleido | the same through a kaleidoscope |
| cards | playing cards drawn by the strands, filling the screen; every kick deals a new random card |
| strands_shapes | thousands of particles swirling into geometric shapes on the beat |
| heart | a heart of glowing dots with strands, thumping on kicks, swinging 120 degrees |
| collatz | rainbow Collatz threads swinging together on each kick, dots flowing into one point |
| balls | a new bouncing ball on every kick; all of them pop bigger with each kick |
| balls_techno | dark chrome balls floating in space: kick shockwaves, network lines, strobe |
| signal | multi-band oscilloscope: every frequency band its own coloured waveform |
| signal_techno | the spectrum around a ring, lows at the top, pulsing on each kick |
| blackhole | a real ray-traced black hole (general relativity); its disk glows in the colours of the frequencies |
| arcade | retro neon maze-chase playing itself to the music, hopping and blinking on the beat |
| genesis | the sacred-geometry journey (see below) |
| hypno, vortex, moire, abyss, lotus, hypnoprism | hypnotic spirals, rings and tunnels |
| nebula, embers, circuit | the first, simple-shape scenes |

`--list-scenes` prints every scene and whether it's on or off.

**Hypnotic motion** (in `[post]`, off by default, per scene too): `breathe` (smooth zoom locked
to the beat), `swirl` (vortex warp), `kick_zoom`, and `[scenes] crossfade_s` for dissolves.

**Layers** (combine any in a scene): `spiral` (hypnotic spiral), `rings` (endless rings +
moire), `solids` (3D polyhedra), `spiro` (spirographs),
`sacred` (Flower of Life / Metatron), `fractal` (whirl spirals), `mandala`, `particles`,
`constellation`, `waveform`, `tunnel`, `spectrum`, `grid`, `shapes`, `glitch`, `tendrils`
(strands), `filaments` (particle swarm), `converge` (Collatz threads), `maze` (arcade game), `balls`, `signal`, `ridges`, `blackhole`,
`genesis`.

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
* Breakdowns: the kick detector remembers how loud your real kicks are, so while the kick is out the
  bassline and other low sounds don't count as kicks (scenes don't change, strands keep their shape).
  `range_db` (6) = how much quieter than your kicks a sound may be and still count - raise it if a
  quieter kick is missed, lower it if a bassline still triggers; `memory_db_per_s` (0.1) = how slowly
  that memory fades when the kick stops.
* Risers and swells: a kick must hit sharply - jump at least `attack_db` (8 dB) within `attack_s`
  (0.1 s). Real kicks jump 10-30 dB; a riser or bass swell before a drop rises slowly, so it doesn't count
  and doesn't throw the detector off. Lower `attack_db` if a very soft kick is missed.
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
