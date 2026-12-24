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
from collections import deque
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
          "solids", "spiro", "sacred", "fractal", "spiral", "rings", "genesis", "filaments", "tendrils", "converge", "maze", "balls", "signal", "ridges", "blackhole"]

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
             "shake_px": 0, "flash": 0.0, "background_kick": "", "decay_s": 0.12,
             "range_db": 6.0, "memory_db_per_s": 0.1,
             "attack_db": 8.0, "attack_s": 0.1},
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
        "filaments": {"count": 9000, "formations": ["bloom", "swarm", "nebula", "bloom", "vortex", "sphere",
                                                      "bloom", "ring", "swarm", "knot"],
                      "change_every_kicks": 1, "jump": True, "gate": 0.75, "gate_release": 0.22,
                      "tail_s": 0.4, "react": 1.0, "release": 0.15, "pulse": 0.35, "twist": 1.2,
                      "warp": 0.12, "flash": 0.9, "flow": 0.25, "flow_scale": 1.6, "flow_speed": 0.35,
                      "spring": 8.0, "damping": 3.0, "kick_push": 0.45, "sparkle": 0.3, "orbit": 0.025,
                      "tilt": 0.35, "size": 0.85, "brightness": 0.8, "exposure": 0.2, "streak": 3,
                      "stream": 0.08,
                      "head_size": 1.5},
        "blackhole": {"inclination": 82, "view": 18, "r_in": 6, "r_out": 14, "shift": 0.0, "direction": 1,
                      "stars": 9000, "star_brightness": 2.5, "flow": 45, "clumps": 1.0, "spot_brightness": 1.2, "brightness": 1.0, "bass_heat": 0.7,
                      "kick_flare": 0.9, "sparkle": 1.5, "exposure": 1.8, "res": 0.5,
                      "edge": False, "edge_amount": 0.35, "edge_kick": 0.08, "edge_width": 0.3, "ring": 0.0,
                      "ring_width": 0.025, "ring_color": "#ffd9a8",
                      "inner": False, "inner_colors": ["#8a1a00", "#ff5a0a", "#ffa030", "#ffe2a0", "#fff6e6", "#ffa030"],
                      "inner_fill": 0.45, "inner_radius": 0.97, "inner_height": 0.45, "inner_brightness": 1.0,
                      "spectrum": False, "spectrum_map": "angle", "spectrum_angle": 90.0, "spectrum_color": 0.85,
                      "spectrum_base": 0.25, "spectrum_gain": 1.6, "bins": 64, "low": 30, "high": 16000,
                      "range_db": 42, "contrast": 1.3, "tilt": 2.0, "fall": 0.15,
                      "colors": ["#ff2d55", "#ff8a1f", "#ffd60a", "#3dff8a", "#2fd5ff", "#b56bff"]},
        "ridges": {"mode": "landscape", "radius": 0.24, "circle_height": 0.2, "inward": 0.25, "spin": 0.0,
                   "fall": 0.12, "flat_height": 0.4, "side": 0.03, "vmirror": True,
                   "fill": 0.25, "bins": 72, "low": 30, "high": 16000, "rows": 46, "rate": 24, "mirror": True,
                   "range_db": 42, "release_db": 12, "contrast": 1.4, "tilt": 2.0, "height": 0.22,
                   "bottom": 0.1, "horizon": 0.22, "front_width": 0.96, "back_width": 0.45, "width": 2.0,
                   "kick_lift": 0.03, "brightness": 1.0, "strobe": 0.12,
                   "colors": ["#ff2d55", "#ff8a1f", "#ffd60a", "#3dff8a", "#2fd5ff", "#b56bff"]},
        "signal": {"mode": "stack", "fill": 0.9, "margin": 0.04, "side": 0.03, "release": 0.8, "floor": 0.04, "compress": 0.55,
                   "width": 2.0, "kick_width": 1.0, "brightness": 1.0, "baseline": True, "labels": False,
                   "bands": [{"name": "sub", "low": 25, "high": 60, "window_ms": 120, "color": "#ff2d55"},
                             {"name": "kick", "low": 60, "high": 130, "window_ms": 70, "color": "#ff8a1f"},
                             {"name": "bass", "low": 130, "high": 350, "window_ms": 35, "color": "#ffd60a"},
                             {"name": "mid", "low": 350, "high": 1500, "window_ms": 12, "color": "#3dff8a"},
                             {"name": "presence", "low": 1500, "high": 5000, "window_ms": 4, "color": "#2fd5ff"},
                             {"name": "hats", "low": 5000, "high": 16000, "window_ms": 1.6, "color": "#b56bff"}]},
        "balls": {"max_balls": 50, "size": 0.02, "size_variety": 0.5, "speed": 0.6, "gravity": 0.35,
                  "bounce": 0.92, "drag": 0.05, "kick_push": 0.15, "pop": 0.6, "pop_release": 0.16, "collide": True,
                  "wall_flash": True, "brightness": 1.0, "spawn": "random", "shock": 0.0, "center_pull": 0.0, "min_speed": 0.0,
                  "links": 0.0, "link_dist": 0.15, "link_color": "#9aa4b4", "flicker": 0.0, "strobe": 0.0,
                  "colors": ["#d8dde6", "#e8b84a", "#c87a4a", "#a8743a", "#e2a49a", "#7d8796", "#f2e6c8"]},
        "maze": {"cols": 13, "seed": 0, "loops": 0.04, "hero_speed": 5.0, "drone_speed": 4.0,
                 "drone_wander": 0.15, "drone_bands": [1, 2, 4, 6], "power_s": 5.0, "trail": 10,
                 "jump": 0.03, "hop": 0.12, "blink": 0.9, "beat_release": 0.14, "flip_every_beats": 16,
                 "wall_color": "#d02bff", "wall_color2": "#1fd2ff", "wall_brightness": 0.8,
                 "pellet_color": "#ffd9a0", "hero_color": "#7dfff0",
                 "drone_colors": ["#ff3b5c", "#3dff8a", "#ffb02e", "#4d8dff"], "hud": True, "hud_color": "#ffffff",
                 "orbs": False, "scatter_every": 8, "scatter_kicks": 3, "grace_s": 1.5, "shield": True, "break_s": 3.0, "confirm_kicks": 4, "steady": 0.2, "shield_beats": 16,
                 "shield_speed": 1.3, "shield_color": "#ffe14d"},
        "converge": {"paths": 700, "max_n": 20000, "max_steps": 170, "seed": 1, "even_angle": 0.11,
                     "odd_angle": 0.2, "variation": 0.45, "change_every_kicks": 1, "flip_every_kicks": 4,
                     "rotate": 0.35, "morph_s": 0.18, "bass_curl": 0.12, "sway": 1.0, "vibrate": 1.0, "fit": 0.84, "fit_s": 0.25,
                     "release": 0.15, "line_brightness": 0.5, "trunk": 1.0, "dots": 900, "dot_speed": 12.0,
                     "dot_boost": 70.0, "kick_boost": 60.0, "dot_brightness": 1.0, "dot_size": 1.6,
                     "root_glow": 1.0, "root_size": 1.2, "root_color": "#ffc24a", "exposure": 1.0,
                     "colors": ["#ff3df0", "#8a3dff", "#2f5bff", "#1fd2ff", "#3dff6a", "#e9ff3d", "#ffb52e",
                                "#ff6a2e"]},
        "tendrils": {"count": 560, "steps": 56, "spread": 1.2, "bass_gate": 0.6,
                     "formations": ["core", "shell", "ring", "line", "column", "cross", "spiral", "torus", "helix", "rose", "knot", "atom", "saturn", "cube", "star", "wave", "lissajous", "cone", "twin", "galaxy", "petals", "grid", "dna", "seed"],
                     "change_every_kicks": 1, "jump": True, "reach": 3.2, "core": 0.15, "radial": 1.15,
                     "curl": 1.6, "flow_scale": 1.6, "speed": 2.0, "twist": 0.8, "react": 1.0, "release": 0.15,
                     "gate": 0.6, "gate_release": 0.3, "rest_reach": 0.7, "hold": 0.6, "beat": 0.0, "card_morph_s": 0.15, "card_transition": "glide", "card_fade_s": 0.15, "card_flip": False, "fine_dots": 0.0, "card_fill": 0.0, "card_fill_brightness": 0.3, "card_symbol_brightness": 1.0, "swing": 0, "swing_s": 8.0, "swing_bars": 0,
                     "dots": 0, "dot_shell": 0.4, "outline": 140, "outline_brightness": 2.0, "outline_size": 3.0,
                     "outline_line": 1.5, "dot_brightness": 0.5, "ripple": 0.0, "ripple_speed": 2.5, "sparkle": 1.5, "links": 3, "link_dist": 0.22,
                     "link_brightness": 1.0, "bridge": True, "bridge_s": 0.35, "bridge_every": 2,
                     "bridge_brightness": 1.2, "orbit": 0.02, "tilt": 0.3, "size": 1.25,
                     "brightness": 5.0, "exposure": 1.4, "fade": 1.0, "smooth": 2, "head_size": 2.0,
                     "head_every": 6},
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
SCENE_KEYS = set(DEFAULTS["visual"]) | set(DEFAULTS["post"]) | set(DEFAULTS["layers"]) | {"name", "enabled"}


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
        for lk in set(sc) & set(DEFAULTS["layers"]):
            if not isinstance(sc[lk], dict):
                raise ValueError(f"scene '{sc.get('name', '?')}': {lk} must be a table, e.g. {lk} = {{ ... }}")
            if lk == "filaments":
                bf = [x for x in sc[lk].get("formations", []) if x not in FIL_FORMS]
                if bf:
                    raise ValueError(f"scene '{sc.get('name', '?')}': unknown filament formation(s) {bf}")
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
    bt = [x for x in cfg["layers"]["tendrils"]["formations"] if x not in TEN_FORMS]
    if bt:
        raise ValueError(f"[layers.tendrils] unknown formation(s) {bt}; use {TEN_FORMS}")
    bf = [x for x in cfg["layers"]["filaments"]["formations"] if x not in FIL_FORMS]
    if bf:
        raise ValueError(f"[layers.filaments] unknown formation(s) {bf}; use {FIL_FORMS}")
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
        self.kick_peak = -30.0       # how loud the real kicks are (remembered through breakdowns); a first guess
        self.kick_seen = False
        self.kick_hist = []          # recent (time, kick-band level) - to tell a sharp hit from a slow swell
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
            # remember how loud the real kicks are, and forget it only slowly, so that in a breakdown
            # the bassline and other low sounds (much quieter than the kick) don't count as kicks
            fade = k["memory_db_per_s"] if self.kick_seen else 1.0   # before the first kick: adapt faster
            self.kick_peak = max(kdb, self.kick_peak - fade * dt)
            # kick strength is measured against that memory too, so the first kick after a long
            # breakdown still stands out
            kr = np.clip((kdb - (self.kick_peak - span)) / span, 0, 1) ** 2
            near_kick = kdb > self.kick_peak - k["range_db"]
            # a kick hits sharply: its level jumps a lot within a split second. Risers and bass swells
            # rise slowly, so they don't count (and don't throw the detector off before a drop)
            self.kick_hist = [(tt, v) for tt, v in self.kick_hist if t - tt <= k["attack_s"]]
            before = min((v for tt, v in self.kick_hist), default=kdb - 99)
            self.kick_hist.append((t, kdb))
            sharp = kdb - before >= k["attack_db"]
            if (kr - self.kick_avg > k["threshold"] and kr > k["min_level"] and near_kick and sharp
                    and t - self.kick_last > k["min_interval_s"]):
                kick = True
                self.kick_seen = True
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


# ------------------------------------------------ filaments: 3D particle strands
FIL_FORMS = ["bloom", "swarm", "nebula", "sphere", "ring", "column", "band", "grid", "helix", "knot", "vortex", "burst"]


class Filaments:
    """Tens of thousands of particles in 3D, swirling through a curl-noise flow and snapping into
    shapes (sphere, ring, column, band, grid, helix, knot, vortex ...) on the beat. Each particle
    leaves a short streak; the canvas trails turn them into long glowing strands."""

    def __init__(self):
        self.n = 0
        self.form = "nebula"
        self.kicks = 0
        self.t = 0.0
        self.yaw = 0.0
        self.bass = 0.0
        self.prev = None
        self.size = None
        self.drift = 0.0
        self.env = np.zeros(4, np.float32)   # fast envelopes: low, mid, high, overall
        self.kenv = 0.0                      # flash on each kick, fades fast
        self.form_rot = np.eye(3, dtype=np.float32)
        self.pitch_off = 0.0
        self.hist = []                       # recent screen positions -> long thin tails

    def reset(self, n):
        rng = np.random.default_rng(7)
        self.n = n
        self.u = rng.random((n, 3)).astype(np.float32)
        d = rng.normal(size=(n, 3)).astype(np.float32)
        d /= np.linalg.norm(d, axis=1, keepdims=True) + 1e-6
        self.pos = d * (0.3 + 0.7 * rng.random((n, 1)).astype(np.float32))
        self.vel = np.zeros((n, 3), np.float32)
        self.dir = d
        self.head = (np.arange(n) % 50) == 0
        self.prev = None
        self.hist = []

    # ---- shapes the particles are pulled towards
    def target(self, form):
        # u1 slowly travels along the shape, so particles stream around it (-> long strands)
        u1 = (self.u[:, 0] + self.drift * (0.6 + 0.8 * self.u[:, 2])) % 1.0
        u2, u3 = self.u[:, 1], self.u[:, 2]
        tau = 2 * np.pi
        if form == "sphere":
            th, z = tau * u1, 2 * u2 - 1
            r = 0.85 + 0.12 * u3
            s = np.sqrt(1 - z * z)
            return np.stack([s * np.cos(th) * r, z * r, s * np.sin(th) * r], 1)
        if form == "ring":
            th = tau * u1
            r = 0.95 + 0.05 * (u2 - 0.5)
            return np.stack([r * np.cos(th), 0.04 * (u3 - 0.5), r * np.sin(th)], 1)
        if form == "column":      # glowing ring on top of a cylinder of strands
            th = tau * u1
            top = u3 < 0.3
            y = np.where(top, 0.62 + 0.02 * (u2 - 0.5), (u2 - 0.5) * 1.1)
            r = np.where(top, 0.62, 0.5)
            return np.stack([r * np.cos(th), y, r * np.sin(th)], 1)
        if form == "band":
            x = (u1 * 2 - 1) * 1.7
            return np.stack([x, 0.06 * (u2 - 0.5) + 0.04 * np.sin(x * 5), (u3 - 0.5) * 0.7], 1)
        if form == "grid":
            g = np.stack([np.round((u1 * 2 - 1) * 6) / 6 * 1.3, np.round((u2 * 2 - 1) * 3) / 3 * 0.55,
                          np.round((u3 * 2 - 1) * 3) / 3 * 0.55], 1)
            return g + 0.015 * (self.u - 0.5)
        if form == "helix":       # double helix
            t = u1
            a = t * tau * 3 + np.where(u2 > 0.5, np.pi, 0)
            return np.stack([0.45 * np.cos(a), (t - 0.5) * 1.8, 0.45 * np.sin(a)], 1) + 0.03 * (self.u - 0.5)
        if form == "knot":        # (2,3) torus knot
            t = tau * u1
            r = 0.55 + 0.25 * np.cos(3 * t)
            return np.stack([r * np.cos(2 * t), 0.3 * np.sin(3 * t), r * np.sin(2 * t)], 1) + 0.04 * (self.u - 0.5)
        if form == "vortex":      # flat spiral galaxy
            r = np.sqrt(u1) * 1.15
            th = tau * u2 + r * 7
            return np.stack([r * np.cos(th), (u3 - 0.5) * 0.12 * (1.2 - r), r * np.sin(th)], 1)
        if form == "burst":
            return self.dir * (1.3 + 0.6 * u1[:, None])
        if form == "bloom":       # bright core with tendrils that reach further when it's loud
            reach = 0.5 + 1.1 * self.env[3]
            r = 0.08 + reach * u2 ** 2.2
            wob = 0.25 * np.sin(u3 * 9 + self.t * 2)
            a = wob * r
            d = self.dir
            rot = np.stack([np.cos(a) * d[:, 0] - np.sin(a) * d[:, 2], d[:, 1], np.sin(a) * d[:, 0] + np.cos(a) * d[:, 2]], 1)
            return rot * r[:, None]
        if form == "swarm":       # no shape: a living cloud, held together loosely
            return self.pos * 0.55
        # nebula: dense core + long tendrils reaching outwards, stirred by the flow
        r = 0.12 + 1.25 * u2 ** 3
        a = tau * u1
        d = self.dir
        twist = np.stack([np.cos(a) * d[:, 0] - np.sin(a) * d[:, 2], d[:, 1], np.sin(a) * d[:, 0] + np.cos(a) * d[:, 2]], 1)
        return twist * r[:, None]

    def kick(self, cfg):
        c = cfg["layers"]["filaments"]
        if not self.n:
            return
        self.kicks += 1
        push = float(c["kick_push"]) * (1 + float(c["react"]))
        d = self.pos / (np.linalg.norm(self.pos, axis=1, keepdims=True) + 1e-3)
        self.vel += d * push * (0.4 + 0.6 * self.u[:, :1])
        self.kenv = 1.0
        every = int(c["change_every_kicks"])
        forms = [f for f in c["formations"] if f in FIL_FORMS] or ["nebula"]
        if every and self.kicks % every == 0 and len(forms) > 1:
            self.form = random.choice([f for f in forms if f != self.form])
            self.vel += d * push        # extra burst when the shape changes
            if c["jump"]:               # new orientation + camera angle: every hit looks different
                q = np.random.normal(size=4)
                q /= np.linalg.norm(q)
                w, x, y, z = q
                self.form_rot = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                                          [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                                          [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]],
                                         np.float32)
                self.yaw += random.uniform(0.6, 2.5) * random.choice([-1, 1])
                self.pitch_off = random.uniform(-0.5, 0.5)

    def draw(self, surf, cfg, energies, colors, dt, level, t):
        c = cfg["layers"]["filaments"]
        W, H = surf.get_size()
        n = int(c["count"])
        if self.n != n:
            self.reset(n)
        if self.size != (W, H):
            self.prev, self.size = None, (W, H)
            self.hist = []
        dt = min(dt, 1 / 20)
        nb = len(energies)
        bass = float(energies[min(1, nb - 1)]) if nb else level
        mid = float(np.mean(energies[2:5])) if nb > 4 else level
        high = float(energies[min(5, nb - 1)]) if nb else level
        k = math.exp(-dt / 0.3)
        self.bass = self.bass * k + bass * (1 - k)
        # fast envelopes: jump up instantly, fall back within ~0.15 s -> the picture follows the sound
        rel = math.exp(-dt / max(0.02, c["release"]))
        now = np.array([bass, mid, high, level], np.float32)
        self.env = np.where(now > self.env, now, self.env * rel)
        react = float(c["react"])
        self.t += dt * c["flow_speed"] * (0.5 + level + react * self.env[3])
        self.drift += dt * c["stream"] * (0.4 + 1.2 * level + react * self.env[1])

        # --- physics: curl-noise flow (swirls, never clumps) + spring to the current shape
        p = self.pos
        s = float(c["flow_scale"])
        x, y, z = p[:, 0] * s, p[:, 1] * s, p[:, 2] * s
        tt = self.t
        dAz_dy = -1.1 * np.sin(1.1 * y + 0.3 * tt)
        dAy_dz = np.cos(z + 0.6 * tt)
        dAx_dz = -1.3 * np.sin(1.3 * z - 0.5 * tt)
        dAz_dx = np.cos(x - 0.8 * tt)
        dAy_dx = -1.2 * np.sin(1.2 * x + 0.4 * tt)
        dAx_dy = np.cos(y + 0.7 * tt)
        curl = np.stack([dAz_dy - dAy_dz, dAx_dz - dAz_dx, dAy_dx - dAx_dy], 1)
        loose = self.form in ("nebula", "swarm")
        flow = c["flow"] * (0.4 + 1.6 * self.bass + react * 2.5 * self.env[3]) * (2.5 if loose else 1.0)
        spring = c["spring"] * (0.5 if loose else 1.0)
        T = self.target(self.form)
        if c["jump"]:
            T = T @ self.form_rot.T
        # the shape itself answers the music: bass swells it, mids twist it, everything warps it
        T = T * (1 + c["pulse"] * react * self.env[0])
        tw = c["twist"] * react * (self.env[1] - 0.3)
        if abs(tw) > 1e-3:
            ry = T[:, 1] / 1.2
            ang = tw * ry
            ca_, sa_ = np.cos(ang), np.sin(ang)
            T = np.stack([T[:, 0] * ca_ - T[:, 2] * sa_, T[:, 1], T[:, 0] * sa_ + T[:, 2] * ca_], 1)
        T = T + curl * (c["warp"] * (0.2 + react * self.env[3]))
        acc = spring * (T - p) + flow * curl - c["damping"] * self.vel
        if high > 0.05:
            acc += np.random.standard_normal(p.shape).astype(np.float32) * (c["sparkle"] * high)
        self.vel += acc.astype(np.float32) * dt
        self.pos = p + self.vel * dt

        # --- camera: slow orbit with a gentle tilt
        self.yaw += c["orbit"] * 2 * math.pi * dt * (1 + 3 * react * self.env[1])
        pitch = c["tilt"] + self.pitch_off + 0.12 * math.sin(t * 0.13) + 0.08 * react * self.env[0]
        cy_, sy_, cp, sp = math.cos(self.yaw), math.sin(self.yaw), math.cos(pitch), math.sin(pitch)
        R = (np.array([[1, 0, 0], [0, cp, -sp], [0, sp, cp]], np.float32) @
             np.array([[cy_, 0, sy_], [0, 1, 0], [-sy_, 0, cy_]], np.float32))
        q = self.pos @ R.T
        dist = 3.0
        zc = np.maximum(q[:, 2] + dist, 0.3)
        f = dist / zc
        scale = min(W, H) * 0.42 * c["size"]
        sx = W / 2 + q[:, 0] * f * scale
        sy = H / 2 - q[:, 1] * f * scale
        cur = np.stack([sx, sy], 1)
        # near = brighter; also keep the look the same at any fps and picture size
        norm = min(4.0, (dt * 60)) * (min(W, H) / 600.0)
        swing = 1 + c["flash"] * react * (self.env[3] + 0.6 * self.env[0] - 0.5)
        # gate: the strands flare up on hits and fall back towards black in between
        self.kenv *= math.exp(-dt / max(0.03, c["gate_release"]))
        hit = min(1.0, max(self.kenv, self.env[0] * 1.2, self.env[3] * 0.8))
        gate = float(c["gate"])
        vis = (1 - gate) + gate * hit ** 1.3
        bright = np.clip(f * f, 0.2, 2.0) * c["brightness"] * norm * max(0.25, swing) * vis

        # --- long thin tails: each particle's recent path, fading towards the end
        WH = W * H
        K = max(1, int(round(c["tail_s"] / max(dt, 1e-3))))
        self.hist.append((cur, bright))
        if len(self.hist) > K + 1:
            del self.hist[:len(self.hist) - (K + 1)]
        steps = max(1, int(c["streak"]))
        a = (np.arange(1, steps + 1, dtype=np.float32) / steps)[:, None]
        pxs, pys, wts = [], [], []
        nseg = len(self.hist) - 1
        jumpmax = (W + H) * 0.25
        for i in range(nseg):
            (p0, _), (p1, b1) = self.hist[i], self.hist[i + 1]
            age = (nseg - 1 - i) / max(1, nseg)                # 0 = newest segment, 1 = oldest
            fade = (1 - age) ** 1.6
            ok_seg = np.abs(p1 - p0).sum(1) < jumpmax
            p0 = np.where(ok_seg[:, None], p0, p1)
            pxs.append((p0[None, :, 0] + (p1[None, :, 0] - p0[None, :, 0]) * a).astype(np.int32).ravel())
            pys.append((p0[None, :, 1] + (p1[None, :, 1] - p0[None, :, 1]) * a).astype(np.int32).ravel())
            wts.append(np.broadcast_to(b1 * (fade / steps), (steps, len(b1))).ravel())
        if not pxs:
            pxs, pys, wts = [cur[:, 0].astype(np.int32)], [cur[:, 1].astype(np.int32)], [bright]
        px, py, wt = np.concatenate(pxs), np.concatenate(pys), np.concatenate(wts)
        ok = (px >= 0) & (px < W) & (py >= 0) & (py < H)
        img = np.bincount(py[ok] * W + px[ok], weights=wt[ok], minlength=WH).astype(np.float32)
        # bright heads leading the strands (small soft dots), also in one go
        hx, hy = cur[self.head, 0].astype(np.int32), cur[self.head, 1].astype(np.int32)
        hb = bright[self.head] * 3.5
        rad = max(1, int(c["head_size"] * min(W, H) / 720))
        offs = [(ox, oy, 1.0 / (1 + ox * ox + oy * oy)) for ox in range(-rad, rad + 1) for oy in range(-rad, rad + 1)]
        PX = np.concatenate([hx + ox for ox, oy, w in offs])
        PY = np.concatenate([hy + oy for ox, oy, w in offs])
        WT = np.concatenate([hb * w for ox, oy, w in offs])
        ok = (PX >= 0) & (PX < W) & (PY >= 0) & (PY < H)
        hi = np.bincount(PY[ok] * W + PX[ok], weights=WT[ok], minlength=WH).astype(np.float32)
        self.prev = cur
        if self.size != getattr(self, "_hist_size", None):
            self._hist_size = self.size

        # --- tone map (soft, never hard-clips) and add onto the layer in the palette colours:
        # the light becomes an 8-bit image whose palette runs black -> colour 1 -> colour 2,
        # and pygame blends it in natively (much faster than per-pixel numpy work)
        lum = img + hi
        lum *= np.float32(c["exposure"])
        lum /= 1 + lum
        g = (lum * 255).astype(np.uint8).reshape(H, W)
        key = (tuple(colors[0]), tuple(colors[1 % len(colors)]))
        if getattr(self, "_pal_key", None) != key:
            ca, cb = np.array(key[0], float), np.array(key[1], float)
            pal = []
            for i in range(256):
                v = i / 255
                rgb = ca * (v / 0.75) if v < 0.75 else ca + (cb - ca) * ((v - 0.75) / 0.25)
                pal.append(tuple(int(max(0, min(255, x))) for x in rgb))
            self._pal, self._pal_key = pal, key
        light = pygame.image.frombuffer(g, (W, H), "P")
        light.set_palette(self._pal)
        surf.blit(light, (0, 0), special_flags=pygame.BLEND_RGB_MAX)


def safe_line(surf, col, a, b, width=1):
    """pygame.draw.line, clipped to the surface first: thick lines that run partly off-screen can
    otherwise come out as long spikes across the picture."""
    seg = surf.get_rect().clipline(a, b)
    if seg:
        pygame.draw.line(surf, col, seg[0], seg[1], width)


# ------------------------------------------------ balls: a new bouncing ball on every kick
class Balls:
    """Every kick drops in a new ball. The balls bounce off the walls and off each other, and all of
    them swell and shrink back (pop) on each kick. When there are too many, the oldest pops away."""

    def __init__(self):
        self.b = []              # each: [x, y, vx, vy, base_r, colour_index, pop]
        self.kenv = 0.0
        self.flashes = []        # [x, y, age, r, colour]
        self.shards = []         # [x, y, vx, vy, age, colour, r]
        self.sprites = {}
        self.ci = 0
        self.pending = 0
        self.size = None

    def sprite(self, col, r):
        """A glossy ball of radius r (cached in 2-pixel steps)."""
        r = max(3, int(r) // 2 * 2)
        key = (col, r)
        sp = self.sprites.get(key)
        if sp is None:
            if len(self.sprites) > 600:
                self.sprites.clear()
            d = 2 * r + 2
            yy, xx = np.mgrid[0:d, 0:d].astype(np.float32)
            cx = cy = d / 2
            nx, ny = (xx - cx) / r, (yy - cy) / r
            dist = np.hypot(nx, ny)
            inside = np.clip((1 - dist) * r, 0, 1)                     # soft (antialiased) edge
            nz = np.sqrt(np.clip(1 - dist * dist, 0, 1))
            # metal = a reflection of the room: bright sky above a dark horizon band, lighter floor below
            ry = ny * (1 - 0.3 * nz)
            env = np.where(ry < 0.05, 1.0 - 0.55 * (ry + 1) / 1.05, 0.12 + 0.55 * (ry - 0.05) / 0.95)
            env = np.where(np.abs(ry - 0.05) < 0.06, 0.05, env)
            env = env * (0.55 + 0.45 * nz) + 0.15 * (1 - nz)
            spec = np.clip(1 - np.hypot(nx + 0.35, ny + 0.45) / 0.28, 0, 1) ** 2
            rim = np.clip((dist - 0.82) / 0.18, 0, 1) * inside * 0.5
            rgb = np.array(col, np.float32)[None, None, :] / 255.0
            img = rgb * env[..., None] * 1.35 + spec[..., None] * 1.0 + rgb * rim[..., None]
            img = np.clip(img * 255, 0, 255).astype(np.uint8)
            alpha = (inside * 255).astype(np.uint8)
            sp = pygame.Surface((d, d), pygame.SRCALPHA)
            px = pygame.surfarray.pixels3d(sp)
            px[...] = img.swapaxes(0, 1)
            del px
            pa = pygame.surfarray.pixels_alpha(sp)
            pa[...] = alpha.swapaxes(0, 1)
            del pa
            self.sprites[key] = sp
        return sp

    def kick(self, cfg):
        self.kenv = 1.0
        self.pending += 1

    def spawn(self, c, W, H):
        u = min(W, H)
        r = c["size"] * u * random.uniform(1 - c["size_variety"], 1 + c["size_variety"])
        a = random.uniform(0, 2 * math.pi)
        if c["spawn"] == "center":
            x = W / 2 + math.cos(a) * r * 2
            y = H / 2 + math.sin(a) * r * 2
        else:
            x = random.uniform(r, W - r)
            y = random.uniform(r, H * 0.4)
        sp = c["speed"] * u * random.uniform(0.6, 1.2)
        self.ci = (self.ci + 1) % max(1, len(c["colors"]))
        while len(self.b) >= int(c["max_balls"]):
            old = self.b.pop(0)                      # the oldest bursts into shards...
            self.flashes.append([old[0], old[1], 0.0, old[4] * 1.4, old[5]])
            for q in range(10):
                aq = q * math.pi / 5 + random.uniform(-0.2, 0.2)
                vq = random.uniform(0.35, 0.6) * min(W, H)
                self.shards.append([old[0], old[1], math.cos(aq) * vq, math.sin(aq) * vq, 0.0, old[5], old[4] * 0.3])
        # ...and the new one grows in with a flash
        self.b.append([x, y, math.cos(a) * sp, math.sin(a) * sp, r, self.ci, 1.0, 0.0])
        self.flashes.append([x, y, 0.0, r * 1.2, self.ci])

    def draw(self, surf, cfg, energies, colors, dt, level, t):
        c = cfg["layers"]["balls"]
        W, H = surf.get_size()
        dt = min(dt, 1 / 20)
        u = min(W, H)
        if self.size != (W, H):
            self.size = (W, H)
            self.b = []
        cols = [hex_rgb(h) for h in c["colors"]] or [tuple(x) for x in colors]
        # a kick: a new ball, every ball pops bigger and gets a little push
        while self.pending:
            self.pending -= 1
            self.spawn(c, W, H)
            bass = getattr(self, "bass", 0.5)
            for b in self.b:
                b[6] = 1.0
                a = random.uniform(0, 2 * math.pi)
                b[2] += math.cos(a) * c["kick_push"] * u
                b[3] += math.sin(a) * c["kick_push"] * u
                if c["shock"]:
                    # a shockwave from the middle: every ball is pushed outwards, harder with more bass
                    dx, dy = b[0] - W / 2, b[1] - H / 2
                    d = math.hypot(dx, dy) or 1.0
                    f = c["shock"] * u * (0.5 + bass) * (1.2 - 0.6 * min(1.0, d / (0.6 * u)))
                    b[2] += dx / d * f
                    b[3] += dy / d * f
            if c["shock"]:
                self.flashes.append([W / 2, H / 2, 0.0, u * 0.05, -1])
        self.kenv *= math.exp(-dt / 0.15)
        nb = len(energies)
        self.bass = float(np.max(energies[1:3])) if nb > 2 else level
        hats = float(energies[min(6, nb - 1)]) if nb else level
        g = c["gravity"] * u
        damp = math.exp(-dt * c["drag"])
        e = c["bounce"]
        vmax = c["speed"] * u * 2.5
        pull = c["center_pull"]
        for b in self.b:
            b[3] += g * dt
            if pull:                                  # drift back to the middle between kicks
                b[2] -= (b[0] - W / 2) * pull * dt
                b[3] -= (b[1] - H / 2) * pull * dt
            b[2] *= damp
            b[3] *= damp
            sp = math.hypot(b[2], b[3])
            if sp > vmax:
                b[2] *= vmax / sp
                b[3] *= vmax / sp
            vmin = c["min_speed"] * u
            if 0 < sp < vmin:                         # keep drifting, never quite stop
                b[2] *= vmin / sp
                b[3] *= vmin / sp
            b[0] += b[2] * dt
            b[1] += b[3] * dt
            b[6] *= math.exp(-dt / max(0.03, c["pop_release"]))
            b[7] += dt
            r = b[4] * (1 + c["pop"] * b[6]) * min(1.0, b[7] / 0.15)
            hit = False
            if b[0] < r:
                b[0], b[2], hit = r, abs(b[2]) * e, True
            elif b[0] > W - r:
                b[0], b[2], hit = W - r, -abs(b[2]) * e, True
            if b[1] < r:
                b[1], b[3], hit = r, abs(b[3]) * e, True
            elif b[1] > H - r:
                b[1], b[3] = H - r, -abs(b[3]) * e
                # keep them lively: a ball resting on the floor gets bounced back up
                if abs(b[3]) < c["speed"] * u * 0.5:
                    b[3] = -c["speed"] * u * random.uniform(0.6, 1.0)
                hit = True
            if hit and c["wall_flash"] and random.random() < 0.5:
                self.flashes.append([b[0], b[1], 0.0, r * 0.6, b[5]])
        # balls bounce off each other
        if c["collide"]:
            n = len(self.b)
            for i in range(n):
                bi = self.b[i]
                ri = bi[4] * (1 + c["pop"] * bi[6])
                for j in range(i + 1, n):
                    bj = self.b[j]
                    rj = bj[4] * (1 + c["pop"] * bj[6])
                    dx, dy = bj[0] - bi[0], bj[1] - bi[1]
                    d = math.hypot(dx, dy)
                    if 0 < d < ri + rj:
                        nx, ny = dx / d, dy / d
                        over = (ri + rj - d) / 2
                        bi[0] -= nx * over; bi[1] -= ny * over
                        bj[0] += nx * over; bj[1] += ny * over
                        rv = (bj[2] - bi[2]) * nx + (bj[3] - bi[3]) * ny
                        if rv < 0:
                            mi, mj = ri * ri, rj * rj
                            imp = -(1 + e) * rv / (1 / mi + 1 / mj)
                            bi[2] -= imp / mi * nx; bi[3] -= imp / mi * ny
                            bj[2] += imp / mj * nx; bj[3] += imp / mj * ny

        # draw: flashes (rings), then the balls
        keep = []
        for f in self.flashes:
            f[2] += dt
            if f[2] < 0.35:
                k = f[2] / 0.35
                if f[4] < 0:                           # the kick shockwave: a wide white ring
                    col = tuple(int(200 * (1 - k)) for _ in range(3))
                    pygame.draw.circle(surf, col, (int(f[0]), int(f[1])), int(f[3] + u * 0.9 * k), max(1, int(u * 0.003)))
                else:
                    col = tuple(int(v * (1 - k)) for v in cols[f[4] % len(cols)])
                    pygame.draw.circle(surf, col, (int(f[0]), int(f[1])), int(f[3] * (1 + 1.5 * k)), max(1, int(u * 0.004)))
                keep.append(f)
        self.flashes = keep
        keep = []
        for q in self.shards:
            q[4] += dt
            if q[4] < 0.45:
                q[0] += q[2] * dt; q[1] += q[3] * dt
                q[2] *= 0.9; q[3] *= 0.9
                f = 1 - q[4] / 0.45
                col = tuple(int(min(255, v * 1.3) * f) for v in cols[q[5] % len(cols)])
                pygame.draw.circle(surf, col, (int(q[0]), int(q[1])), max(1, int(q[6] * f)))
                keep.append(q)
        self.shards = keep
        bright = c["brightness"] * (0.85 + 0.15 * min(1.0, level * 1.5)) + 0.3 * self.kenv
        if c["links"] > 0 and len(self.b) > 1:
            # thin lines between nearby balls: a moving network
            P = np.array([[b[0], b[1]] for b in self.b], np.float32)
            D = np.hypot(P[:, None, 0] - P[None, :, 0], P[:, None, 1] - P[None, :, 1])
            maxd = c["link_dist"] * u
            ii, jj = np.nonzero(np.triu(D < maxd, 1))
            lc = hex_rgb(c["link_color"])
            for a_, b_ in zip(ii, jj):
                f = (1 - D[a_, b_] / maxd) * c["links"] * (0.6 + 0.8 * self.kenv)
                col = tuple(min(255, int(v * f)) for v in lc)
                safe_line(surf, col, (int(P[a_, 0]), int(P[a_, 1])), (int(P[b_, 0]), int(P[b_, 1])), 1)
        for b in self.b:
            r = b[4] * (1 + c["pop"] * b[6]) * min(1.0, b[7] / 0.15)
            if r < 2:
                continue
            fl = 1 - c["flicker"] * min(1.0, hats * 1.5) * random.random()
            col = tuple(min(255, int(v * bright * fl)) for v in cols[b[5] % len(cols)])
            sp = self.sprite(col, r)
            surf.blit(sp, (int(b[0] - sp.get_width() / 2), int(b[1] - sp.get_height() / 2)))
        if c["strobe"] and self.kenv > 0.5:
            v = int(255 * c["strobe"] * ((self.kenv - 0.5) * 2) ** 3)
            if v > 2:
                surf.fill((v, v, v), special_flags=pygame.BLEND_RGB_ADD)


# ------------------------------------------------ signal: a multi-band oscilloscope
class Signal:
    """The sound split into frequency bands, each drawn as its own waveform in its own colour - like a
    multi-band oscilloscope. Each band shows a few cycles of its own frequencies (slow wide waves for the
    sub, fast tight ones for the hats) and is triggered on a rising zero crossing so it stands still.
    Wave heights are scaled to the height of the video, so they fill the frame at any size."""

    def __init__(self):
        self.pk = None
        self.kenv = 0.0
        self.font = None
        self.masks = {}

    def kick(self, cfg):
        self.kenv = 1.0

    def mask(self, n, sr, lo, hi):
        key = (n, sr, lo, hi)
        m = self.masks.get(key)
        if m is None:
            f = np.fft.rfftfreq(n, 1 / sr)
            lf = np.log2(np.maximum(f, 1.0))
            soft = 0.25                                    # soft band edges (octaves)
            a = np.clip((lf - math.log2(lo)) / soft + 0.5, 0, 1)
            b = np.clip((math.log2(hi) - lf) / soft + 0.5, 0, 1)
            m = (a * b).astype(np.float32)
            self.masks[key] = m
        return m

    def draw(self, surf, cfg, samples, sr, dt, level):
        c = cfg["layers"]["signal"]
        W, H = surf.get_size()
        bands = c["bands"]
        nb = len(bands)
        if nb == 0 or len(samples) < 4096:
            return
        x = samples.astype(np.float32)
        x = x - x.mean()
        n = len(x)
        spec = np.fft.rfft(x)
        if self.pk is None or len(self.pk) != nb:
            self.pk = np.full(nb, 1e-3, np.float32)
        self.kenv *= math.exp(-dt / 0.15)
        rel = math.exp(-dt / max(0.1, c["release"]))
        stack = c["mode"] != "overlay"
        top, bot = H * c["margin"], H * (1 - c["margin"])
        lane = (bot - top) / nb if stack else (bot - top)
        edge = 1024                                        # skip the ends of the filtered block
        segs = []
        for i, bd in enumerate(bands):
            y = np.fft.irfft(spec * self.mask(n, sr, float(bd["low"]), float(bd["high"])), n)
            nw = max(32, int(float(bd["window_ms"]) * sr / 1000))
            end = n - edge
            start = end - nw
            # oscilloscope trigger: start at a rising zero crossing, searched back up to two periods
            per = int(sr / math.sqrt(float(bd["low"]) * float(bd["high"]))) * 2 + 2
            lo_ = max(edge, start - per)
            z = np.nonzero((y[lo_:start] <= 0) & (y[lo_ + 1:start + 1] > 0))[0]
            if len(z):
                start = lo_ + int(z[-1]) + 1
            seg = y[start:start + nw]
            pk = float(np.abs(seg).max()) if len(seg) else 0.0
            self.pk[i] = max(pk, self.pk[i] * rel)
            segs.append(seg)
        loud = float(self.pk.max())
        floor = max(1e-4, loud * c["floor"])
        npts = int(min(900, W / 1.2))
        kw = 1 + c["kick_width"] * self.kenv
        for i, (bd, seg) in enumerate(zip(bands, segs)):
            if len(seg) < 2:
                continue
            col = hex_rgb(bd["color"])
            # lows at the bottom, highs at the top
            mid = (bot - (i + 0.5) * lane) if stack else (top + bot) / 2
            amp = lane / 2 * c["fill"] * float(bd.get("gain", 1.0))
            v = np.clip(seg / max(self.pk[i], floor), -1, 1)
            v = np.sign(v) * np.abs(v) ** c["compress"]           # soft compression: quiet parts stay visible
            xs = np.linspace(0, len(seg) - 1, npts)
            v = np.interp(xs, np.arange(len(seg)), v)
            px = np.linspace(W * c["side"], W * (1 - c["side"]), npts)
            py = mid - v * amp
            pts = list(zip(px.tolist(), py.tolist()))
            if c["baseline"]:
                safe_line(surf, tuple(int(q * 0.18) for q in col), (int(px[0]), int(mid)), (int(px[-1]), int(mid)), 1)
            act = min(1.0, self.pk[i] / max(loud, 1e-6))        # brighter when the band is busy
            b = c["brightness"] * (0.45 + 0.55 * act) + 0.35 * self.kenv
            w = max(1, int(c["width"] * min(W, H) / 720 * kw))
            pygame.draw.lines(surf, tuple(min(255, int(q * 0.3 * b)) for q in col), False, pts, w * 3)
            pygame.draw.lines(surf, tuple(min(255, int(q * 0.8 * b)) for q in col), False, pts, w)
            pygame.draw.aalines(surf, tuple(min(255, int(q * b + 60 * b)) for q in col), False, pts)
            if c["labels"]:
                if self.font is None or self.font[0] != int(H * 0.022):
                    self.font = (int(H * 0.022), pygame.font.Font(None, max(10, int(H * 0.022))))
                t_ = self.font[1].render(str(bd["name"]), True, tuple(int(q * 0.7) for q in col))
                surf.blit(t_, (int(W * c["side"]), int(mid - amp - t_.get_height())))


# ------------------------------------------------ ridges: a scrolling spectrum landscape
class Ridges:
    """The spectrum as a landscape: every frame the frequencies become one glowing ridge line (lows in
    the middle, highs at the sides), and older lines scroll back into the distance. Colours run from
    red (sub) to purple (hats). Each kick lifts the landscape and flashes the front line. Heights are
    scaled to the video height."""

    def __init__(self):
        self.hist = None
        self.pk = 1e-3
        self.kenv = 0.0
        self.acc = 0.0
        self.key = None

    def kick(self, cfg):
        self.kenv = 1.0

    def setup(self, c, sr, n):
        nb = int(c["bins"])
        f = np.fft.rfftfreq(n, 1 / sr)
        edges = np.geomspace(float(c["low"]), min(float(c["high"]), sr / 2 - 1), nb + 1)
        self.idx = [np.nonzero((f >= edges[i]) & (f < edges[i + 1]))[0] for i in range(nb)]
        # bins narrower than a few FFT steps (the lows): read the spectrum smoothly between steps
        self.freqs = f
        self.centers = np.sqrt(edges[:-1] * edges[1:])
        self.narrow = np.array([len(ix) < 3 for ix in self.idx])
        for i in range(nb):
            if len(self.idx[i]) == 0:
                self.idx[i] = np.array([int(np.argmin(np.abs(f - self.centers[i])))])
        self.win = np.hanning(n).astype(np.float32)
        self.hist = np.zeros((int(c["rows"]), nb), np.float32)
        self.flash = np.zeros(int(c["rows"]), np.float32)
        cols = [hex_rgb(h) for h in c["colors"]]
        u = np.linspace(0, 1, nb)
        xg = u * (len(cols) - 1)
        i0 = np.minimum(xg.astype(int), len(cols) - 2)
        fr = (xg - i0)[:, None]
        cc = np.array(cols, np.float32)
        self.bincol = cc[i0] * (1 - fr) + cc[i0 + 1] * fr
        self.key = (nb, int(c["rows"]), float(c["low"]), float(c["high"]), sr, n, tuple(c["colors"]))

    def draw(self, surf, cfg, samples, sr, dt, level):
        c = cfg["layers"]["ridges"]
        W, H = surf.get_size()
        n = 4096
        if len(samples) < n:
            return
        key = (int(c["bins"]), int(c["rows"]), float(c["low"]), float(c["high"]), sr, n, tuple(c["colors"]))
        if self.key != key:
            self.setup(c, sr, n)
        x = samples[-n:].astype(np.float32)
        mag = np.abs(np.fft.rfft((x - x.mean()) * self.win))
        row = np.array([mag[ix].max() for ix in self.idx], np.float32)
        smooth = np.interp(self.centers, self.freqs, mag).astype(np.float32)
        row = np.where(self.narrow, smooth, row)
        row *= (np.linspace(0, 1, len(row)) * c["tilt"] + 1)          # lift the highs a little
        db = 20 * np.log10(row + 1e-9)
        top = float(db.max())
        self.pk = max(top, self.pk - dt * c["release_db"]) if self.pk > -200 else top
        v = np.clip((db - (self.pk - c["range_db"])) / c["range_db"], 0, 1) ** c["contrast"]
        self.kenv *= math.exp(-dt / 0.14)
        # scroll: a new line every 1/rate seconds
        self.acc += dt * c["rate"]
        while self.acc >= 1:
            self.acc -= 1
            self.hist = np.roll(self.hist, 1, axis=0)
            self.flash = np.roll(self.flash, 1)
            self.hist[0] = v
            self.flash[0] = self.kenv
        self.hist[0] = np.maximum(self.hist[0], v)                    # the front line is always live

        if c["mode"] == "flat":
            self.draw_flat(surf, c, v, dt)
            return
        if c["mode"] == "circle":
            self.draw_circle(surf, c, v, dt)
            return
        R, nb = self.hist.shape
        mirror = c["mirror"]
        if mirror:
            # lows in the middle, highs out to both sides
            order = np.concatenate([np.arange(nb - 1, -1, -1), np.arange(nb)])
        else:
            order = np.arange(nb)
        npt = len(order)
        u = np.linspace(-1, 1, npt) if mirror else np.linspace(-1, 1, npt)
        lift = c["kick_lift"] * self.kenv * H
        front_y = H * (1 - c["bottom"]) - lift
        back_y = H * c["horizon"] - lift * 0.3
        amp_front = H * c["height"]
        lw = max(1, int(c["width"] * min(W, H) / 720))
        # draw from the back to the front; each ridge hides what is behind it
        for k in range(R - 1, -1, -1):
            z = k / max(1, R - 1)                     # 0 = front, 1 = back
            p = (1 - z) ** 1.6                        # perspective
            yb = back_y + (front_y - back_y) * p
            half = W * (c["back_width"] + (c["front_width"] - c["back_width"]) * p) / 2
            amp = amp_front * (0.25 + 0.75 * p)
            vals = self.hist[k][order]
            xs = W / 2 + u * half
            ys = yb - vals * amp
            pts = list(zip(xs.tolist(), ys.tolist()))
            poly = pts + [(xs[-1], yb + 2), (xs[0], yb + 2)]
            pygame.draw.polygon(surf, (0, 0, 0), poly)
            fade = (0.25 + 0.75 * p) * c["brightness"] * (1 + 1.2 * self.flash[k])
            cols = self.bincol[order]
            # coloured by frequency: draw in short runs so each run gets its band colour
            step = max(2, npt // 24)
            for s0 in range(0, npt - 1, step):
                s1 = min(npt, s0 + step + 1)
                col = cols[(s0 + s1) // 2]
                bright = (0.35 + 0.65 * float(vals[s0:s1].max())) * fade
                cc = tuple(int(min(255, q * bright)) for q in col)
                pygame.draw.lines(surf, cc, False, pts[s0:s1], lw if k > 0 else lw + 1)
        self.strobe(surf, c)

    def strobe(self, surf, c):
        if c["strobe"] and self.kenv > 0.6:
            g = int(255 * c["strobe"] * ((self.kenv - 0.6) / 0.4) ** 3)
            if g > 2:
                surf.fill((g, g, g), special_flags=pygame.BLEND_RGB_ADD)

    def draw_circle(self, surf, c, v, dt):
        """The spectrum once around a circle: lows at the top, clockwise to the highs, peaks outwards."""
        W, H = surf.get_size()
        fall = math.exp(-dt / max(0.02, c["fall"]))
        cur = getattr(self, "flat", None)
        if cur is None or len(cur) != len(v):
            cur = v.copy()
        cur = np.maximum(v, cur * fall)
        self.flat = cur
        nb = len(cur)
        if c["mirror"]:
            # both sides the same: lows at the top, highs meeting at the bottom
            vals = np.concatenate([cur, cur[::-1]])
            cols = np.concatenate([self.bincol, self.bincol[::-1]])
        else:
            # once around; the last few points blend back into the first so there is no seam
            vals = cur.copy()
            k = max(2, nb // 12)
            w = np.linspace(0, 1, k)
            vals[-k:] = vals[-k:] * (1 - w) + cur[0] * w
            cols = self.bincol
        npt = len(vals)
        self.rot = getattr(self, "rot", 0.0) + c["spin"] * 2 * math.pi * dt
        ang = -math.pi / 2 + self.rot + np.arange(npt) * 2 * math.pi / npt
        m = min(W, H)
        r0 = m * c["radius"] * (1 + c["kick_lift"] * 4 * self.kenv)
        amp = m * c["circle_height"]
        ro = r0 + vals * amp
        ri = r0 - vals * amp * c["inward"]
        cx, cy = W / 2, H / 2
        ca, sa = np.cos(ang), np.sin(ang)
        ox, oy = cx + ca * ro, cy + sa * ro
        ix, iy = cx + ca * ri, cy + sa * ri
        lw = max(1, int(c["width"] * m / 720 * (1 + 0.6 * self.kenv)))
        fade = c["brightness"] * (1 + 0.6 * self.kenv)
        step = max(2, npt // 48)
        for s0 in range(0, npt, step):
            s1 = s0 + step + 1
            idx = [q % npt for q in range(s0, s1)]
            col = cols[idx[len(idx) // 2]]
            bright = (0.4 + 0.6 * float(vals[idx].max())) * fade
            line_c = tuple(int(min(255, q * bright)) for q in col)
            outer = list(zip(ox[idx].tolist(), oy[idx].tolist()))
            inner = list(zip(ix[idx].tolist(), iy[idx].tolist()))
            if c["fill"] > 0:
                fill_c = tuple(int(min(255, q * bright * c["fill"])) for q in col)
                pygame.draw.polygon(surf, fill_c, outer + inner[::-1])
            pygame.draw.lines(surf, line_c, False, outer, lw)
            if c["inward"] > 0:
                pygame.draw.lines(surf, line_c, False, inner, max(1, lw - 1))
        self.strobe(surf, c)

    def draw_flat(self, surf, c, v, dt):
        """One spectrum line across the screen (2D), mirrored up and down from the centre line."""
        W, H = surf.get_size()
        fall = math.exp(-dt / max(0.02, c["fall"]))
        cur = getattr(self, "flat", None)
        if cur is None or len(cur) != len(v):
            cur = v.copy()
        cur = np.maximum(v, cur * fall)          # jumps up at once, falls back smoothly
        self.flat = cur
        nb = len(cur)
        order = np.concatenate([np.arange(nb - 1, -1, -1), np.arange(nb)]) if c["mirror"] else np.arange(nb)
        vals = cur[order]
        cols = self.bincol[order]
        npt = len(order)
        xs = W * c["side"] + np.linspace(0, 1, npt) * W * (1 - 2 * c["side"])
        mid = H / 2
        amp = H * c["flat_height"] * (1 + c["kick_lift"] * 4 * self.kenv)
        up = mid - vals * amp
        dn = mid + vals * amp
        lw = max(1, int(c["width"] * min(W, H) / 720 * (1 + 0.6 * self.kenv)))
        fade = c["brightness"] * (1 + 0.6 * self.kenv)
        step = max(2, npt // 36)
        for s0 in range(0, npt - 1, step):
            s1 = min(npt, s0 + step + 1)
            col = cols[(s0 + s1) // 2]
            bright = (0.4 + 0.6 * float(vals[s0:s1].max())) * fade
            line_c = tuple(int(min(255, q * bright)) for q in col)
            fill_c = tuple(int(min(255, q * bright * c["fill"])) for q in col)
            top = list(zip(xs[s0:s1].tolist(), up[s0:s1].tolist()))
            if c["vmirror"]:
                bottom = list(zip(xs[s0:s1].tolist(), dn[s0:s1].tolist()))
                if c["fill"] > 0:
                    pygame.draw.polygon(surf, fill_c, top + bottom[::-1])
                pygame.draw.lines(surf, line_c, False, bottom, lw)
            elif c["fill"] > 0:
                pygame.draw.polygon(surf, fill_c, top + [(xs[s1 - 1], mid), (xs[s0], mid)])
            pygame.draw.lines(surf, line_c, False, top, lw)
        safe_line(surf, (40, 40, 40), (int(xs[0]), int(mid)), (int(xs[-1]), int(mid)), 1)
        self.strobe(surf, c)


# ------------------------------------------------ blackhole: a general-relativistic black hole
class BlackHole:
    """A real (Schwarzschild, non-spinning) black hole with a thin accretion disk, ray traced with
    general relativity. Light paths are found by integrating the photon orbit equation
    d2u/dphi2 = 3u^2 - u (u = M/r) once per impact parameter; every pixel then looks up where its ray
    crosses the disk plane (direct image, then the lensed image of the far side, then the next order) or
    where it ends up in the sky. The disk follows Keplerian orbits (inner parts faster), shows Doppler
    beaming and gravitational redshift (brightness ~ g^4), and is lit by the music. Units: G = c = M = 1."""

    def __init__(self):
        self.key = None
        self.kenv = 0.0
        self.t = 0.0
        self.bass = 0.0

    # ---------- photon orbits, one per impact parameter b
    @staticmethod
    def trace_table(bmax, nphi=1500, phimax=3 * math.pi, steps=9000):
        bc = 3 * math.sqrt(3)
        bs = np.unique(np.concatenate([
            np.linspace(0.02, bmax, 900),
            bc + np.sign(np.linspace(-1, 1, 801)) * np.linspace(-1, 1, 801) ** 2 * 0.8,
        ]))
        bs = bs[bs > 0.01]
        D = 2000.0
        u = np.full(len(bs), 1 / D)
        v = np.sqrt(np.maximum(0.0, 1 / bs ** 2 - u * u * (1 - 2 * u)))
        alive = np.ones(len(bs), bool)
        end = np.full(len(bs), phimax)                  # where the ray stops (falls in or escapes)
        escaped = np.zeros(len(bs), bool)
        U = np.full((len(bs), nphi + 1), np.nan)
        U[:, 0] = u
        h = phimax / steps
        rec = steps // nphi
        f = lambda uu: 3 * uu * uu - uu
        for s in range(1, steps + 1):
            k1u, k1v = v, f(u)
            k2u, k2v = v + 0.5 * h * k1v, f(u + 0.5 * h * k1u)
            k3u, k3v = v + 0.5 * h * k2v, f(u + 0.5 * h * k2u)
            k4u, k4v = v + h * k3v, f(u + h * k3u)
            un = u + h / 6 * (k1u + 2 * k2u + 2 * k3u + k4u)
            vn = v + h / 6 * (k1v + 2 * k2v + 2 * k3v + k4v)
            phi = s * h
            fell = alive & (un >= 0.5)
            out = alive & (un <= 0)
            end[fell | out] = phi
            escaped |= out
            alive &= ~(fell | out)
            u = np.where(alive, un, u)
            v = np.where(alive, vn, v)
            if s % rec == 0:
                U[alive, s // rec] = u[alive]
        return bs, U, end, escaped, phimax / nphi

    def build(self, c, W, H):
        incl = math.radians(float(c["inclination"]))
        view = float(c["view"])                         # half of the smaller side, in units of M
        m = min(W, H)
        scale = view / (m / 2)
        bmax = math.hypot(W, H) / 2 * scale * 1.05
        bs, U, end, escaped, dphi = self.trace_table(bmax)
        ys, xs = np.mgrid[0:H, 0:W].astype(np.float64)
        X = (xs - W / 2 + 0.5) * scale
        Y = -(ys - H / 2 + 0.5) * scale - float(c["shift"]) * view
        b = np.hypot(X, Y)
        al = np.arctan2(Y, X)
        ib = np.clip(np.searchsorted(bs, b) - 1, 0, len(bs) - 2)
        wb = np.clip((b - bs[ib]) / (bs[ib + 1] - bs[ib]), 0, 1)
        endp = end[ib] * (1 - wb) + end[ib + 1] * wb
        esc = escaped[ib] & escaped[ib + 1]
        si, ci_ = math.sin(incl), math.cos(incl)
        # where the ray's plane cuts the disk plane: phi = g0 + k*pi
        g0 = np.mod(np.arctan2(-ci_, np.sin(al) * si), math.pi)
        r_hit = np.full(b.shape, np.nan)
        phd = np.zeros(b.shape)
        gz = np.zeros(b.shape)
        order = np.full(b.shape, -1, np.int8)
        rin, rout = float(c["r_in"]), float(c["r_out"])
        for k in range(3):
            ph = g0 + k * math.pi
            ok = (ph < endp) & np.isnan(r_hit)
            fj = ph / dphi
            j = np.clip(fj.astype(int), 0, U.shape[1] - 2)
            wj = np.clip(fj - j, 0, 1)
            uu = ((U[ib, j] * (1 - wj) + U[ib, j + 1] * wj) * (1 - wb)
                  + (U[ib + 1, j] * (1 - wj) + U[ib + 1, j + 1] * wj) * wb)
            rr = 1 / np.where(np.isfinite(uu) & (uu > 0), uu, np.nan)
            hit = ok & np.isfinite(rr) & (rr >= rin) & (rr <= rout)
            r_hit = np.where(hit, rr, r_hit)
            # azimuth in the disk: position = cos(ph) n_obs + sin(ph) e_alpha
            px = np.sin(ph) * np.cos(al)
            py = -np.cos(ph) * si + np.sin(ph) * np.sin(al) * ci_
            phd = np.where(hit, np.arctan2(py, px), phd)
            # redshift: 1+z = (1 + Omega * Lz) / sqrt(1 - 3/r), Lz = b cos(alpha) sin(i)
            with np.errstate(invalid="ignore", divide="ignore"):
                om = rr ** -1.5
                onez = (1 + om * b * np.cos(al) * si * float(c["direction"])) / np.sqrt(1 - 3 / rr)
            gz = np.where(hit, 1 / onez, gz)
            if k == 0:
                front = hit & (ph < math.pi / 2)
            order = np.where(hit, k, order)
        self.hit = np.isfinite(r_hit)
        self.front = front
        self.r = np.where(self.hit, r_hit, rin)
        self.phd = phd
        self.g = gz
        self.order = order
        # the sky: escaped rays look at the direction they leave in (lensed stars); the rest is the shadow
        phe = np.where(esc, endp, 0.0)
        dx = np.sin(phe) * np.cos(al)
        dy = np.sin(phe) * np.sin(al)
        dz = np.cos(phe)
        sky = self.starfield(dx, dy, dz, esc & ~self.hit, c)
        self.shadow = (~esc) & (~self.hit)
        self.bimp = b.astype(np.float32)               # impact parameter per pixel (the shadow edge is at 3*sqrt(3))
        self.sky = sky
        # disk texture in (log r, angle): faint rings plus clumps of hot gas that orbit and shear
        rng = np.random.default_rng(7)
        nr, na = 256, 1024
        lr = np.linspace(0, 1, nr)[:, None].astype(np.float32)
        tex = np.full((nr, na), 0.55, np.float32)
        for _ in range(30):                            # rings of hotter and cooler gas
            tex += 0.05 * np.sin(lr * rng.uniform(4, 50) * 2 * np.pi + rng.uniform(0, 6.3)).astype(np.float32)
        tex = np.clip(tex, 0.25, 4.0).astype(np.float32)
        self.tex = tex / tex.mean()
        # hot spots: each keeps its shape and travels round its own orbit at the speed for its radius
        n_cl = int(22 * float(c["clumps"]))
        self.cl_r = np.exp(rng.uniform(math.log(rin * 1.1), math.log(rout * 0.85), n_cl))
        self.cl_lr = ((np.log(self.cl_r) - math.log(rin)) / (math.log(rout) - math.log(rin))).astype(np.float32)
        self.cl_a = rng.uniform(0, 2 * np.pi, n_cl)
        self.cl_wr = rng.uniform(0.06, 0.13, n_cl).astype(np.float32)
        self.cl_wa = rng.uniform(0.25, 0.55, n_cl).astype(np.float32)
        self.cl_amp = rng.uniform(1.0, 2.5, n_cl).astype(np.float32)
        self.cnr, self.cna = 128, 512
        self.lr = (np.log(self.r) - math.log(rin)) / (math.log(rout) - math.log(rin))
        self.ir = np.clip((self.lr * (nr - 1)).astype(int), 0, nr - 1)
        self.cir = np.clip((self.lr * (self.cnr - 1)).astype(int), 0, self.cnr - 1)
        self.cia = (np.mod(self.phd, 2 * np.pi) / (2 * np.pi) * self.cna).astype(int) % self.cna
        # brightness and colour temperature of the disk (Novikov-Thorne-like emission, peaks near 9M)
        with np.errstate(invalid="ignore"):
            F = np.where(self.hit, self.r ** -3 * np.clip(1 - np.sqrt(6 / self.r), 0, None), 0)
        rr_ = np.linspace(6.01, 40, 2000)
        Fmax = float(np.max(rr_ ** -3 * (1 - np.sqrt(6 / rr_))))
        self.F = (F / Fmax).astype(np.float32)
        self.Tobs = (self.g * self.F ** 0.25).astype(np.float32)
        self.I = (self.g ** 4 * self.F).astype(np.float32)
        edge = np.clip((rout - self.r) / (0.15 * rout), 0, 1)       # soft outer edge
        self.I *= edge
        self.om = (self.r ** -1.5).astype(np.float32)
        self.key = (W, H, float(c["inclination"]), float(c["view"]), float(c["r_in"]), float(c["r_out"]),
                    float(c["shift"]), float(c["direction"]))

    @staticmethod
    def starfield(dx, dy, dz, mask, c):
        """Stars painted on the sky sphere, looked up in the (lensed) direction each pixel sees."""
        H, W = dx.shape
        out = np.zeros((H, W, 3), np.float32)
        lon = np.arctan2(dx, -dz)
        lat = np.arcsin(np.clip(dy, -1, 1))
        n = 2048
        rng = np.random.default_rng(11)
        sky = np.zeros((n // 2, n), np.float32)
        ns = int(c["stars"])
        si = rng.integers(0, n // 2, ns)
        sj = rng.integers(0, n, ns)
        sky[si, sj] = rng.uniform(0.2, 1, ns) ** 3
        # a few bigger, brighter stars
        nbig = max(1, ns // 25)
        bi, bj = rng.integers(1, n // 2 - 1, nbig), rng.integers(1, n - 1, nbig)
        bv = rng.uniform(0.6, 1.0, nbig)
        for di, dj, f in ((0, 0, 1.0), (1, 0, 0.5), (-1, 0, 0.5), (0, 1, 0.5), (0, -1, 0.5)):
            sky[bi + di, bj + dj] = np.maximum(sky[bi + di, bj + dj], bv * f)
        # a faint band of the galaxy
        yy = np.linspace(-1, 1, n // 2)[:, None]
        xx = np.linspace(0, 2 * np.pi, n)[None, :]
        band = np.exp(-((yy - 0.25 * np.sin(xx)) / 0.12) ** 2) * 0.05 * (1 + 0.5 * np.sin(xx * 7))
        sky += band.astype(np.float32)
        iy = np.clip(((lat / np.pi + 0.5) * (n // 2 - 1)).astype(int), 0, n // 2 - 1)
        ix = np.clip(((lon / (2 * np.pi) + 0.5) * (n - 1)).astype(int), 0, n - 1)
        v = np.where(mask, sky[iy, ix], 0) * float(c["star_brightness"])
        out[..., 0] = v * 0.9
        out[..., 1] = v * 0.95
        out[..., 2] = v
        return out

    def kick(self, cfg):
        self.kenv = 1.0

    def spectrum(self, c, samples, sr, dt):
        """Log-spaced spectrum (0..1 per bin): jumps up at once, falls back smoothly."""
        n = 4096
        nb = int(c["bins"])
        key = (nb, sr, float(c["low"]), float(c["high"]))
        if getattr(self, "skey", None) != key:
            f = np.fft.rfftfreq(n, 1 / sr)
            edges = np.geomspace(float(c["low"]), min(float(c["high"]), sr / 2 - 1), nb + 1)
            self.cent = np.sqrt(edges[:-1] * edges[1:])
            self.sidx = [np.nonzero((f >= edges[i]) & (f < edges[i + 1]))[0] for i in range(nb)]
            self.snarrow = np.array([len(ix) < 3 for ix in self.sidx])
            self.sidx = [ix if len(ix) else np.array([int(np.argmin(np.abs(f - self.cent[i])))]) for i, ix in enumerate(self.sidx)]
            self.sf = f
            self.swin = np.hanning(n).astype(np.float32)
            self.spk = -200.0
            self.sval = np.zeros(nb, np.float32)
            self.skey = key
        if len(samples) < n:
            return self.sval
        x = samples[-n:].astype(np.float32)
        mag = np.abs(np.fft.rfft((x - x.mean()) * self.swin))
        row = np.array([mag[ix].max() for ix in self.sidx], np.float32)
        row = np.where(self.snarrow, np.interp(self.cent, self.sf, mag), row)
        row *= np.linspace(0, 1, nb) * float(c["tilt"]) + 1
        db = 20 * np.log10(row + 1e-9)
        self.spk = max(float(db.max()), self.spk - dt * 12)
        v = np.clip((db - (self.spk - float(c["range_db"]))) / float(c["range_db"]), 0, 1) ** float(c["contrast"])
        self.sval = np.maximum(v, self.sval * math.exp(-dt / max(0.02, float(c["fall"]))))
        return self.sval

    def band_map(self, c):
        """Which frequency each disk pixel shows: by angle around the disk (or by radius)."""
        nb = int(c["bins"])
        key = (nb, str(c["spectrum_map"]), tuple(c["colors"]), float(c["spectrum_angle"]))
        if getattr(self, "bkey", None) == (key, self.key):
            return
        if c["spectrum_map"] == "radius":
            u = np.clip(self.lr, 0, 1)                         # lows at the inner edge, highs outside
        else:
            u = np.mod(self.phd - math.radians(float(c["spectrum_angle"])), 2 * np.pi) / (2 * np.pi)
        x = u * (nb - 1)
        self.bi0 = np.clip(x.astype(np.int32), 0, nb - 2)
        self.bw = (x - self.bi0).astype(np.float32)
        cols = np.array([hex_rgb(h) for h in c["colors"]], np.float32) / 255.0
        gx = u * (len(cols) - 1)
        g0 = np.minimum(gx.astype(int), len(cols) - 2)
        gf = (gx - g0)[..., None].astype(np.float32)
        self.bcol = (cols[g0] * (1 - gf) + cols[g0 + 1] * gf).astype(np.float32)
        # going round the disk, the highs blend back into the lows so there is no hard seam
        self.bseam = np.zeros(u.shape, np.float32)
        if c["spectrum_map"] != "radius":
            self.bseam = np.clip((u - 0.9) / 0.1, 0, 1).astype(np.float32)
            self.bcol = self.bcol * (1 - self.bseam[..., None]) + cols[0] * self.bseam[..., None]
        self.bkey = (key, self.key)

    def frame(self, c, dt, energies, level, spec=None):
        nb = len(energies)
        bass = float(np.max(energies[1:3])) if nb > 2 else level
        self.bass = max(bass, self.bass * math.exp(-dt / 0.25))
        hats = float(energies[min(6, nb - 1)]) if nb else level
        self.kenv *= math.exp(-dt / 0.2)
        self.t += dt
        # Keplerian flow: every ring turns at its own speed, so the streaks wind up
        ang = self.phd - self.om * (self.t * float(c["flow"]))
        ia = (np.mod(ang, 2 * np.pi) / (2 * np.pi) * self.tex.shape[1]).astype(int) % self.tex.shape[1]
        tx = self.tex[self.ir, ia]
        # the hot spots, drawn into a small (radius, angle) map and looked up per pixel
        if len(self.cl_r):
            gl = np.linspace(0, 1, self.cnr, dtype=np.float32)[:, None]
            ga = np.linspace(0, 2 * np.pi, self.cna, endpoint=False, dtype=np.float32)[None, :]
            cm = np.zeros((self.cnr, self.cna), np.float32)
            pos = self.cl_a + self.cl_r ** -1.5 * (self.t * float(c["flow"]))
            for k in range(len(self.cl_r)):
                da = np.angle(np.exp(1j * (ga - pos[k]))).astype(np.float32)
                cm += self.cl_amp[k] * np.exp(-((gl - self.cl_lr[k]) / self.cl_wr[k]) ** 2) * np.exp(-(da / self.cl_wa[k]) ** 2)
            spots = cm[self.cir, self.cia]
        else:
            spots = 0.0
        heat = float(c["brightness"]) * (0.55 + float(c["bass_heat"]) * self.bass + float(c["kick_flare"]) * self.kenv)
        base = 1.0 - min(0.85, float(c["spot_brightness"]) * 0.55) if len(self.cl_r) else 1.0
        I = self.I * tx * heat * base                 # the smooth disk, dimmer when there are hot spots
        mix = float(c["spectrum_color"]) if spec is not None else 0.0
        if spec is not None:
            # each part of the disk glows with its own frequency band
            sv = spec[self.bi0] * (1 - self.bw) + spec[self.bi0 + 1] * self.bw
            sv = sv * (1 - self.bseam) + spec[0] * self.bseam
            I = I * (float(c["spectrum_base"]) + float(c["spectrum_gain"]) * sv)
        I = I + self.I * heat * spots * float(c["spot_brightness"])
        if c["sparkle"] and hats > 0.1:
            I = I * (1 + float(c["sparkle"]) * hats * (np.random.random(I.shape).astype(np.float32) > 0.985))
        # colour from the observed temperature: deep red - orange - yellow-white - blue-white
        T = self.Tobs * (1 + 0.15 * self.kenv)
        stops = np.array([[0.35, 0.05, 0.0], [1.0, 0.35, 0.05], [1.0, 0.75, 0.4], [1.0, 0.97, 0.9],
                          [0.75, 0.85, 1.0]], np.float32)
        x = np.clip((T - 0.35) / 0.9, 0, 1) * (len(stops) - 1)
        i0 = np.minimum(x.astype(int), len(stops) - 2)
        fr = (x - i0)[..., None]
        col = stops[i0] * (1 - fr) + stops[i0 + 1] * fr
        if mix > 0:
            col = col * (1 - mix) + self.bcol * mix
        L = col * I[..., None] * float(c["exposure"])
        L = np.where(self.hit[..., None], L, 0) + self.sky
        if c["ring"] > 0:
            # a glowing rim along the photon ring, in the disk's own warm light, lit by the music
            bc = 3 * math.sqrt(3)
            rim = np.exp(-((self.bimp - bc * 1.02) / (bc * float(c["ring_width"]))) ** 2)
            glow = float(c["ring"]) * (0.5 + 0.8 * self.bass + 1.2 * self.kenv)
            rc_ = np.array(hex_rgb(c["ring_color"]), np.float32) / 255.0
            L = L + (rim * ~self.front)[..., None] * glow * rc_
        img = (255 * L / (1 + L)).clip(0, 255).astype(np.uint8)
        return img

    def draw(self, surf, cfg, energies, dt, level, samples=None, sr=44100):
        c = cfg["layers"]["blackhole"]
        W, H = surf.get_size()
        q = float(c["res"])
        w, h = max(16, int(W * q)), max(16, int(H * q))
        key = (w, h, float(c["inclination"]), float(c["view"]), float(c["r_in"]), float(c["r_out"]),
               float(c["shift"]), float(c["direction"]))
        if self.key != key:
            self.build(c, w, h)
        spec = None
        if c["spectrum"] and samples is not None:
            spec = self.spectrum(c, samples, sr, dt)
            self.band_map(c)
        img = self.frame(c, dt, energies, level, spec)
        if c["edge"] and spec is not None:
            img = self.warp_edge(img, c, spec)
        small = pygame.image.frombuffer(np.ascontiguousarray(img).tobytes(), (w, h), "RGB")
        big = pygame.transform.smoothscale(small, (W, H)) if (w, h) != (W, H) else small
        surf.blit(big, (0, 0), special_flags=pygame.BLEND_RGB_MAX)
        if c["inner"] and spec is not None:
            self.draw_inner(surf, c, spec)

    def warp_edge(self, img, c, spec):
        """Bend the black hole's own inner circle (the shadow's edge and the photon ring) with the music:
        around the circle each direction follows one frequency band - lows at the top, clockwise to the
        highs - and the edge bulges where that band is loud. Only a band around the edge moves."""
        h, w = img.shape[:2]
        m = min(w, h)
        if getattr(self, "wkey", None) != (w, h, self.key):
            cx, cy = w / 2, h / 2 - float(c["shift"]) * m / 2
            ys, xs = np.mgrid[0:h, 0:w].astype(np.float32)
            dx, dy = xs - cx, ys - cy
            self.wr = np.hypot(dx, dy)
            self.wca = np.where(self.wr > 0, dx / np.maximum(self.wr, 1e-6), 0).astype(np.float32)
            self.wsa = np.where(self.wr > 0, dy / np.maximum(self.wr, 1e-6), 0).astype(np.float32)
            th = np.mod(np.arctan2(dy, dx) + math.pi / 2, 2 * math.pi)       # 0 at the top, clockwise
            self.wu = (th / (2 * math.pi)).astype(np.float32)
            self.wc = (cx, cy)
            self.wrc = 3 * math.sqrt(3) * (m / 2) / float(c["view"])         # shadow radius in pixels
            self.wkey = (w, h, self.key)
        nb = len(spec)
        vals = spec.copy()
        k = max(2, nb // 12)
        wk = np.linspace(0, 1, k)
        vals[-k:] = vals[-k:] * (1 - wk) + spec[0] * wk                     # no seam at the top
        d = np.interp(self.wu * nb, np.arange(nb + 1), np.append(vals, vals[0])).astype(np.float32)
        rc = self.wrc
        amt = rc * (float(c["edge_amount"]) * d + float(c["edge_kick"]) * self.kenv)
        band = np.exp(-((self.wr - rc) / (rc * float(c["edge_width"]))) ** 2)     # only near the edge
        src = np.maximum(0.0, self.wr - amt * band)
        sx = np.clip((self.wc[0] + self.wca * src).astype(np.int32), 0, w - 1)
        sy = np.clip((self.wc[1] + self.wsa * src).astype(np.int32), 0, h - 1)
        # the front of the disk passes in front of the hole: it is not moved, and nothing is pulled from it
        fr = self.front
        src_img = img.copy()
        src_img[fr] = 0
        out = src_img[sy, sx]
        out[fr] = img[fr]
        return out

    def draw_inner(self, surf, c, spec):
        """The spectrum around the inside edge of the shadow, peaks pointing inwards; the disk in front
        still covers it (it is only drawn where the shadow is)."""
        W, H = surf.get_size()
        m = min(W, H)
        if getattr(self, "mkey", None) != (W, H, self.key):
            sm = pygame.Surface(self.shadow.shape[::-1])
            a = (self.shadow.T[..., None] * np.array([255, 255, 255], np.uint8)).astype(np.uint8)
            pygame.surfarray.blit_array(sm, a)
            self.mask = pygame.transform.smoothscale(sm, (W, H))
            self.tmp = pygame.Surface((W, H))
            self.mkey = (W, H, self.key)
        rc = 3 * math.sqrt(3) * (m / 2) / float(c["view"])       # shadow radius on screen
        cx, cy = W / 2, H / 2 - float(c["shift"]) * m / 2
        nb = len(spec)
        vals = spec.copy()
        k = max(2, nb // 12)                                   # highs blend back into the lows: no seam
        wk = np.linspace(0, 1, k)
        vals[-k:] = vals[-k:] * (1 - wk) + spec[0] * wk
        cols = np.array([hex_rgb(h) for h in (c["inner_colors"] or c["colors"])], np.float32)
        u = np.linspace(0, 1, nb)
        gx = u * (len(cols) - 1)
        g0 = np.minimum(gx.astype(int), len(cols) - 2)
        cc = cols[g0] * (1 - (gx - g0))[:, None] + cols[g0 + 1] * (gx - g0)[:, None]
        cc[-k:] = cc[-k:] * (1 - wk)[:, None] + cols[0] * wk[:, None]
        ang = -math.pi / 2 + np.arange(nb) * 2 * math.pi / nb
        r0 = rc * float(c["inner_radius"]) * (1 + 0.04 * self.kenv)
        ri = r0 - vals * rc * float(c["inner_height"]) * (1 + 0.5 * self.kenv)
        ca, sa = np.cos(ang), np.sin(ang)
        ox, oy = cx + ca * r0, cy + sa * r0
        ix, iy = cx + ca * ri, cy + sa * ri
        self.tmp.fill((0, 0, 0))
        lw = max(1, int(2 * m / 720))
        fade = float(c["inner_brightness"]) * (1 + 0.5 * self.kenv)
        for i in range(nb):
            j = (i + 1) % nb
            b = (0.35 + 0.65 * float(max(vals[i], vals[j]))) * fade
            col = tuple(int(min(255, q * b)) for q in cc[i])
            if c["inner_fill"] > 0:
                fill = tuple(int(min(255, q * b * c["inner_fill"])) for q in cc[i])
                pygame.draw.polygon(self.tmp, fill, [(ox[i], oy[i]), (ox[j], oy[j]), (ix[j], iy[j]), (ix[i], iy[i])])
            pygame.draw.line(self.tmp, col, (ix[i], iy[i]), (ix[j], iy[j]), lw)
        self.tmp.blit(self.mask, (0, 0), special_flags=pygame.BLEND_RGB_MULT)
        surf.blit(self.tmp, (0, 0), special_flags=pygame.BLEND_RGB_MAX)


# ------------------------------------------------ maze: a retro arcade maze-chase driven by the music
class Maze:
    """An original arcade maze-chase that plays itself to the music. A glowing spark runs the maze
    eating pellets; four geometric drones chase it, each moving with its own band (kick, bass, mids,
    hats). Power orbs make the drones flee. On every kick the whole game hops and the walls blink."""

    DIRS = ((1, 0), (-1, 0), (0, 1), (0, -1))

    def __init__(self):
        self.key = None
        self.level = 0
        self.score = 0
        self.kenv = 0.0
        self.env = np.zeros(8, np.float32)
        self.rings = []
        self.font = None
        self.beats = 0
        # shield on the drop: the kick stops for a while, then comes back steadily
        self.clock = 0.0
        self.last_kick = None
        self.in_break = False
        self.back = []            # kick times since the break
        self.shield = 0.0
        self.shield_total = 1.0
        self.events = []          # (time, what) - for checking

    # ---------- maze
    def new_level(self, c):
        rng = random.Random(self.maze_seed(c) * 1000 + self.level)
        cols, rows = self.cols, self.rows
        adj = [set() for _ in range(cols * rows)]
        idx = lambda x, y: y * cols + x

        def link(a, b):
            ax, ay = a % cols, a // cols
            bx, by = b % cols, b // cols
            adj[a].add(b); adj[b].add(a)
            ma, mb = idx(cols - 1 - ax, ay), idx(cols - 1 - bx, by)
            adj[ma].add(mb); adj[mb].add(ma)

        hc = (cols + 1) // 2
        seen = {idx(hc - 1, rows // 2)}
        stack = [idx(hc - 1, rows // 2)]
        while stack:                                   # carve the left half, mirror it to the right
            a = stack[-1]
            x, y = a % cols, a // cols
            nb = [(x + dx, y + dy) for dx, dy in self.DIRS if 0 <= x + dx < hc and 0 <= y + dy < rows]
            nb = [idx(*p) for p in nb if idx(*p) not in seen]
            if not nb:
                stack.pop(); continue
            b = rng.choice(nb)
            link(a, b); seen.add(b); stack.append(b)
        # arcade mazes have loops and no dead ends
        for y in range(rows):
            for x in range(hc):
                a = idx(x, y)
                if len(adj[a]) <= 1:
                    opts = [idx(x + dx, y + dy) for dx, dy in self.DIRS
                            if 0 <= x + dx < cols and 0 <= y + dy < rows and idx(x + dx, y + dy) not in adj[a]]
                    if opts:
                        link(a, rng.choice(opts))
        for _ in range(int(cols * rows * c["loops"])):
            x, y = rng.randrange(hc), rng.randrange(rows)
            dx, dy = rng.choice(self.DIRS)
            if 0 <= x + dx < cols and 0 <= y + dy < rows:
                link(idx(x, y), idx(x + dx, y + dy))
        self.adj = adj
        self.home = idx(cols // 2, rows // 2)
        self.start = idx(cols // 2, rows - 1)
        self.pellets = set(range(cols * rows)) - {self.home, self.start}
        corners = [idx(0, 0), idx(cols - 1, 0), idx(0, rows - 1), idx(cols - 1, rows - 1)]
        self.orbs = set(corners) if c["orbs"] else set()    # power orbs in the corners (off: only the shield)
        self.pellets -= self.orbs
        self.hero = [self.start, self.start, 0.0]
        self.trail = []
        self.drones = [[self.home, self.home, 0.0, 0.0] for _ in range(4)]   # from, to, t, delay
        for i, d in enumerate(self.drones):
            d[3] = i * 1.2
        self.power = 0.0
        self.combo = 1
        self.scatter = 0.0
        self.hero_path = []
        self.grace = 0.0

    def bfs(self, sources):
        n = self.cols * self.rows
        dist = np.full(n, 9999, np.int32)
        q = deque()
        for s_ in sources:
            dist[s_] = 0
            q.append(s_)
        while q:
            a = q.popleft()
            for b in self.adj[a]:
                if dist[b] > dist[a] + 1:
                    dist[b] = dist[a] + 1
                    q.append(b)
        return dist

    def maze_seed(self, c):
        """seed = 0: new mazes every run (picked once per run, printed so a run can be repeated)."""
        sd = int(c["seed"])
        if sd:
            return sd
        if getattr(self, "rseed", None) is None:
            self.rseed = random.randrange(1, 1000000)
            print(f"arcade: maze seed {self.rseed} (put seed = {self.rseed} in [layers.maze] to get these mazes again)")
        return self.rseed

    def kick(self, cfg):
        c = cfg["layers"]["maze"]
        self.kenv = 1.0
        self.beats += 1
        if self.last_kick is not None and 0.25 < self.clock - self.last_kick < 1.0:
            self.beat_iv = 0.8 * getattr(self, "beat_iv", 0.45) + 0.2 * (self.clock - self.last_kick)
        ev = int(c["scatter_every"])
        if ev and self.beats % ev == 0:
            # the drones scatter to their corners for a few beats (timed in seconds, so it always ends)
            self.scatter = int(c["scatter_kicks"]) * getattr(self, "beat_iv", 0.45)
        now = self.clock
        if self.last_kick is not None and now - self.last_kick > c["break_s"] and not self.in_break:
            self.in_break = True
            self.back = []
            self.events.append((round(self.last_kick, 2), "break"))
        self.last_kick = now
        if self.in_break and c["shield"]:
            # make sure the kick is really back: several kicks in a row, evenly spaced, at a
            # believable tempo - a single hit or a fill doesn't count
            self.back.append(now)
            n = max(2, int(c["confirm_kicks"]))
            if len(self.back) >= n:
                iv = np.diff(self.back[-n:])
                m = float(iv.mean())
                steady = 0.25 <= iv.min() and iv.max() <= 1.0 and (iv.max() - iv.min()) <= c["steady"] * m
                if steady:
                    self.in_break = False
                    self.shield_total = self.shield = c["shield_beats"] * m
                    self.power = max(self.power, self.shield)
                    self.combo = 1
                    if self.trail:
                        x, y = self.trail[-1]
                        for k_ in range(3):
                            self.rings.append([x, y, -0.12 * k_, tuple(hex_rgb(c["shield_color"]))])
                    self.events.append((round(now, 2), "shield"))
                else:
                    self.back = self.back[-(n - 1):]      # slide: wait for a steady run of kicks

    def pos(self, e):
        a, b, t = e[0], e[1], e[2]
        ax, ay = a % self.cols, a // self.cols
        bx, by = b % self.cols, b // self.cols
        return ax + (bx - ax) * t, ay + (by - ay) * t

    # ---------- play
    def route(self, start, goals, blocked=()):
        """Shortest route from start to the nearest goal, avoiding blocked cells; returns the cells."""
        goals = set(goals)
        if not goals:
            return []
        blocked = set(blocked) - {start}
        prev = {start: None}
        q = deque([start])
        while q:
            a = q.popleft()
            if a in goals and a != start:
                path = [a]
                while prev[path[-1]] != start:
                    path.append(prev[path[-1]])
                return path[::-1]
            for b in self.adj[a]:
                if b not in prev and b not in blocked:
                    prev[b] = a
                    q.append(b)
        return []

    def drone_target(self, i, d, c, hero_cell, hd):
        """Each drone has its own way of hunting, so they spread out instead of forming one stack."""
        cols = self.cols
        corner = [0, cols - 1, (self.rows - 1) * cols, self.rows * cols - 1][i % 4]
        if self.scatter > 0:
            return corner                                    # on the music: everyone back to their corner
        here = d[0]
        if i % 4 == 0:                                       # the hunter: straight at the spark
            return hero_cell
        if i % 4 == 1:                                       # the ambusher: where the spark is heading
            p = self.hero_path
            return p[min(len(p) - 1, 3)] if p else hero_cell
        if i % 4 == 2:                                       # the guard: only hunts when close, else patrols
            return hero_cell if hd[here] <= 5 else corner
        # the wanderer: roams, hunts only when very close
        if hd[here] <= 3:
            return hero_cell
        if getattr(self, "roam", None) is None or random.random() < 0.01 or self.roam == here:
            self.roam = random.randrange(cols * self.rows)
        return self.roam

    def step(self, c, dt, level):
        hero = self.hero
        self.grace = max(0.0, getattr(self, "grace", 0.0) - dt)
        self.scatter = max(0.0, getattr(self, "scatter", 0.0) - dt)
        hunting = self.shield > 0 or self.power > 0
        active = [d for d in self.drones if d[3] <= 0]
        dcells = [d[1] if d[2] > 0.5 else d[0] for d in active]
        speed = c["hero_speed"] * (0.55 + 0.9 * min(1.0, level * 1.4) + 0.6 * self.kenv)
        if self.shield > 0:
            speed *= c["shield_speed"]
        hero[2] += speed * dt
        while hero[2] >= 1:
            hero[2] -= 1
            came = hero[0]
            hero[0] = hero[1]
            a = hero[0]
            if a in self.pellets:
                self.pellets.discard(a); self.score += 10
            if a in self.orbs:
                self.orbs.discard(a); self.score += 50
                self.power = c["power_s"]; self.combo = 1
                self.rings.append([*self.pos(hero), 0.0, (255, 255, 255)])
            goals = self.pellets | self.orbs
            if not goals:
                return "clear"
            if hunting and dcells:
                path = self.route(a, dcells)                 # shielded: go and get them
            else:
                # plan a safe route to the nearest pellet, around the drones and the cells next to them
                danger = set(dcells)
                for x in dcells:
                    danger |= self.adj[x]
                path = self.route(a, goals, danger)
                if not path:
                    # no safe route: run - to the neighbour furthest from the drones (not straight back)
                    cd = self.bfs(dcells) if dcells else None
                    opts = list(self.adj[a])
                    if opts and cd is not None:
                        path = [max(opts, key=lambda b: cd[b] - (0.5 if b == came else 0) + random.random() * 0.2)]
                    elif opts:
                        path = [random.choice(opts)]
            self.hero_path = path
            hero[1] = path[0] if path else a
        hp = self.pos(hero)
        self.trail.append(hp)
        self.trail = self.trail[-int(c["trail"]):]

        # drones: each moves with its own band and hunts in its own way; they flee while the spark is shielded
        hero_cell = hero[1] if hero[2] > 0.5 else hero[0]
        hd = self.bfs([hero_cell])
        nb_ = len(self.env)
        for i, d in enumerate(self.drones):
            if d[3] > 0:
                d[3] -= dt
                continue
            band = c["drone_bands"][i % len(c["drone_bands"])]
            e = float(self.env[min(band, nb_ - 1)])
            sp = c["drone_speed"] * (0.35 + 1.6 * e)
            if hunting:
                sp *= 0.55
            d[2] += sp * dt
            while d[2] >= 1:
                d[2] -= 1
                d[0] = d[1]
                opts = list(self.adj[d[0]])
                if not opts:
                    break
                others = {o[1] for o in self.drones if o is not d} | {o[0] for o in self.drones if o is not d}
                if hunting:
                    d[1] = max(opts, key=lambda b: hd[b] + random.random() * 2 - (1.5 if b in others else 0))
                elif random.random() < c["drone_wander"]:
                    d[1] = random.choice(opts)
                else:
                    td = self.bfs([self.drone_target(i, d, c, hero_cell, hd)])
                    d[1] = min(opts, key=lambda b: td[b] + random.random() * 0.4 + (2.5 if b in others else 0))
            dp = self.pos(d)
            if math.hypot(dp[0] - hp[0], dp[1] - hp[1]) < 0.55:
                if hunting:                                  # eaten: back to the middle
                    self.score += 200 * self.combo; self.combo *= 2
                    self.rings.append([dp[0], dp[1], 0.0, tuple(hex_rgb(c["drone_colors"][i % 4]))])
                    d[0] = d[1] = self.home; d[2] = 0.0; d[3] = 2.0
                elif self.grace <= 0:                        # caught: flash and start again
                    self.rings.append([hp[0], hp[1], 0.0, tuple(hex_rgb(c["hero_color"]))])
                    self.hero = [self.start, self.start, 0.0]
                    self.hero_path = []
                    self.trail = []
                    self.grace = c["grace_s"]
                    for j_, dd in enumerate(self.drones):
                        dd[0] = dd[1] = self.home; dd[2] = 0.0; dd[3] = 0.8 + j_ * 0.8
                    return "caught"
        return None

    # ---------- draw
    def draw(self, surf, cfg, energies, colors, dt, level, t):
        c = cfg["layers"]["maze"]
        W, H = surf.get_size()
        dt = min(dt, 1 / 20)
        key = (W, H, int(c["cols"]), self.maze_seed(c))
        if self.key != key:
            cols = int(c["cols"]) | 1
            hud = 0.07 if c["hud"] else 0.0
            rows = max(7, int(round(cols * (H * (0.9 - hud)) / (W * 0.92))))
            self.cols, self.rows = cols, rows
            self.level = 0
            self.new_level(c)
            self.key = key
        nb = len(energies)
        e = np.zeros(8, np.float32)
        e[:min(8, nb)] = energies[:8]
        rel = math.exp(-dt / 0.15)
        self.env = np.where(e > self.env, e, self.env * rel)
        self.kenv *= math.exp(-dt / max(0.03, c["beat_release"]))
        self.power = max(0.0, self.power - dt)
        self.shield = max(0.0, self.shield - dt)
        self.clock += dt
        res = self.step(c, dt, level)
        if res == "clear":
            self.level += 1
            self.rings.append([self.cols / 2 - 0.5, self.rows / 2 - 0.5, 0.0, (255, 255, 255)])
            self.new_level(c)

        # the whole game hops and pulses with the beat
        cols, rows = self.cols, self.rows
        hud = 0.07 * H if c["hud"] else 0.0
        cell = min(W * 0.92 / cols, (H * 0.9 - hud) / rows)
        k = self.kenv
        s = cell * (1 + c["jump"] * k)
        cx, cy = W / 2, H / 2 + hud / 2 - c["hop"] * k * cell

        def P(gx, gy):
            return (cx + (gx - (cols - 1) / 2) * s, cy + (gy - (rows - 1) / 2) * s)

        def mix(col, f):
            return tuple(int(max(0, min(255, v * f))) for v in col)

        # walls: a neon double line that blinks on the beat (every Nth beat flips to the second colour)
        flip = c["flip_every_beats"] and (self.beats // int(c["flip_every_beats"])) % 2 == 1
        wc = hex_rgb(c["wall_color2"] if flip else c["wall_color"])
        wb = c["wall_brightness"] * (0.75 + 0.25 * min(1.0, level * 1.5)) + c["blink"] * k
        lw = max(2, int(s * 0.12))
        segs = []
        adj = self.adj
        for y in range(rows):
            for x in range(cols):
                a = y * cols + x
                if x + 1 >= cols or (a + 1) not in adj[a]:
                    segs.append(((x + 0.5, y - 0.5), (x + 0.5, y + 0.5)))
                if y + 1 >= rows or (a + cols) not in adj[a]:
                    segs.append(((x - 0.5, y + 0.5), (x + 0.5, y + 0.5)))
                if x == 0:
                    segs.append(((x - 0.5, y - 0.5), (x - 0.5, y + 0.5)))
                if y == 0:
                    segs.append(((x - 0.5, y - 0.5), (x + 0.5, y - 0.5)))
        outer = mix(wc, 0.55 * wb)
        inner = mix(tuple(min(255, v + 90) for v in wc), wb)
        for (p0, p1) in segs:
            a_, b_ = P(*p0), P(*p1)
            safe_line(surf, outer, a_, b_, lw)
        for (p0, p1) in segs:
            a_, b_ = P(*p0), P(*p1)
            safe_line(surf, inner, a_, b_, max(1, lw // 3))
            pygame.draw.circle(surf, outer, (int(a_[0]), int(a_[1])), lw // 2)

        # pellets twinkle with the hats, power orbs pulse with the bass
        hats = float(self.env[min(6, nb - 1)]) if nb else level
        bass = float(self.env[min(2, nb - 1)]) if nb else level
        pc = hex_rgb(c["pellet_color"])
        pr = max(1, int(s * 0.07 * (1 + 0.4 * hats)))
        for a in self.pellets:
            x, y = P(a % cols, a // cols)
            pygame.draw.circle(surf, mix(pc, 0.7 + 0.5 * hats), (int(x), int(y)), pr)
        orb = max(2, int(s * (0.16 + 0.08 * bass + 0.06 * k)))
        if int(t * 4) % 2 == 0 or k > 0.3:
            for a in self.orbs:
                x, y = P(a % cols, a // cols)
                pygame.draw.circle(surf, pc, (int(x), int(y)), orb)

        # drones: spinning polygons with a glowing core, each sized by its band
        for i, d in enumerate(self.drones):
            band = c["drone_bands"][i % len(c["drone_bands"])]
            e_ = float(self.env[min(band, nb - 1)]) if nb else level
            gx, gy = self.pos(d)
            x, y = P(gx, gy)
            col = hex_rgb(c["drone_colors"][i % len(c["drone_colors"])])
            if self.power > 0:
                col = (200, 210, 255) if (self.power > 1.5 or int(t * 8) % 2) else (255, 255, 255)
                col = mix(col, 0.6)
            sides = 3 + i
            r = s * (0.32 + 0.1 * e_)
            rot = t * (1 + 4 * e_) * (1 if i % 2 else -1)
            pts = [(x + r * math.cos(rot + j * 2 * math.pi / sides), y + r * math.sin(rot + j * 2 * math.pi / sides))
                   for j in range(sides)]
            pygame.draw.polygon(surf, col, pts, max(2, int(s * 0.07)))
            pygame.draw.circle(surf, mix(col, 0.8 + 0.6 * e_), (int(x), int(y)), max(2, int(s * (0.08 + 0.08 * e_))))

        # hero: a spinning four-point spark with a fading trail
        hc = hex_rgb(c["hero_color"])
        for j, (gx, gy) in enumerate(self.trail[:-1]):
            f = (j + 1) / len(self.trail)
            x, y = P(gx, gy)
            pygame.draw.circle(surf, mix(hc, 0.5 * f), (int(x), int(y)), max(1, int(s * 0.12 * f)))
        if self.trail and not (getattr(self, "grace", 0) > 0 and int(t * 12) % 2):
            gx, gy = self.trail[-1]
            x, y = P(gx, gy)
            R = s * (0.42 + 0.18 * k)
            r_ = R * 0.32
            rot = t * 3
            pts = []
            for j in range(8):
                rr = R if j % 2 == 0 else r_
                a_ = rot + j * math.pi / 4
                pts.append((x + rr * math.cos(a_), y + rr * math.sin(a_)))
            pygame.draw.polygon(surf, hc, pts)
            pygame.draw.circle(surf, (255, 255, 255), (int(x), int(y)), max(2, int(s * 0.1)))
            if self.shield > 0:
                # a spinning bubble of light; blinks when it is about to run out
                left = self.shield
                if left > 1.5 or int(t * 10) % 2 == 0:
                    sc_ = hex_rgb(c["shield_color"])
                    rad = s * (0.62 + 0.12 * k + 0.04 * math.sin(t * 9))
                    pygame.draw.circle(surf, mix(sc_, 0.35), (int(x), int(y)), int(rad), max(2, int(s * 0.1)))
                    for j in range(6):
                        a0 = t * 4 + j * math.pi / 3
                        p0 = (x + rad * math.cos(a0), y + rad * math.sin(a0))
                        p1 = (x + rad * math.cos(a0 + 0.6), y + rad * math.sin(a0 + 0.6))
                        safe_line(surf, sc_, p0, p1, max(2, int(s * 0.07)))

        # flashes: rings when the spark powers up, eats a drone, gets caught or clears the maze
        keep = []
        for rg in self.rings:
            rg[2] += dt
            if rg[2] < 0.6:
                x, y = P(rg[0], rg[1])
                f = 1 - rg[2] / 0.6
                pygame.draw.circle(surf, mix(rg[3], f), (int(x), int(y)), int(s * (0.4 + 3 * rg[2])), max(1, int(s * 0.08)))
                keep.append(rg)
        self.rings = keep

        if c["hud"]:
            if self.font is None or self.font[0] != int(hud * 0.6):
                self.font = (int(hud * 0.6), pygame.font.Font(None, max(10, int(hud * 0.6))))
            f = self.font[1]
            col = mix(hex_rgb(c["hud_color"]), 0.85 + 0.3 * k)
            txt = f.render(f"SCORE {self.score:06d}", True, col)
            surf.blit(txt, (int(W * 0.05), int(hud * 0.3 - c["hop"] * k * cell)))
            txt = f.render(f"LEVEL {self.level + 1}", True, col)
            surf.blit(txt, (int(W * 0.95 - txt.get_width()), int(hud * 0.3 - c["hop"] * k * cell)))
            if self.shield > 0 and (self.shield > 1.5 or int(t * 10) % 2 == 0):
                txt = f.render("SHIELD", True, hex_rgb(c["shield_color"]))
                surf.blit(txt, (int(W / 2 - txt.get_width() / 2), int(hud * 0.3 - c["hop"] * k * cell)))


# ------------------------------------------------ converge: Collatz threads flowing into one point
class Converge:
    """Every thread is the Collatz path of a number down to 1: from the bright point outwards, each
    step bends one way when the number is even and the other way when it is odd. All threads obey the
    same rule, so they bundle into a coral-like tree and swing together when the angles change (on
    each beat). Glowing dots run along the threads into the point, each colour group driven by one
    frequency band."""

    def __init__(self):
        self.key = None
        self.kicks = 0
        self.kenv = 0.0
        self.env = np.zeros(8, np.float32)
        self.ang = None          # current [even, odd, rotation]
        self.tgt = None
        self.sign = 1.0
        self.fit = None
        self.root_flash = 0.0

    def build(self, c):
        rng = np.random.default_rng(int(c["seed"]))
        P = int(c["paths"])
        maxn = max(P + 2, int(c["max_n"]))
        starts = rng.choice(np.arange(2, maxn + 1), size=P, replace=False)
        smax = int(c["max_steps"])
        ids, parent, paths = {1: 0}, [-1], []
        vals = [1]
        for n in starts:
            seq = []
            v = int(n)
            while v != 1:
                seq.append(v)
                v = v // 2 if v % 2 == 0 else 3 * v + 1
            seq = seq[::-1][:smax]                     # from 1 outwards
            prev = 0
            node_path = [0]
            for v in seq:
                if v not in ids:
                    ids[v] = len(vals)
                    vals.append(v)
                    parent.append(prev)
                prev = ids[v]
                node_path.append(prev)
            paths.append(node_path)
        N = len(vals)
        self.vals = np.array(vals, np.int64)
        self.parent = np.array(parent, np.int64)
        self.even = (self.vals % 2 == 0)
        depth = np.zeros(N, np.int64)
        for i in range(1, N):                          # parents are always created before children
            depth[i] = depth[self.parent[i]] + 1
        self.depth = depth
        order = np.argsort(depth, kind="stable")
        self.levels = [order[depth[order] == d] for d in range(1, depth.max() + 1)]
        L = max(len(p) for p in paths)
        self.plen = np.array([len(p) for p in paths], np.int64)
        self.pnodes = np.zeros((P, L), np.int64)
        for i, p in enumerate(paths):
            self.pnodes[i, :len(p)] = p
        # how many threads run through each node (the trunk gets brighter)
        cnt = np.bincount(self.pnodes[self.pnodes > 0].ravel(), minlength=N).astype(np.float32)
        cnt[0] = P
        self.count = cnt
        self.N, self.P = N, P
        # colour order: sort the threads by where their tips point, so neighbours get similar colours
        pos = self.layout(c["even_angle"], c["odd_angle"], 0.0)
        tip = pos[self.pnodes[np.arange(P), self.plen - 1]]
        rank = np.argsort(np.argsort(np.arctan2(tip[:, 1], tip[:, 0])))
        u_path = rank / max(1, P - 1)
        su = np.zeros(N, np.float32)
        m = np.arange(L)[None, :] < self.plen[:, None]
        np.add.at(su, self.pnodes[m], np.broadcast_to(u_path[:, None], (P, L))[m])
        self.u = np.where(cnt > 0, su / np.maximum(cnt, 1), 0.5).astype(np.float32)
        self.u[0] = 0.5
        self.path_u = u_path.astype(np.float32)
        # dots
        D = int(c["dots"])
        self.dp = rng.integers(0, P, D)
        self.ds = rng.random(D) * (self.plen[self.dp] - 1)
        self.key = (P, maxn, smax, int(c["seed"]), D)

    def layout(self, ea, oa, rot):
        """Node positions for the given even/odd bend angles (radians) and overall rotation."""
        N = self.N
        th = np.zeros(N, np.float64)
        pos = np.zeros((N, 2), np.float64)
        th[0] = math.pi / 2 + rot
        turn = np.where(self.even, ea, -oa)
        for lv in self.levels:
            p = self.parent[lv]
            th[lv] = th[p] + turn[lv]
            pos[lv, 0] = pos[p, 0] + np.cos(th[lv])
            pos[lv, 1] = pos[p, 1] + np.sin(th[lv])
        self.th = th
        return pos

    def kick(self, cfg):
        c = cfg["layers"]["converge"]
        self.kicks += 1
        self.kenv = 1.0
        if self.tgt is None:
            return
        every = int(c["change_every_kicks"])
        if every and self.kicks % every == 0:
            fl = int(c["flip_every_kicks"])
            if fl and (self.kicks // every) % fl == 0:
                self.sign = -self.sign                   # curl the other way: the whole tree unfurls and turns over
            var = float(c["variation"])
            r = random.uniform
            self.tgt = np.array([c["even_angle"] * r(1 - var, 1 + var) * self.sign,
                                 c["odd_angle"] * r(1 - var, 1 + var) * self.sign,
                                 r(-1, 1) * c["rotate"]], np.float64)

    @staticmethod
    def gradient(cols, u):
        cols = np.asarray(cols, np.float32)
        x = np.clip(u, 0, 1) * (len(cols) - 1)
        i = np.minimum(x.astype(np.int64), len(cols) - 2)
        f = (x - i)[:, None]
        return cols[i] * (1 - f) + cols[i + 1] * f

    def draw(self, surf, cfg, energies, colors, dt, level, t):
        c = cfg["layers"]["converge"]
        W, H = surf.get_size()
        key = (int(c["paths"]), max(int(c["paths"]) + 2, int(c["max_n"])), int(c["max_steps"]), int(c["seed"]), int(c["dots"]))
        if self.key != key:
            self.build(c)
        dt = min(dt, 1 / 20)
        nb = len(energies)
        e = np.zeros(8, np.float32)
        e[:min(8, nb)] = energies[:8]
        rel = math.exp(-dt / max(0.02, c["release"]))
        self.env = np.where(e > self.env, e, self.env * rel)
        self.kenv *= math.exp(-dt / 0.25)
        bass = float(self.env[min(1, nb - 1)]) if nb else level

        base = np.array([c["even_angle"], c["odd_angle"], 0.0], np.float64)
        if self.tgt is None:
            self.tgt = base.copy()
            self.ang = base.copy()
        k = 1 - math.exp(-dt / max(0.02, c["morph_s"]))
        self.ang += (self.tgt - self.ang) * k
        curl = 1 + c["bass_curl"] * bass
        pos = self.layout(self.ang[0] * curl, self.ang[1] * curl, self.ang[2])

        # the threads move with the music: a slow wave from the bass sways the whole bundle, and each
        # colour group vibrates like a plucked string with its own band (hats = fast, fine shimmer).
        # The point stays still, the tips move most.
        if c["sway"] or c["vibrate"]:
            if getattr(self, "_dmax", None) is None or len(self.depth) != len(pos):
                self._dmax = max(1, self.depth.max())
                self._grp = np.minimum((self.u * 7).astype(np.int64), 6)
            dn = self.depth / self._dmax
            amp = dn ** 1.3
            nbands = max(1, min(7, nb))
            eb = self.env[np.minimum(self._grp, nbands - 1)]
            hz = 6 + 4 * self._grp                              # higher bands vibrate faster
            off = c["sway"] * (0.25 + 1.2 * bass + 0.8 * self.kenv) * np.sin(self.depth * 0.06 - t * 2.2) \
                + c["vibrate"] * eb ** 1.2 * np.sin(self.depth * 0.5 - t * hz + self._grp * 1.7)
            off = off * amp * 3.0
            pos = pos + np.stack([-np.sin(self.th), np.cos(self.th)], 1) * off[:, None]

        # fit the whole tree on screen (smoothly), the point stays where the tree puts it
        lo, hi = pos.min(0), pos.max(0)
        size = np.maximum(hi - lo, 1e-3)
        sc = c["fit"] * min(W / size[0], H / size[1])
        ctr = (lo + hi) / 2
        cur = np.array([sc, ctr[0], ctr[1]])
        if self.fit is None:
            self.fit = cur
        self.fit += (cur - self.fit) * (1 - math.exp(-dt / max(0.05, c["fit_s"])))
        # never let the tree spill off the screen, even while the view is still catching up
        m_ = 0.05 * min(W, H)
        self.fit[0] = min(self.fit[0], min((W - 2 * m_) / size[0], (H - 2 * m_) / size[1]))
        hx, hy = (W / 2 - m_) / self.fit[0], (H / 2 - m_) / self.fit[0]
        self.fit[1] = min(max(self.fit[1], hi[0] - hx), lo[0] + hx)
        self.fit[2] = min(max(self.fit[2], hi[1] - hy), lo[1] + hy)
        sc, cx, cy = self.fit
        sx = W / 2 + (pos[:, 0] - cx) * sc
        sy = H / 2 - (pos[:, 1] - cy) * sc

        cols = [hex_rgb(h) for h in c["colors"]] if c["colors"] else colors
        rgb_node = self.gradient(cols, self.u) / 255.0
        WH = W * H
        acc = np.zeros((3, WH), np.float32)
        norm = min(4.0, dt * 60) * (min(W, H) / 600)

        # threads: one line per node to its parent, brighter where many threads share it
        ch = np.arange(1, self.N)
        par = self.parent[ch]
        x0, y0, x1, y1 = sx[par], sy[par], sx[ch], sy[ch]
        seg = np.hypot(x1 - x0, y1 - y0)
        S = int(min(40, max(2, np.percentile(seg, 95) / 0.9)))
        a = (np.arange(S, dtype=np.float32) + 0.5) / S
        px = (x0[None] + (x1 - x0)[None] * a[:, None]).astype(np.int32).ravel()
        py = (y0[None] + (y1 - y0)[None] * a[:, None]).astype(np.int32).ravel()
        dens = np.maximum(seg, 0.5) / (0.9 * S)
        w = (np.sqrt(self.count[ch]) ** c["trunk"] / max(1.0, math.sqrt(self.P) ** c["trunk"]) * 2 + 0.45) * dens
        w = w * c["line_brightness"] * (0.6 + 0.4 * min(1.0, level * 1.5) + 0.5 * self.kenv) * norm
        W_ = np.broadcast_to(w, (S, len(ch))).ravel()
        ok = (px >= 0) & (px < W) & (py >= 0) & (py < H)
        idx = py[ok].astype(np.int64) * W + px[ok]
        Wk = W_[ok]
        cc = np.broadcast_to(rgb_node[ch][None], (S, len(ch), 3)).reshape(-1, 3)[ok]
        for j in range(3):
            acc[j] += np.bincount(idx, weights=Wk * cc[:, j], minlength=WH)

        # dots flowing along the threads into the point; each colour group listens to one band
        band = np.minimum((self.path_u[self.dp] * 7).astype(np.int64), 6)
        nbands = max(1, min(7, nb))
        en = self.env[np.minimum(band, nbands - 1)]
        speed = c["dot_speed"] + c["dot_boost"] * en ** 1.5 + c["kick_boost"] * self.kenv ** 2
        self.ds -= speed * dt
        done = self.ds <= 0
        if done.any():
            self.root_flash = min(3.0, self.root_flash + done.sum() * 0.02)
            nd = int(done.sum())
            self.dp[done] = np.random.randint(0, self.P, nd)
            self.ds[done] = (self.plen[self.dp[done]] - 1) * np.random.uniform(0.6, 1.0, nd)
        i0 = np.floor(self.ds).astype(np.int64)
        fr = (self.ds - i0)[:, None]
        n0 = self.pnodes[self.dp, i0]
        n1 = self.pnodes[self.dp, np.minimum(i0 + 1, self.plen[self.dp] - 1)]
        dx = sx[n0] * (1 - fr[:, 0]) + sx[n1] * fr[:, 0]
        dy = sy[n0] * (1 - fr[:, 0]) + sy[n1] * fr[:, 0]
        dcol = self.gradient(cols, self.path_u[self.dp]) / 255.0 * 0.8 + 0.2
        db = c["dot_brightness"] * (0.5 + 1.5 * en + self.kenv) * norm * 4
        rad = max(1, int(round(c["dot_size"] * min(W, H) / 720)))
        offs = [(ox, oy, 1.0 / (1 + ox * ox + oy * oy)) for ox in range(-rad, rad + 1)
                for oy in range(-rad, rad + 1) if ox * ox + oy * oy <= rad * rad + 1]
        bx, by = dx.astype(np.int32), dy.astype(np.int32)
        PX = np.concatenate([bx + o[0] for o in offs])
        PY = np.concatenate([by + o[1] for o in offs])
        WB = np.concatenate([db * o[2] for o in offs])
        CB = np.concatenate([dcol] * len(offs))
        ok = (PX >= 0) & (PX < W) & (PY >= 0) & (PY < H)
        idx = PY[ok].astype(np.int64) * W + PX[ok]
        for j in range(3):
            acc[j] += np.bincount(idx, weights=WB[ok] * CB[ok, j], minlength=WH)

        # the point: a warm glow that flashes as dots arrive and on kicks
        self.root_flash *= math.exp(-dt / 0.15)
        g = c["root_glow"] * (0.6 + 0.8 * self.kenv + 0.4 * self.root_flash)
        r = max(2.0, c["root_size"] * min(W, H) / 100 * (1 + 0.5 * self.kenv))
        rx, ry = sx[0], sy[0]
        R = int(r * 3)
        gx, gy = np.meshgrid(np.arange(-R, R + 1), np.arange(-R, R + 1))
        gw = np.exp(-(gx * gx + gy * gy) / (2 * r * r)).ravel() * g * 3
        GX, GY = (gx.ravel() + int(rx)), (gy.ravel() + int(ry))
        ok = (GX >= 0) & (GX < W) & (GY >= 0) & (GY < H)
        idx = GY[ok].astype(np.int64) * W + GX[ok]
        rc = np.array(hex_rgb(c["root_color"]), np.float32) / 255.0
        for j in range(3):
            acc[j] += np.bincount(idx, weights=gw[ok] * rc[j], minlength=WH)

        lum = acc * np.float32(c["exposure"])
        m = lum.max(0)
        img = (255 * np.minimum(1, lum / (1 + m) * (1 + 0.25 * np.minimum(m, 2)))).astype(np.uint8)   # keeps the colours
        frame = pygame.image.frombuffer(np.ascontiguousarray(img.T.reshape(H, W, 3)).tobytes(), (W, H), "RGB")
        surf.blit(frame, (0, 0), special_flags=pygame.BLEND_RGB_MAX)


# ------------------------------------------------ tendrils: flow-field strands
TEN_FORMS = ["core", "shell", "ring", "line", "column", "cross", "spiral", "torus", "helix", "rose", "knot",
             "atom", "saturn", "cube", "star", "wave", "lissajous", "cone", "twin", "galaxy", "petals",
             "grid", "dna", "seed", "heart", "heart3d", "card"]


# ------------------------------------------------ playing cards drawn as points (for the strands)
CARD_RANKS = ["A", "2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K"]
CARD_SUITS = ["spade", "heart", "diamond", "club"]
CARD_W, CARD_H = 0.42, 0.6          # half width / half height


_SUITS = {}


def _suit_mask(suit):
    """A suit symbol as a grid mask, with its edge pixels (cached)."""
    if suit not in _SUITS:
        g = np.linspace(-1.2, 1.2, 241, dtype=np.float32)
        x, y = np.meshgrid(g, -g)
        if suit == "heart":
            hx, hy = x / 0.95, (y - 0.15) / 0.95
            inside = (hx * hx + hy * hy - 1) ** 3 - hx * hx * hy ** 3 < 0
        elif suit == "diamond":
            inside = np.abs(x) / 0.72 + np.abs(y) < 1.0
        elif suit == "spade":
            hx, hy = x / 0.9, -(y - 0.25) / 0.9               # an upside-down heart...
            body = (hx * hx + hy * hy - 1) ** 3 - hx * hx * hy ** 3 < 0
            stem = (y < -0.35) & (y > -1.0) & (np.abs(x) < 0.08 + (-0.35 - y) * 0.45)
            inside = body | stem                               # ...on a little stem
        else:                                                  # club: three balls and a stem
            r = 0.4
            inside = ((x ** 2 + (y - 0.48) ** 2 < r * r) | ((x + 0.43) ** 2 + (y + 0.05) ** 2 < r * r)
                      | ((x - 0.43) ** 2 + (y + 0.05) ** 2 < r * r)
                      | ((y < 0.1) & (y > -1.0) & (np.abs(x) < 0.07 + np.clip(-0.35 - y, 0, None) * 0.45)))
        er = inside.copy()
        for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1), (2, 0), (-2, 0), (0, 2), (0, -2)):
            er &= np.roll(np.roll(inside, dy, 0), dx, 1)
        edge = inside & ~er
        _SUITS[suit] = (np.stack([x[inside], y[inside]], 1), np.stack([x[edge], y[edge]], 1))
    return _SUITS[suit]


def _suit_points(suit, m, rng):
    """m points drawing a suit symbol (box about -1..1): most on its edge, so the silhouette reads, the
    rest filling it."""
    fill, edge = _suit_mask(suit)
    me = int(m * 0.6)
    P = np.concatenate([edge[rng.integers(0, len(edge), me)], fill[rng.integers(0, len(fill), m - me)]])
    return (P + rng.normal(0, 0.012, P.shape)).astype(np.float32)


_GLYPHS = {}


def _glyph_points(text, m, rng):
    """m points filling the shape of a rank (A, 2 ... 10, J, Q, K), height about -1..1."""
    if text not in _GLYPHS:
        if not pygame.font.get_init():
            pygame.font.init()
        f = pygame.font.Font(None, 220)
        f.set_bold(True)
        s = f.render(text, True, (255, 255, 255), (0, 0, 0))     # solid background: shape in the colour channel
        a = pygame.surfarray.array3d(s)[..., 0].T
        ys, xs = np.nonzero(a > 128)
        x0, x1, y0, y1 = xs.min(), xs.max(), ys.min(), ys.max()
        h = max(1, y1 - y0)
        P = np.stack([(xs - (x0 + x1) / 2) / h * 2, -(ys - (y0 + y1) / 2) / h * 2], 1).astype(np.float32)
        _GLYPHS[text] = P
    P = _GLYPHS[text]
    return P[rng.integers(0, len(P), m)] + rng.normal(0, 0.01, (m, 2)).astype(np.float32)


def _pips(rank):
    """Where the suit symbols go on a card (x, y, size), like a real deck."""
    L, R, C = -0.17, 0.17, 0.0
    T, M2, M, B2, B = 0.36, 0.12, 0.0, -0.12, -0.36
    lay = {
        "A": [(C, M, 0.3)],
        "2": [(C, T, .1), (C, B, .1)],
        "3": [(C, T, .1), (C, M, .1), (C, B, .1)],
        "4": [(L, T, .1), (R, T, .1), (L, B, .1), (R, B, .1)],
        "5": [(L, T, .1), (R, T, .1), (C, M, .1), (L, B, .1), (R, B, .1)],
        "6": [(L, T, .1), (R, T, .1), (L, M, .1), (R, M, .1), (L, B, .1), (R, B, .1)],
        "7": [(L, T, .1), (R, T, .1), (C, 0.18, .1), (L, M, .1), (R, M, .1), (L, B, .1), (R, B, .1)],
        "8": [(L, T, .1), (R, T, .1), (C, 0.18, .1), (L, M, .1), (R, M, .1), (C, -0.18, .1), (L, B, .1), (R, B, .1)],
        "9": [(L, T, .09), (R, T, .09), (L, M2, .09), (R, M2, .09), (C, M, .09), (L, B2, .09), (R, B2, .09),
              (L, B, .09), (R, B, .09)],
        "10": [(L, T, .09), (R, T, .09), (C, 0.24, .09), (L, M2, .09), (R, M2, .09), (L, B2, .09), (R, B2, .09),
               (C, -0.24, .09), (L, B, .09), (R, B, .09)],
    }
    return lay.get(rank, [])


def card_points(rank, suit, n, rng, fill=0.0):
    """n points drawing a playing card: its rounded outline, the pips (or a big letter for J, Q, K)
    and the corner marks. Returned grouped (outline, middle, corners) so a card can morph into the next."""
    W, H = CARD_W, CARD_H
    n_fill = int(n * fill)                      # dots spread over the whole card face, so it looks full
    n = n - n_fill
    n_out = int(n * 0.16)                       # outline
    n_cor = int(n * 0.2)                        # corner marks
    n_mid = n - n_out - n_cor                   # pips / letter: most of the dots
    if rank == "A":                             # one big pip: fewer dots, or it burns out to a blob
        extra = int(n_mid * 0.45)
        n_mid -= extra
        n_out += extra
    # rounded outline
    r = 0.06
    per = 4 * (W - r) + 4 * (H - r) + 2 * math.pi * r
    s_ = np.sort(rng.uniform(0, per, n_out))
    pts = []
    for v in s_:
        segs = [(2 * (W - r), lambda u: (-W + r + u, H)), (math.pi * r / 2, lambda u: (W - r + r * math.sin(u / r), H - r + r * math.cos(u / r))),
                (2 * (H - r), lambda u: (W, H - r - u)), (math.pi * r / 2, lambda u: (W - r + r * math.cos(u / r), -H + r - r * math.sin(u / r))),
                (2 * (W - r), lambda u: (W - r - u, -H)), (math.pi * r / 2, lambda u: (-W + r - r * math.sin(u / r), -H + r - r * math.cos(u / r))),
                (2 * (H - r), lambda u: (-W, -H + r + u)), (math.pi * r / 2, lambda u: (-W + r - r * math.cos(u / r), H - r + r * math.sin(u / r)))]
        for L_, fn in segs:
            if v <= L_:
                pts.append(fn(v)); break
            v -= L_
        else:
            pts.append((-W + r, H))
    outline = np.array(pts, np.float32)
    # middle: pips, or a big letter in a frame for the face cards
    lay = _pips(rank)
    if lay:
        each = max(1, n_mid // len(lay))
        mids = []
        for i, (x, y, sz) in enumerate(lay):
            m = each if i < len(lay) - 1 else n_mid - each * (len(lay) - 1)
            p = _suit_points(suit, m, rng) * sz
            if y < 0:
                p = -p                                     # the lower half is upside down, like a real card
            mids.append(p + np.array([x, y], np.float32))
        middle = np.concatenate(mids)
    else:
        m_frame = n_mid // 3
        t = rng.uniform(0, 1, m_frame)
        fw, fh = W * 0.62, H * 0.7
        side = rng.integers(0, 4, m_frame)
        fx = np.where(side == 0, -fw + 2 * fw * t, np.where(side == 1, fw, np.where(side == 2, fw - 2 * fw * t, -fw)))
        fy = np.where(side == 0, fh, np.where(side == 1, fh - 2 * fh * t, np.where(side == 2, -fh, -fh + 2 * fh * t)))
        frame = np.stack([fx, fy], 1).astype(np.float32)
        m_let = n_mid - m_frame - 2 * (n_mid // 8)
        letter = _glyph_points(rank, m_let, rng) * 0.2
        s1 = _suit_points(suit, n_mid // 8, rng) * 0.06 + np.array([-fw + 0.08, fh - 0.08], np.float32)
        s2 = -(_suit_points(suit, n_mid // 8, rng) * 0.06) + np.array([fw - 0.08, -fh + 0.08], np.float32)
        middle = np.concatenate([frame, letter, s1, s2])
    # corners: rank and a small suit, top left and (upside down) bottom right
    q = n_cor // 4
    ix, iy = -W + 0.095, H - 0.105
    rk = _glyph_points(rank, q, rng) * 0.07 * np.array([0.75 if rank == "10" else 1, 1], np.float32) + np.array([ix, iy], np.float32)
    st = _suit_points(suit, q, rng) * 0.045 + np.array([ix, iy - 0.13], np.float32)
    top = np.concatenate([rk, st])
    rest = n_cor - 2 * len(top)
    corners = np.concatenate([top, -top, top[:rest] if rest > 0 else top[:0]])
    P2 = np.concatenate([outline, middle, corners])[:n]
    if len(P2) < n:
        P2 = np.concatenate([P2, P2[rng.integers(0, len(P2), n - len(P2))]])
    if n_fill:
        face = rng.uniform([-W * 0.96, -H * 0.97], [W * 0.96, H * 0.97], (n_fill, 2)).astype(np.float32)
        P2 = np.concatenate([P2, face])
        n = len(P2)
    P = np.zeros((n, 3), np.float32)
    P[:, 0], P[:, 1] = P2[:, 0], P2[:, 1]
    P[:, 2] = rng.normal(0, 0.008, n)
    return P


class Tendrils:
    """Long thin strands traced through a swirling 3D flow field, growing out of a seed shape.
    Their length follows the music (hits shoot them out, quiet pulls them back), the mids twist
    them, every kick picks a new seed shape and angle, and the brightness is gated by the hits."""

    def __init__(self):
        self.form = "core"
        self.kicks = 0
        self.t = 0.0
        self.yaw = 0.0
        self.pitch_off = 0.0
        self.rot = np.eye(3, dtype=np.float32)
        self.env = np.zeros(4, np.float32)
        self.kenv = 0.0
        self.reach = 0.3
        self.n = 0
        self.last_dots = None      # screen positions of the dots in the previous frame
        self.bridge_from = None    # dots of the previous shape, joined to the new one after a kick
        self.bridge = 0.0

    def reset(self, n):
        rng = np.random.default_rng(11)
        self.n = n
        self.u = rng.random((n, 3)).astype(np.float32)
        d = rng.normal(size=(n, 3)).astype(np.float32)
        self.dir = d / (np.linalg.norm(d, axis=1, keepdims=True) + 1e-6)
        self.len = (0.35 + 0.65 * rng.random(n) ** 0.7).astype(np.float32)     # each strand its own length
        self.bias = rng.normal(size=(n, 3)).astype(np.float32) * 0.6

    def roll(self):
        """New random proportions for the current shape, so a shape never looks quite the same twice."""
        r = random.random
        self.p = {"a": r(), "b": r(), "c": r(), "k": random.randint(2, 7), "m": random.randint(1, 4),
                  "q": random.choice([(2, 3), (3, 2), (2, 5), (3, 4), (3, 5), (1, 2), (5, 4)])}

    def seeds(self, c):
        u1, u2, u3 = self.u[:, 0], self.u[:, 1], self.u[:, 2]
        tau = 2 * np.pi
        r0 = c["core"]
        f = self.form
        p = getattr(self, "p", None) or {"a": 0.5, "b": 0.5, "c": 0.5, "k": 3, "m": 2, "q": (2, 3)}
        A, B, C, K, M = p["a"], p["b"], p["c"], p["k"], p["m"]
        z = np.zeros_like(u1)

        def st(x, y, w):
            return np.stack([x, y, w], 1).astype(np.float32)

        if f == "shell":
            return self.dir * (0.3 + 0.3 * A)
        if f == "ring":
            a = tau * u1
            R = 0.3 + 0.25 * A
            return st(np.cos(a) * R, (u2 - 0.5) * 0.03, np.sin(a) * R * (0.6 + 0.4 * B))
        if f == "line":
            return st((u1 * 2 - 1) * (0.5 + 0.4 * A), (u2 - 0.5) * 0.04, (u3 - 0.5) * 0.04)
        if f == "column":
            a = tau * u1
            R = 0.12 + 0.2 * A
            return st(np.cos(a) * R, (u2 - 0.5) * (0.6 + 0.6 * B), np.sin(a) * R)
        if f == "cross":
            k = (u3 * 3).astype(int)
            v = (u1 * 2 - 1) * 0.7
            return np.where(k[:, None] == 0, st(v, z, z), np.where(k[:, None] == 1, st(z, v, z), st(z, z, v)))
        if f == "spiral":
            r = u1 * 0.55
            a = tau * u2 * 0 + r * (8 + 14 * A) + tau * (u2 * M).astype(int) / M
            return st(np.cos(a) * r, (u3 - 0.5) * 0.05, np.sin(a) * r)
        if f == "torus":
            a, b = tau * u1, tau * u2
            R, r = 0.32 + 0.12 * A, 0.08 + 0.12 * B
            return st((R + r * np.cos(b)) * np.cos(a), r * np.sin(b), (R + r * np.cos(b)) * np.sin(a))
        if f == "helix":
            t = u1 * 2 - 1
            a = t * tau * (1 + 2 * A) + np.pi * (u2 < 0.5)
            R = 0.15 + 0.15 * B
            return st(np.cos(a) * R, t * 0.6, np.sin(a) * R)
        if f == "rose":
            a = tau * u1
            r = 0.5 * np.abs(np.cos(K * a / 2 if K % 2 == 0 else K * a))
            return st(np.cos(a) * r, (u2 - 0.5) * 0.04, np.sin(a) * r)
        if f == "knot":
            pq = p["q"]
            a = tau * u1 * pq[0] if pq[0] > 1 else tau * u1
            pp, qq = pq
            t = tau * u1
            r = 0.28 + 0.12 * np.cos(qq * t)
            return st(r * np.cos(pp * t), 0.12 * np.sin(qq * t), r * np.sin(pp * t))
        if f == "atom":
            k = (u2 * 3).astype(int)
            a = tau * u1
            ring = st(np.cos(a) * 0.45, z, np.sin(a) * 0.18)
            out = ring.copy()
            for i, ang in enumerate((0.0, tau / 3, 2 * tau / 3)):
                ca, sa = math.cos(ang + A), math.sin(ang + A)
                rot = st(ring[:, 0] * ca - ring[:, 1] * sa, ring[:, 0] * sa + ring[:, 1] * ca, ring[:, 2])
                rot = st(rot[:, 0], rot[:, 1] * math.cos(ang) - rot[:, 2] * math.sin(ang),
                         rot[:, 1] * math.sin(ang) + rot[:, 2] * math.cos(ang))
                out = np.where((k == i)[:, None], rot, out)
            return np.where((u3 < 0.15)[:, None], self.dir * 0.06, out)
        if f == "saturn":
            a = tau * u1
            R = 0.35 + 0.15 * A
            ring = st(np.cos(a) * R, (u2 - 0.5) * 0.02, np.sin(a) * R)
            return np.where((u3 < 0.4)[:, None], self.dir * (0.12 + 0.08 * B), ring)
        if f == "cube":
            # points on the 12 edges of a cube
            e = (u2 * 12).astype(int)
            t = u1 * 2 - 1
            s1 = np.where(e % 2 == 0, -1.0, 1.0)
            s2 = np.where((e // 2) % 2 == 0, -1.0, 1.0)
            ax = e // 4
            h = 0.3 + 0.1 * A
            x = np.where(ax == 0, t, s1) * h
            y = np.where(ax == 1, t, np.where(ax == 0, s1, s2)) * h
            w = np.where(ax == 2, t, s2) * h
            return st(x, y, w)
        if f == "star":
            # spikes from the middle out to K+2 points spread over a sphere
            n_sp = K + 2
            g = np.arange(n_sp)
            phi = np.arccos(1 - 2 * (g + 0.5) / n_sp)
            th = np.pi * (1 + 5 ** 0.5) * g + A * tau
            tips = np.stack([np.sin(phi) * np.cos(th), np.cos(phi), np.sin(phi) * np.sin(th)], 1)
            pick = (u2 * n_sp).astype(int)
            return (tips[pick] * (u1 ** 0.7 * (0.45 + 0.15 * B))[:, None]).astype(np.float32)
        if f == "wave":
            x = u1 * 2 - 1
            w = u2 * 2 - 1
            y = 0.15 * np.sin(x * (2 + 4 * A) * np.pi + B * tau) * np.cos(w * (1 + 3 * C) * np.pi)
            return st(x * 0.55, y, w * 0.55)
        if f == "lissajous":
            t = tau * u1
            pq = p["q"]
            return st(0.45 * np.sin(pq[0] * t + A * tau), 0.45 * np.sin(pq[1] * t), 0.2 * np.cos((pq[0] + pq[1]) * t))
        if f == "cone":
            h = u1
            a = tau * u2
            r = h * (0.25 + 0.2 * A)
            return st(np.cos(a) * r, (h - 0.5) * 0.9, np.sin(a) * r)
        if f == "twin":
            a = tau * u1
            R = 0.22 + 0.1 * A
            side = np.where(u2 < 0.5, -1.0, 1.0)
            return st(np.cos(a) * R + side * (0.2 + 0.15 * B), np.sin(a) * R * (u3 < 2), (u3 - 0.5) * 0.03)
        if f == "galaxy":
            arms = M + 1
            r = u1 ** 0.8 * 0.6
            a = tau * (u2 * arms).astype(int) / arms + r * (5 + 6 * A) + (u3 - 0.5) * 0.4
            return st(np.cos(a) * r, (u3 - 0.5) * 0.04 * (1 - r), np.sin(a) * r)
        if f == "petals":
            # K petal loops arranged around the centre in 3D
            k = (u2 * K).astype(int)
            a = tau * u1
            ang = tau * k / K
            px_ = 0.18 * (1 - np.cos(a))
            py_ = 0.12 * np.sin(a)
            return st(px_ * np.cos(ang) - py_ * np.sin(ang) * 0.3, py_ * (0.5 + B), px_ * np.sin(ang) + py_ * np.cos(ang) * 0.3)
        if f == "grid":
            g = 3 + (K % 3)
            gx = ((u1 * g).astype(int) + 0.5) / g * 2 - 1
            gz = ((u2 * g).astype(int) + 0.5) / g * 2 - 1
            return st(gx * 0.5, (u3 - 0.5) * 0.04, gz * 0.5)
        if f == "dna":
            t = u1 * 2 - 1
            a = t * tau * (1.5 + A)
            rung = u2 < 0.3
            s = np.where(rung, u3 * 2 - 1, np.where(u2 < 0.65, 1.0, -1.0))
            return st(np.cos(a) * 0.18 * s, t * 0.65, np.sin(a) * 0.18 * s)
        if f == "card":
            return self.card_now(c)
        if f == "heart":
            # a puffy heart: most strands start on the outline, the rest on smaller hearts inside
            # that bulge out to the front and back, so it shows its volume when it swings
            t = tau * u1
            hx = 16 * np.sin(t) ** 3
            hy = 13 * np.cos(t) - 5 * np.cos(2 * t) - 2 * np.cos(3 * t) - np.cos(4 * t)
            sc = np.where(u2 < 0.6, 1.0, 0.2 + 0.75 * u3)
            side = np.where(u3 * 1000 % 1 < 0.5, -1.0, 1.0)
            hz = side * 0.16 * np.sqrt(np.maximum(0.0, 1 - sc * sc))
            k = 0.55 / 17
            return st(hx * k * sc, (hy + 2.5) * k * sc, hz)
        if f == "heart3d":
            # a solid 3D heart: 65% of the strands start on its surface, the rest from inside it
            surf_, vol_ = self._heart(len(u1))
            return np.where((u2 < 0.65)[:, None], surf_, vol_)
        if f == "seed":
            # sunflower / phyllotaxis disc
            i = u1
            a = i * len(u1) * 2.39996
            r = np.sqrt(i) * (0.4 + 0.15 * A)
            return st(np.cos(a) * r, (r ** 2) * (B - 0.5) * 0.8, np.sin(a) * r)
        return self.dir * ((r0 * (0.6 + 0.8 * A)) * u1 ** 0.5)[:, None]  # core: a dense knot in the middle

    def new_card(self, c):
        """Deal a random card (never the same twice in a row); the dots glide from the old card to it."""
        rng = np.random.default_rng()
        while True:
            card = (random.choice(CARD_RANKS), random.choice(CARD_SUITS))
            if card != getattr(self, "card", None):
                break
        old = self.card_now(c) if getattr(self, "card_pts", None) is not None else None
        self.card = card
        self.card_pts = card_points(card[0], card[1], self.n, rng, float(c["card_fill"]))
        # the dots spread over the card face are dimmer, so the outline, pips and marks stay clear
        self.card_w = np.full(self.n, float(c["card_symbol_brightness"]), np.float32)
        nf = int(self.n * float(c["card_fill"]))
        if nf:
            self.card_w[-nf:] = float(c["card_fill_brightness"])
        self.card_from = old if old is not None and len(old) == self.n else self.card_pts.copy()
        self.card_m = 0.0 if old is not None else 1.0
        if c["card_transition"] == "fade":
            # fade: the new card is in place at once and fades in; the old one fades out behind it
            self.card_m = 1.0
            self.card_fade = 0.0 if old is not None else 1.0

    def card_now(self, c):
        if getattr(self, "card_pts", None) is None or len(self.card_pts) != self.n:
            self.card_pts = None
            self.new_card(c)
        m = getattr(self, "card_m", 1.0)
        if m >= 1:
            return self.card_pts
        e = m * m * (3 - 2 * m)                             # smooth in and out
        P = self.card_from * (1 - e) + self.card_pts * e
        P = P.copy()
        P[:, 2] += np.sin(e * math.pi) * 0.12 * np.cos(P[:, 0] * 7)   # a little ripple mid-way
        return P

    def kick(self, cfg):
        c = cfg["layers"]["tendrils"]
        self.kicks += 1
        self.kenv = 1.0
        self.kick_t = getattr(self, "now", 0.0)
        every = int(c["change_every_kicks"])
        forms = [f for f in c["formations"] if f in TEN_FORMS] or ["core"]
        if every and self.kicks % every == 0:
            if len(forms) > 1:
                # shuffle-bag: go through every shape once before any comes back
                bag = getattr(self, "bag", None)
                if not bag or set(bag) - set(forms):
                    bag = list(forms)
                    random.shuffle(bag)
                    if bag[-1] == self.form and len(bag) > 1:
                        bag[0], bag[-1] = bag[-1], bag[0]
                self.form = bag.pop()
                self.bag = bag
            self.roll()
            if self.form == "card":
                self.new_card(c)
            if c["bridge"] and self.last_dots is not None:
                self.bridge_from = self.last_dots.copy()
                self.bridge = 1.0
            if c["jump"]:
                q = np.random.normal(size=4)
                q /= np.linalg.norm(q)
                w, x, y, z = q
                self.rot = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]],
                                    np.float32)
                self.yaw += random.uniform(0.5, 2.0) * random.choice([-1, 1])
                self.pitch_off = random.uniform(-0.45, 0.45)
            self.t += random.uniform(3, 9)      # jump the flow pattern too: new strand shapes

    @staticmethod
    def _heart_radius(d):
        """Distance from the middle to the surface of the 3D heart along each direction d (bisection)."""
        lo = np.zeros(len(d), np.float32)
        hi = np.full(len(d), 2.0, np.float32)
        for _ in range(22):
            m = (lo + hi) / 2
            x, y, z = d[:, 0] * m, d[:, 1] * m, d[:, 2] * m
            # classic heart surface (z up, y = depth): (x² + 9/4 y² + z² − 1)³ − x²z³ − 9/80 y²z³ = 0
            f = (x * x + 2.25 * y * y + z * z - 1) ** 3 - x * x * z ** 3 - 0.1125 * y * y * z ** 3
            inside = f < 0
            lo = np.where(inside, m, lo)
            hi = np.where(inside, hi, m)
        return lo

    def _heart(self, n, seed=5):
        """n points on the surface and n points filling the volume of a 3D heart (cached)."""
        key = (n, seed)
        cache = getattr(self, "_heart_cache", {})
        if key not in cache:
            rng = np.random.default_rng(seed)
            d = rng.normal(size=(n, 3)).astype(np.float32)
            d /= np.linalg.norm(d, axis=1, keepdims=True) + 1e-6
            r = self._heart_radius(d)
            k = 0.42
            def to_scene(p):                       # heart z is up, y is depth -> our y up, z depth
                return np.stack([p[:, 0], p[:, 2] - 0.1, p[:, 1]], 1).astype(np.float32) * k
            surf_ = to_scene(d * r[:, None])
            # fill the volume evenly: random points in a box, keep the ones inside the heart
            vols = []
            while sum(len(v) for v in vols) < n:
                q = (rng.random((n * 3, 3)).astype(np.float32) * 2 - 1) * np.array([1.2, 0.75, 1.3], np.float32)
                x, y, z = q[:, 0], q[:, 1], q[:, 2]
                f = (x * x + 2.25 * y * y + z * z - 1) ** 3 - x * x * z ** 3 - 0.1125 * y * y * z ** 3
                vols.append(q[f < 0])
            vol_ = to_scene(np.concatenate(vols)[:n])
            cache[key] = (surf_, vol_)
            self._heart_cache = cache
        return cache[key]

    def _heart_outline(self, n):
        """n evenly spaced points along the heart's edge (its widest outline, front view)."""
        cache = getattr(self, "_outline_cache", {})
        if n not in cache:
            a = np.linspace(0, 2 * np.pi, 4000, endpoint=False).astype(np.float32)
            d = np.stack([np.cos(a), np.zeros_like(a), np.sin(a)], 1)
            r = self._heart_radius(d)
            p = d * r[:, None]
            seg = np.linalg.norm(np.roll(p, -1, 0) - p, axis=1)
            cum = np.concatenate([[0], np.cumsum(seg)])
            want = np.linspace(0, cum[-1], n, endpoint=False)
            idx = np.searchsorted(cum, want, side="right") - 1
            q = p[np.clip(idx, 0, len(p) - 1)]
            cache[n] = (np.stack([q[:, 0], q[:, 2] - 0.1, q[:, 1]], 1) * 0.42).astype(np.float32)
            self._outline_cache = cache
        return cache[n]

    @staticmethod
    def _lines(x0, y0, x1, y1, w, W, H):
        """Sample points along straight lines for splatting; returns pixel index + weight."""
        L = np.hypot(x1 - x0, y1 - y0)
        if len(L) == 0:
            return np.zeros(0, np.int64), np.zeros(0, np.float32)
        S = int(min(600, max(8, L.max() / 1.2)))
        a = (np.arange(S, dtype=np.float32) + 0.5) / S
        px = (x0[None] + (x1 - x0)[None] * a[:, None]).astype(np.int32).ravel()
        py = (y0[None] + (y1 - y0)[None] * a[:, None]).astype(np.int32).ravel()
        wt = np.broadcast_to(w * np.maximum(L, 1.0) / (1.2 * S), (S, len(L))).ravel()
        ok = (px >= 0) & (px < W) & (py >= 0) & (py < H)
        return py[ok].astype(np.int64) * W + px[ok], wt[ok]

    @staticmethod
    def _curl(p, s, tt):
        x, y, z = p[:, 0] * s, p[:, 1] * s, p[:, 2] * s
        return np.stack([-1.1 * np.sin(1.1 * y + 0.3 * tt) - np.cos(z + 0.6 * tt),
                         -1.3 * np.sin(1.3 * z - 0.5 * tt) - np.cos(x - 0.8 * tt),
                         -1.2 * np.sin(1.2 * x + 0.4 * tt) - np.cos(y + 0.7 * tt)], 1)

    def draw(self, surf, cfg, energies, colors, dt, level, t):
        c = cfg["layers"]["tendrils"]
        W, H = surf.get_size()
        n = int(c["count"])
        if self.n != n:
            self.reset(n)
        dt = min(dt, 1 / 20)
        nb = len(energies)
        bass = float(energies[min(1, nb - 1)]) if nb else level
        mid = float(np.mean(energies[2:5])) if nb > 4 else level
        high = float(energies[min(5, nb - 1)]) if nb else level
        rel = math.exp(-dt / max(0.02, c["release"]))
        now = np.array([bass, mid, high, level], np.float32)
        self.env = np.where(now > self.env, now, self.env * rel)
        self.kenv *= math.exp(-dt / max(0.03, c["gate_release"]))
        react = float(c["react"])
        # hits = kicks and bass punches (not the overall loudness, so it can fall back to dark)
        hit = min(1.0, max(self.kenv, self.env[0] * c["bass_gate"]))
        # strands reach out on hits and pull back in between (smoothly, so they don't flicker)
        rest = min(1.0, max(0.0, float(c["rest_reach"])))
        target = c["reach"] * (rest + (1.15 - rest) * min(1.0, react * hit))
        k = 1 - math.exp(-dt / (0.04 if target > self.reach else max(0.03, c["hold"])))
        self.reach += (target - self.reach) * k
        self.t += dt * c["speed"] * (0.4 + react * (1.5 * self.env[3] + 0.8 * self.env[2]))

        # --- trace every strand through the flow field
        steps = max(4, int(c["steps"]))
        forms = [f for f in c["formations"] if f in TEN_FORMS] or ["core"]
        if self.form not in forms:
            self.form = forms[0]
        if self.form == "card" and getattr(self, "card_m", 1.0) < 1:
            self.card_m = min(1.0, self.card_m + dt / max(0.01, c["card_morph_s"]))
        if self.form == "card" and getattr(self, "card_fade", 1.0) < 1:
            self.card_fade = min(1.0, self.card_fade + dt / max(0.01, c["card_fade_s"]))
        P = self.seeds(c)
        if self.form == "card" and c["card_flip"] and getattr(self, "card_m", 1.0) < 1:
            # the card turns over: the old one goes edge-on, the new one comes round from the other side
            m = self.card_m
            a = math.pi * (m if m < 0.5 else m - 1)
            ca, sa = math.cos(a), math.sin(a)
            P = np.stack([P[:, 0] * ca + P[:, 2] * sa, P[:, 1], -P[:, 0] * sa + P[:, 2] * ca], 1).astype(np.float32)
        if c["beat"]:
            P = P * (1 + c["beat"] * self.kenv ** 2)          # heartbeat: the shape thumps on each kick
        if c["jump"]:
            P = P @ self.rot.T
        s = float(c["flow_scale"])
        twist = c["twist"] * (0.3 + react * self.env[1])
        step = self.reach / steps * self.len
        pts = [P]
        for i in range(steps):
            rad = P / (np.linalg.norm(P, axis=1, keepdims=True) + 0.05)
            v = rad * c["radial"] + self._curl(P + self.bias * c["spread"], s, self.t) * c["curl"]
            v[:, 0] += -P[:, 2] * twist                            # swirl around the vertical axis
            v[:, 2] += P[:, 0] * twist
            v /= np.linalg.norm(v, axis=1, keepdims=True) + 1e-6
            P = P + v * step[:, None]
            pts.append(P)
        A = np.stack(pts)                                          # (steps+1, n, 3)

        # --- camera
        if c["swing"]:
            # swing left and right through `swing` degrees instead of turning all the way round
            bpm = getattr(self, "bpm", None)
            per = c["swing_bars"] * 4 * 60 / bpm if (c["swing_bars"] and bpm) else c["swing_s"]
            self.swing_ph = getattr(self, "swing_ph", 0.0) + dt / max(0.5, per)
            self.yaw = math.radians(c["swing"] / 2) * math.sin(2 * math.pi * self.swing_ph)
        else:
            self.yaw += c["orbit"] * 2 * math.pi * dt * (1 + 2 * react * self.env[1])
        pitch = c["tilt"] + self.pitch_off + 0.1 * math.sin(t * 0.13)
        cy_, sy_, cp, sp = math.cos(self.yaw), math.sin(self.yaw), math.cos(pitch), math.sin(pitch)
        R = (np.array([[1, 0, 0], [0, cp, -sp], [0, sp, cp]], np.float32) @
             np.array([[cy_, 0, sy_], [0, 1, 0], [-sy_, 0, cy_]], np.float32))
        Q = A.reshape(-1, 3) @ R.T
        dist = 3.0
        zc = np.maximum(Q[:, 2] + dist, 0.3)
        f = dist / zc
        scale = min(W, H) * 0.42 * c["size"]
        sx = (W / 2 + Q[:, 0] * f * scale).reshape(steps + 1, n)
        sy = (H / 2 - Q[:, 1] * f * scale).reshape(steps + 1, n)
        depth = np.clip(f * f, 0.3, 2.0).reshape(steps + 1, n)

        # --- brightness: bright at the root, fading to the tip; gated by the hits
        gate = float(c["gate"])
        vis = (1 - gate) + gate * hit ** 1.3
        norm = (min(W, H) / 600.0) * 0.5
        along = (1 - np.arange(steps, dtype=np.float32) / steps) ** c["fade"]          # per segment
        sub = max(1, int(c["smooth"]))
        a = (np.arange(1, sub + 1, dtype=np.float32) / sub)[:, None, None]
        x0, x1, y0, y1 = sx[:-1], sx[1:], sy[:-1], sy[1:]
        px = (x0[None] + (x1 - x0)[None] * a).astype(np.int32).ravel()
        py = (y0[None] + (y1 - y0)[None] * a).astype(np.int32).ravel()
        sw = getattr(self, "card_w", None) if self.form == "card" else None
        if sw is None or len(sw) != n:
            sw = np.ones(n, np.float32)                    # per-strand brightness (cards: dimmer face dots)
        elif getattr(self, "card_fade", 1.0) < 1:
            f_ = self.card_fade
            sw = sw * (f_ * f_ * (3 - 2 * f_))             # the new card fading in
        wt = np.broadcast_to((depth[1:] * along[:, None] * sw[None, :]) * (c["brightness"] * vis * norm / sub),
                             (sub, steps, n)).ravel()
        ok = (px >= 0) & (px < W) & (py >= 0) & (py < H)
        WH = W * H
        img = np.bincount(py[ok] * W + px[ok], weights=wt[ok], minlength=WH).astype(np.float32)
        # bright heads: the strand roots (and some tips) glow
        rad = max(1, int(c["head_size"] * min(W, H) / 720))
        sel = (np.arange(n) % max(1, int(c["head_every"]))) == 0
        hx = np.concatenate([sx[0, sel], sx[-1, sel][::3]]).astype(np.int32)
        hy = np.concatenate([sy[0, sel], sy[-1, sel][::3]]).astype(np.int32)
        hb = np.concatenate([depth[0, sel] * sw[sel], depth[-1, sel][::3] * 0.5 * sw[sel][::3]]) * (c["brightness"] * vis * 2.5 * norm)
        offs = [(ox, oy, 1.0 / (1 + ox * ox + oy * oy)) for ox in range(-rad, rad + 1) for oy in range(-rad, rad + 1)]
        PX = np.concatenate([hx + ox for ox, oy, w in offs])
        PY = np.concatenate([hy + oy for ox, oy, w in offs])
        WT = np.concatenate([hb * w for ox, oy, w in offs])
        ok = (PX >= 0) & (PX < W) & (PY >= 0) & (PY < H)
        img += np.bincount(PY[ok] * W + PX[ok], weights=WT[ok], minlength=WH).astype(np.float32)
        if c["fine_dots"] > 0:
            # a small, sharp dot at every strand root (all of them), so fine shapes like card symbols read
            fx = sx[0].astype(np.int32)
            fy = sy[0].astype(np.int32)
            fb = depth[0] * sw * (c["fine_dots"] * vis * norm * 2.0)
            PX = np.concatenate([fx, fx + 1, fx, fx + 1])
            PY = np.concatenate([fy, fy, fy + 1, fy + 1])
            WT = np.concatenate([fb, fb * 0.5, fb * 0.5, fb * 0.3])
            ok = (PX >= 0) & (PX < W) & (PY >= 0) & (PY < H)
            img += np.bincount(PY[ok] * W + PX[ok], weights=WT[ok], minlength=WH).astype(np.float32)

        # a cloud of dots filling the shape: a shockwave runs from the middle outwards on each kick,
        # and the dots sparkle with the hi-hats
        nd = int(c["dots"])
        if nd > 0:
            if self.form == "heart3d":
                hs, hv = self._heart(nd, seed=9)
                m = int(nd * c["dot_shell"])
                V = np.concatenate([hs[:m], hv[:nd - m]])            # a bright skin + a filled inside
            else:
                rng = np.random.default_rng(9)
                keep_u = self.u
                self.u = rng.random((len(self.u), 3)).astype(np.float32)
                V = self.seeds(c)[:nd] * (0.5 + 0.5 * rng.random((min(nd, len(self.u)), 1)).astype(np.float32))
                self.u = keep_u
            nd = len(V)
            if c["jump"]:
                V = V @ self.rot.T
            if c["beat"]:
                V = V * (1 + c["beat"] * self.kenv ** 2)
            rr = np.linalg.norm(V, axis=1)
            rr = rr / (rr.max() + 1e-6)
            Qd = V @ R.T
            fd = dist / np.maximum(Qd[:, 2] + dist, 0.3)
            vx = (W / 2 + Qd[:, 0] * fd * scale).astype(np.int32)
            vy = (H / 2 - Qd[:, 1] * fd * scale).astype(np.int32)
            ph = getattr(self, "_dot_ph", None)
            if ph is None or len(ph) != nd:
                rng = np.random.default_rng(4)
                ph = self._dot_ph = rng.random((2, nd)).astype(np.float32)
            since = t - getattr(self, "kick_t", -99.0)
            wave = np.exp(-((rr - since * c["ripple_speed"]) / 0.09) ** 2) * math.exp(-since / 0.6) * c["ripple"]
            tw = (0.5 + 0.5 * np.sin(t * (6 + 14 * ph[0]) + ph[1] * 6.28)) ** 6
            sparkle = c["sparkle"] * min(1.0, self.env[2] * 1.5) * tw
            bd = (c["dot_brightness"] * (0.3 + 0.7 * vis) + wave + sparkle) * np.clip(fd * fd, 0.3, 2.0) * norm * 2.0
            ok = (vx >= 1) & (vx < W - 1) & (vy >= 1) & (vy < H - 1)
            vx, vy, bd = vx[ok], vy[ok], bd[ok]
            base = vy * W + vx
            DI = np.concatenate([base, base + 1, base - 1, base + W, base - W])
            DW = np.concatenate([bd, bd * 0.35, bd * 0.35, bd * 0.35, bd * 0.35])
            img += np.bincount(DI, weights=DW, minlength=WH).astype(np.float32)

        # the heart's edge: a ring of bright, evenly spaced dots joined by a thin line
        no = int(c["outline"])
        if self.form == "heart3d" and no > 2:
            O = self._heart_outline(no)
            if c["jump"]:
                O = O @ self.rot.T
            if c["beat"]:
                O = O * (1 + c["beat"] * self.kenv ** 2)
            Qo = O @ R.T
            fo = dist / np.maximum(Qo[:, 2] + dist, 0.3)
            ox = W / 2 + Qo[:, 0] * fo * scale
            oy = H / 2 - Qo[:, 1] * fo * scale
            ob = c["outline_brightness"] * (0.5 + 0.5 * vis) * norm * 2.5
            orad = max(1, int(c["outline_size"] * min(W, H) / 720))
            offs = [(dx_, dy_, 1.0 / (1 + dx_ * dx_ + dy_ * dy_)) for dx_ in range(-orad, orad + 1)
                    for dy_ in range(-orad, orad + 1) if dx_ * dx_ + dy_ * dy_ <= orad * orad + 1]
            oxi, oyi = ox.astype(np.int32), oy.astype(np.int32)
            PX = np.concatenate([oxi + a_ for a_, b_, w_ in offs])
            PY = np.concatenate([oyi + b_ for a_, b_, w_ in offs])
            WT = np.concatenate([np.full(no, ob * w_, np.float32) for a_, b_, w_ in offs])
            ok = (PX >= 0) & (PX < W) & (PY >= 0) & (PY < H)
            img += np.bincount(PY[ok] * W + PX[ok], weights=WT[ok], minlength=WH).astype(np.float32)
            if c["outline_line"] > 0:
                a_, b_ = self._lines(ox, oy, np.roll(ox, -1), np.roll(oy, -1),
                                     np.full(no, c["outline_line"] * (0.5 + 0.5 * vis) * norm, np.float32), W, H)
                img += np.bincount(a_, weights=b_, minlength=WH).astype(np.float32)

        # threads between the dots: each dot joins its nearest neighbours (like a constellation),
        # and after a kick the old shape's dots stay joined to the new shape's dots for a moment
        dx, dy = sx[0, sel], sy[0, sel]
        dd = depth[0, sel]
        idx, wts = [], []
        k = int(c["links"])
        if k > 0 and len(dx) > 1:
            maxd = c["link_dist"] * min(W, H)
            D = np.hypot(dx[:, None] - dx[None], dy[:, None] - dy[None])
            np.fill_diagonal(D, np.inf)
            kk = min(k, len(dx) - 1)
            nn = np.argpartition(D, kk - 1, axis=1)[:, :kk] if kk < len(dx) - 1 else np.argsort(D, axis=1)[:, :kk]
            nn = np.take_along_axis(nn, np.argsort(np.take_along_axis(D, nn, 1), axis=1), 1)   # nearest first
            i = np.repeat(np.arange(len(dx)), nn.shape[1])
            j = nn.ravel()
            keep = (i < j) | (np.take_along_axis(nn, np.zeros((len(dx), 1), int), 1).ravel()[i] == j)
            d = D[i, j]
            keep &= d < maxd
            i, j, d = i[keep], j[keep], d[keep]
            ss_ = sw[sel]
            w = (1 - d / maxd) ** 1.5 * np.sqrt(dd[i] * dd[j] * ss_[i] * ss_[j]) * (c["link_brightness"] * (0.35 + 0.65 * vis) * norm)
            a, b = self._lines(dx[i], dy[i], dx[j], dy[j], w, W, H)
            idx.append(a); wts.append(b)
        self.bridge *= math.exp(-dt / max(0.05, c["bridge_s"]))
        if self.bridge > 0.02 and self.bridge_from is not None and len(self.bridge_from) == len(dx):
            m = np.arange(len(dx)) % max(1, int(c["bridge_every"])) == 0
            fx, fy = self.bridge_from[m, 0], self.bridge_from[m, 1]
            w = np.full(int(m.sum()), c["bridge_brightness"] * self.bridge ** 1.5 * norm, np.float32)
            a, b = self._lines(fx, fy, dx[m], dy[m], w, W, H)
            idx.append(a); wts.append(b)
        if idx:
            img += np.bincount(np.concatenate(idx), weights=np.concatenate(wts), minlength=WH).astype(np.float32)
        self.last_dots = np.stack([dx, dy], 1)

        lum = img * np.float32(c["exposure"])
        lum /= 1 + lum
        g = (lum * 255).astype(np.uint8).reshape(H, W)
        key = (tuple(colors[0]), tuple(colors[1 % len(colors)]))
        if getattr(self, "_pal_key", None) != key:
            ca, cb = np.array(key[0], float), np.array(key[1], float)
            pal = []
            for i in range(256):
                v = i / 255
                rgb = ca * (v / 0.75) if v < 0.75 else ca + (cb - ca) * ((v - 0.75) / 0.25)
                pal.append(tuple(int(max(0, min(255, x))) for x in rgb))
            self._pal, self._pal_key = pal, key
        light = pygame.image.frombuffer(g, (W, H), "P")
        light.set_palette(self._pal)
        surf.blit(light, (0, 0), special_flags=pygame.BLEND_RGB_MAX)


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
        self.filaments = Filaments()
        self.tendrils = Tendrils()
        self.converge = Converge()
        self.maze = Maze()
        self.balls = Balls()
        self.signal = Signal()
        self.ridges = Ridges()
        self.blackhole = BlackHole()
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
        v.update({k: val for k, val in self.scene().items()
                  if k not in ("name", "enabled") and k not in self.cfg["layers"]})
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
        # a scene can override layer settings, e.g.  filaments = { formations = ["bloom"] }
        over = {kk: val for kk, val in self.scene().items() if kk in cfg["layers"] and isinstance(val, dict)}
        if over:
            cfg = dict(cfg)
            cfg["layers"] = {**cfg["layers"], **{kk: {**cfg["layers"][kk], **val} for kk, val in over.items()}}
        self._cfg_eff = cfg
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
            if "filaments" in layers:
                self.filaments.kick(cfg)
            if "tendrils" in layers:
                self.tendrils.kick(cfg)
            if "converge" in layers:
                self.converge.kick(cfg)
            if "maze" in layers:
                self.maze.kick(cfg)
            if "balls" in layers:
                self.balls.kick(cfg)
            if "signal" in layers:
                self.signal.kick(cfg)
            if "ridges" in layers:
                self.ridges.kick(cfg)
            if "blackhole" in layers:
                self.blackhole.kick(cfg)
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
            # pygame's multiply rounds up, so the darkest pixels never reach black and leave a grey
            # haze; take a tiny bit off so faded trails really disappear
            blend_fill(self.canvas, (2, 2, 2), pygame.BLEND_RGB_SUB)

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
        if "filaments" in layers:
            self.filaments.draw(layer, cfg, energies, colors, dt, level, self.t)
        if "tendrils" in layers:
            self.tendrils.bpm = self.an.bpm(self.t)
            self.tendrils.now = self.t
            self.tendrils.draw(layer, cfg, energies, colors, dt, level, self.t)
        if "blackhole" in layers:
            self.blackhole.draw(layer, cfg, energies, dt, level, self.buf.latest(8192), self.buf.sr)
        if "ridges" in layers:
            self.ridges.draw(layer, cfg, self.buf.latest(8192), self.buf.sr, dt, level)
        if "signal" in layers:
            self.signal.draw(layer, cfg, self.buf.latest(16384), self.buf.sr, dt, level)
        if "balls" in layers:
            self.balls.draw(layer, cfg, energies, colors, dt, level, self.t)
        if "maze" in layers:
            self.maze.draw(layer, cfg, energies, colors, dt, level, self.t)
        if "converge" in layers:
            self.converge.draw(layer, cfg, energies, colors, dt, level, self.t)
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
