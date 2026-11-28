#!/usr/bin/env python3
"""
Sound Shapes - a sound-reactive geometric visualiser for techno.

Shapes, a kick-driven tunnel, a spectrum ring, a flashing grid and glitch slices react
to the sound. Scenes (palette + layout + layers) switch automatically every few bars.
Everything is set in config.toml, which is re-read automatically when you save it.

  python sound_shapes.py                          live from default input
  python sound_shapes.py --list-devices           show audio devices
  python sound_shapes.py --device 3               live from device #3
  python sound_shapes.py --file set.wav           play a file and visualise it
  python sound_shapes.py --record out.mp4         record what you see + hear (live or --file)
  python sound_shapes.py --file set.wav --render out.mp4 [--size 1080x1920]
                                                  render a file to video, frame-perfect

Keys
  N next scene   B auto-scenes on/off   F fullscreen   H hud   T trails   R random shapes
  M mirror   P spawn position   K kick effects   1-9 toggle bands   +/- sensitivity
  C clear   Space freeze   V start/stop recording   L reload config   Esc/Q quit
"""
import argparse
import colorsys
import copy
import math
import os
import queue
import random
import subprocess
import sys
import tempfile
import threading
import time

import numpy as np

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
import pygame  # noqa: E402

try:
    import tomllib  # Python 3.11+
except ModuleNotFoundError:  # pragma: no cover
    import tomli as tomllib  # pip install tomli

HERE = os.path.dirname(os.path.abspath(__file__))
ALL_SHAPES = ["circle", "ring", "square", "diamond", "triangle", "pentagon",
              "hexagon", "octagon", "star", "spark", "line", "cross"]
MIRRORS = ["none", "horizontal", "vertical", "quad", "kaleido"]
POSITIONS = ["random", "center", "grid", "radial"]
FORMATIONS = ["single", "ring", "line", "burst"]
LAYERS = ["shapes", "tunnel", "spectrum", "grid", "glitch", "mandala", "waveform", "particles", "constellation",
          "solids", "spiro", "sacred", "fractal", "spiral", "rings", "genesis"]

# --------------------------------------------------------------- defaults
DEFAULTS = {
    "window": {"width": 1280, "height": 720, "fullscreen": False, "fps": 60, "show_hud": True,
               "render_scale": 1.0},
    "audio": {"device": "", "fft_size": 2048, "sensitivity": 1.0, "range_db": 36.0,
              "tilt_db_per_octave": 4.5, "peak_fall_db_per_s": 3.0, "release_s": 0.15},
    "visual": {"background": "#000000", "trails": 0.16, "max_shapes": 250,
               "hue_shift_speed": 0.0, "mirror": "none", "spawn_position": "random",
               "center_spread": 0.25, "grid_cells": 8, "motion": "random", "random_shapes": False,
               "palette": "bands", "layers": ["shapes"], "rotate_speed": 0.0, "rotate_sway": 0.0,
               "rotate_kick": 0.0, "rotate_fill": True, "shape_set": []},
    "post": {"style": "thin", "blend": "light", "glow": 0.8, "glow_size": 1.0,
             "feedback_zoom": 1.0, "feedback_rotate": 0.0, "feedback_dx": 0.0, "feedback_dy": 0.0,
             "chroma": 0.0, "chroma_kick": 6.0, "vignette": 0.45, "grain": 0.06,
             "background_top": "#000000", "background_bottom": "#000000", "brightness": 1.0,
             "kaleido_slices": 8, "kaleido_spin": 0.02, "kaleido_zoom": 1.0,
             "swirl": 0.0, "swirl_breath": 0.0, "swirl_spin": 0.0,
             "breathe": 0.0, "breathe_beats": 1, "kick_zoom": 1.0,
             "saturation": 1.0, "exposure": 0.0, "filmic": 0.0, "contrast": 1.0,
             "shadows_tint": "#808080", "highlights_tint": "#808080", "tint_strength": 0.0},
    "kick": {"enabled": True, "low": 40, "high": 120, "threshold": 0.25, "min_level": 0.45,
             "min_interval_s": 0.18, "burst_band": "kick", "burst": [3, 6], "zoom_pulse": 0.06,
             "shake_px": 0, "flash": 0.0, "background_kick": "", "decay_s": 0.12},
    "scenes": {"auto": True, "change_every_beats": 32, "change_every_s": 20.0, "order": "sequence",
               "clear_on_change": True, "crossfade_s": 0.0, "list": []},
    "palettes": {},
    "output": {"bitrate": "6M", "crf": 0, "preset": "medium", "live_preset": "veryfast",
               "audio_bitrate": "256k"},
    "layers": {
        "tunnel": {"shapes": ["square", "hexagon", "triangle", "circle"], "on_kick": True,
                   "on_band": "", "speed": 1.8, "start_size": 0.04, "width": 3, "spin": 0.15,
                   "max": 24, "same_shape_per_scene": True},
        "spectrum": {"bars": 72, "radius": 0.22, "length": 0.22, "width": 4, "kick_pulse": 0.25,
                     "low": 30, "high": 16000, "spin": 0.05},
        "grid": {"cols": 16, "gap": 4, "decay_s": 0.25, "kick_pattern": True, "hit_cells": 3},
        "glitch": {"chance": 0.35, "slices": 8, "max_shift": 0.08, "rgb_split": 8, "decay_s": 0.15},
        "mandala": {"rings": 6, "copies": 8, "sides": [3, 4, 5, 6, 8, 12], "radius": 0.42,
                    "react": 0.35, "spin": 0.04, "width": 1, "kick_spin": 0.15},
        "waveform": {"mode": "ring", "radius": 0.3, "amplitude": 0.25, "points": 360, "width": 2,
                     "copies": 2},
        "particles": {"count": 700, "speed": 60, "flow_scale": 0.004, "flow_change": 0.25,
                      "kick_push": 260, "streak": 0.06, "size": 1.5},
        "constellation": {"distance": 0.14, "max_lines": 260, "width": 1},
        "solids": {"types": ["icosahedron", "dodecahedron", "cube"], "count": 3, "radius": 0.4,
                   "react": 0.3, "spin": 0.08, "kick_spin": 0.6, "perspective": 3.0, "width": 1,
                   "vertices": True},
        "spiro": {"curves": 3, "radius": 0.42, "points": 900, "react": 0.6, "spin": 0.03,
                  "change_every_kicks": 16, "width": 1},
        "sacred": {"rings": 2, "radius": 0.1, "metatron": True, "spin": 0.02, "kick_pulse": 0.06},
        "genesis": {"size": 0.09, "speed": 1.0, "spin2d": 0.008, "spin3d": 0.05, "camera": True,
                    "camera_zoom": [3.2, 2.8, 2.3, 1.9, 1.5, 1.15, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0],
                    "palettes": ["gold_leaf", "silver", "copper", "ocean"],
                    "beats": {"point": 8, "circle": 8, "vesica": 8, "seed": 16, "flower": 16, "fruit": 12,
                              "metatron": 16, "cube": 16, "star": 16, "octa": 16, "cosmos": 32, "return": 8}},
        "spiral": {"arms": 4, "twist": 2.5, "radius": 1.1, "spin": 0.06, "width": 0.5, "fill": 0.55,
                   "react": 0.5, "points": 160, "kick_spin": 0.05},
        "rings": {"spacing": 0.045, "speed": 0.6, "width": 2, "moire": True, "moire_offset": 0.05,
                  "wobble": 0.02},
        "fractal": {"sides": 4, "depth": 36, "radius": 0.46, "twist": 0.06, "react": 0.1,
                    "spin": 0.03, "copies": 1},
    },
    "bands": [],
}
BAND_DEFAULTS = {"name": "band", "low": 20, "high": 20000, "shapes": ["random"], "colors": [],
                 "hue": None, "size": [20, 60], "rate": 3.0, "life": [0.3, 1.0], "fill": 0.4,
                 "spin": [-0.3, 0.3], "drift": [5, 40], "grow": [0.0, 0.4], "hit_burst": [1, 3],
                 "gain_db": 0.0, "hit_threshold": 0.25, "hit_min": 0.5, "pulse": 0.5,
                 "hit_mode": "level", "flux_threshold": 1.6, "pitch_position": "",
                 "formations": ["single"], "enabled": True}
FALLBACK_BANDS = [
    {"name": "sub", "low": 20, "high": 60, "shapes": ["ring"], "hue": 0.0, "size": [80, 160]},
    {"name": "kick", "low": 60, "high": 150, "shapes": ["circle"], "hue": 0.05, "size": [50, 110]},
    {"name": "mid", "low": 150, "high": 2500, "shapes": ["triangle", "hexagon"], "hue": 0.35},
    {"name": "high", "low": 2500, "high": 16000, "shapes": ["star", "spark"], "hue": 0.7,
     "size": [10, 35], "rate": 6},
]
SCENE_KEYS = set(DEFAULTS["visual"]) | set(DEFAULTS["post"]) | {"name", "enabled"}


def deep_merge(base, over):
    out = copy.deepcopy(base)
    for k, v in over.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = deep_merge(out[k], v)
        else:
            out[k] = v
    return out


def load_config(path):
    with open(path, "rb") as f:
        user = tomllib.load(f)
    cfg = deep_merge(DEFAULTS, user)
    bands = cfg.get("bands") or FALLBACK_BANDS
    cfg["bands"] = [deep_merge(BAND_DEFAULTS, b) for b in bands]
    for b in cfg["bands"]:
        bad = [s for s in b["shapes"] if s not in ALL_SHAPES + ["random"]]
        if bad:
            raise ValueError(f"band '{b['name']}': unknown shape(s) {bad}")
        if b["low"] >= b["high"]:
            raise ValueError(f"band '{b['name']}': low must be below high")
        if b["hit_mode"] not in ("level", "flux"):
            raise ValueError(f"band '{b['name']}': hit_mode must be \"level\" or \"flux\"")
        if b["pitch_position"] not in ("", "x", "y"):
            raise ValueError(f"band '{b['name']}': pitch_position must be \"\", \"x\" or \"y\"")
        badf = [f for f in b["formations"] if f not in FORMATIONS]
        if badf:
            raise ValueError(f"band '{b['name']}': unknown formation(s) {badf}")
    for name, cols in cfg["palettes"].items():
        for c in cols:
            hex_rgb(c)
    for sc in cfg["scenes"]["list"]:
        bad = set(sc) - SCENE_KEYS
        if bad:
            raise ValueError(f"scene '{sc.get('name', '?')}': unknown setting(s) {sorted(bad)}")
        badl = [x for x in sc.get("layers", []) if x not in LAYERS]
        if badl:
            raise ValueError(f"scene '{sc.get('name', '?')}': unknown layer(s) {badl}")
        bads = [x for x in sc.get("shape_set", []) if x not in ALL_SHAPES]
        if bads:
            raise ValueError(f"scene '{sc.get('name', '?')}': unknown shape(s) in shape_set {bads}")
        p = sc.get("palette", "bands")
        if p != "bands" and p not in cfg["palettes"]:
            raise ValueError(f"scene '{sc.get('name', '?')}': unknown palette '{p}'")
    for key in ("shadows_tint", "highlights_tint", "background_top", "background_bottom"):
        hex_rgb(cfg["post"][key])
        for sc in cfg["scenes"]["list"]:
            if key in sc:
                hex_rgb(sc[key])
    o = cfg["output"]
    br = str(o["bitrate"])
    if not (br[:-1] if br[-1:].isalpha() else br).replace(".", "").isdigit():
        raise ValueError('[output] bitrate must look like "6M" or "4500k"')
    if o["preset"] not in ("ultrafast", "superfast", "veryfast", "faster", "fast", "medium", "slow", "slower", "veryslow"):
        raise ValueError('[output] preset must be one of ultrafast .. veryslow (e.g. "medium")')
    if cfg["post"]["style"] not in ("thin", "bold"):
        raise ValueError('[post] style must be "thin" or "bold"')
    if cfg["post"]["blend"] not in ("light", "add", "normal"):
        raise ValueError('[post] blend must be "light", "add" or "normal"')
    for sc in cfg["scenes"]["list"]:
        for key in ("style", "blend"):
            if key in sc and sc[key] not in (("thin", "bold") if key == "style" else ("light", "add", "normal")):
                raise ValueError(f"scene '{sc.get('name', '?')}': bad {key} '{sc[key]}'")
    gp = [x for x in cfg["layers"]["genesis"]["palettes"] if x not in cfg["palettes"]]
    if gp:
        raise ValueError(f"[layers.genesis] unknown palette(s) {gp}")
    gb = [x for x in cfg["layers"]["genesis"]["beats"] if x not in GENESIS_STAGES]
    if gb:
        raise ValueError(f"[layers.genesis.beats] unknown stage(s) {gb}; stages are {GENESIS_STAGES}")
    bads = [x for x in cfg["layers"]["solids"]["types"] if x not in SOLIDS]
    if bads:
        raise ValueError(f"[layers.solids] unknown type(s) {bads}; use {SOLIDS}")
    badl = [x for x in cfg["visual"]["layers"] if x not in LAYERS]
    if badl:
        raise ValueError(f"[visual] unknown layer(s) {badl}")
    return cfg


def hex_rgb(h):
    h = h.lstrip("#")
    if len(h) != 6:
        raise ValueError(f"bad colour '#{h}' (use #rrggbb)")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def rand_range(r):
    return random.uniform(r[0], r[1]) if isinstance(r, (list, tuple)) else float(r)


_SOLIDS = {}


def solid(size, col):
    """Cached plain-colour surface. Blitting one with a blend flag is ~20x faster
    than Surface.fill(..., special_flags=...)."""
    key = (size, col)
    sfc = _SOLIDS.get(key)
    if sfc is None:
        if len(_SOLIDS) > 300:
            _SOLIDS.clear()
        sfc = pygame.Surface(size)
        sfc.fill(col)
        _SOLIDS[key] = sfc
    return sfc


def blend_fill(surf, col, flag):
    surf.blit(solid(surf.get_size(), tuple(int(c) for c in col)), (0, 0), special_flags=flag)


def saturate(rgb, sat):
    """Move a colour towards its grey value (sat < 1) - natural, less neon colours."""
    if sat >= 0.999:
        return tuple(rgb)
    g = 0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2]
    return tuple(int(max(0, min(255, g + (c - g) * sat))) for c in rgb)


def fade_to(bg, rgb, f):
    f = 0.0 if f < 0 else (1.0 if f > 1 else f)
    return (int(bg[0] + (rgb[0] - bg[0]) * f), int(bg[1] + (rgb[1] - bg[1]) * f),
            int(bg[2] + (rgb[2] - bg[2]) * f))


# ------------------------------------------------------------ audio input
class AudioBuffer:
    """Keeps the latest samples (mono) for analysis; forwards raw blocks to listeners."""

    def __init__(self, size=16384):
        self.data = np.zeros(size, dtype=np.float32)
        self.lock = threading.Lock()
        self.listeners = []
        self.sr = 44100
        self.channels = 2

    def push(self, block):
        block = np.asarray(block, dtype=np.float32)
        for fn in list(self.listeners):
            fn(block)
        mono = block.mean(axis=1) if block.ndim > 1 else block
        n = len(mono)
        with self.lock:
            if n >= len(self.data):
                self.data[:] = mono[-len(self.data):]
            else:
                self.data[:-n] = self.data[n:]
                self.data[-n:] = mono

    def latest(self, n):
        with self.lock:
            return self.data[-n:].copy()


class LiveInput:
    def __init__(self, buf, device):
        import sounddevice as sd
        if isinstance(device, str) and device.isdigit():
            device = int(device)
        info = sd.query_devices(device if device != "" else None, "input")
        buf.sr = int(info["default_samplerate"])
        buf.channels = max(1, min(2, int(info["max_input_channels"])))
        self.stream = sd.InputStream(device=device if device != "" else None,
                                     channels=buf.channels, samplerate=buf.sr, blocksize=512,
                                     callback=lambda d, f, t, s: buf.push(d.copy()))
        self.name = f"LIVE  {info['name']}  {buf.sr} Hz"

    def start(self):
        self.stream.start()

    def stop(self):
        self.stream.stop()
        self.stream.close()


class FileSource:
    """Plays a file in real time (or silently) and feeds the buffer in sync."""

    def __init__(self, buf, path, mute=False, loop=True):
        import soundfile as sf
        self.data, sr = sf.read(path, dtype="float32", always_2d=True)
        buf.sr, buf.channels = sr, min(2, self.data.shape[1])
        self.data = self.data[:, :buf.channels]
        self.buf, self.sr, self.path = buf, sr, path
        self.pos, self.loop, self.mute = 0, loop, mute
        self.name = f"FILE  {os.path.basename(path)}"
        self.stream = None
        self.running = False

    def next_block(self, frames):
        out = self.data[self.pos:self.pos + frames]
        self.pos += frames
        if len(out) < frames:
            if self.loop:
                self.pos = frames - len(out)
                out = np.concatenate([out, self.data[:self.pos]])
            else:
                out = np.concatenate([out, np.zeros((frames - len(out), self.data.shape[1]), np.float32)])
        return out

    def start(self):
        self.running = True
        if not self.mute:
            try:
                import sounddevice as sd

                def cb(outdata, frames, t, status):
                    chunk = self.next_block(frames)
                    outdata[:] = chunk
                    self.buf.push(chunk)

                self.stream = sd.OutputStream(samplerate=self.sr, channels=self.data.shape[1],
                                              blocksize=512, callback=cb)
                self.stream.start()
                return
            except Exception as e:
                print(f"No audio output ({e}); running silently.")
        threading.Thread(target=self._silent, daemon=True).start()

    def _silent(self):
        t0, sent = time.perf_counter(), 0
        while self.running:
            if int((time.perf_counter() - t0) * self.sr) - sent >= 512:
                self.buf.push(self.next_block(512))
                sent += 512
            else:
                time.sleep(0.002)

    def stop(self):
        self.running = False
        if self.stream:
            self.stream.stop()
            self.stream.close()


# --------------------------------------------------------------- analysis
class Analyzer:
    def __init__(self, cfg, sr):
        self.sr = sr
        self.peak = -40.0
        self.kick_avg = 0.0
        self.kick_last = -10.0
        self.kick_times = []
        self.level = 0.0
        self.configure(cfg)

    def configure(self, cfg):
        self.cfg = cfg
        a = cfg["audio"]
        self.n = int(a["fft_size"])
        self.window = np.hanning(self.n).astype(np.float32)
        freqs = np.fft.rfftfreq(self.n, 1 / self.sr)
        self.masks = []
        for b in cfg["bands"]:
            m = (freqs >= b["low"]) & (freqs < b["high"])
            if not m.any():  # band narrower than one FFT bin: take nearest bin
                m = np.zeros_like(freqs, bool)
                m[np.argmin(abs(freqs - math.sqrt(b["low"] * b["high"])))] = True
            self.masks.append(m)
        k = cfg["kick"]
        self.kick_mask = (freqs >= k["low"]) & (freqs < k["high"])
        centres = np.array([math.sqrt(b["low"] * b["high"]) for b in cfg["bands"]])
        self.tilt = a["tilt_db_per_octave"] * np.log2(np.maximum(centres, 100) / 100) \
            + np.array([float(b["gain_db"]) for b in cfg["bands"]])
        self.hit_thr = np.array([float(b["hit_threshold"]) for b in cfg["bands"]])
        self.hit_min = np.array([float(b["hit_min"]) for b in cfg["bands"]])
        nb = len(cfg["bands"])
        self.smooth = np.zeros(nb)
        self.avg = np.zeros(nb)
        self.prev_raw = np.zeros(nb)
        self.last_hit = np.full(nb, -10.0)
        self.flux_mode = np.array([b["hit_mode"] == "flux" for b in cfg["bands"]])
        self.flux_thr = np.array([float(b["flux_threshold"]) for b in cfg["bands"]])
        self.flux_avg = np.zeros(nb)
        self.prev_log = None
        self.freqs = freqs
        self.dom = np.array([math.sqrt(b["low"] * b["high"]) for b in cfg["bands"]])
        # log-spaced bins for the spectrum ring
        sp = cfg["layers"]["spectrum"]
        nbar = max(8, int(sp["bars"]) // 2)
        edges = np.geomspace(max(20, sp["low"]), min(self.sr / 2 - 1, sp["high"]), nbar + 1)
        idx = np.searchsorted(freqs, edges)
        self.bar_idx = [(int(idx[i]), max(int(idx[i]) + 1, int(idx[i + 1]))) for i in range(nbar)]
        bc = np.sqrt(edges[:-1] * edges[1:])
        self.bar_tilt = a["tilt_db_per_octave"] * np.log2(np.maximum(bc, 100) / 100)
        self.bars = np.zeros(nbar)

    def process(self, samples, t, dt):
        a, k = self.cfg["audio"], self.cfg["kick"]
        spec = np.abs(np.fft.rfft(samples * self.window)) / (self.n / 4)
        p2 = spec ** 2
        db = np.array([10 * np.log10(p2[m].mean() + 1e-18) for m in self.masks]) + self.tilt

        # one shared, slowly falling reference -> loud bands win, quiet ones stay quiet
        self.peak = max(self.peak - a["peak_fall_db_per_s"] * dt, db.max(), -90)
        span = a["range_db"] / max(0.1, a["sensitivity"])
        raw = np.clip((db - (self.peak - span)) / span, 0, 1) ** 2

        rel = math.exp(-dt / max(1e-3, a["release_s"]))
        self.smooth = np.where(raw > self.smooth, raw, self.smooth * rel + raw * (1 - rel))
        level_hits = (raw - self.avg > self.hit_thr) & (raw > self.prev_raw)

        # spectral flux: catches NEW NOTES (arps, melodies) even when the level stays flat
        logs = np.log1p(spec * 50)
        if self.prev_log is None or len(self.prev_log) != len(logs):
            self.prev_log = logs
        rise = np.maximum(0, logs - self.prev_log)
        self.prev_log = logs
        flux = np.array([rise[m].mean() for m in self.masks])
        flux_hits = flux > self.flux_avg * self.flux_thr + 1e-3
        fw = math.exp(-dt / 0.5)
        self.flux_avg = self.flux_avg * fw + flux * (1 - fw)
        for i, m in enumerate(self.masks):   # strongest frequency in each band (for pitch_position)
            self.dom[i] = self.freqs[m][np.argmax(spec[m])]

        hits = (np.where(self.flux_mode, flux_hits, level_hits) & (raw > self.hit_min)
                & (t - self.last_hit > 0.06))
        self.last_hit = np.where(hits, t, self.last_hit)
        self.prev_raw = raw
        w = math.exp(-dt / 0.08)
        self.avg = self.avg * w + raw * (1 - w)

        # spectrum ring bars
        bdb = np.array([10 * np.log10(p2[i:j].mean() + 1e-18) for i, j in self.bar_idx]) + self.bar_tilt
        braw = np.clip((bdb - (self.peak - span)) / span, 0, 1) ** 1.5
        self.bars = np.where(braw > self.bars, braw, self.bars * rel + braw * (1 - rel))

        # kick
        kick = False
        if self.kick_mask.any():
            kdb = 10 * np.log10(p2[self.kick_mask].mean() + 1e-18)
            kr = np.clip((kdb - (self.peak - span)) / span, 0, 1) ** 2
            if (kr - self.kick_avg > k["threshold"] and kr > k["min_level"]
                    and t - self.kick_last > k["min_interval_s"]):
                kick = True
                self.kick_times = [x for x in self.kick_times if t - x < 12] + [t]
                self.kick_last = t
            kw = math.exp(-dt / 0.25)
            self.kick_avg = self.kick_avg * kw + kr * (1 - kw)

        rms = float(np.sqrt(np.mean(samples ** 2)))
        lvl = np.clip((20 * np.log10(rms + 1e-9) + 60) / 60 * a["sensitivity"], 0, 1)
        self.level = max(lvl, self.level * math.exp(-dt / 0.2))
        return self.smooth, self.level, hits, kick

    def bpm(self, t):
        ts = [x for x in self.kick_times if t - x < 8]
        if len(ts) < 4:
            return None
        iv = np.diff(ts)
        iv = iv[(iv > 0.25) & (iv < 1.5)]
        if len(iv) < 3:
            return None
        med = float(np.median(iv))
        iv = iv[(iv > med * 0.7) & (iv < med * 1.3)]   # drop missed/double kicks
        return 60.0 / float(np.mean(iv))               # mean cancels frame-step rounding


# ----------------------------------------------------------------- shapes
import pygame.gfxdraw  # noqa: E402

BLACK = (0, 0, 0)
LIM = 30000  # gfxdraw works with 16-bit coordinates


def _poly(cx, cy, r, sides, rot):
    return [(cx + r * math.cos(rot + i * 2 * math.pi / sides),
             cy + r * math.sin(rot + i * 2 * math.pi / sides)) for i in range(sides)]


def _star(cx, cy, r, rot, points=5):
    return [(cx + (r if i % 2 == 0 else r * 0.45) * math.cos(rot + i * math.pi / points),
             cy + (r if i % 2 == 0 else r * 0.45) * math.sin(rot + i * math.pi / points))
            for i in range(points * 2)]


def _ipts(pts):
    return [(max(-LIM, min(LIM, int(x))), max(-LIM, min(LIM, int(y)))) for x, y in pts]


GLASS = 0.3   # filled shapes in "thin" style: see-through fill at this brightness + bright edge


def _dim(col, f):
    return (int(col[0] * f), int(col[1] * f), int(col[2] * f))


def aa_polygon(surf, col, pts, width, filled):
    """Smooth polygon: glassy fill with a bright edge, or a thin anti-aliased outline (width 1-3)."""
    p = _ipts(pts)
    if filled:
        pygame.gfxdraw.filled_polygon(surf, p, _dim(col, GLASS))
        pygame.gfxdraw.aapolygon(surf, p, col)
    elif width <= 1:
        pygame.gfxdraw.aapolygon(surf, p, col)
    else:
        pygame.draw.polygon(surf, col, p, width)
        pygame.draw.aalines(surf, col, True, p)


def aa_circle(surf, col, x, y, r, width, filled):
    x, y, r = max(-LIM, min(LIM, int(x))), max(-LIM, min(LIM, int(y))), max(1, min(LIM, int(r)))
    if filled:
        pygame.gfxdraw.filled_circle(surf, x, y, r, _dim(col, GLASS))
        pygame.gfxdraw.aacircle(surf, x, y, r, col)
        pygame.gfxdraw.aacircle(surf, x, y, max(1, r - 1), col)
    else:
        if width > 1:
            pygame.draw.circle(surf, col, (x, y), r, width)
        pygame.gfxdraw.aacircle(surf, x, y, r, col)
        if width > 1:
            pygame.gfxdraw.aacircle(surf, x, y, max(1, r - width + 1), col)


def aa_line(surf, col, a, b, width):
    if width <= 1:
        pygame.draw.aaline(surf, col, a, b)
    else:
        pygame.draw.line(surf, col, a, b, width)


def draw_kind(surf, kind, col, x, y, s, rot, width, style="bold"):
    """Draw one shape. width 0 = filled. style 'thin' = fine anti-aliased lines."""
    if s < 1 or s > LIM:
        return
    filled = width == 0
    if style == "thin":
        w = 0 if filled else max(1, min(3, int(s / 60) + 1))
        if kind == "circle":
            aa_circle(surf, col, x, y, s, w, filled)
        elif kind == "ring":
            aa_circle(surf, col, x, y, s, max(1, w), False)
            aa_circle(surf, col, x, y, s * 0.82, 1, False)
        elif kind in ("square", "triangle", "pentagon", "hexagon", "octagon"):
            n = {"square": 4, "triangle": 3, "pentagon": 5, "hexagon": 6, "octagon": 8}[kind]
            aa_polygon(surf, col, _poly(x, y, s, n, rot), w, filled)
        elif kind == "diamond":
            pts = _poly(x, y, s, 4, rot)
            pts = [(x + (px - x) * (0.6 if i % 2 else 1), y + (py - y) * (0.6 if i % 2 else 1))
                   for i, (px, py) in enumerate(pts)]
            aa_polygon(surf, col, pts, w, filled)
        elif kind == "star":
            aa_polygon(surf, col, _star(x, y, s, rot), w, filled)
        elif kind == "spark":
            for i in range(4):
                a = rot + i * math.pi / 4
                aa_line(surf, col, (x - s * math.cos(a), y - s * math.sin(a)),
                        (x + s * math.cos(a), y + s * math.sin(a)), 1)
        elif kind == "line":
            aa_line(surf, col, (x - s * math.cos(rot), y - s * math.sin(rot)),
                    (x + s * math.cos(rot), y + s * math.sin(rot)), 1)
        elif kind == "cross":
            for a in (rot, rot + math.pi / 2):
                aa_line(surf, col, (x - s * math.cos(a), y - s * math.sin(a)),
                        (x + s * math.cos(a), y + s * math.sin(a)), 2)
        return
    w = width
    if kind == "circle":
        pygame.draw.circle(surf, col, (int(x), int(y)), int(s), w)
    elif kind == "ring":
        pygame.draw.circle(surf, col, (int(x), int(y)), int(s), max(2, w or int(s / 14)))
    elif kind == "square":
        pygame.draw.polygon(surf, col, _poly(x, y, s, 4, rot), w)
    elif kind == "diamond":
        pts = _poly(x, y, s, 4, rot)
        pts = [(x + (px - x) * (0.6 if i % 2 else 1), y + (py - y) * (0.6 if i % 2 else 1))
               for i, (px, py) in enumerate(pts)]
        pygame.draw.polygon(surf, col, pts, w)
    elif kind == "triangle":
        pygame.draw.polygon(surf, col, _poly(x, y, s, 3, rot), w)
    elif kind == "pentagon":
        pygame.draw.polygon(surf, col, _poly(x, y, s, 5, rot), w)
    elif kind == "hexagon":
        pygame.draw.polygon(surf, col, _poly(x, y, s, 6, rot), w)
    elif kind == "octagon":
        pygame.draw.polygon(surf, col, _poly(x, y, s, 8, rot), w)
    elif kind == "star":
        pygame.draw.polygon(surf, col, _star(x, y, s, rot), w)
    elif kind == "spark":
        for i in range(4):
            a = rot + i * math.pi / 4
            pygame.draw.line(surf, col, (x - s * math.cos(a), y - s * math.sin(a)),
                             (x + s * math.cos(a), y + s * math.sin(a)), 2)
    elif kind == "line":
        pygame.draw.line(surf, col, (x - s * math.cos(rot), y - s * math.sin(rot)),
                         (x + s * math.cos(rot), y + s * math.sin(rot)), max(2, w or int(s / 10)))
    elif kind == "cross":
        t = max(2, int(s / 4))
        for a in (rot, rot + math.pi / 2):
            pygame.draw.line(surf, col, (x - s * math.cos(a), y - s * math.sin(a)),
                             (x + s * math.cos(a), y + s * math.sin(a)), t)


class Shape:
    __slots__ = ("kind", "x", "y", "size", "rgb", "bright", "rot", "spin", "life", "max_life",
                 "filled", "vx", "vy", "grow", "band", "pulse")

    def color(self, hue_shift):
        fade = max(0.0, self.life / self.max_life)
        f = min(1.0, self.bright) * fade
        rgb = self.rgb
        if hue_shift:
            h, s, v = colorsys.rgb_to_hsv(rgb[0] / 255, rgb[1] / 255, rgb[2] / 255)
            rgb = tuple(int(c * 255) for c in colorsys.hsv_to_rgb((h + hue_shift) % 1, s, v))
        return fade_to(BLACK, rgb, f)

    def draw(self, surf, hue_shift, energies, style):
        e = energies[self.band] if self.band < len(energies) else 0
        s = self.size * (1 + self.pulse * e)
        w = 0 if self.filled else max(1, int(s / 22) + 1)
        draw_kind(surf, self.kind, self.color(hue_shift), self.x, self.y, s, self.rot, w, style)


# ----------------------------------------------------------------- layers
class Tunnel:
    """Nested outlines rushing out from the centre - one per kick (or band hit)."""

    def __init__(self):
        self.items = []
        self.kind = "square"

    def new_scene(self, cfg):
        self.kind = random.choice(cfg["layers"]["tunnel"]["shapes"])

    def trigger(self, cfg, colors):
        c = cfg["layers"]["tunnel"]
        kind = self.kind if c["same_shape_per_scene"] else random.choice(c["shapes"])
        self.items.append([c["start_size"], random.uniform(0, 2 * math.pi), kind, random.choice(colors), 1.0])
        if len(self.items) > c["max"]:
            self.items.pop(0)

    def update_draw(self, surf, cfg, dt, level, style):
        c = cfg["layers"]["tunnel"]
        W, H = surf.get_size()
        diag = math.hypot(W, H) / 2
        keep = []
        for it in self.items:
            it[0] *= 1 + c["speed"] * dt          # exponential growth = depth feel
            it[1] += c["spin"] * 2 * math.pi * dt
            r = it[0] * min(W, H)
            if r > diag * 1.1:
                continue
            f = min(1.0, it[0] * 6) * (0.5 + 0.5 * level)   # fades in from the centre
            width = max(1, int(c["width"] * (0.5 + it[0] * 4)))
            draw_kind(surf, it[2], fade_to(BLACK, it[3], f), W / 2, H / 2, r, it[1],
                      width if style == "bold" else 1, style)
            keep.append(it)
        self.items = keep


class SpectrumRing:
    def __init__(self):
        self.rot = 0.0

    def draw(self, surf, cfg, bars, kick_pulse, colors, dt, style):
        c = cfg["layers"]["spectrum"]
        W, H = surf.get_size()
        m = min(W, H)
        r0 = m * c["radius"] * (1 + c["kick_pulse"] * kick_pulse)
        L = m * c["length"]
        n = len(bars)
        self.rot += c["spin"] * 2 * math.pi * dt
        cx, cy = W / 2, H / 2
        width = int(c["width"]) if style == "bold" else max(1, int(c["width"]) // 2)
        for side in (1, -1):                        # mirrored left/right
            for i, v in enumerate(bars):
                if v < 0.02:
                    continue
                a = self.rot - math.pi / 2 + side * (i + 0.5) * math.pi / n
                col = fade_to(BLACK, colors[i * len(colors) // n], 0.35 + 0.65 * v)
                x1, y1 = cx + r0 * math.cos(a), cy + r0 * math.sin(a)
                x2, y2 = cx + (r0 + L * v) * math.cos(a), cy + (r0 + L * v) * math.sin(a)
                aa_line(surf, col, (x1, y1), (x2, y2), width)
                if style == "thin":
                    pygame.gfxdraw.filled_circle(surf, int(x2), int(y2), 2, col)


class Grid:
    PATTERNS = ["row", "column", "checker", "cross", "diagonal", "random"]

    def __init__(self):
        self.cells = {}

    def layout(self, cfg, W, H):
        cols = max(2, int(cfg["layers"]["grid"]["cols"]))
        cw = W / cols
        rows = max(2, round(H / cw))
        return cols, rows, cw, H / rows

    def light(self, i, j, rgb):
        self.cells[(i, j)] = [1.0, rgb]

    def kick(self, cfg, W, H, colors):
        cols, rows, *_ = self.layout(cfg, W, H)
        p = random.choice(self.PATTERNS)
        rgb = random.choice(colors)
        if p == "row":
            j = random.randrange(rows)
            for i in range(cols):
                self.light(i, j, rgb)
        elif p == "column":
            i = random.randrange(cols)
            for j in range(rows):
                self.light(i, j, rgb)
        elif p == "checker":
            o = random.randrange(2)
            for i in range(cols):
                for j in range(rows):
                    if (i + j) % 2 == o and random.random() < 0.5:
                        self.light(i, j, rgb)
        elif p == "cross":
            ci, cj = random.randrange(cols), random.randrange(rows)
            for i in range(cols):
                self.light(i, cj, rgb)
            for j in range(rows):
                self.light(ci, j, rgb)
        elif p == "diagonal":
            o = random.randrange(-rows, cols)
            for j in range(rows):
                if 0 <= j + o < cols:
                    self.light(j + o, j, rgb)
        else:
            for _ in range(cols * rows // 6):
                self.light(random.randrange(cols), random.randrange(rows), rgb)

    def hit(self, cfg, W, H, rgb):
        cols, rows, *_ = self.layout(cfg, W, H)
        for _ in range(int(cfg["layers"]["grid"]["hit_cells"])):
            self.light(random.randrange(cols), random.randrange(rows), rgb)

    def update_draw(self, surf, cfg, dt, style):
        c = cfg["layers"]["grid"]
        W, H = surf.get_size()
        cols, rows, cw, ch = self.layout(cfg, W, H)
        g = c["gap"]
        k = math.exp(-dt / max(1e-3, c["decay_s"]))
        for key in list(self.cells):
            v = self.cells[key]
            v[0] *= k
            if v[0] < 0.03:
                del self.cells[key]
                continue
            i, j = key
            rect = (int(i * cw + g / 2), int(j * ch + g / 2), int(cw - g), int(ch - g))
            col = fade_to(BLACK, v[1], v[0])
            if style == "thin":   # glowing outline + faint fill
                pygame.draw.rect(surf, fade_to(BLACK, v[1], v[0] * 0.25), rect)
                pygame.draw.rect(surf, col, rect, 1)
            else:
                pygame.draw.rect(surf, col, rect)


class Mandala:
    """Rotating rosettes of polygons - one ring per band, breathing with its level."""

    def __init__(self):
        self.rot = 0.0
        self.kick_spin = 0.0

    def kick(self, cfg):
        self.kick_spin = cfg["layers"]["mandala"]["kick_spin"]

    def draw(self, surf, cfg, energies, colors, dt, level):
        c = cfg["layers"]["mandala"]
        W, H = surf.get_size()
        m = min(W, H)
        cx, cy = W / 2, H / 2
        self.rot += (c["spin"] + self.kick_spin) * 2 * math.pi * dt
        self.kick_spin *= math.exp(-dt / 0.3)
        rings = int(c["rings"])
        sides = c["sides"]
        nb = len(energies)
        for k in range(rings):
            e = float(energies[min(nb - 1, k * nb // max(1, rings))]) if nb else level
            frac = (k + 1) / rings
            R = m * c["radius"] * frac * (1 + c["react"] * e)
            orbit = R * 0.5
            size = R * 0.55
            n = int(sides[k % len(sides)])
            copies = int(c["copies"])
            dirn = 1 if k % 2 == 0 else -1
            base = self.rot * dirn * (1 + 0.3 * k)
            col = fade_to(BLACK, colors[k % len(colors)], 0.25 + 0.75 * e)
            for j in range(copies):
                a = base + j * 2 * math.pi / copies
                px, py = cx + orbit * math.cos(a), cy + orbit * math.sin(a)
                aa_polygon(surf, col, _poly(px, py, size, n, a * 2), int(c["width"]), False)
            # outer star connecting the copies
            if e > 0.2:
                pts = _poly(cx, cy, R, copies, base)
                star = [pts[(i * 3) % copies] for i in range(copies)]
                aa_polygon(surf, fade_to(BLACK, colors[(k + 1) % len(colors)], e * 0.6), star, 1, False)


class Waveform:
    def __init__(self):
        self.rot = 0.0

    def draw(self, surf, cfg, samples, colors, kick_pulse, dt):
        c = cfg["layers"]["waveform"]
        W, H = surf.get_size()
        m = min(W, H)
        n = int(c["points"])
        s = samples[-n * 2:]
        if len(s) < n * 2:
            return
        s = s.reshape(n, 2).mean(axis=1).astype(float).tolist()
        s = np.array(s)
        peak = max(1e-3, float(np.abs(s).max()))
        s = s / max(peak, 0.25)               # gentle auto-gain, but keep quiet parts calm
        self.rot += 0.05 * 2 * math.pi * dt
        for cpy in range(int(c["copies"])):
            col = colors[cpy % len(colors)]
            if c["mode"] == "line":
                y0 = H * (0.5 + (cpy - (c["copies"] - 1) / 2) * 0.12)
                pts = [(W * i / (n - 1), y0 + float(s[i]) * c["amplitude"] * H * 0.5) for i in range(n)]
                pygame.draw.aalines(surf, col, False, pts)
            else:
                r0 = m * c["radius"] * (1 + 0.15 * kick_pulse) * (1 - 0.18 * cpy)
                amp = m * c["amplitude"] * 0.5
                off = self.rot * (1 if cpy % 2 == 0 else -1)
                pts = []
                for i in range(n):
                    a = off + i * 2 * math.pi / n
                    # blend the ends so the loop closes smoothly
                    v = float(s[i]) * min(1.0, i / 12, (n - 1 - i) / 12)
                    r = r0 + v * amp
                    pts.append((W / 2 + r * math.cos(a), H / 2 + r * math.sin(a)))
                pygame.draw.aalines(surf, col, True, pts)
                if c["width"] > 1:
                    pygame.draw.lines(surf, fade_to(BLACK, col, 0.5), True, pts, int(c["width"]))


class Particles:
    """Particles flowing through a slowly changing field; each one glows with its band."""

    def __init__(self):
        self.n = 0
        self.size = (0, 0)

    def reset(self, n, W, H, nbands):
        self.n = n
        self.x = np.random.uniform(0, W, n)
        self.y = np.random.uniform(0, H, n)
        self.vx = np.zeros(n)
        self.vy = np.zeros(n)
        self.band = np.random.randint(0, max(1, nbands), n)
        self.shade = np.random.uniform(0.5, 1.0, n)
        self.size = (W, H)

    def kick(self, cfg):
        if not self.n:
            return
        W, H = self.size
        dx, dy = self.x - W / 2, self.y - H / 2
        d = np.hypot(dx, dy) + 1
        p = cfg["layers"]["particles"]["kick_push"] * (min(W, H) / 720)
        self.vx += dx / d * p
        self.vy += dy / d * p

    def draw(self, surf, cfg, energies, colors, level, t, dt):
        c = cfg["layers"]["particles"]
        W, H = surf.get_size()
        n = int(c["count"])
        if self.n != n or self.size != (W, H):
            self.reset(n, W, H, len(energies))
        sc = c["flow_scale"] * 720 / min(W, H)
        tt = t * c["flow_change"]
        ang = (np.sin(self.x * sc + tt) * 2.1 + np.cos(self.y * sc * 1.3 - tt * 0.7) * 2.1
               + np.sin((self.x + self.y) * sc * 0.5 + tt * 0.4))
        speed = c["speed"] * (min(W, H) / 720) * (0.25 + 2.0 * level)
        fx, fy = np.cos(ang) * speed, np.sin(ang) * speed
        k = math.exp(-dt / 0.35)
        self.vx = self.vx * k + fx * (1 - k) * 3
        self.vy = self.vy * k + fy * (1 - k) * 3
        self.x += self.vx * dt
        self.y += self.vy * dt
        out = (self.x < -20) | (self.x > W + 20) | (self.y < -20) | (self.y > H + 20)
        if out.any():
            m = int(out.sum())
            self.x[out] = np.random.uniform(0, W, m)
            self.y[out] = np.random.uniform(0, H, m)
            self.vx[out] = 0
            self.vy[out] = 0
        e = np.asarray(energies)[np.minimum(self.band, len(energies) - 1)] if len(energies) else np.full(n, level)
        bright = np.clip(0.15 + 0.85 * e, 0, 1) * self.shade
        streak = c["streak"]
        size = c["size"]
        ncol = len(colors)
        for i in range(self.n):
            b = bright[i]
            if b < 0.08:
                continue
            col = fade_to(BLACK, colors[self.band[i] % ncol], b)
            x, y = self.x[i], self.y[i]
            ex, ey = x - self.vx[i] * streak, y - self.vy[i] * streak
            if abs(ex - x) + abs(ey - y) > 2:
                pygame.draw.aaline(surf, col, (ex, ey), (x, y))
            elif size > 1:
                pygame.gfxdraw.filled_circle(surf, int(x), int(y), int(size), col)
            else:
                surf.set_at((int(x) % W, int(y) % H), col)


def constellation(surf, cfg, shapes, hue_shift):
    """Fine lines between shapes that are close to each other."""
    c = cfg["layers"]["constellation"]
    pts = shapes[-160:]
    if len(pts) < 2:
        return
    W, H = surf.get_size()
    xy = np.array([(s.x, s.y) for s in pts])
    dmax = c["distance"] * min(W, H)
    d = np.hypot(xy[:, None, 0] - xy[None, :, 0], xy[:, None, 1] - xy[None, :, 1])
    i, j = np.where(np.triu(d < dmax, 1))
    if len(i) > c["max_lines"]:
        sel = np.argsort(d[i, j])[:int(c["max_lines"])]
        i, j = i[sel], j[sel]
    cols = [s.color(hue_shift) for s in pts]
    for a, b in zip(i, j):
        f = 1 - d[a, b] / dmax
        ca, cb = cols[a], cols[b]
        col = (int((ca[0] + cb[0]) * 0.5 * f), int((ca[1] + cb[1]) * 0.5 * f), int((ca[2] + cb[2]) * 0.5 * f))
        aa_line(surf, col, (pts[a].x, pts[a].y), (pts[b].x, pts[b].y), int(c["width"]))


def glitch(surf, cfg, amount, colors):
    """Shift horizontal slices sideways and split one colour channel off."""
    c = cfg["layers"]["glitch"]
    W, H = surf.get_size()
    src = surf.copy()
    for _ in range(int(c["slices"])):
        h = random.randint(max(2, H // 60), max(3, H // 8))
        y = random.randint(0, H - h)
        dx = int(random.uniform(-1, 1) * c["max_shift"] * W * amount)
        surf.blit(src, (dx, y), (0, y, W, h))
    sp = int(c["rgb_split"] * amount)
    if sp:
        tint = src.copy()
        blend_fill(tint, random.choice(colors), pygame.BLEND_RGB_MULT)
        surf.blit(tint, (sp, 0), special_flags=pygame.BLEND_RGB_ADD)


# ------------------------------------------------------- complex geometry
PHI = (1 + 5 ** 0.5) / 2


def _solid(name):
    """Unit-radius vertices + edges of a Platonic solid."""
    if name == "tetrahedron":
        v = [(1, 1, 1), (1, -1, -1), (-1, 1, -1), (-1, -1, 1)]
    elif name == "cube":
        v = [(x, y, z) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)]
    elif name == "octahedron":
        v = [(1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)]
    elif name == "icosahedron":
        v = []
        for a in (-1, 1):
            for b in (-PHI, PHI):
                v += [(0, a, b), (a, b, 0), (b, 0, a)]
    elif name == "dodecahedron":
        v = [(x, y, z) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)]
        for a in (-1 / PHI, 1 / PHI):
            for b in (-PHI, PHI):
                v += [(0, a, b), (a, b, 0), (b, 0, a)]
    else:
        raise ValueError(f"unknown solid '{name}'")
    v = np.array(v, float)
    v /= np.linalg.norm(v[0])
    d = np.linalg.norm(v[:, None] - v[None], axis=2)
    m = d[d > 1e-6].min()
    i, j = np.where(np.triu(np.abs(d - m) < 1e-3, 1))
    return v, list(zip(i.tolist(), j.tolist()))


SOLIDS = ["tetrahedron", "cube", "octahedron", "icosahedron", "dodecahedron"]
_SOLID_CACHE = {n: _solid(n) for n in SOLIDS}


class Solids:
    """Nested 3D wireframe polyhedra, each turning with its own band."""

    def __init__(self):
        self.ang = np.zeros((8, 3))
        self.spin = np.zeros((8, 3))

    def kick(self, cfg):
        k = cfg["layers"]["solids"]["kick_spin"]
        self.spin += np.random.uniform(-k, k, self.spin.shape)

    def draw(self, surf, cfg, energies, colors, dt, kick_pulse):
        c = cfg["layers"]["solids"]
        W, H = surf.get_size()
        m = min(W, H)
        cx, cy = W / 2, H / 2
        n = min(8, int(c["count"]))
        types = c["types"]
        nb = len(energies)
        persp = float(c["perspective"])
        self.spin *= math.exp(-dt / 0.6)
        for k in range(n):
            e = float(energies[min(nb - 1, (k * nb) // max(1, n))]) if nb else 0
            base = np.array([0.31, 0.47, 0.17]) * (1 + 0.4 * k) * (1 if k % 2 == 0 else -1)
            self.ang[k] += (base * c["spin"] * (1 + 2 * e) + self.spin[k]) * 2 * math.pi * dt
            v, edges = _SOLID_CACHE[types[k % len(types)]]
            ax, ay, az = self.ang[k]
            cxr, sxr, cyr, syr, czr, szr = math.cos(ax), math.sin(ax), math.cos(ay), math.sin(ay), math.cos(az), math.sin(az)
            rot = (np.array([[1, 0, 0], [0, cxr, -sxr], [0, sxr, cxr]]) @
                   np.array([[cyr, 0, syr], [0, 1, 0], [-syr, 0, cyr]]) @
                   np.array([[czr, -szr, 0], [szr, czr, 0], [0, 0, 1]]))
            p = v @ rot.T
            R = m * c["radius"] * (0.35 + 0.65 * (k + 1) / n) * (1 + c["react"] * e + 0.06 * kick_pulse)
            f = persp / (persp + p[:, 2])
            sx, sy = cx + p[:, 0] * R * f, cy + p[:, 1] * R * f
            col = colors[k % len(colors)]
            for a, b in edges:
                depth = (2 - (p[a, 2] + p[b, 2]) / 2) / 3          # front edges brighter
                cc = fade_to(BLACK, col, (0.25 + 0.75 * e) * (0.35 + 0.65 * depth))
                aa_line(surf, cc, (sx[a], sy[a]), (sx[b], sy[b]), int(c["width"]))
            if c["vertices"]:
                for i in range(len(v)):
                    cc = fade_to(BLACK, col, 0.4 + 0.6 * e)
                    aa_circle(surf, cc, sx[i], sy[i], max(1, int(2 + 3 * e)), 1, True)


SPIRO_RATIOS = [(3, 7), (2, 5), (5, 13), (3, 8), (4, 9), (5, 12), (7, 17), (3, 10), (5, 11)]


class Spiro:
    """Spirograph curves (hypotrochoids) that breathe with the music."""

    def __init__(self):
        self.ratios = []
        self.rot = 0.0
        self.kicks = 0

    def new_scene(self, cfg):
        n = int(cfg["layers"]["spiro"]["curves"])
        self.ratios = random.sample(SPIRO_RATIOS, min(n, len(SPIRO_RATIOS)))

    def kick(self, cfg):
        self.kicks += 1
        every = int(cfg["layers"]["spiro"]["change_every_kicks"])
        if every and self.kicks % every == 0 and self.ratios:
            self.ratios[random.randrange(len(self.ratios))] = random.choice(SPIRO_RATIOS)

    def draw(self, surf, cfg, energies, colors, dt, level):
        c = cfg["layers"]["spiro"]
        if len(self.ratios) != int(c["curves"]):
            self.new_scene(cfg)
        W, H = surf.get_size()
        m = min(W, H)
        cx, cy = W / 2, H / 2
        self.rot += c["spin"] * 2 * math.pi * dt
        nb = len(energies)
        npts = int(c["points"])
        for k, (p, q) in enumerate(self.ratios):
            e = float(energies[min(nb - 1, (k * 2 + 1) % max(1, nb))]) if nb else level
            r = p / q
            d = r * (0.45 + c["react"] * e)
            t = np.linspace(0, 2 * math.pi * p, npts)
            x = (1 - r) * np.cos(t) + d * np.cos((1 - r) / r * t)
            y = (1 - r) * np.sin(t) - d * np.sin((1 - r) / r * t)
            scale = m * c["radius"] / (1 - r + d) * (0.7 + 0.3 * (k + 1) / len(self.ratios))
            a = self.rot * (1 if k % 2 == 0 else -1) * (1 + 0.5 * k)
            ca, sa = math.cos(a), math.sin(a)
            px, py = cx + (x * ca - y * sa) * scale, cy + (x * sa + y * ca) * scale
            col = fade_to(BLACK, colors[k % len(colors)], 0.3 + 0.7 * e)
            pygame.draw.aalines(surf, col, True, list(zip(px.tolist(), py.tolist())))
            if c["width"] > 1:
                pygame.draw.lines(surf, fade_to(BLACK, col, 0.5), True, list(zip(px.tolist(), py.tolist())), int(c["width"]))


class Sacred:
    """Flower of Life + Metatron's Cube; each ring of circles lights up with a band."""

    def __init__(self):
        self.rot = 0.0

    def draw(self, surf, cfg, energies, colors, dt, kick_pulse, level):
        c = cfg["layers"]["sacred"]
        W, H = surf.get_size()
        m = min(W, H)
        cx, cy = W / 2, H / 2
        self.rot += c["spin"] * 2 * math.pi * dt
        r = m * c["radius"] * (1 + c["kick_pulse"] * kick_pulse)
        rings = int(c["rings"])
        nb = len(energies)
        # hex lattice of circle centres
        pts = []
        for i in range(-rings, rings + 1):
            for j in range(-rings, rings + 1):
                if abs(i + j) > rings:
                    continue
                x = r * (i + j / 2)
                y = r * j * math.sqrt(3) / 2
                ring = max(abs(i), abs(j), abs(i + j))
                ca, sa = math.cos(self.rot), math.sin(self.rot)
                pts.append((cx + x * ca - y * sa, cy + x * sa + y * ca, ring))
        for x, y, ring in pts:
            e = float(energies[min(nb - 1, ring)]) if nb else level
            aa_circle(surf, fade_to(BLACK, colors[ring % len(colors)], 0.25 + 0.75 * e), x, y, r, 1, False)
        aa_circle(surf, fade_to(BLACK, colors[-1], 0.5 + 0.5 * level), cx, cy, r * (rings + 1), 1, False)
        if c["metatron"]:
            # 13 centres: middle, inner hexagon, outer hexagon -> every pair connected
            cen = [(cx, cy)]
            for k in range(6):
                a = self.rot * -1.5 + k * math.pi / 3
                cen.append((cx + r * 2 * math.cos(a), cy + r * 2 * math.sin(a)))
                cen.append((cx + r * 4 * math.cos(a), cy + r * 4 * math.sin(a)))
            col = fade_to(BLACK, colors[1 % len(colors)], 0.15 + 0.6 * max(level, kick_pulse))
            for i in range(len(cen)):
                for j in range(i + 1, len(cen)):
                    pygame.draw.aaline(surf, col, cen[i], cen[j])
            for x, y in cen:
                aa_circle(surf, fade_to(BLACK, colors[0], 0.6 + 0.4 * level), x, y, max(2, r * 0.12), 1, True)


class Fractal:
    """'Whirl' / pursuit pattern: each polygon is drawn inside the last, a little turned."""

    def __init__(self):
        self.rot = 0.0

    def draw(self, surf, cfg, energies, colors, dt, level, kick_pulse):
        c = cfg["layers"]["fractal"]
        W, H = surf.get_size()
        m = min(W, H)
        cx, cy = W / 2, H / 2
        self.rot += c["spin"] * 2 * math.pi * dt
        n = int(c["sides"])
        depth = int(c["depth"])
        nb = len(energies)
        e_low = float(energies[min(1, nb - 1)]) if nb else level
        e_mid = float(energies[min(3, nb - 1)]) if nb else level
        t = min(0.45, max(0.01, c["twist"] + c["react"] * e_mid))
        copies = int(c["copies"])
        for cp in range(copies):
            if copies == 1:
                ox, oy, R0 = cx, cy, m * c["radius"]
            else:   # a ring of whirls around the centre
                a = self.rot * 0.5 + cp * 2 * math.pi / copies
                ox, oy = cx + m * 0.3 * math.cos(a), cy + m * 0.3 * math.sin(a)
                R0 = m * c["radius"] * 0.45
            R0 *= 1 + 0.08 * kick_pulse + 0.1 * e_low
            pts = _poly(ox, oy, R0, n, self.rot * (1 if cp % 2 == 0 else -1))
            for d in range(depth):
                f = 1 - d / depth
                col = fade_to(BLACK, colors[(d * len(colors)) // depth], (0.25 + 0.75 * max(level, e_mid)) * (0.35 + 0.65 * f))
                pygame.draw.aalines(surf, col, True, pts)
                pts = [(pts[i][0] + (pts[(i + 1) % n][0] - pts[i][0]) * t,
                        pts[i][1] + (pts[(i + 1) % n][1] - pts[i][1]) * t) for i in range(n)]


# ------------------------------------------------------------ hypnotic layers
# ------------------------------------------------- genesis: the sacred journey
GENESIS_STAGES = ["point", "circle", "vesica", "seed", "flower", "fruit", "metatron",
                  "cube", "star", "octa", "cosmos", "return"]


def _ease(u):
    u = 0.0 if u < 0 else (1.0 if u > 1 else u)
    return u * u * (3 - 2 * u)


def _rot_xyz(ax, ay):
    cx, sx, cy, sy = math.cos(ax), math.sin(ax), math.cos(ay), math.sin(ay)
    return (np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]]) @
            np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]]))


class Genesis:
    """One continuous piece: point -> circle -> Vesica Piscis -> Seed of Life -> Flower of Life
    -> Fruit of Life -> Metatron's Cube -> the cube rises out of Metatron's lines in 3D ->
    star tetrahedron -> octahedron -> icosahedron + dodecahedron -> folds back into the point.
    Every stage grows out of the one before; timing follows the beat."""

    def __init__(self):
        self.progress = 0.0      # in beats
        self.rot = 0.0           # slow 2D turn of the whole figure
        self.spin = 0.0          # 3D turn of the solids
        self.spin_speed = 0.0
        # cube seen along its diagonal = a hexagon with a "Y" inside = Metatron's cube outline
        d = np.array([1.0, 1.0, 1.0]) / math.sqrt(3)
        z = np.array([0.0, 0.0, 1.0])
        v = np.cross(d, z)
        s, c = np.linalg.norm(v), float(d @ z)
        vx = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
        R = np.eye(3) + vx + vx @ vx * ((1 - c) / (s * s))
        cube, cedges = _SOLID_CACHE["cube"]
        p = cube @ R.T
        k = int(np.argmax(np.hypot(p[:, 0], p[:, 1])))
        phi = math.atan2(p[k, 1], p[k, 0])
        Rz = np.array([[math.cos(-phi), -math.sin(-phi), 0], [math.sin(-phi), math.cos(-phi), 0], [0, 0, 1]])
        self.R0 = Rz @ R
        self.cube, self.cube_e = cube, cedges
        prod = cube[:, 0] * cube[:, 1] * cube[:, 2]
        a, b = np.where(prod > 0)[0], np.where(prod < 0)[0]
        self.tetA = [(int(i), int(j)) for n, i in enumerate(a) for j in a[n + 1:]]
        self.tetB = [(int(i), int(j)) for n, i in enumerate(b) for j in b[n + 1:]]
        f = 1 / math.sqrt(3)       # octahedron at the cube's face centres (the two tetrahedra's core)
        self.octa = np.array([(f, 0, 0), (-f, 0, 0), (0, f, 0), (0, -f, 0), (0, 0, f), (0, 0, -f)])
        self.octa_e = [(i, j) for i in range(6) for j in range(i + 1, 6) if j != (i ^ 1)]
        self.icosa, self.icosa_e = _SOLID_CACHE["icosahedron"]
        self.dodeca, self.dodeca_e = _SOLID_CACHE["dodecahedron"]

    # ---- timing
    def lengths(self, c):
        b = c["beats"]
        sp = max(0.05, float(c["speed"]))
        return [max(0.5, float(b.get(n, 8)) / sp) for n in GENESIS_STAGES]

    def stage(self, c):
        L = self.lengths(c)
        total = sum(L)
        cyc = int(self.progress // total)
        s = self.progress - cyc * total
        for i, ln in enumerate(L):
            if s < ln:
                return i, s / ln, cyc
            s -= ln
        return len(L) - 1, 1.0, cyc

    def name(self, cfg):
        i, u, _ = self.stage(cfg["layers"]["genesis"])
        return f"{GENESIS_STAGES[i]} {int(u * 100)}%"

    # ---- drawing helpers
    @staticmethod
    def _arc(surf, col, x, y, r, a0, u):
        if u <= 0.005 or r < 1:
            return
        n = max(6, int(110 * u))
        pts = [(x + r * math.cos(a0 + 2 * math.pi * u * i / n), y + r * math.sin(a0 + 2 * math.pi * u * i / n))
               for i in range(n + 1)]
        pygame.draw.aalines(surf, col, u >= 0.999, pts)

    @staticmethod
    def _seg(surf, col, a, b, u):
        if u <= 0.005:
            return
        pygame.draw.aaline(surf, col, a, (a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u))

    def draw(self, surf, cfg, energies, palettes, dt, level, kick_pulse, bpm):
        c = cfg["layers"]["genesis"]
        self.progress += dt * (bpm or 125.0) / 60.0
        i, u, cyc = self.stage(c)
        st = GENESIS_STAGES[i]

        def vis(name):                               # 0 before the stage, 0..1 during, 1 after
            k = GENESIS_STAGES.index(name)
            return 0.0 if i < k else (u if i == k else 1.0)

        W, H = surf.get_size()
        m = min(W, H)
        cx, cy = W / 2, H / 2
        r = m * c["size"]
        self.rot += c["spin2d"] * 2 * math.pi * dt
        g = 1 - _ease(u) if st == "return" else 1.0                     # fold back into the point
        if c["camera"]:   # start close on the point, pull back as the figure grows
            zs = c["camera_zoom"]
            z0, z1 = zs[i % len(zs)], zs[(i + 1) % len(zs)]
            g *= z0 + (z1 - z0) * _ease(u)
        ca, sa = math.cos(self.rot), math.sin(self.rot)

        def P(x, y):
            return (cx + (x * ca - y * sa) * g, cy + (x * sa + y * ca) * g)

        # colours: this cycle's palette, blending into the next one while folding back
        pa, pb = palettes[cyc % len(palettes)], palettes[(cyc + 1) % len(palettes)]
        mix = _ease(u) if st == "return" else 0.0

        def col(k, f):
            a, b = pa[k % len(pa)], pb[k % len(pb)]
            rgb = (a[0] + (b[0] - a[0]) * mix, a[1] + (b[1] - a[1]) * mix, a[2] + (b[2] - a[2]) * mix)
            return fade_to(BLACK, rgb, f)

        nb = len(energies)

        def en(k):
            return float(energies[min(nb - 1, k)]) if nb else level

        lift = 0.3 * kick_pulse

        def br(e, f=1.0):
            return min(1.0, (0.4 + 0.6 * e + lift) * f)

        # the point: where everything starts and ends
        pf = _ease(vis("point") * 2) * (1 - 0.6 * vis("flower"))
        if st == "return":
            pf = max(pf, _ease(u * 1.5))
        if pf > 0.01:
            x, y = P(0, 0)
            rr = max(2, int((3 + 6 * kick_pulse + 4 * en(1)) * (m / 720)))
            aa_circle(surf, col(4, br(en(1), pf)), x, y, rr, 1, True)

        # Seed / Flower of Life: hex lattice of circles, drawn on one by one
        dim2d = 1 - 0.55 * vis("fruit") - 0.3 * _ease(vis("cube"))
        lattice = [(0, 0, 0)]
        for k in range(6):
            a = k * math.pi / 3
            lattice.append((r * math.cos(a), r * math.sin(a), 1))
        for k in range(6):
            a = k * math.pi / 3
            lattice.append((2 * r * math.cos(a), 2 * r * math.sin(a), 2))
            a2 = a + math.pi / 6
            lattice.append((r * math.sqrt(3) * math.cos(a2), r * math.sqrt(3) * math.sin(a2), 2))
        for n, (x, y, ring) in enumerate(lattice):
            if n == 0:
                p = _ease(vis("circle"))
            elif n == 1:
                p = _ease(vis("vesica"))
            elif n < 7:
                p = _ease(vis("seed") * 5 - (n - 2))
            else:
                p = _ease(vis("flower") * 13 - (n - 7))
            if p <= 0:
                continue
            X, Y = P(x, y)
            a0 = math.atan2(-y, -x) if n else -math.pi / 2                # draw from the touching point
            self._arc(surf, col(ring, br(en(ring + 1), dim2d)), X, Y, r * g, a0 + self.rot, p)
        p = _ease(vis("flower") * 13 - 12)                                   # the enclosing circle
        if p > 0:
            X, Y = P(0, 0)
            self._arc(surf, col(3, br(en(2), dim2d)), X, Y, 3 * r * g, -math.pi / 2 + self.rot, p)

        # Fruit of Life (13 circles) and Metatron's Cube (all 78 connecting lines)
        cen = [(0.0, 0.0)]
        for k in range(6):
            a = k * math.pi / 3
            cen.append((2 * r * math.cos(a), 2 * r * math.sin(a)))
        for k in range(6):
            a = k * math.pi / 3
            cen.append((4 * r * math.cos(a), 4 * r * math.sin(a)))
        fdim = 1 - 0.6 * _ease(vis("cube")) - 0.2 * vis("cosmos")
        for n, (x, y) in enumerate(cen[1:]):
            p = _ease(vis("fruit") * 12 - n)
            if p > 0:
                X, Y = P(x, y)
                self._arc(surf, col(2, br(en(3), fdim)), X, Y, r * g, math.atan2(y, x) + math.pi + self.rot, p)
        pairs = [(a, b) for a in range(13) for b in range(a + 1, 13)]
        mdim = 1 - 0.85 * _ease(vis("cube") * 1.5)
        if vis("metatron") > 0 and mdim > 0.02:
            for n, (a, b) in enumerate(pairs):
                p = _ease(vis("metatron") * 2 - n / len(pairs))
                if p > 0:
                    self._seg(surf, col(1, br(en(4), mdim)), P(*cen[a]), P(*cen[b]), p)
            for x, y in cen:
                X, Y = P(x, y)
                aa_circle(surf, col(4, br(en(5), mdim * vis("metatron"))), X, Y, max(2, int(r * 0.08 * g)), 1, True)

        # 3D: the cube rises out of Metatron's lines, then the other solids grow inside it
        if i < GENESIS_STAGES.index("cube"):
            self.spin, self.spin_speed = 0.0, 0.0
        else:
            target = 0.0 if st == "return" else _ease(vis("cube"))
            self.spin_speed += (target - self.spin_speed) * min(1.0, dt * 2)
            self.spin += self.spin_speed * c["spin3d"] * 2 * math.pi * dt * (1 + 0.6 * level)
        if vis("cube") > 0:
            R = _rot_xyz(self.spin * 0.6, self.spin) @ self.R0
            scale = 4 * r / math.sqrt(2 / 3)
            persp = 0.35 * min(1.0, self.spin_speed)

            def proj(vs, rad=1.0):
                q = vs @ R.T
                f = 1 / (1 + persp * q[:, 2])
                out = []
                for (x, y, _), ff in zip(q, f):
                    out.append(P(x * scale * rad * ff, y * scale * rad * ff))
                return out

            def edges(pts, es, k, e, f, grow=1.0):
                cc = col(k, br(e, f))
                for a, b in es:
                    if grow >= 0.999:
                        pygame.draw.aaline(surf, cc, pts[a], pts[b])
                    else:   # lines grow out from their middle
                        mx, my = (pts[a][0] + pts[b][0]) / 2, (pts[a][1] + pts[b][1]) / 2
                        self._seg(surf, cc, (mx, my), pts[a], grow)
                        self._seg(surf, cc, (mx, my), pts[b], grow)

            cp = proj(self.cube)
            cube_f = _ease(vis("cube") * 2) * (1 - 0.6 * vis("star"))
            edges(cp, self.cube_e, 0, en(1), cube_f)
            for x, y in cp:
                aa_circle(surf, col(4, br(en(5), cube_f)), x, y, max(2, int(3 * m / 720)), 1, True)
            if vis("star") > 0:
                gs = _ease(vis("star") * 1.5)
                edges(cp, self.tetA, 1, en(2), 1 - 0.3 * vis("cosmos"), gs)
                edges(cp, self.tetB, 3, en(3), 1 - 0.3 * vis("cosmos"), gs)
            if vis("octa") > 0:
                edges(proj(self.octa), self.octa_e, 2, en(4), 1.0, _ease(vis("octa") * 1.5))
            if vis("cosmos") > 0:
                gc = _ease(vis("cosmos") * 2)
                edges(proj(self.icosa, 0.5 * gc + 0.2), self.icosa_e, 4, en(5), gc)
                edges(proj(self.dodeca, 0.6 + 0.45 * gc), self.dodeca_e, 0, en(6), gc * 0.8)


class Spiral:
    """Classic hypnotic spiral: filled arms turning endlessly, twisting with the mids."""

    def __init__(self):
        self.rot = 0.0
        self.twist = 0.0
        self.kick_spin = 0.0

    def kick(self, cfg):
        self.kick_spin = cfg["layers"]["spiral"]["kick_spin"]

    def draw(self, surf, cfg, energies, colors, dt, level, breath):
        c = cfg["layers"]["spiral"]
        W, H = surf.get_size()
        cx, cy = W / 2, H / 2
        R = math.hypot(W, H) / 2 * c["radius"]
        nb = len(energies)
        mid = float(energies[min(3, nb - 1)]) if nb else level
        k = math.exp(-dt / 0.6)                        # slow, smooth reaction - no jitter
        self.twist = self.twist * k + mid * (1 - k)
        self.kick_spin *= math.exp(-dt / 0.5)
        self.rot += (c["spin"] * (1 + 0.5 * level) + self.kick_spin) * 2 * math.pi * dt
        arms = max(1, int(c["arms"]))
        twist = c["twist"] * (1 + c["react"] * self.twist) * 2 * math.pi
        npts = int(c["points"])
        rs = np.linspace(2, R, npts)
        th = twist * (rs / R) ** 0.85
        wid = c["width"] * 2 * math.pi / arms
        for a in range(arms):
            t0 = self.rot + a * 2 * math.pi / arms
            col = colors[a % len(colors)]
            f = (0.25 + 0.55 * level + 0.2 * breath)
            x1, y1 = cx + rs * np.cos(t0 + th), cy + rs * np.sin(t0 + th)
            x2, y2 = cx + rs * np.cos(t0 + th + wid), cy + rs * np.sin(t0 + th + wid)
            poly = list(zip(x1.tolist(), y1.tolist())) + list(zip(x2[::-1].tolist(), y2[::-1].tolist()))
            pygame.gfxdraw.filled_polygon(surf, _ipts(poly), fade_to(BLACK, col, f * c["fill"]))
            pygame.draw.aalines(surf, fade_to(BLACK, col, min(1.0, f * 1.3)), False, list(zip(x1.tolist(), y1.tolist())))


class Rings:
    """Concentric rings flowing outwards forever; a second set drifting against them
    makes moire interference patterns."""

    def __init__(self):
        self.phase = 0.0
        self.phase2 = 0.0

    def draw(self, surf, cfg, energies, colors, dt, level, t, breath):
        c = cfg["layers"]["rings"]
        W, H = surf.get_size()
        m = min(W, H)
        diag = math.hypot(W, H) / 2
        sp = max(3.0, c["spacing"] * m)
        speed = c["speed"] * (0.4 + 1.6 * level)
        self.phase += speed * dt
        self.phase2 -= speed * 0.7 * dt
        nb = len(energies)
        width = int(c["width"])
        sets = [(W / 2, H / 2, self.phase, 1.0)]
        if c["moire"]:
            off = c["moire_offset"] * m
            sets.append((W / 2 + off * math.cos(t * 0.31), H / 2 + off * math.sin(t * 0.23), self.phase2, 0.6))
        for cx, cy, ph, dim in sets:
            base = math.floor(ph)
            frac = ph - base
            n = int(diag / sp) + 2
            for i in range(n):
                r = (i + frac) * sp * (1 + c["wobble"] * math.sin(t * 1.3 + i * 0.4))
                if r < 2:
                    continue
                e = float(energies[min(nb - 1, int(r / diag * nb))]) if nb else level
                edge = min(1.0, r / (sp * 3))                     # fade in from the centre
                f = dim * edge * (0.35 + 0.55 * e + 0.25 * breath)
                col = fade_to(BLACK, colors[(i - base) % len(colors)], f)
                if width > 1:
                    pygame.draw.circle(surf, col, (int(cx), int(cy)), int(r), width)
                pygame.gfxdraw.aacircle(surf, int(cx), int(cy), int(r), col)


class Swirl:
    """Twists the whole picture into a vortex - strongest in the middle."""

    def __init__(self):
        self.key = None
        self.rot = 0.0

    def apply(self, src, amount, spin, dt):
        W, H = src.get_size()
        hw, hh = max(8, W // 2), max(8, H // 2)
        if self.key != (hw, hh):
            yy, xx = np.mgrid[0:hh, 0:hw].astype(np.float32)
            dx, dy = xx.T - hw / 2, yy.T - hh / 2
            self.r = np.hypot(dx, dy)
            self.theta = np.arctan2(dy, dx)
            self.fall = np.clip(1 - self.r / (math.hypot(hw, hh) / 2), 0, 1) ** 2
            self.key = (hw, hh)
        self.rot += spin * 2 * math.pi * dt
        a = self.theta - amount * self.fall - self.rot
        sx = np.clip((hw / 2 + self.r * np.cos(a)).astype(np.int32), 0, hw - 1)
        sy = np.clip((hh / 2 + self.r * np.sin(a)).astype(np.int32), 0, hh - 1)
        small = pygame.transform.smoothscale(src, (hw, hh))
        arr = pygame.surfarray.array3d(small)
        return pygame.transform.smoothscale(pygame.surfarray.make_surface(arr[sx, sy]), (W, H))


class Kaleidoscope:
    """True N-slice kaleidoscope: one wedge of the picture, mirrored around the centre."""

    def __init__(self):
        self.key = None
        self.rot = 0.0

    def apply(self, src, slices, spin, zoom, dt):
        W, H = src.get_size()
        hw, hh = max(8, W // 2), max(8, H // 2)          # work at half size, then scale up
        if self.key != (hw, hh):
            yy, xx = np.mgrid[0:hh, 0:hw].astype(np.float32)
            dx, dy = xx.T - hw / 2, yy.T - hh / 2           # (w, h) layout like surfarray
            self.r = np.hypot(dx, dy)
            self.theta = np.arctan2(dy, dx)
            self.key = (hw, hh)
        self.rot += spin * 2 * math.pi * dt
        seg = 2 * math.pi / max(2, int(slices))
        a = np.mod(self.theta + self.rot, seg)
        a = np.where(a > seg / 2, seg - a, a) - math.pi / 2 - seg / 4   # mirror, sample from the top
        rr = self.r * zoom
        sx = np.clip((hw / 2 + rr * np.cos(a)).astype(np.int32), 0, hw - 1)
        sy = np.clip((hh / 2 + rr * np.sin(a)).astype(np.int32), 0, hh - 1)
        small = pygame.transform.smoothscale(src, (hw, hh))
        arr = pygame.surfarray.array3d(small)
        out = pygame.surfarray.make_surface(arr[sx, sy])
        return pygame.transform.smoothscale(out, (W, H))


# ------------------------------------------------------------- post effects
class PostFX:
    """Glow, chromatic aberration, vignette, film grain and gradient background."""

    def __init__(self):
        self.cache = {}

    def _get(self, key, make):
        if key not in self.cache:
            if len(self.cache) > 40:
                self.cache.clear()
            self.cache[key] = make()
        return self.cache[key]

    def glow(self, frame, strength, size):
        if strength <= 0:
            return
        W, H = frame.get_size()
        d1 = 6 * size
        s1 = pygame.transform.smoothscale(frame, (max(4, int(W / d1)), max(4, int(H / d1))))
        w1, h1 = s1.get_size()
        s2 = pygame.transform.smoothscale(s1, (max(2, w1 // 3), max(2, h1 // 3)))   # wide haze
        s1 = pygame.transform.smoothscale(pygame.transform.smoothscale(s1, (max(2, w1 // 2), max(2, h1 // 2))), (w1, h1))
        s1.blit(pygame.transform.smoothscale(s2, (w1, h1)), (0, 0), special_flags=pygame.BLEND_RGB_ADD)
        st = strength
        while st > 1:                       # brighten on the small image (cheap)
            s1.blit(s1.copy(), (0, 0), special_flags=pygame.BLEND_RGB_ADD)
            st /= 2
        if st < 1:
            blend_fill(s1, (int(255 * st),) * 3, pygame.BLEND_RGB_MULT)
        frame.blit(pygame.transform.smoothscale(s1, (W, H)), (0, 0), special_flags=pygame.BLEND_RGB_ADD)

    def chroma(self, frame, px):
        """Shift red right and blue left by px pixels (lens colour fringing)."""
        px = int(px)
        if px < 1:
            return frame
        arr = pygame.surfarray.pixels3d(frame)
        px = min(px, arr.shape[0] // 4)
        arr[px:, :, 0] = arr[:-px, :, 0].copy()
        arr[:-px, :, 2] = arr[px:, :, 2].copy()
        del arr
        return frame

    def grade(self, frame, v):
        """Film-style colour grading: saturation, exposure, soft highlight roll-off,
        contrast and split toning (tinted shadows / highlights)."""
        key = (round(float(v["exposure"]), 3), round(float(v["filmic"]), 3), round(float(v["contrast"]), 3),
               v["shadows_tint"], v["highlights_tint"], round(float(v["tint_strength"]), 3))
        if key == (0.0, 0.0, 1.0, "#808080", "#808080", 0.0) or (key[:3] == (0.0, 0.0, 1.0) and key[5] == 0.0):
            return

        def make():
            x = np.arange(256) / 255.0
            x = x * 2 ** key[0]                                   # exposure in stops
            x = np.clip(x, 0, 1)
            if key[1] > 0:     # soft shoulder: only the brightest tones are rolled off (creamy, not clipped)
                kn = 1 - 0.8 * min(1.0, key[1])
                hi = x > kn
                x[hi] = kn + (1 - kn) * np.tanh((x[hi] - kn) / (1 - kn))
            if key[2] != 1.0:                                     # S-curve contrast
                sm = x * x * (3 - 2 * x)
                x = np.clip(x + (sm - x) * (key[2] - 1) * 2, 0, 1)
            luts = []
            st = (np.array(hex_rgb(key[3])) - 128) / 128.0
            ht = (np.array(hex_rgb(key[4])) - 128) / 128.0
            for ch in range(3):
                y = x + key[5] * (st[ch] * (1 - x) ** 2 * 0.5 + ht[ch] * x ** 2 * 0.35)
                luts.append((np.clip(y, 0, 1) * 255).astype(np.uint8))
            return luts
        luts = self._get(("lut",) + key, make)
        arr = pygame.surfarray.pixels3d(frame)
        for ch in range(3):
            arr[:, :, ch] = luts[ch][arr[:, :, ch]]
        del arr

    def vignette(self, frame, amount):
        if amount <= 0:
            return
        W, H = frame.get_size()

        def make():
            yy, xx = np.mgrid[0:H, 0:W]
            r = np.hypot((xx - W / 2) / (W / 2), (yy - H / 2) / (H / 2)) / math.sqrt(2)
            v = np.clip(1 - amount * r ** 2 * 1.6, 0, 1)
            arr = (np.repeat(v.T[:, :, None], 3, axis=2) * 255).astype(np.uint8)
            return pygame.surfarray.make_surface(arr)
        frame.blit(self._get(("vig", W, H, round(amount, 2)), make), (0, 0),
                   special_flags=pygame.BLEND_RGB_MULT)

    def grain(self, frame, amount):
        if amount <= 0:
            return
        W, H = frame.get_size()

        def make(seed):
            def f():
                rng = np.random.default_rng(seed)
                g = (rng.random((W, H)) * 255 * min(1.0, amount)).astype(np.uint8)
                return pygame.surfarray.make_surface(np.repeat(g[:, :, None], 3, axis=2))
            return f
        k = random.randrange(4)
        k2 = (k + 1 + random.randrange(3)) % 4
        frame.blit(self._get(("grain", W, H, round(amount, 2), k), make(k)), (0, 0),
                   special_flags=pygame.BLEND_RGB_ADD)
        frame.blit(self._get(("grain", W, H, round(amount, 2), k2), make(k2)), (0, 0),
                   special_flags=pygame.BLEND_RGB_SUB)

    def background(self, W, H, top, bottom):
        def make():
            t, b = np.array(hex_rgb(top)), np.array(hex_rgb(bottom))
            ramp = np.linspace(0, 1, H)[None, :, None]
            arr = (t * (1 - ramp) + b * ramp).repeat(W, axis=0).astype(np.uint8)
            return pygame.surfarray.make_surface(arr)
        return self._get(("bg", W, H, top, bottom), make)


# ---------------------------------------------------------------- recording
def ffmpeg_exe():
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return "ffmpeg"


def video_args(out, live=False):
    """Encoder settings from [output]: a target bitrate (predictable file size) or a CRF quality."""
    crf = int(out.get("crf", 0) or 0)
    preset = out.get("live_preset", "veryfast") if live else out.get("preset", "medium")
    args = ["-c:v", "libx264", "-preset", str(preset), "-pix_fmt", "yuv420p"]
    if crf > 0:
        args += ["-crf", str(crf)]
    else:
        br = str(out.get("bitrate", "6M"))
        num = float(br.rstrip("kKmM") or 6)
        unit = br[-1].upper() if br[-1].isalpha() else "M"
        args += ["-b:v", br, "-maxrate", f"{num * 1.33:g}{unit}", "-bufsize", f"{num * 2.66:g}{unit}"]
    return args


class VideoWriter:
    def __init__(self, path, size, fps, audio_path=None, out=None, live=False):
        out = out or {}
        w, h = size
        self.size = (w - w % 2, h - h % 2)
        cmd = [ffmpeg_exe(), "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
               "-s", f"{self.size[0]}x{self.size[1]}", "-r", str(fps), "-i", "-"]
        if audio_path:
            cmd += ["-i", audio_path, "-c:a", "aac", "-b:a", str(out.get("audio_bitrate", "256k")), "-shortest"]
        cmd += video_args(out, live) + [path]
        self.proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)

    def write(self, surf, times=1):
        if surf.get_size() != self.size:
            surf = pygame.transform.smoothscale(surf, self.size)
        data = pygame.image.tobytes(surf, "RGB")
        for _ in range(times):
            self.proc.stdin.write(data)

    def close(self):
        self.proc.stdin.close()
        self.proc.wait()


class LiveRecorder:
    """Records the picture and the incoming sound in real time, then joins them."""

    def __init__(self, path, size, fps, buf, out=None):
        import soundfile as sf
        self.path, self.fps, self.buf = path, fps, buf
        self.tmpdir = tempfile.mkdtemp(prefix="soundshapes_")
        self.vpath = os.path.join(self.tmpdir, "video.mp4")
        self.apath = os.path.join(self.tmpdir, "audio.wav")
        self.out = out or {}
        self.video = VideoWriter(self.vpath, size, fps, out=self.out, live=True)
        self.q = queue.Queue()
        self.wav = sf.SoundFile(self.apath, "w", samplerate=buf.sr, channels=buf.channels)
        self.alive = True
        self.thread = threading.Thread(target=self._write_audio, daemon=True)
        self.thread.start()
        self.listener = lambda b: self.q.put(b.copy())
        buf.listeners.append(self.listener)
        self.t0 = time.perf_counter()
        self.frames = 0

    def _write_audio(self):
        while self.alive or not self.q.empty():
            try:
                b = self.q.get(timeout=0.1)
            except queue.Empty:
                continue
            if b.ndim == 1:
                b = b[:, None]
            if b.shape[1] != self.wav.channels:
                b = np.repeat(b[:, :1], self.wav.channels, axis=1)
            self.wav.write(b)

    def add_frame(self, surf):
        due = int((time.perf_counter() - self.t0) * self.fps) + 1
        if due > self.frames:
            self.video.write(surf, due - self.frames)
            self.frames = due

    def elapsed(self):
        return time.perf_counter() - self.t0

    def stop(self):
        self.buf.listeners.remove(self.listener)
        self.alive = False
        self.thread.join()
        self.wav.close()
        self.video.close()
        subprocess.run([ffmpeg_exe(), "-y", "-loglevel", "error", "-i", self.vpath, "-i", self.apath,
                        "-c:v", "copy", "-c:a", "aac", "-b:a", str(self.out.get("audio_bitrate", "256k")),
                        "-shortest", self.path], check=False)
        print(f"Saved recording: {self.path}")


# -------------------------------------------------------------------- app
class App:
    def __init__(self, cfg_path, source, buf, headless=False, size=None, scene_filter=None):
        self.cfg_path = cfg_path
        self.scene_filter = scene_filter or []
        self.cfg = load_config(cfg_path)
        self.cfg_mtime = os.path.getmtime(cfg_path)
        self.size_override = size
        if size:
            self.cfg["window"]["width"], self.cfg["window"]["height"] = size
        self.source, self.buf = source, buf
        w = self.cfg["window"]
        flags = 0 if headless else pygame.RESIZABLE
        if w["fullscreen"] and not headless:
            flags |= pygame.FULLSCREEN
        self.screen = pygame.display.set_mode((w["width"], w["height"]), flags)
        pygame.display.set_caption("Sound Shapes")
        self.font = pygame.font.SysFont(None, 22)
        self.an = Analyzer(self.cfg, buf.sr)
        self.shapes = []
        self.canvas = None
        self.kick_pulse = 0.0
        self.glitch_amt = 0.0
        self.angle = 0.0        # continuous rotation
        self.kick_angle = 0.0   # jolt on kicks, springs back
        self.frozen = False
        self.message, self.message_until = "", 0
        self.recorder = None
        self.t = 0.0
        self.last = (np.zeros(len(self.cfg["bands"])), 0.0)
        self.tunnel, self.ring, self.grid = Tunnel(), SpectrumRing(), Grid()
        self.mandala, self.wave, self.particles, self.fx = Mandala(), Waveform(), Particles(), PostFX()
        self.solids, self.spiro, self.sacred, self.fractal = Solids(), Spiro(), Sacred(), Fractal()
        self.kaleido = Kaleidoscope()
        self.spiral, self.rings, self.swirl = Spiral(), Rings(), Swirl()
        self.genesis = Genesis()
        self.beat_count, self.breath = 0, 0.0
        self.xfade_img, self.xfade_left, self.xfade_dur = None, 0.0, 1.0
        self.last_comp = None
        self.scene_idx, self.manual, self.beats, self.scene_t0 = 0, {}, 0, 0.0
        self.tunnel.new_scene(self.cfg)

    # ---- config / scenes
    def apply_cli(self):
        """Command-line options win over config.toml (also after it is reloaded)."""
        self.cfg["output"].update(getattr(self, "cli_output", {}))
        if getattr(self, "cli_fps", None):
            self.cfg["window"]["fps"] = int(self.cli_fps)

    def reload(self, force=False):
        try:
            m = os.path.getmtime(self.cfg_path)
            if not force and m == self.cfg_mtime:
                return
            self.cfg_mtime = m
            cfg = load_config(self.cfg_path)
            if self.size_override:
                cfg["window"]["width"], cfg["window"]["height"] = self.size_override
            self.cfg = cfg
            self.apply_cli()
            self.an.configure(self.cfg)
            self.scene_idx %= max(1, len(self.scenes()))
            self.flash_msg("config reloaded")
        except Exception as e:
            self.flash_msg(f"CONFIG ERROR: {e}", 6)

    def flash_msg(self, text, secs=2.5):
        self.message, self.message_until = text, time.time() + secs
        print(text)

    def scenes(self):
        if self.scene_filter:      # --scenes on the command line: exactly these, in this order
            by_name = {s.get("name"): s for s in self.cfg["scenes"]["list"]}
            return [by_name[n] for n in self.scene_filter if n in by_name] or [{"name": "main"}]
        return [s for s in self.cfg["scenes"]["list"] if s.get("enabled", True)] or [{"name": "main"}]

    def scene(self):
        return self.scenes()[self.scene_idx % len(self.scenes())]

    def vis(self):
        """[visual] settings, overridden by the current scene, then by live key presses."""
        v = dict(self.cfg["visual"])
        v.update(self.cfg["post"])
        v.update({k: val for k, val in self.scene().items() if k not in ("name", "enabled")})
        v.update(self.manual)
        return v

    def next_scene(self, reason=""):
        sc = self.scenes()
        if len(sc) > 1:
            if self.cfg["scenes"]["order"] == "random":
                self.scene_idx = random.choice([i for i in range(len(sc)) if i != self.scene_idx])
            else:
                self.scene_idx = (self.scene_idx + 1) % len(sc)
        self.manual.clear()
        self.beats, self.scene_t0 = 0, self.t
        self.angle = self.kick_angle = 0.0
        self.tunnel.new_scene(self.cfg)
        self.spiro.new_scene(self.cfg)
        xf = float(self.cfg["scenes"]["crossfade_s"])
        if xf > 0 and self.last_comp is not None:
            self.xfade_img, self.xfade_left, self.xfade_dur = self.last_comp, xf, xf
        if self.cfg["scenes"]["clear_on_change"]:
            self.shapes.clear()
            self.tunnel.items.clear()
            self.grid.cells.clear()
            self.canvas = None
        self.flash_msg(f"scene: {self.scene().get('name', self.scene_idx + 1)} {reason}", 1.5)

    def palette(self, v=None):
        v = v or self.vis()
        p = v.get("palette", "bands")
        return self.cfg["palettes"].get(p) if p != "bands" else None

    def layer_colors(self, v):
        sat = float(v["saturation"])
        pal = self.palette(v)
        if pal:
            return [saturate(hex_rgb(c), sat) for c in pal]
        cols = [saturate(hex_rgb(b["colors"][0]), sat) for b in self.cfg["bands"] if b["colors"]]
        return cols or [(255, 255, 255)]

    def band_rgb(self, i, band, v):
        sat = float(v["saturation"])
        pal = self.palette(v)
        if pal:
            return saturate(hex_rgb(pal[i % len(pal)] if random.random() < 0.75 else random.choice(pal)), sat)
        if band["colors"]:
            return saturate(hex_rgb(random.choice(band["colors"])), sat)
        hue = band["hue"] if band["hue"] is not None else i / max(1, len(self.cfg["bands"]))
        r, g, b = colorsys.hsv_to_rgb((hue + random.uniform(-0.03, 0.03)) % 1, min(1.0, sat), 1)
        return (int(r * 255), int(g * 255), int(b * 255))

    # ---- spawning
    def vsize(self):
        """Size of the internal drawing surface (window size x render_scale)."""
        W, H = self.screen.get_size()
        sc = float(self.cfg["window"].get("render_scale", 1.0))
        return (max(16, int(W * sc)), max(16, int(H * sc))) if sc != 1.0 else (W, H)

    def position(self, i, nbands, v):
        W, H = self.vsize()
        mode = v["spawn_position"]
        if mode == "center":
            sp = v["center_spread"]
            return (min(W, max(0, random.gauss(W / 2, W * sp / 2))),
                    min(H, max(0, random.gauss(H / 2, H * sp / 2))))
        if mode == "grid":
            n = max(1, int(v["grid_cells"]))
            cw = W / n
            rows = max(1, round(H / cw))
            ch = H / rows
            return (cw * (random.randrange(n) + 0.5), ch * (random.randrange(rows) + 0.5))
        if mode == "radial":
            r = (0.08 + 0.85 * (i + random.random()) / max(1, nbands)) * min(W, H) / 2
            a = random.uniform(0, 2 * math.pi)
            return (W / 2 + r * math.cos(a), H / 2 + r * math.sin(a))
        return (random.uniform(0, W), random.uniform(0, H))

    def make_shape(self, band, i, e, level, v, boost=1.0, pos=None, vel=None):
        W, H = self.vsize()
        scale = min(W, H) / 720
        sh = Shape()
        if v["random_shapes"]:
            pool = ALL_SHAPES
        elif v["shape_set"]:        # the scene's own shapes, for every band
            pool = v["shape_set"]
        else:
            pool = ALL_SHAPES if "random" in band["shapes"] else band["shapes"]
        sh.kind = random.choice(pool)
        sh.x, sh.y = pos if pos else self.position(i, len(self.cfg["bands"]), v)
        pp = band["pitch_position"]
        if pp and pos is None:
            # place by the band's strongest note: low notes left/bottom, high notes right/top
            fr = self.an.dom[i]
            p = math.log(max(fr, band["low"]) / band["low"]) / math.log(band["high"] / band["low"])
            p = min(1.0, max(0.0, p))
            if pp == "x":
                sh.x = (0.06 + 0.88 * p) * W
            else:
                sh.y = (0.94 - 0.88 * p) * H
        sh.size = rand_range(band["size"]) * scale * (0.3 + 0.7 * e) * boost
        sh.rgb = self.band_rgb(i, band, v)
        sh.bright = 0.35 + 0.65 * max(e, level)
        sh.rot = random.uniform(0, 2 * math.pi)
        sh.spin = rand_range(band["spin"]) * 2 * math.pi
        sh.life = sh.max_life = max(0.05, rand_range(band["life"]))
        sh.filled = random.random() < band["fill"]
        sh.band, sh.pulse = i, float(band["pulse"])
        speed = rand_range(band["drift"]) * scale
        if vel is not None:
            sh.vx, sh.vy = vel[0] * speed, vel[1] * speed
        elif v["motion"] in ("outward", "inward"):
            dx, dy = sh.x - W / 2, sh.y - H / 2
            d = math.hypot(dx, dy) or 1
            sgn = 1 if v["motion"] == "outward" else -1
            sh.vx, sh.vy = sgn * dx / d * speed, sgn * dy / d * speed
        elif v["motion"] == "still":
            sh.vx = sh.vy = 0.0
        else:
            a = random.uniform(0, 2 * math.pi)
            sh.vx, sh.vy = math.cos(a) * speed, math.sin(a) * speed
        sh.grow = rand_range(band["grow"])
        return sh

    def formation(self, band, i, n, level, v, boost=1.0):
        """A group of shapes arranged as single / ring / line / burst."""
        W, H = self.vsize()
        m = min(W, H)
        f = random.choice(band["formations"])
        if f == "ring":
            n = max(n, 6)
            cx, cy = (W / 2, H / 2) if random.random() < 0.6 else (random.uniform(0.2, 0.8) * W, random.uniform(0.2, 0.8) * H)
            R = random.uniform(0.12, 0.38) * m
            a0 = random.uniform(0, 2 * math.pi)
            out = []
            for k in range(n):
                a = a0 + k * 2 * math.pi / n
                out.append(self.make_shape(band, i, 1.0, level, v, boost * 0.7,
                                           (cx + R * math.cos(a), cy + R * math.sin(a)), (math.cos(a) * 1.5, math.sin(a) * 1.5)))
            return out
        if f == "line":
            n = max(n, 5)
            horiz = random.random() < 0.5
            c = random.uniform(0.15, 0.85)
            d = random.choice([-1, 1])
            return [self.make_shape(band, i, 1.0, level, v, boost * 0.7,
                                    ((0.08 + 0.84 * k / (n - 1)) * W, c * H) if horiz else (c * W, (0.08 + 0.84 * k / (n - 1)) * H),
                                    (0, d) if horiz else (d, 0)) for k in range(n)]
        if f == "burst":
            n = max(n, 6)
            p = self.position(i, len(self.cfg["bands"]), v)
            out = []
            for _ in range(n):
                a = random.uniform(0, 2 * math.pi)
                out.append(self.make_shape(band, i, 1.0, level, v, boost * 0.8, p, (math.cos(a) * 4, math.sin(a) * 4)))
            return out
        return [self.make_shape(band, i, 1.0, level, v, boost) for _ in range(n)]

    def spawn(self, energies, level, hits, kick, dt, v):
        bands = self.cfg["bands"]
        new = []
        for i, b in enumerate(bands):
            if not b["enabled"]:
                continue
            e = energies[i]
            n = np.random.poisson(e * e * b["rate"] * (0.5 + level) * dt)
            new += [self.make_shape(b, i, e, level, v) for _ in range(n)]
            if hits[i]:
                new += self.formation(b, i, random.randint(*[int(x) for x in b["hit_burst"]]), level, v)
        k = self.cfg["kick"]
        if kick and k["enabled"]:
            idx = next((j for j, b in enumerate(bands) if b["name"] == k["burst_band"]), 0)
            if bands and bands[idx]["enabled"]:
                new += self.formation(bands[idx], idx, random.randint(*[int(x) for x in k["burst"]]), level, v, 1.2)
        self.shapes.extend(new)
        maxn = int(v["max_shapes"])
        if len(self.shapes) > maxn:
            del self.shapes[:len(self.shapes) - maxn]

    def update_shapes(self, dt):
        alive = []
        for s in self.shapes:
            s.life -= dt
            if s.life <= 0:
                continue
            s.rot += s.spin * dt
            s.x += s.vx * dt
            s.y += s.vy * dt
            s.size *= max(0.0, 1 + s.grow * dt)
            alive.append(s)
        self.shapes = alive

    # ---- drawing
    def render(self, dt, samples):
        """Analyse + draw one frame onto self.screen (without HUD)."""
        cfg, k, sc = self.cfg, self.cfg["kick"], self.cfg["scenes"]
        self.t += dt
        energies, level, hits, kick = self.an.process(samples, self.t, dt)
        self.last = (energies, level)

        # automatic scene changes: every N kicks, or every N seconds without kicks
        if sc["auto"] and len(self.scenes()) > 1:
            if kick:
                self.beats += 1
            if self.beats >= sc["change_every_beats"]:
                self.next_scene()
            elif self.t - self.an.kick_last > 2 and self.t - self.scene_t0 > sc["change_every_s"]:
                self.next_scene("(timer)")

        v = self.vis()
        layers = v["layers"]
        colors = self.layer_colors(v)
        style = v["style"]
        kfx = kick and k["enabled"]
        if kfx:
            self.kick_pulse = 1.0
            self.kick_angle = random.choice([-1, 1]) * v["rotate_kick"]
            if "glitch" in layers and random.random() < cfg["layers"]["glitch"]["chance"]:
                self.glitch_amt = 1.0
            if "particles" in layers:
                self.particles.kick(cfg)
            if "mandala" in layers:
                self.mandala.kick(cfg)
            if "solids" in layers:
                self.solids.kick(cfg)
            if "spiral" in layers:
                self.spiral.kick(cfg)
            if "spiro" in layers:
                self.spiro.kick(cfg)
        else:
            self.kick_pulse *= math.exp(-dt / max(1e-3, k["decay_s"]))
        self.glitch_amt *= math.exp(-dt / max(1e-3, cfg["layers"]["glitch"]["decay_s"]))
        self.angle = (self.angle + v["rotate_speed"] * 360 * dt) % 360
        self.kick_angle *= math.exp(-dt / 0.25)
        # breathing: a smooth wave locked to the beat (1 at each kick, 0 half-way)
        if kick:
            self.beat_count += 1
        bpm = self.an.bpm(self.t) or 125.0
        period = 60.0 / bpm
        nbeats = max(1, int(v["breathe_beats"]))
        ph = ((self.t - self.an.kick_last) / period + (self.beat_count % nbeats)) / nbeats
        self.breath = 0.5 + 0.5 * math.cos(2 * math.pi * ph)

        if not self.frozen:
            if "shapes" in layers or "constellation" in layers:
                self.spawn(energies, level, hits, kick, dt, v)
            self.update_shapes(dt)

        size = self.vsize()
        W, H = size
        view = self.screen if size == self.screen.get_size() else (
            self.view if getattr(self, "view", None) and self.view.get_size() == size else pygame.Surface(size))
        self.view = view

        # 1) persistent canvas: fade it (trails) and optionally zoom/turn/shift it (feedback)
        if self.canvas is None or self.canvas.get_size() != size:
            self.canvas = pygame.Surface(size)
            self.canvas.fill(BLACK)
        trails = float(v["trails"])
        if trails >= 1 or trails <= 0:
            self.canvas.fill(BLACK)
        else:
            fz, fr = float(v["feedback_zoom"]), float(v["feedback_rotate"])
            fdx, fdy = float(v["feedback_dx"]), float(v["feedback_dy"])
            step = 60 * dt
            if abs(fz - 1) > 1e-4 or abs(fr) > 1e-4 or fdx or fdy:
                z = fz ** step
                src = pygame.transform.rotate(self.canvas, fr * step) if abs(fr) > 1e-4 else self.canvas
                rw, rh = src.get_size()
                src = pygame.transform.smoothscale(src, (max(2, int(rw * z)), max(2, int(rh * z))))
                sw, sh = src.get_size()
                self.canvas.fill(BLACK)
                self.canvas.blit(src, ((W - sw) // 2 + int(fdx * step), (H - sh) // 2 + int(fdy * step)))
            keep = int(255 * max(0.0, 1 - trails) ** step)
            blend_fill(self.canvas, (keep, keep, keep), pygame.BLEND_RGB_MULT)

        # 2) this frame's light, drawn on black
        layer = self.layer if getattr(self, "layer", None) and self.layer.get_size() == size else pygame.Surface(size)
        self.layer = layer
        layer.fill(BLACK)
        if "grid" in layers:
            if kfx and cfg["layers"]["grid"]["kick_pattern"]:
                self.grid.kick(cfg, W, H, colors)
            for i, h in enumerate(hits):
                if h and cfg["bands"][i]["enabled"]:
                    self.grid.hit(cfg, W, H, self.band_rgb(i, cfg["bands"][i], v))
            self.grid.update_draw(layer, cfg, dt, style)
        if "particles" in layers:
            self.particles.draw(layer, cfg, energies, colors, level, self.t, dt)
        if "tunnel" in layers:
            tc = cfg["layers"]["tunnel"]
            if (kfx and tc["on_kick"]) or any(h and b["name"] == tc["on_band"] for h, b in zip(hits, cfg["bands"])):
                self.tunnel.trigger(cfg, colors)
            self.tunnel.update_draw(layer, cfg, dt, level, style)
        if "genesis" in layers:
            sat = float(v["saturation"])
            pals = [[saturate(hex_rgb(h), sat) for h in cfg["palettes"][p]] for p in cfg["layers"]["genesis"]["palettes"]] \
                or [colors]
            self.genesis.draw(layer, cfg, energies, pals, dt, level, self.kick_pulse, self.an.bpm(self.t))
        if "spiral" in layers:
            self.spiral.draw(layer, cfg, energies, colors, dt, level, self.breath)
        if "rings" in layers:
            self.rings.draw(layer, cfg, energies, colors, dt, level, self.t, self.breath)
        if "mandala" in layers:
            self.mandala.draw(layer, cfg, energies, colors, dt, level)
        if "sacred" in layers:
            self.sacred.draw(layer, cfg, energies, colors, dt, self.kick_pulse, level)
        if "fractal" in layers:
            self.fractal.draw(layer, cfg, energies, colors, dt, level, self.kick_pulse)
        if "spiro" in layers:
            self.spiro.draw(layer, cfg, energies, colors, dt, level)
        if "solids" in layers:
            self.solids.draw(layer, cfg, energies, colors, dt, self.kick_pulse)
        hue_shift = (self.t * v["hue_shift_speed"] / 60.0) % 1 if v["hue_shift_speed"] else 0
        if "constellation" in layers:
            constellation(layer, cfg, self.shapes, hue_shift)
        if "shapes" in layers:
            for s in self.shapes:
                s.draw(layer, hue_shift, energies, style)
        if "waveform" in layers:
            self.wave.draw(layer, cfg, samples, colors, self.kick_pulse, dt)
        if "spectrum" in layers:
            self.ring.draw(layer, cfg, self.an.bars, self.kick_pulse, colors, dt, style)

        if v["blend"] == "light":    # brightest wins: trails never burn out to white
            self.canvas.blit(layer, (0, 0), special_flags=pygame.BLEND_RGB_MAX)
        elif v["blend"] == "add":    # light piles up: intense, can burn out with long trails
            self.canvas.blit(layer, (0, 0), special_flags=pygame.BLEND_RGB_ADD)
        else:
            layer.set_colorkey(BLACK)
            self.canvas.blit(layer, (0, 0))
            layer.set_colorkey(None)

        # 3) mirror
        frame = self.canvas
        mirror = v["mirror"]
        if mirror == "kaleido":
            frame = self.kaleido.apply(self.canvas, v["kaleido_slices"], v["kaleido_spin"], v["kaleido_zoom"], dt)
        elif mirror != "none":
            frame = self.canvas.copy()
            if mirror in ("horizontal", "quad"):
                left = frame.subsurface((0, 0, W // 2, H)).copy()
                frame.blit(pygame.transform.flip(left, True, False), (W - W // 2, 0))
            if mirror in ("vertical", "quad"):
                top = frame.subsurface((0, 0, W, H // 2)).copy()
                frame.blit(pygame.transform.flip(top, False, True), (0, H - H // 2))

        sw = float(v["swirl"])
        if sw:
            frame = self.swirl.apply(frame, sw * (1 + float(v["swirl_breath"]) * (self.breath - 0.5) * 2),
                                     float(v["swirl_spin"]), dt)

        # 4) camera: rotation, breathing, kick zoom, shake
        angle = self.angle + self.kick_angle + v["rotate_sway"] * math.sin(2 * math.pi * self.t / 8)
        zoom = 1 + (k["zoom_pulse"] * float(v["kick_zoom"]) * self.kick_pulse if k["enabled"] else 0)
        zoom *= 1 + float(v["breathe"]) * self.breath
        if v["rotate_fill"] and abs(angle % 360) > 0.05:
            ra = math.radians(angle)
            c_, s_ = abs(math.cos(ra)), abs(math.sin(ra))
            zoom *= max((W * c_ + H * s_) / W, (W * s_ + H * c_) / H)
        shake = k["shake_px"] * self.kick_pulse if k["enabled"] else 0
        ox = random.uniform(-shake, shake) if shake else 0
        oy = random.uniform(-shake, shake) if shake else 0
        if abs(angle % 360) > 0.05:
            frame = pygame.transform.rotate(frame, angle)
        if zoom > 1.002:
            fw, fh = frame.get_size()
            frame = pygame.transform.scale(frame, (int(fw * zoom), int(fh * zoom)))
        fw, fh = frame.get_size()
        out = self.out if getattr(self, "out", None) and self.out.get_size() == size else pygame.Surface(size)
        self.out = out
        out.fill(BLACK)
        out.blit(frame, ((W - fw) // 2 + ox, (H - fh) // 2 + oy))

        # 5) light & lens: glow, colour fringes, glitch
        br = float(v["brightness"])
        if br != 1.0:
            b8 = int(255 * min(1.0, br))
            blend_fill(out, (b8, b8, b8), pygame.BLEND_RGB_MULT)
        self.fx.glow(out, float(v["glow"]) * (1 + 0.6 * self.kick_pulse), float(v["glow_size"]))
        out = self.fx.chroma(out, v["chroma"] + v["chroma_kick"] * self.kick_pulse)
        if "glitch" in layers and self.glitch_amt > 0.05:
            glitch(out, cfg, self.glitch_amt, colors)

        # 6) background gradient (+ kick tint), vignette, grain
        bgt, bgb = v["background_top"], v["background_bottom"]
        if v["background"] != "#000000" and bgt == "#000000" and bgb == "#000000":
            bgt = bgb = v["background"]
        view.blit(self.fx.background(W, H, bgt, bgb), (0, 0))
        if k["enabled"] and k["background_kick"] and self.kick_pulse > 0.01:
            kb = fade_to(BLACK, hex_rgb(k["background_kick"]), self.kick_pulse)
            blend_fill(view, kb, pygame.BLEND_RGB_ADD)
        view.blit(out, (0, 0), special_flags=pygame.BLEND_RGB_ADD)
        if self.xfade_left > 0 and self.xfade_img is not None:
            # dissolve: the old scene zooms gently towards you while it fades out
            p = 1 - self.xfade_left / self.xfade_dur
            img = self.xfade_img
            if img.get_size() != size:
                img = pygame.transform.smoothscale(img, size)
            z = 1 + 0.12 * p
            zi = pygame.transform.smoothscale(img, (int(W * z), int(H * z)))
            zi.set_alpha(int(255 * (1 - p) ** 1.5))
            view.blit(zi, ((W - zi.get_width()) // 2, (H - zi.get_height()) // 2))
            self.xfade_left -= dt
        if float(self.cfg["scenes"]["crossfade_s"]) > 0:
            self.last_comp = view.copy()
        self.fx.grade(view, v)
        self.fx.vignette(view, float(v["vignette"]))
        self.fx.grain(view, float(v["grain"]))
        if k["enabled"] and k["flash"] > 0 and self.kick_pulse > 0.01:
            fl = solid(size, (255, 255, 255))
            fl.set_alpha(int(255 * min(1, k["flash"]) * self.kick_pulse))
            view.blit(fl, (0, 0))
            fl.set_alpha(None)
        if view is not self.screen:
            pygame.transform.smoothscale(view, self.screen.get_size(), self.screen)

    def draw_hud(self):
        if not self.cfg["window"]["show_hud"]:
            return
        energies, level = self.last
        W, H = self.screen.get_size()
        bw, x0 = 16, 12
        for i, b in enumerate(self.cfg["bands"]):
            h = int(energies[i] * 110) if i < len(energies) else 0
            col = hex_rgb(b["colors"][0]) if b["colors"] else (200, 200, 200)
            if not b["enabled"]:
                col = (60, 60, 60)
            pygame.draw.rect(self.screen, col, (x0 + i * (bw + 4), H - 14 - h, bw, h))
            self.screen.blit(self.font.render(str(i + 1), True, (120, 120, 120)), (x0 + i * (bw + 4) + 3, H - 13))
        lx = x0 + len(self.cfg["bands"]) * (bw + 4) + 8
        pygame.draw.rect(self.screen, (230, 230, 230), (lx, H - 14 - int(level * 110), bw, int(level * 110)))
        bpm = self.an.bpm(self.t)
        v, k, sc = self.vis(), self.cfg["kick"], self.cfg["scenes"]
        scene = self.scene().get("name", str(self.scene_idx + 1))
        if "genesis" in self.vis()["layers"]:
            scene += " - " + self.genesis.name(self.cfg)
        auto = f"{self.beats}/{sc['change_every_beats']}" if sc["auto"] else "manual"
        line1 = f"{self.source.name}   BPM {bpm:.1f}" if bpm else f"{self.source.name}   BPM --"
        line2 = (f"scene '{scene}' ({auto})   layers {'+'.join(v['layers'])}   palette {v['palette']}   "
                 f"mirror {v['mirror']}   pos {v['spawn_position']}   sens {self.cfg['audio']['sensitivity']:.1f}   "
                 f"shapes {len(self.shapes)}{'   RANDOM' if v['random_shapes'] else ''}{'' if k['enabled'] else '   KICK-FX OFF'}")
        self.screen.blit(self.font.render(line1, True, (160, 160, 160)), (lx + bw + 12, H - 44))
        self.screen.blit(self.font.render(line2, True, (160, 160, 160)), (lx + bw + 12, H - 24))
        if self.kick_pulse > 0.5:
            pygame.draw.circle(self.screen, (255, 60, 60), (lx + bw + 4, H - 52), 5)
        if self.recorder:
            pygame.draw.circle(self.screen, (255, 0, 0), (W - 70, 22), 8)
            self.screen.blit(self.font.render(f"REC {self.recorder.elapsed():5.1f}s", True, (255, 80, 80)), (W - 58, 14))
        if time.time() < self.message_until:
            self.screen.blit(self.font.render(self.message, True, (255, 220, 120)), (12, 12))

    # ---- input
    def key(self, ev):
        c, k, a = self.cfg, self.cfg["kick"], self.cfg["audio"]
        v = self.vis()
        key = ev.key
        if key in (pygame.K_ESCAPE, pygame.K_q):
            return False
        if key == pygame.K_f:
            pygame.display.toggle_fullscreen()
        elif key == pygame.K_h:
            c["window"]["show_hud"] = not c["window"]["show_hud"]
        elif key == pygame.K_n:
            self.next_scene("(key)")
        elif key == pygame.K_b:
            c["scenes"]["auto"] = not c["scenes"]["auto"]
            self.flash_msg(f"auto scenes {'on' if c['scenes']['auto'] else 'off'}")
        elif key == pygame.K_t:
            self.manual["trails"] = 1.0 if v["trails"] < 1 else 0.16
            self.flash_msg(f"trails {'off' if self.manual['trails'] >= 1 else 'on'}")
        elif key == pygame.K_r:
            self.manual["random_shapes"] = not v["random_shapes"]
            self.flash_msg(f"random shapes {'on' if self.manual['random_shapes'] else 'off'}")
        elif key == pygame.K_m:
            cur = v["mirror"] if v["mirror"] in MIRRORS else "none"
            self.manual["mirror"] = MIRRORS[(MIRRORS.index(cur) + 1) % len(MIRRORS)]
            self.flash_msg(f"mirror {self.manual['mirror']}")
        elif key == pygame.K_p:
            cur = v["spawn_position"] if v["spawn_position"] in POSITIONS else "random"
            self.manual["spawn_position"] = POSITIONS[(POSITIONS.index(cur) + 1) % len(POSITIONS)]
            self.flash_msg(f"spawn position {self.manual['spawn_position']}")
        elif key == pygame.K_k:
            k["enabled"] = not k["enabled"]
            self.flash_msg(f"kick effects {'on' if k['enabled'] else 'off'}")
        elif key == pygame.K_c:
            self.shapes.clear()
            self.canvas = None
        elif key == pygame.K_SPACE:
            self.frozen = not self.frozen
        elif key in (pygame.K_PLUS, pygame.K_EQUALS, pygame.K_KP_PLUS):
            a["sensitivity"] = round(min(4.0, a["sensitivity"] + 0.1), 2)
        elif key in (pygame.K_MINUS, pygame.K_KP_MINUS):
            a["sensitivity"] = round(max(0.2, a["sensitivity"] - 0.1), 2)
        elif key == pygame.K_l:
            self.reload(force=True)
        elif key == pygame.K_v:
            self.toggle_record()
        elif pygame.K_1 <= key <= pygame.K_9:
            i = key - pygame.K_1
            if i < len(c["bands"]):
                c["bands"][i]["enabled"] = not c["bands"][i]["enabled"]
                self.flash_msg(f"band {i + 1} '{c['bands'][i]['name']}' {'on' if c['bands'][i]['enabled'] else 'off'}")
        return True

    def toggle_record(self, path=None):
        if self.recorder:
            self.flash_msg("saving recording...")
            pygame.display.flip()
            self.recorder.stop()
            self.flash_msg(f"saved {self.recorder.path}", 4)
            self.recorder = None
        else:
            path = path or time.strftime("soundshapes_%Y%m%d_%H%M%S.mp4")
            self.recorder = LiveRecorder(path, self.screen.get_size(), self.cfg["window"]["fps"], self.buf,
                                         out=self.cfg["output"])
            self.flash_msg(f"recording to {path}")

    # ---- loops
    def run(self, record_path=None):
        clock = pygame.time.Clock()
        self.source.start()
        if record_path:
            self.toggle_record(record_path)
        last_check = 0
        try:
            running = True
            while running:
                dt = min(0.1, clock.tick(self.cfg["window"]["fps"]) / 1000.0)
                for ev in pygame.event.get():
                    if ev.type == pygame.QUIT:
                        running = False
                    elif ev.type == pygame.KEYDOWN:
                        running = self.key(ev) and running
                if time.time() - last_check > 0.5:
                    self.reload()
                    last_check = time.time()
                self.render(dt, self.buf.latest(self.an.n))
                if self.recorder:
                    self.recorder.add_frame(self.screen)
                self.draw_hud()
                pygame.display.flip()
        finally:
            if self.recorder:
                self.recorder.stop()
            self.source.stop()
            pygame.quit()

    def render_file(self, source, out_path, start=0.0, duration=None, show=True):
        """Offline: step through the file frame by frame -> MP4 with the original audio."""
        fps = int(self.cfg["window"]["fps"])
        sr = source.sr
        total = len(source.data) / sr
        end = total if duration is None else min(total, start + duration)
        audio_in = source.path
        if start > 0 or duration is not None:
            import soundfile as sf
            audio_in = os.path.join(tempfile.mkdtemp(prefix="soundshapes_"), "cut.wav")
            sf.write(audio_in, source.data[int(start * sr):int(end * sr)], sr)
        writer = VideoWriter(out_path, self.screen.get_size(), fps, audio_in, out=self.cfg["output"])
        pos = int(start * sr)
        pre = source.data[max(0, pos - self.an.n):pos]
        if len(pre):
            self.buf.push(pre)
        nframes = int((end - start) * fps)
        f = 0
        while f < nframes:
            a = int(start * sr + f * sr / fps)
            b = int(start * sr + (f + 1) * sr / fps)
            self.buf.push(source.data[a:b])
            self.render(1.0 / fps, self.buf.latest(self.an.n))
            writer.write(self.screen)
            if show:
                for ev in pygame.event.get():
                    if ev.type == pygame.QUIT or (ev.type == pygame.KEYDOWN and ev.key == pygame.K_ESCAPE):
                        nframes = f
                self.draw_hud()
                pygame.display.flip()
            if f % fps == 0:
                print(f"\rrendering {f / fps:6.1f} / {(end - start):.1f} s", end="", flush=True)
            f += 1
        writer.close()
        print(f"\nSaved video: {out_path}")


def main():
    p = argparse.ArgumentParser(description="Sound-reactive geometric visualiser.")
    p.add_argument("--config", default=os.path.join(HERE, "config.toml"), help="settings file")
    p.add_argument("--file", help="audio file to visualise (wav, flac, aiff, ...)")
    p.add_argument("--mute", action="store_true", help="with --file: don't play the sound")
    p.add_argument("--device", help="live input device number or name (overrides config)")
    p.add_argument("--list-devices", action="store_true", help="list audio devices and exit")
    p.add_argument("--record", metavar="OUT.mp4", help="start recording immediately (V key also toggles)")
    p.add_argument("--render", metavar="OUT.mp4", help="with --file: render the file to video offline")
    p.add_argument("--start", type=float, default=0.0, help="with --render: start time in seconds")
    p.add_argument("--duration", type=float, help="with --render: length in seconds")
    p.add_argument("--hidden", action="store_true", help="with --render: don't show a window (faster)")
    p.add_argument("--size", metavar="WxH", help="window/video size, e.g. 1080x1920 for Shorts (overrides config)")
    p.add_argument("--seed", type=int, help="random seed, for repeatable renders")
    p.add_argument("--scenes", metavar="A,B,C", help="use only these scenes, in this order (switched-off ones too), "
                                                       "e.g. --scenes kaleido,sacred")
    p.add_argument("--list-scenes", action="store_true", help="list the scenes in the config and exit")
    p.add_argument("--bitrate", help="video bitrate = file size, e.g. 4M, 6M, 10M (overrides config)")
    p.add_argument("--crf", type=int, help="constant quality instead of bitrate, e.g. 20 (lower = better, bigger)")
    p.add_argument("--fps", type=int, help="frames per second, e.g. 30 (overrides config)")
    a = p.parse_args()

    if a.list_devices:
        import sounddevice as sd
        print(sd.query_devices())
        return
    if not os.path.exists(a.config):
        sys.exit(f"Config file not found: {a.config}")
    if a.render and not a.file:
        sys.exit("--render needs --file")
    if a.hidden:
        os.environ["SDL_VIDEODRIVER"] = "dummy"
    if a.seed is not None:
        random.seed(a.seed)
        np.random.seed(a.seed)

    try:
        cfg = load_config(a.config)
    except Exception as e:
        sys.exit(f"Config error: {e}")
    names = [s.get("name", "?") for s in cfg["scenes"]["list"]]
    if a.list_scenes:
        for s in cfg["scenes"]["list"]:
            print(f"  {s.get('name', '?'):12s} {'on ' if s.get('enabled', True) else 'off'}")
        return
    scene_filter = None
    if a.scenes:
        scene_filter = [x.strip() for x in a.scenes.split(",") if x.strip()]
        bad = [x for x in scene_filter if x not in names]
        if bad:
            sys.exit(f"Unknown scene(s): {', '.join(bad)}\nAvailable: {', '.join(names)}")
    pygame.init()
    buf = AudioBuffer()
    if a.file:
        src = FileSource(buf, a.file, mute=a.mute or bool(a.render), loop=not a.render)
    else:
        src = LiveInput(buf, a.device if a.device is not None else cfg["audio"]["device"])
    size = None
    if a.size:
        try:
            size = tuple(int(v) for v in a.size.lower().split("x"))
        except ValueError:
            sys.exit("--size must look like 1080x1920")
    app = App(a.config, src, buf, headless=a.hidden, size=size, scene_filter=scene_filter)
    app.cli_output = {k: v for k, v in (("bitrate", a.bitrate), ("crf", a.crf)) if v is not None}
    if a.bitrate and a.crf is None:
        app.cli_output["crf"] = 0
    app.cli_fps = a.fps
    app.apply_cli()
    if a.render:
        try:
            app.render_file(src, a.render, a.start, a.duration, show=not a.hidden)
        finally:
            pygame.quit()
    else:
        app.run(record_path=a.record)


if __name__ == "__main__":
    main()
