from __future__ import annotations

import argparse
import ctypes
import json
import math
import random
import shutil
import tempfile
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Optional
from urllib.error import URLError
from urllib.request import Request, urlopen

import cv2
import numpy as np

try:
    import winsound
except ImportError:  # pragma: no cover - non-Windows platforms
    winsound = None

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_FOOD_PATH = BASE_DIR / "images__1_-removebg-preview.png"
HIGH_SCORE_PATH = BASE_DIR / "high_score.json"
MODEL_PATH = BASE_DIR / "hand_landmarker.task"
HAND_MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/hand_landmarker/"
    "hand_landmarker/float16/1/hand_landmarker.task"
)
MIN_HAND_MODEL_BYTES = 7_000_000
WINDOW_NAME = "AI Virtual Snake Game"

HUD_TOP_H = 60
HUD_BOTTOM_H = 38
PLAY_PADDING = 22

# (label, (margin_x, margin_y), min_alpha, max_alpha)
SENSITIVITY_PRESETS: list[tuple[str, tuple[float, float], float, float]] = [
    ("LOW", (0.04, 0.05), 0.25, 0.65),
    ("MED", (0.10, 0.12), 0.35, 0.85),
    ("HIGH", (0.16, 0.18), 0.48, 0.96),
]

HAND_CONNECTIONS: tuple[tuple[int, int], ...] = (
    (0, 1), (1, 2), (2, 3), (3, 4),
    (0, 5), (5, 6), (6, 7), (7, 8),
    (5, 9), (9, 10), (10, 11), (11, 12),
    (9, 13), (13, 14), (14, 15), (15, 16),
    (13, 17), (17, 18), (18, 19), (19, 20),
    (0, 17),
)


# ---------------------------------------------------------------------------
# Characters / Skins, Levels, NPCs, and Missions
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class CharacterConfig:
    id: str
    name: str
    perk: str
    tail_bgr: tuple[int, int, int]
    head_bgr: tuple[int, int, int]
    outline_bgr: tuple[int, int, int]
    spine_bgr: tuple[int, int, int]
    accent_bgr: tuple[int, int, int]
    eat_bonus_radius: float = 0.0
    combo_bonus_sec: float = 0.0
    bonus_spark: bool = False


CHARACTERS: list[CharacterConfig] = [
    CharacterConfig(
        id="emerald",
        name="EMERALD",
        perk="Classic balanced feel",
        tail_bgr=(185, 165, 45),
        head_bgr=(95, 255, 180),
        outline_bgr=(20, 40, 26),
        spine_bgr=(165, 255, 205),
        accent_bgr=(120, 255, 175),
    ),
    CharacterConfig(
        id="sakura",
        name="SAKURA",
        perk="+15% snack pickup reach",
        tail_bgr=(185, 120, 245),
        head_bgr=(215, 190, 255),
        outline_bgr=(65, 28, 70),
        spine_bgr=(240, 225, 255),
        accent_bgr=(210, 165, 255),
        eat_bonus_radius=12.0,
    ),
    CharacterConfig(
        id="cyber",
        name="CYBER",
        perk="+0.8s combo window",
        tail_bgr=(230, 80, 150),
        head_bgr=(255, 235, 95),
        outline_bgr=(45, 20, 55),
        spine_bgr=(255, 250, 190),
        accent_bgr=(255, 225, 90),
        combo_bonus_sec=0.8,
    ),
    CharacterConfig(
        id="solar",
        name="SOLAR",
        perk="Dragon horns  |  extra sparks",
        tail_bgr=(45, 75, 235),
        head_bgr=(85, 215, 255),
        outline_bgr=(22, 22, 65),
        spine_bgr=(180, 245, 255),
        accent_bgr=(95, 205, 255),
        bonus_spark=True,
    ),
]


@dataclass(frozen=True)
class LevelConfig:
    index: int
    name: str
    tagline: str
    target_score: int
    points_per_food: int
    growth_per_food: float
    food_scale: float
    accent_bgr: tuple[int, int, int]


LEVELS: list[LevelConfig] = [
    LevelConfig(0, "CLASSIC", "Goal 10  |  1 slow NPC", 10, 1, 50.0, 1.00, (120, 255, 175)),
    LevelConfig(1, "TWIN GATES", "Goal 15  |  2 walls + 2 NPCs", 15, 1, 55.0, 0.96, (255, 210, 90)),
    LevelConfig(2, "PILLARS", "Goal 25  |  x2 pts + 3 NPCs", 25, 2, 60.0, 0.92, (255, 150, 215)),
    LevelConfig(3, "CROSS RUSH", "Goal 35  |  x3 pts + 4 NPCs", 35, 3, 66.0, 0.86, (95, 150, 255)),
]


@dataclass
class NPC:
    id: int
    kind: str  # "drone" or "rival"
    name: str
    x: float
    y: float
    vx: float
    vy: float
    radius: float
    color_bgr: tuple[int, int, int]


def build_level_obstacles(
    level_index: int,
    play_left: int,
    play_top: int,
    play_right: int,
    play_bottom: int,
) -> list[tuple[int, int, int, int]]:
    pw = max(1, play_right - play_left)
    ph = max(1, play_bottom - play_top)

    def _rect(nx1: float, ny1: float, nx2: float, ny2: float) -> tuple[int, int, int, int]:
        return (
            int(round(play_left + nx1 * pw)),
            int(round(play_top + ny1 * ph)),
            int(round(play_left + nx2 * pw)),
            int(round(play_top + ny2 * ph)),
        )

    idx = level_index % len(LEVELS)
    if idx == 0:
        return []
    if idx == 1:
        return [
            _rect(0.30, 0.20, 0.325, 0.56),
            _rect(0.675, 0.44, 0.70, 0.80),
        ]
    if idx == 2:
        return [
            _rect(0.22, 0.24, 0.29, 0.36),
            _rect(0.71, 0.24, 0.78, 0.36),
            _rect(0.22, 0.66, 0.29, 0.78),
            _rect(0.71, 0.66, 0.78, 0.78),
        ]
    return [
        _rect(0.488, 0.16, 0.512, 0.38),
        _rect(0.488, 0.62, 0.512, 0.84),
        _rect(0.24, 0.482, 0.40, 0.518),
        _rect(0.60, 0.482, 0.76, 0.518),
    ]


def build_level_npcs(
    level_index: int,
    play_left: int,
    play_top: int,
    play_right: int,
    play_bottom: int,
) -> list[NPC]:
    """Spawn predictable, fair patrolling/roaming NPCs for each level."""
    pw = max(1, play_right - play_left)
    ph = max(1, play_bottom - play_top)

    def _pt(nx: float, ny: float) -> tuple[float, float]:
        return play_left + nx * pw, play_top + ny * ph

    idx = level_index % len(LEVELS)
    if idx == 0:
        x, y = _pt(0.78, 0.50)
        return [NPC(0, "drone", "PATROL DRONE", x, y, -62.0, 28.0, 20.0, (70, 145, 255))]
    if idx == 1:
        x1, y1 = _pt(0.50, 0.30)
        x2, y2 = _pt(0.84, 0.65)
        return [
            NPC(0, "drone", "DRONE #1", x1, y1, 0.0, 78.0, 20.0, (70, 145, 255)),
            NPC(1, "drone", "DRONE #2", x2, y2, -74.0, 0.0, 20.0, (70, 125, 255)),
        ]
    if idx == 2:
        x1, y1 = _pt(0.50, 0.25)
        x2, y2 = _pt(0.50, 0.78)
        x3, y3 = _pt(0.84, 0.50)
        return [
            NPC(0, "drone", "DRONE #1", x1, y1, 95.0, 0.0, 20.0, (70, 145, 255)),
            NPC(1, "drone", "DRONE #2", x2, y2, -95.0, 0.0, 20.0, (70, 125, 255)),
            NPC(2, "rival", "RIVAL BUG", x3, y3, -78.0, 68.0, 22.0, (145, 70, 245)),
        ]
    # Level 4: 3 drones + 1 faster rival bug
    p0 = _pt(0.20, 0.26)
    p1 = _pt(0.80, 0.74)
    p2 = _pt(0.82, 0.24)
    p3 = _pt(0.20, 0.76)
    return [
        NPC(0, "drone", "DRONE #1", p0[0], p0[1], 112.0, 0.0, 19.0, (70, 145, 255)),
        NPC(1, "drone", "DRONE #2", p1[0], p1[1], -112.0, 0.0, 19.0, (70, 125, 255)),
        NPC(2, "drone", "DRONE #3", p2[0], p2[1], 0.0, 108.0, 19.0, (70, 110, 255)),
        NPC(3, "rival", "RIVAL BUG", p3[0], p3[1], 92.0, -86.0, 22.0, (145, 70, 245)),
    ]


@dataclass
class Mission:
    kind: str  # "eat", "combo", "special", "score", "length"
    title: str
    target: int
    reward: int
    progress: int = 0

    @property
    def done(self) -> bool:
        return self.progress >= self.target


def build_mission(step: int) -> Mission:
    cycle = step % 5
    tier = step // 5
    if cycle == 0:
        target = 3 + tier
        return Mission("eat", f"Eat {target} snacks", target, 3 + tier)
    if cycle == 1:
        target = min(4, 2 + tier)
        return Mission("combo", f"Hit x{target} combo", target, 4 + tier)
    if cycle == 2:
        target = 1 + (tier // 2)
        return Mission("special", f"Grab {target} Gold/Shield", target, 4 + tier * 2)
    if cycle == 3:
        target = 280 + tier * 90
        return Mission("length", f"Grow to {target} len", target, 4 + tier * 2)
    target = 8 + tier * 6
    return Mission("score", f"Score +{target} pts", target, 5 + tier * 2)


# ---------------------------------------------------------------------------
# Windows IME-safe physical key poller
# ---------------------------------------------------------------------------


class WindowsKeyPoller:
    """Edge-triggered key poller using GetAsyncKeyState so keys work even with Chinese IME."""

    VK_MAP: dict[str, int] = {
        "r": ord("R"),
        "n": ord("N"),
        "l": ord("L"),
        "c": ord("C"),
        "p": ord("P"),
        "s": ord("S"),
        "g": ord("G"),
        "m": ord("M"),
        "q": ord("Q"),
        "space": 0x20,
        "enter": 0x0D,
        "esc": 0x1B,
        "1": ord("1"),
        "2": ord("2"),
        "3": ord("3"),
        "4": ord("4"),
    }

    def __init__(self, window_title: str) -> None:
        self.window_title = window_title
        windll = getattr(ctypes, "windll", None)
        self._user32 = windll.user32 if windll is not None else None
        self._prev_down: dict[str, bool] = {k: False for k in self.VK_MAP}

    def _is_window_focused(self) -> bool:
        if self._user32 is None:
            return False
        hwnd = self._user32.GetForegroundWindow()
        if not hwnd:
            return False
        buf = ctypes.create_unicode_buffer(256)
        self._user32.GetWindowTextW(hwnd, buf, 256)
        return self.window_title in buf.value

    def poll(self) -> list[str]:
        if self._user32 is None:
            return []
        if not self._is_window_focused():
            for k in self._prev_down:
                self._prev_down[k] = False
            return []

        pressed: list[str] = []
        for name, vk in self.VK_MAP.items():
            is_down = bool(self._user32.GetAsyncKeyState(vk) & 0x8000)
            if is_down and not self._prev_down[name]:
                pressed.append(name)
            self._prev_down[name] = is_down
        return pressed


# ---------------------------------------------------------------------------
# Image & overlay helpers (Unicode-path safe on Windows)
# ---------------------------------------------------------------------------


def crop_to_alpha(img: np.ndarray, threshold: int = 10) -> np.ndarray:
    if img.ndim != 3 or img.shape[2] < 4:
        return img
    ys, xs = np.where(img[:, :, 3] > threshold)
    if len(xs) == 0 or len(ys) == 0:
        return img
    return img[ys.min() : ys.max() + 1, xs.min() : xs.max() + 1]


def resize_keep_aspect(img: np.ndarray, target_size: int) -> np.ndarray:
    h, w = img.shape[:2]
    if h == 0 or w == 0:
        return img
    scale = target_size / float(max(h, w))
    new_w = max(1, int(round(w * scale)))
    new_h = max(1, int(round(h * scale)))
    interp = cv2.INTER_AREA if scale < 1.0 else cv2.INTER_CUBIC
    return cv2.resize(img, (new_w, new_h), interpolation=interp)


def make_fallback_donut(size: int = 68) -> np.ndarray:
    img = np.zeros((size, size, 4), dtype=np.uint8)
    center = (size // 2, size // 2)
    outer = int(size * 0.44)
    inner = int(size * 0.16)
    cv2.circle(img, center, outer, (90, 170, 235, 255), -1, cv2.LINE_AA)
    cv2.circle(img, center, int(outer * 0.9), (185, 130, 250, 255), -1, cv2.LINE_AA)
    rng = random.Random(42)
    colors = [
        (0, 220, 255, 255),
        (255, 210, 60, 255),
        (120, 240, 110, 255),
        (255, 255, 255, 255),
    ]
    for _ in range(18):
        angle = rng.uniform(0, 2 * math.pi)
        radius = rng.uniform(inner * 1.45, outer * 0.78)
        px = int(center[0] + math.cos(angle) * radius)
        py = int(center[1] + math.sin(angle) * radius)
        dx = int(math.cos(angle + 1.2) * 3)
        dy = int(math.sin(angle + 1.2) * 3)
        cv2.line(img, (px - dx, py - dy), (px + dx, py + dy), rng.choice(colors), 2, cv2.LINE_AA)
    cv2.circle(img, center, inner, (0, 0, 0, 0), -1, cv2.LINE_AA)
    return img


def make_golden_sprite(base: np.ndarray) -> np.ndarray:
    gold = base.astype(np.float32).copy()
    gold[:, :, 0] = gold[:, :, 0] * 0.25 + 35.0
    gold[:, :, 1] = np.clip(gold[:, :, 1] * 0.92 + 65.0, 0, 255)
    gold[:, :, 2] = np.clip(gold[:, :, 2] * 1.05 + 85.0, 0, 255)
    return gold.astype(np.uint8)


def load_food_sprite(path: Path = DEFAULT_FOOD_PATH, target_size: int = 68) -> np.ndarray:
    try:
        raw = Path(path).read_bytes()
        buf = np.frombuffer(raw, dtype=np.uint8)
        img = cv2.imdecode(buf, cv2.IMREAD_UNCHANGED)
    except OSError:
        img = None

    if img is None:
        return make_fallback_donut(target_size)

    if img.ndim == 2:
        img = cv2.cvtColor(img, cv2.COLOR_GRAY2BGRA)
    elif img.shape[2] == 3:
        alpha = np.full(img.shape[:2] + (1,), 255, dtype=np.uint8)
        img = np.concatenate([img, alpha], axis=2)

    img = crop_to_alpha(img)
    return resize_keep_aspect(img, target_size)


def overlay_bgra(canvas: np.ndarray, sprite: np.ndarray, cx: int, cy: int) -> np.ndarray:
    if sprite is None or sprite.size == 0:
        return canvas

    ch, cw = canvas.shape[:2]
    sh, sw = sprite.shape[:2]
    x1 = cx - sw // 2
    y1 = cy - sh // 2
    x2 = x1 + sw
    y2 = y1 + sh

    cx1, cy1 = max(0, x1), max(0, y1)
    cx2, cy2 = min(cw, x2), min(ch, y2)
    if cx1 >= cx2 or cy1 >= cy2:
        return canvas

    sx1, sy1 = cx1 - x1, cy1 - y1
    sx2, sy2 = sx1 + (cx2 - cx1), sy1 + (cy2 - cy1)

    roi = canvas[cy1:cy2, cx1:cx2]
    patch = sprite[sy1:sy2, sx1:sx2]

    if patch.shape[2] == 4:
        alpha = patch[:, :, 3:4].astype(np.float32) / 255.0
        blended = patch[:, :, :3].astype(np.float32) * alpha + roi.astype(np.float32) * (1.0 - alpha)
        canvas[cy1:cy2, cx1:cx2] = blended.astype(np.uint8)
    else:
        canvas[cy1:cy2, cx1:cx2] = patch[:, :, :3]
    return canvas


def blend_rect(
    img: np.ndarray,
    x1: int,
    y1: int,
    x2: int,
    y2: int,
    color: tuple[int, int, int],
    alpha: float,
) -> None:
    h, w = img.shape[:2]
    rx1, ry1 = max(0, x1), max(0, y1)
    rx2, ry2 = min(w, x2), min(h, y2)
    if rx1 >= rx2 or ry1 >= ry2:
        return
    roi = img[ry1:ry2, rx1:rx2]
    fill = np.empty_like(roi)
    fill[:] = color
    cv2.addWeighted(fill, alpha, roi, 1.0 - alpha, 0.0, roi)


def map_active_zone(
    norm_x: float,
    norm_y: float,
    width: int,
    height: int,
    margin_x: float,
    margin_y: float,
    top_pad: int = HUD_TOP_H + PLAY_PADDING,
    bottom_pad: int = HUD_BOTTOM_H + PLAY_PADDING,
    side_pad: int = PLAY_PADDING,
) -> tuple[float, float]:
    denom_x = max(1e-3, 1.0 - 2.0 * margin_x)
    denom_y = max(1e-3, 1.0 - 2.0 * margin_y)
    tx = max(0.0, min(1.0, (norm_x - margin_x) / denom_x))
    ty = max(0.0, min(1.0, (norm_y - margin_y) / denom_y))
    px = side_pad + tx * max(1, width - 2 * side_pad)
    py = top_pad + ty * max(1, height - top_pad - bottom_pad)
    return px, py


def point_to_segment_distance(
    px: float, py: float, x1: float, y1: float, x2: float, y2: float
) -> float:
    dx = x2 - x1
    dy = y2 - y1
    seg_len_sq = dx * dx + dy * dy
    if seg_len_sq == 0.0:
        return math.hypot(px - x1, py - y1)
    t = ((px - x1) * dx + (py - y1) * dy) / seg_len_sq
    t = max(0.0, min(1.0, t))
    proj_x = x1 + t * dx
    proj_y = y1 + t * dy
    return math.hypot(px - proj_x, py - proj_y)


def point_in_rect(
    px: float, py: float, rect: tuple[int, int, int, int], pad: float = 0.0
) -> bool:
    x1, y1, x2, y2 = rect
    return (x1 - pad) <= px <= (x2 + pad) and (y1 - pad) <= py <= (y2 + pad)


# ---------------------------------------------------------------------------
# High score, preferences & sound helpers
# ---------------------------------------------------------------------------


def load_profile(path: Path = HIGH_SCORE_PATH) -> tuple[int, dict[int, int], int]:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        overall = max(0, int(data.get("high_score", 0)))
        raw_levels = data.get("levels", {})
        levels: dict[int, int] = {}
        if isinstance(raw_levels, dict):
            for k, v in raw_levels.items():
                try:
                    levels[int(k)] = max(0, int(v))
                except (ValueError, TypeError):
                    continue
        if overall and 0 not in levels:
            levels[0] = overall
        char_idx = int(data.get("character_index", 0)) % len(CHARACTERS)
        return overall, levels, char_idx
    except (OSError, ValueError, TypeError, json.JSONDecodeError):
        return 0, {}, 0


def load_high_score(path: Path = HIGH_SCORE_PATH) -> int:
    overall, _, _ = load_profile(path)
    return overall


def save_high_score(
    score: int,
    path: Path = HIGH_SCORE_PATH,
    level_scores: Optional[dict[int, int]] = None,
    character_index: int = 0,
) -> None:
    try:
        payload: dict[str, object] = {
            "high_score": int(max(0, score)),
            "character_index": int(character_index) % len(CHARACTERS),
        }
        if level_scores is not None:
            payload["levels"] = {str(k): int(max(0, v)) for k, v in sorted(level_scores.items())}
        Path(path).write_text(json.dumps(payload, indent=2), encoding="utf-8")
    except OSError:
        pass


class SoundPlayer:
    def __init__(self, enabled: bool = True) -> None:
        self.enabled = enabled and (winsound is not None)

    def toggle(self) -> bool:
        if winsound is None:
            self.enabled = False
            return False
        self.enabled = not self.enabled
        return self.enabled

    def _play_sequence(self, tones: list[tuple[int, int]]) -> None:
        if not self.enabled or winsound is None:
            return

        def _worker() -> None:
            for freq, duration_ms in tones:
                try:
                    winsound.Beep(freq, duration_ms)
                except RuntimeError:
                    break

        threading.Thread(target=_worker, daemon=True).start()

    def play_eat(self) -> None:
        self._play_sequence([(660, 40), (990, 60)])

    def play_special(self) -> None:
        self._play_sequence([(784, 45), (1046, 45), (1318, 75)])

    def play_mission(self) -> None:
        self._play_sequence([(523, 50), (659, 50), (784, 55), (1046, 110)])

    def play_victory(self) -> None:
        self._play_sequence([(523, 60), (659, 60), (784, 60), (1046, 90), (1318, 160)])

    def play_shield_break(self) -> None:
        self._play_sequence([(440, 65), (294, 95)])

    def play_game_over(self) -> None:
        self._play_sequence([(330, 110), (247, 130), (185, 220)])


# ---------------------------------------------------------------------------
# Effects & Core Game Engine
# ---------------------------------------------------------------------------


@dataclass
class Particle:
    x: float
    y: float
    vx: float
    vy: float
    color: tuple[int, int, int]
    radius: float
    life: float
    max_life: float


@dataclass
class ScorePopup:
    x: float
    y: float
    text: str
    color: tuple[int, int, int]
    scale: float
    life: float
    max_life: float


@dataclass
class RingPulse:
    x: float
    y: float
    radius: float
    max_radius: float
    color: tuple[int, int, int]
    life: float
    max_life: float


class SnakeGame:
    """Core AI Virtual Snake Game with goals/victory, NPCs, crash highlights, skins, and quests."""

    def __init__(
        self,
        width: int = 1280,
        height: int = 720,
        food_sprite: Optional[np.ndarray] = None,
        food_path: Path = DEFAULT_FOOD_PATH,
        high_score_path: Optional[Path] = HIGH_SCORE_PATH,
        sound: Optional[SoundPlayer] = None,
        rng: Optional[random.Random] = None,
        initial_length: float = 150.0,
        growth_per_food: Optional[float] = None,
        min_step: float = 3.0,
        smoothing: Optional[float] = None,
        sensitivity_index: int = 1,
        level_index: int = 0,
        character_index: Optional[int] = None,
        collision_buffer: float = 115.0,
        collision_distance: float = 8.0,
        eat_distance: Optional[float] = None,
        hand_lost_grace: float = 0.30,
    ) -> None:
        self.width = width
        self.height = height
        self._base_food_sprite = (
            food_sprite if food_sprite is not None else load_food_sprite(food_path, target_size=68)
        )
        self.high_score_path = high_score_path
        self.sound = sound if sound is not None else SoundPlayer(enabled=False)
        self.rng = rng if rng is not None else random.Random()

        self.initial_length = initial_length
        self._growth_override = growth_per_food
        self.min_step = min_step
        self.fixed_smoothing = smoothing
        self.sensitivity_index = sensitivity_index % len(SENSITIVITY_PRESETS)
        self.level_index = level_index % len(LEVELS)
        self.collision_buffer = collision_buffer
        self.collision_distance = collision_distance
        self._eat_distance_override = eat_distance
        self.hand_lost_grace = hand_lost_grace

        self.play_left = PLAY_PADDING
        self.play_right = max(self.play_left + 1, self.width - PLAY_PADDING)
        self.play_top = min(HUD_TOP_H + PLAY_PADDING, self.height // 2 - 1)
        self.play_bottom = max(self.play_top + 1, self.height - HUD_BOTTOM_H - PLAY_PADDING)

        if high_score_path:
            self.high_score, self.level_scores, saved_char = load_profile(high_score_path)
        else:
            self.high_score, self.level_scores, saved_char = 0, {}, 0

        self.character_index = (
            saved_char if character_index is None else (character_index % len(CHARACTERS))
        )

        self.buttons: dict[str, tuple[int, int, int, int]] = {}
        self.hover_button: Optional[str] = None
        self.level_menu_open: bool = False
        self.char_menu_open: bool = False
        self.elapsed = 0.0
        self._apply_level_assets()
        self.reset()

    @property
    def level(self) -> LevelConfig:
        return LEVELS[self.level_index]

    @property
    def character(self) -> CharacterConfig:
        return CHARACTERS[self.character_index]

    @property
    def sensitivity(self) -> tuple[str, tuple[float, float], float, float]:
        return SENSITIVITY_PRESETS[self.sensitivity_index]

    @property
    def combo_window(self) -> float:
        return 4.2 + self.character.combo_bonus_sec

    def _apply_level_assets(self) -> None:
        cfg = self.level
        scale = cfg.food_scale
        if abs(scale - 1.0) < 1e-3:
            self.food_sprite = self._base_food_sprite
        else:
            new_size = max(38, int(round(max(self._base_food_sprite.shape[:2]) * scale)))
            self.food_sprite = resize_keep_aspect(self._base_food_sprite, new_size)
        self.golden_sprite = make_golden_sprite(self.food_sprite)
        self.food_h, self.food_w = self.food_sprite.shape[:2]
        self.growth_per_food = (
            self._growth_override if self._growth_override is not None else cfg.growth_per_food
        )
        # Generous forgiving pickup reach
        base_eat = max(self.food_w, self.food_h) * 0.60 + 18.0
        self.eat_distance = (
            self._eat_distance_override
            if self._eat_distance_override is not None
            else base_eat + self.character.eat_bonus_radius
        )
        self.obstacles = build_level_obstacles(
            self.level_index,
            self.play_left,
            self.play_top,
            self.play_right,
            self.play_bottom,
        )

    def select_level(self, index: int) -> LevelConfig:
        self.level_index = index % len(LEVELS)
        self.level_menu_open = False
        self.char_menu_open = False
        self._apply_level_assets()
        self.reset()
        return self.level

    def next_level(self) -> LevelConfig:
        return self.select_level((self.level_index + 1) % len(LEVELS))

    def select_character(self, index: int) -> CharacterConfig:
        self.character_index = index % len(CHARACTERS)
        self.char_menu_open = False
        self.level_menu_open = False
        self._apply_level_assets()
        if self.high_score_path:
            save_high_score(
                self.high_score,
                self.high_score_path,
                self.level_scores,
                self.character_index,
            )
        return self.character

    def toggle_level_menu(self) -> bool:
        self.level_menu_open = not self.level_menu_open
        if self.level_menu_open:
            self.char_menu_open = False
            self.notify_hand_lost()
        return self.level_menu_open

    def toggle_char_menu(self) -> bool:
        self.char_menu_open = not self.char_menu_open
        if self.char_menu_open:
            self.level_menu_open = False
            self.notify_hand_lost()
        return self.char_menu_open

    def cycle_sensitivity(self) -> str:
        self.sensitivity_index = (self.sensitivity_index + 1) % len(SENSITIVITY_PRESETS)
        return self.sensitivity[0]

    def reset(self) -> None:
        self.points: list[tuple[float, float]] = []
        self.lengths: list[float] = []
        self.current_length: float = 0.0
        self.allowed_length: float = self.initial_length
        self.previous_head: Optional[tuple[float, float]] = None
        self.smoothed_head: Optional[tuple[float, float]] = None
        self.hand_lost_timer: float = 0.0
        self.spawn_grace: float = 1.2  # Fair grace window on start/restart

        self.score: int = 0
        self.snacks_eaten: int = 0
        self.combo_count: int = 0
        self.combo_timer: float = 0.0
        self.shield_active: bool = False
        self.shield_invuln: float = 0.0
        self.new_record: bool = False
        self.won: bool = False
        self.game_over: bool = False
        self.game_over_reason: str = ""
        self.death_point: Optional[tuple[float, float]] = None
        self.death_obstacle: Optional[tuple[int, int, int, int]] = None
        self.death_npc_id: Optional[int] = None
        self.death_segment_idx: Optional[int] = None
        self.paused: bool = False
        self.hand_detected: bool = False
        self.direction: tuple[float, float] = (1.0, 0.0)

        self.npcs: list[NPC] = build_level_npcs(
            self.level_index,
            self.play_left,
            self.play_top,
            self.play_right,
            self.play_bottom,
        )

        self.mission_step: int = 0
        self.missions_completed: int = 0
        self.mission: Mission = build_mission(0)
        self.mission_score_base: int = 0
        self.mission_banner_timer: float = 0.0
        self.mission_banner_text: str = ""

        self.particles: list[Particle] = []
        self.popups: list[ScorePopup] = []
        self.rings: list[RingPulse] = []

        self.food_type: str = "donut"
        self.food_timer: float = 0.0
        self.food_max_timer: float = 0.0
        self.food_pos: tuple[int, int] = self._pick_food_position()

    def _clamp_to_playfield(self, x: float, y: float) -> tuple[float, float]:
        cx = max(float(self.play_left), min(float(self.play_right), float(x)))
        cy = max(float(self.play_top), min(float(self.play_bottom), float(y)))
        return cx, cy

    def _pick_food_position(self) -> tuple[int, int]:
        margin_x = max(self.play_left + self.food_w // 2 + 24, 96)
        margin_top = max(self.play_top + self.food_h // 2 + 64, 162)  # clear goal & quest pills
        margin_bottom = max(HUD_BOTTOM_H + PLAY_PADDING + self.food_h // 2 + 24, 108)
        min_x = min(margin_x, self.width // 2)
        max_x = max(min_x, self.width - margin_x)
        min_y = min(margin_top, self.height // 2)
        max_y = max(min_y, self.height - margin_bottom)

        obstacle_pad = max(self.food_w, self.food_h) * 0.62 + 18.0
        best_pos = (self.width // 2, self.height // 2)
        for _ in range(80):
            fx = self.rng.randint(min_x, max_x)
            fy = self.rng.randint(min_y, max_y)
            if any(point_in_rect(fx, fy, obs, pad=obstacle_pad) for obs in self.obstacles):
                continue
            best_pos = (fx, fy)
            if not self.points:
                return best_pos
            too_close = any(math.hypot(fx - px, fy - py) < 60.0 for px, py in self.points[::3])
            if not too_close:
                return best_pos
        return best_pos

    def _spawn_next_food(self) -> None:
        roll = self.rng.random()
        if self.snacks_eaten > 0 and (self.snacks_eaten % 5 == 0 or roll < 0.25):
            if not self.shield_active and roll < 0.12:
                self.food_type = "shield"
                self.food_max_timer = 8.0
            else:
                self.food_type = "golden"
                self.food_max_timer = 7.0
            self.food_timer = self.food_max_timer
        else:
            self.food_type = "donut"
            self.food_max_timer = 0.0
            self.food_timer = 0.0
        self.food_pos = self._pick_food_position()

    def notify_hand_lost(self) -> None:
        self.hand_detected = False
        self.previous_head = None
        self.smoothed_head = None
        self.hand_lost_timer = 0.0

    def toggle_pause(self) -> bool:
        if not self.game_over and not self.won and not self.level_menu_open and not self.char_menu_open:
            self.paused = not self.paused
            if self.paused:
                self.notify_hand_lost()
        return self.paused

    def handle_hover(self, x: int, y: int) -> Optional[str]:
        self.hover_button = None
        for name, rect in self.buttons.items():
            if point_in_rect(x, y, rect):
                self.hover_button = name
                break
        return self.hover_button

    def handle_click(self, x: int, y: int) -> Optional[str]:
        for name, rect in self.buttons.items():
            if point_in_rect(x, y, rect):
                if name == "restart":
                    self.level_menu_open = False
                    self.char_menu_open = False
                    self.reset()
                elif name == "next_level":
                    self.next_level()
                elif name == "pause":
                    self.toggle_pause()
                elif name == "levels":
                    self.toggle_level_menu()
                elif name == "chars":
                    self.toggle_char_menu()
                elif name == "close_levels":
                    self.level_menu_open = False
                elif name == "close_chars":
                    self.char_menu_open = False
                elif name.startswith("level_"):
                    self.select_level(int(name.split("_", 1)[1]))
                elif name.startswith("char_"):
                    self.select_character(int(name.split("_", 1)[1]))
                return name
        return None

    def _adaptive_alpha(self, prev_x: float, prev_y: float, tx: float, ty: float) -> float:
        if self.fixed_smoothing is not None:
            return self.fixed_smoothing
        _, _, min_a, max_a = self.sensitivity
        speed_dist = math.hypot(tx - prev_x, ty - prev_y)
        t = max(0.0, min(1.0, (speed_dist - 4.0) / 60.0))
        return min_a + (max_a - min_a) * t

    def _spawn_confetti(self) -> None:
        colors = [
            (95, 255, 175),
            (80, 225, 255),
            (255, 195, 240),
            (255, 235, 95),
            (255, 255, 255),
        ]
        for _ in range(70):
            x = self.rng.uniform(80.0, self.width - 80.0)
            y = self.rng.uniform(HUD_TOP_H + 10, HUD_TOP_H + 90)
            vx = self.rng.uniform(-160.0, 160.0)
            vy = self.rng.uniform(-60.0, 220.0)
            life = self.rng.uniform(1.4, 2.8)
            self.particles.append(
                Particle(x, y, vx, vy, self.rng.choice(colors), self.rng.uniform(4.0, 8.0), life, life)
            )

    def _award_points(self, amount: int) -> None:
        self.score += amount
        lv_best = self.level_scores.get(self.level_index, 0)
        changed = False
        if self.score > lv_best:
            self.level_scores[self.level_index] = self.score
            changed = True
        if self.score > self.high_score:
            self.high_score = self.score
            self.new_record = True
            changed = True
        if changed and self.high_score_path:
            save_high_score(
                self.high_score,
                self.high_score_path,
                self.level_scores,
                self.character_index,
            )

        if not self.won and self.score >= self.level.target_score:
            self.won = True
            self._spawn_confetti()
            self.sound.play_victory()

    def _spawn_eat_effects(
        self,
        x: float,
        y: float,
        label: str = "+1",
        color: tuple[int, int, int] = (120, 255, 175),
        count: int = 18,
    ) -> None:
        palette = [color, (255, 225, 130), (255, 195, 240), (120, 255, 140), (255, 255, 255)]
        if self.character.bonus_spark:
            count += 8
        for _ in range(count):
            angle = self.rng.uniform(0.0, 2.0 * math.pi)
            speed = self.rng.uniform(75.0, 260.0)
            life = self.rng.uniform(0.35, 0.78)
            self.particles.append(
                Particle(
                    x=x,
                    y=y,
                    vx=math.cos(angle) * speed,
                    vy=math.sin(angle) * speed,
                    color=self.rng.choice(palette),
                    radius=self.rng.uniform(3.0, 7.0),
                    life=life,
                    max_life=life,
                )
            )
        self.rings.append(
            RingPulse(x=x, y=y, radius=18.0, max_radius=82.0, color=color, life=0.48, max_life=0.48)
        )
        self.popups.append(
            ScorePopup(x=x, y=y - 20.0, text=label, color=color, scale=0.92, life=0.85, max_life=0.85)
        )

    def _check_mission_progress(self, event: str) -> None:
        m = self.mission
        if m.kind == "eat" and event in ("donut", "golden", "shield"):
            m.progress += 1
        elif m.kind == "special" and event in ("golden", "shield"):
            m.progress += 1
        elif m.kind == "combo":
            m.progress = max(m.progress, self.combo_count)
        elif m.kind == "length":
            m.progress = max(m.progress, int(self.current_length))
        elif m.kind == "score":
            m.progress = max(m.progress, self.score - self.mission_score_base)

        if m.done:
            reward = m.reward
            self._award_points(reward)
            self.missions_completed += 1
            self.mission_banner_text = f"QUEST CLEAR! +{reward}"
            self.mission_banner_timer = 2.0
            if not self.won:
                self.sound.play_mission()
            if self.points:
                hx, hy = self.points[-1]
                self._spawn_eat_effects(hx, hy, f"QUEST +{reward}", (95, 225, 255), count=24)
            self.mission_step += 1
            self.mission = build_mission(self.mission_step)
            self.mission_score_base = self.score

    def _eat_food(self) -> None:
        fx, fy = self.food_pos
        ftype = self.food_type
        self.snacks_eaten += 1

        if self.combo_timer > 0.0:
            self.combo_count = min(5, self.combo_count + 1)
        else:
            self.combo_count = 1
        self.combo_timer = self.combo_window

        base = self.level.points_per_food
        if ftype == "golden":
            gain = base * 3 * self.combo_count
            self.allowed_length += self.growth_per_food * 1.25
            self._award_points(gain)
            self._spawn_eat_effects(float(fx), float(fy), f"+{gain} GOLD!", (80, 225, 255), count=26)
            if not self.won:
                self.sound.play_special()
        elif ftype == "shield":
            gain = base * self.combo_count
            self.shield_active = True
            self.allowed_length += self.growth_per_food * 0.8
            self._award_points(gain)
            self._spawn_eat_effects(float(fx), float(fy), f"+{gain} SHIELD", (255, 235, 95), count=22)
            if not self.won:
                self.sound.play_special()
        else:
            gain = base * self.combo_count
            self.allowed_length += self.growth_per_food
            self._award_points(gain)
            label = f"+{gain}" if self.combo_count == 1 else f"+{gain} x{self.combo_count}"
            self._spawn_eat_effects(float(fx), float(fy), label, self.character.accent_bgr)
            if not self.won:
                self.sound.play_eat()

        if not self.won:
            self._check_mission_progress(ftype)
            self._spawn_next_food()

    def _handle_hit(
        self,
        reason: str,
        hx: float,
        hy: float,
        obstacle: Optional[tuple[int, int, int, int]] = None,
        npc: Optional[NPC] = None,
        segment_idx: Optional[int] = None,
    ) -> None:
        if self.shield_invuln > 0.0:
            return
        if self.shield_active:
            self.shield_active = False
            self.shield_invuln = 1.4
            if npc is not None:
                # Bounce the NPC away so shield break always feels clean and safe
                npc.vx = -npc.vx
                npc.vy = -npc.vy
            self._spawn_eat_effects(hx, hy, "SHIELD SAVED!", (255, 235, 95), count=22)
            self.sound.play_shield_break()
            return
        self.game_over = True
        self.game_over_reason = reason
        self.death_point = (hx, hy)
        self.death_obstacle = obstacle
        self.death_npc_id = npc.id if npc is not None else None
        self.death_segment_idx = segment_idx
        self.sound.play_game_over()

    def _update_npcs(self, dt: float) -> None:
        top_bound = self.play_top + 66  # stay below mission/goal pills
        for npc in self.npcs:
            nx = npc.x + npc.vx * dt
            ny = npc.y + npc.vy * dt
            r = npc.radius

            if nx - r < self.play_left:
                nx = self.play_left + r
                npc.vx = abs(npc.vx)
            elif nx + r > self.play_right:
                nx = self.play_right - r
                npc.vx = -abs(npc.vx)

            if ny - r < top_bound:
                ny = top_bound + r
                npc.vy = abs(npc.vy)
            elif ny + r > self.play_bottom:
                ny = self.play_bottom - r
                npc.vy = -abs(npc.vy)

            for obs in self.obstacles:
                if point_in_rect(nx, ny, obs, pad=r):
                    ox1, oy1, ox2, oy2 = obs
                    cx, cy = (ox1 + ox2) / 2.0, (oy1 + oy2) / 2.0
                    if abs(npc.x - cx) / max(1.0, (ox2 - ox1) / 2.0) > abs(npc.y - cy) / max(1.0, (oy2 - oy1) / 2.0):
                        npc.vx = -npc.vx
                        nx = npc.x + npc.vx * dt
                    else:
                        npc.vy = -npc.vy
                        ny = npc.y + npc.vy * dt
                    break

            npc.x = nx
            npc.y = ny

    def _update_effects(self, dt: float) -> None:
        alive_particles: list[Particle] = []
        for p in self.particles:
            p.life -= dt
            if p.life > 0.0:
                p.x += p.vx * dt
                p.y += p.vy * dt
                p.vx *= 0.96 if self.won else 0.93
                p.vy *= 0.96 if self.won else 0.93
                alive_particles.append(p)
        self.particles = alive_particles

        alive_rings: list[RingPulse] = []
        for r in self.rings:
            r.life -= dt
            if r.life > 0.0:
                progress = 1.0 - (r.life / r.max_life)
                r.radius = 18.0 + (r.max_radius - 18.0) * progress
                alive_rings.append(r)
        self.rings = alive_rings

        alive_popups: list[ScorePopup] = []
        for pop in self.popups:
            pop.life -= dt
            if pop.life > 0.0:
                pop.y -= 48.0 * dt
                alive_popups.append(pop)
        self.popups = alive_popups

        if self.mission_banner_timer > 0.0:
            self.mission_banner_timer = max(0.0, self.mission_banner_timer - dt)

    def _trim_tail(self) -> None:
        while self.current_length > self.allowed_length and self.lengths:
            self.current_length -= self.lengths.pop(0)
            self.points.pop(0)

    def find_self_collision(self, head_x: float, head_y: float) -> Optional[int]:
        if len(self.points) < 10:
            return None
        acc = 0.0
        cutoff_idx = len(self.lengths) - 1
        while cutoff_idx >= 0 and acc < self.collision_buffer:
            acc += self.lengths[cutoff_idx]
            cutoff_idx -= 1
        if cutoff_idx < 1:
            return None
        for i in range(cutoff_idx):
            x1, y1 = self.points[i]
            x2, y2 = self.points[i + 1]
            if point_to_segment_distance(head_x, head_y, x1, y1, x2, y2) <= self.collision_distance:
                return i
        return None

    def check_self_collision(self, head_x: float, head_y: float) -> bool:
        return self.find_self_collision(head_x, head_y) is not None

    def find_hit_obstacle(self, head_x: float, head_y: float, pad: float = 9.0) -> Optional[tuple[int, int, int, int]]:
        for obs in self.obstacles:
            if point_in_rect(head_x, head_y, obs, pad=pad):
                return obs
        return None

    def check_obstacle_collision(self, head_x: float, head_y: float, pad: float = 9.0) -> bool:
        return self.find_hit_obstacle(head_x, head_y, pad=pad) is not None

    def find_hit_npc(self, head_x: float, head_y: float, head_radius: float = 11.0) -> Optional[NPC]:
        for npc in self.npcs:
            if math.hypot(head_x - npc.x, head_y - npc.y) <= (npc.radius + head_radius):
                return npc
        return None

    def update(self, target_head: Optional[tuple[float, float]], dt: float = 1.0 / 30.0) -> None:
        dt = max(0.0, min(dt, 0.2))
        self.elapsed += dt
        self._update_effects(dt)

        if self.paused or self.game_over or self.won or self.level_menu_open or self.char_menu_open:
            return

        self._update_npcs(dt)

        if self.combo_timer > 0.0:
            self.combo_timer = max(0.0, self.combo_timer - dt)
            if self.combo_timer == 0.0:
                self.combo_count = 0

        if self.shield_invuln > 0.0:
            self.shield_invuln = max(0.0, self.shield_invuln - dt)

        if self.food_max_timer > 0.0:
            self.food_timer -= dt
            if self.food_timer <= 0.0:
                self.food_type = "donut"
                self.food_max_timer = 0.0
                self.food_timer = 0.0
                self.food_pos = self._pick_food_position()

        if target_head is None:
            self.hand_lost_timer += dt
            if self.hand_lost_timer >= self.hand_lost_grace:
                self.notify_hand_lost()
            # Even while hand is momentarily absent, check NPC hit if snake head exists
            if self.points and self.spawn_grace <= 0.0:
                hx, hy = self.points[-1]
                npc = self.find_hit_npc(hx, hy)
                if npc is not None:
                    self._handle_hit(f"HIT {npc.name}!", hx, hy, npc=npc)
            return

        self.hand_lost_timer = 0.0
        self.hand_detected = True
        if self.spawn_grace > 0.0:
            self.spawn_grace = max(0.0, self.spawn_grace - dt)

        tx, ty = self._clamp_to_playfield(target_head[0], target_head[1])

        if self.smoothed_head is None:
            cx, cy = tx, ty
        else:
            sx, sy = self.smoothed_head
            a = self._adaptive_alpha(sx, sy, tx, ty)
            cx = sx * (1.0 - a) + tx * a
            cy = sy * (1.0 - a) + ty * a
        self.smoothed_head = (cx, cy)

        if self.previous_head is None:
            self.previous_head = (cx, cy)
            if not self.points:
                self.points.append((cx, cy))
            return

        px, py = self.previous_head
        dist = math.hypot(cx - px, cy - py)
        if dist >= self.min_step:
            self.direction = ((cx - px) / dist, (cy - py) / dist)
            self.points.append((cx, cy))
            self.lengths.append(dist)
            self.current_length += dist
            self.previous_head = (cx, cy)
            self._trim_tail()

            fx, fy = self.food_pos
            if point_to_segment_distance(float(fx), float(fy), px, py, cx, cy) <= self.eat_distance:
                self._eat_food()
                if self.won:
                    return
            elif self.mission.kind == "length":
                self._check_mission_progress("tick")

        if self.spawn_grace > 0.0:
            return

        hx, hy = self.points[-1] if self.points else (cx, cy)

        npc = self.find_hit_npc(hx, hy)
        if npc is not None:
            self._handle_hit(f"HIT {npc.name}!", hx, hy, npc=npc)
            return

        obs = self.find_hit_obstacle(hx, hy)
        if obs is not None:
            self._handle_hit("HIT BARRIER WALL!", hx, hy, obstacle=obs)
            return

        seg = self.find_self_collision(hx, hy)
        if seg is not None:
            self._handle_hit("BIT YOUR OWN TAIL!", hx, hy, segment_idx=seg)

    # -----------------------------------------------------------------------
    # Rendering (clean game visuals + crystal-clear win/loss/NPC signifiers)
    # -----------------------------------------------------------------------

    def _draw_button(
        self,
        img: np.ndarray,
        btn_id: str,
        label: str,
        rect: tuple[int, int, int, int],
        accent: tuple[int, int, int],
        font_scale: float = 0.52,
        fill_bgr: tuple[int, int, int] = (52, 42, 36),
    ) -> None:
        self.buttons[btn_id] = rect
        x1, y1, x2, y2 = rect
        hovered = self.hover_button == btn_id
        fill = tuple(min(255, c + 24) for c in fill_bgr) if hovered else fill_bgr
        cv2.rectangle(img, (x1, y1), (x2, y2), fill, -1, cv2.LINE_AA)
        cv2.rectangle(img, (x1, y1), (x2, y2), accent, 2 if hovered else 1, cv2.LINE_AA)

        font = cv2.FONT_HERSHEY_SIMPLEX
        thickness = 2 if hovered else 1
        (tw, th), _ = cv2.getTextSize(label, font, font_scale, thickness)
        tx = x1 + (x2 - x1 - tw) // 2
        ty = y1 + (y2 - y1 + th) // 2
        cv2.putText(img, label, (tx, ty), font, font_scale, (245, 248, 255), thickness, cv2.LINE_AA)

    def _draw_playfield_frame(self, img: np.ndarray) -> None:
        x1, y1 = self.play_left - 12, self.play_top - 12
        x2, y2 = self.play_right + 12, self.play_bottom + 12
        c = self.character.accent_bgr if self.hand_detected else (95, 115, 140)
        seg = 24
        for cx, cy, dx, dy in (
            (x1, y1, seg, seg),
            (x2, y1, -seg, seg),
            (x1, y2, seg, -seg),
            (x2, y2, -seg, -seg),
        ):
            cv2.line(img, (cx, cy), (cx + dx, cy), c, 2, cv2.LINE_AA)
            cv2.line(img, (cx, cy), (cx, cy + dy), c, 2, cv2.LINE_AA)

    def _draw_obstacles(self, img: np.ndarray) -> None:
        if not self.obstacles:
            return
        for obs in self.obstacles:
            x1, y1, x2, y2 = obs
            is_hit = self.game_over and self.death_obstacle == obs
            accent = (60, 60, 255) if is_hit else self.level.accent_bgr
            blend_rect(img, x1, y1, x2, y2, (40, 24, 90) if is_hit else (36, 26, 24), 0.80)
            cv2.rectangle(img, (x1 - 2, y1 - 2), (x2 + 2, y2 + 2), (20, 20, 28), 2, cv2.LINE_AA)
            cv2.rectangle(img, (x1, y1), (x2, y2), accent, 5 if is_hit else 3, cv2.LINE_AA)

    def _draw_npcs(self, img: np.ndarray) -> None:
        for npc in self.npcs:
            cx, cy = int(round(npc.x)), int(round(npc.y))
            r = int(round(npc.radius))
            is_hit = self.game_over and self.death_npc_id == npc.id
            spd = math.hypot(npc.vx, npc.vy) or 1.0
            dx, dy = npc.vx / spd, npc.vy / spd
            perp_x, perp_y = -dy, dx

            # Subtle pulsing warning halo so players read NPCs immediately as hazards
            pulse = int(round(math.sin(self.elapsed * 7.0 + npc.id) * 3.0))
            halo_col = (55, 55, 255) if is_hit else (70, 95, 255)
            cv2.circle(img, (cx, cy), r + 7 + pulse, halo_col, 3 if is_hit else 1, cv2.LINE_AA)

            # Animated little legs/spikes
            wiggle = math.sin(self.elapsed * 14.0 + npc.id) * 3.0
            for side in (-1, 1):
                for back in (-0.35, 0.25):
                    bx = int(round(cx - dx * r * back + perp_x * side * (r - 2)))
                    by = int(round(cy - dy * r * back + perp_y * side * (r - 2)))
                    tx = int(round(bx + perp_x * side * 7 + dx * wiggle * side))
                    ty = int(round(by + perp_y * side * 7 + dy * wiggle * side))
                    cv2.line(img, (bx, by), (tx, ty), (30, 25, 45), 4, cv2.LINE_AA)
                    cv2.line(img, (bx, by), (tx, ty), npc.color_bgr, 2, cv2.LINE_AA)

            body_col = (60, 60, 255) if is_hit else npc.color_bgr
            cv2.circle(img, (cx, cy), r + 2, (25, 18, 30), -1, cv2.LINE_AA)
            cv2.circle(img, (cx, cy), r - 1, body_col, -1, cv2.LINE_AA)

            # Angry little eyes pointing along travel direction
            for side in (-1, 1):
                ex = int(round(cx + dx * 6 + perp_x * side * 7))
                ey = int(round(cy + dy * 6 + perp_y * side * 7))
                cv2.circle(img, (ex, ey), 4, (255, 255, 255), -1, cv2.LINE_AA)
                cv2.circle(img, (int(round(ex + dx * 1.5)), int(round(ey + dy * 1.5))), 2, (20, 15, 20), -1, cv2.LINE_AA)

            # Tiny hazard tag above rival
            tag = "NPC" if npc.kind == "drone" else "RIVAL"
            (tw, _), _ = cv2.getTextSize(tag, cv2.FONT_HERSHEY_SIMPLEX, 0.36, 1)
            cv2.putText(img, tag, (cx - tw // 2, cy - r - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.36, (180, 195, 255), 1, cv2.LINE_AA)

    def _draw_food(self, img: np.ndarray) -> None:
        if self.won:
            return
        fx, fy = self.food_pos
        bob = int(round(math.sin(self.elapsed * 4.2) * 5.0))
        cy = fy + bob

        sx1, sy1 = max(0, fx - self.food_w // 2), max(0, fy + self.food_h // 4)
        sx2, sy2 = min(self.width, fx + self.food_w // 2), min(self.height, fy + self.food_h // 2 + 12)
        if sx1 < sx2 and sy1 < sy2:
            roi = img[sy1:sy2, sx1:sx2]
            shadow = roi.copy()
            cv2.ellipse(
                shadow,
                (fx - sx1, (fy + self.food_h // 2 - 4) - sy1),
                (max(8, self.food_w // 3), max(5, self.food_h // 10)),
                0,
                0,
                360,
                (10, 10, 10),
                -1,
                cv2.LINE_AA,
            )
            cv2.addWeighted(shadow, 0.34, roi, 0.66, 0.0, roi)

        if self.food_max_timer > 0.0:
            ratio = max(0.0, min(1.0, self.food_timer / self.food_max_timer))
            arc_color = (80, 225, 255) if self.food_type == "golden" else (255, 235, 95)
            cv2.ellipse(
                img,
                (fx, cy),
                (self.food_w // 2 + 12, self.food_h // 2 + 12),
                -90,
                0,
                int(360 * ratio),
                arc_color,
                3,
                cv2.LINE_AA,
            )

        if self.food_type == "shield":
            r_outer = 24 + int(round(math.sin(self.elapsed * 6.0) * 3.0))
            cv2.circle(img, (fx, cy), r_outer, (255, 225, 80), 2, cv2.LINE_AA)
            cv2.circle(img, (fx, cy), 19, (220, 185, 45), -1, cv2.LINE_AA)
            cv2.circle(img, (fx, cy), 13, (255, 248, 175), -1, cv2.LINE_AA)
            pts = np.array([[fx, cy - 11], [fx + 9, cy], [fx, cy + 11], [fx - 9, cy]], dtype=np.int32)
            cv2.fillPoly(img, [pts], (255, 255, 255), cv2.LINE_AA)
            return

        if self.food_type == "golden":
            glow_r = self.food_w // 2 + 6 + int(round(math.sin(self.elapsed * 7.0) * 3.0))
            cv2.circle(img, (fx, cy), glow_r, (70, 220, 255), 2, cv2.LINE_AA)
            overlay_bgra(img, self.golden_sprite, fx, cy)
            return

        glow_r = self.food_w // 2 + 4 + int(round(math.sin(self.elapsed * 4.0) * 3.0))
        cv2.circle(img, (fx, cy), glow_r, (205, 145, 240), 1, cv2.LINE_AA)
        overlay_bgra(img, self.food_sprite, fx, cy)

    def _draw_snake(self, img: np.ndarray) -> None:
        n = len(self.points)
        if n == 0:
            return
        ch = self.character

        if n >= 2:
            tb, tg, tr = ch.tail_bgr
            hb, hg, hr = ch.head_bgr
            for i in range(n - 1):
                p1 = (int(round(self.points[i][0])), int(round(self.points[i][1])))
                p2 = (int(round(self.points[i + 1][0])), int(round(self.points[i + 1][1])))
                t = i / max(1, n - 1)
                thickness = int(11 + 12 * t)
                cv2.line(img, p1, p2, ch.outline_bgr, thickness + 6, cv2.LINE_AA)
                cv2.circle(img, p1, (thickness + 6) // 2, ch.outline_bgr, -1, cv2.LINE_AA)

            for i in range(n - 1):
                p1 = (int(round(self.points[i][0])), int(round(self.points[i][1])))
                p2 = (int(round(self.points[i + 1][0])), int(round(self.points[i + 1][1])))
                t = i / max(1, n - 1)
                if self.game_over and self.death_segment_idx is not None and abs(i - self.death_segment_idx) <= 1:
                    col = (60, 60, 255)
                else:
                    col = (
                        int(tb * (1.0 - t) + hb * t),
                        int(tg * (1.0 - t) + hg * t),
                        int(tr * (1.0 - t) + hr * t),
                    )
                thickness = int(9 + 12 * t)
                cv2.line(img, p1, p2, col, thickness, cv2.LINE_AA)
                cv2.circle(img, p1, thickness // 2, col, -1, cv2.LINE_AA)

            for i in range(n - 1):
                p1 = (int(round(self.points[i][0])), int(round(self.points[i][1] - 3)))
                p2 = (int(round(self.points[i + 1][0])), int(round(self.points[i + 1][1] - 3)))
                cv2.line(img, p1, p2, ch.spine_bgr, 2, cv2.LINE_AA)

        hx, hy = int(round(self.points[-1][0])), int(round(self.points[-1][1]))
        dx, dy = self.direction
        perp_x, perp_y = -dy, dx

        if self.shield_active or (self.shield_invuln > 0.0 and int(self.elapsed * 14) % 2 == 0):
            pulse = int(round(math.sin(self.elapsed * 8.0) * 2.0))
            cv2.circle(img, (hx, hy), 26 + pulse, (255, 235, 95), 2, cv2.LINE_AA)

        if ch.id == "solar":
            for side in (-1, 1):
                bx = int(round(hx - dx * 4 + perp_x * side * 12))
                by = int(round(hy - dy * 4 + perp_y * side * 12))
                tx = int(round(hx - dx * 18 + perp_x * side * 18))
                ty = int(round(hy - dy * 18 + perp_y * side * 18))
                cv2.line(img, (bx, by), (tx, ty), (45, 70, 240), 5, cv2.LINE_AA)
                cv2.line(img, (bx, by), (tx, ty), (110, 230, 255), 2, cv2.LINE_AA)

        if not self.game_over and math.sin(self.elapsed * 10.0) > 0.35:
            tx1, ty1 = int(hx + dx * 15), int(hy + dy * 15)
            tx2, ty2 = int(hx + dx * 27), int(hy + dy * 27)
            cv2.line(img, (tx1, ty1), (tx2, ty2), (60, 60, 245), 2, cv2.LINE_AA)
            cv2.line(img, (tx2, ty2), (int(tx2 + (dx + perp_x * 0.6) * 6), int(ty2 + (dy + perp_y * 0.6) * 6)), (60, 60, 245), 2, cv2.LINE_AA)
            cv2.line(img, (tx2, ty2), (int(tx2 + (dx - perp_x * 0.6) * 6), int(ty2 + (dy - perp_y * 0.6) * 6)), (60, 60, 245), 2, cv2.LINE_AA)

        head_color = (65, 80, 255) if self.game_over else ch.head_bgr
        cv2.circle(img, (hx, hy), 18, ch.outline_bgr, -1, cv2.LINE_AA)
        cv2.circle(img, (hx, hy), 15, head_color, -1, cv2.LINE_AA)

        if ch.id == "sakura":
            for side in (-1, 1):
                rx = int(round(hx + dx * 2 + perp_x * side * 11))
                ry = int(round(hy + dy * 2 + perp_y * side * 11))
                cv2.circle(img, (rx, ry), 3, (145, 115, 255), -1, cv2.LINE_AA)

        if ch.id == "cyber":
            p1 = (int(round(hx + dx * 6 + perp_x * 10)), int(round(hy + dy * 6 + perp_y * 10)))
            p2 = (int(round(hx + dx * 6 - perp_x * 10)), int(round(hy + dy * 6 - perp_y * 10)))
            cv2.line(img, p1, p2, (40, 20, 50), 8, cv2.LINE_AA)
            cv2.line(img, p1, p2, (255, 240, 120), 4, cv2.LINE_AA)
        else:
            for side in (-1, 1):
                ex = int(round(hx + dx * 5 + perp_x * side * 7))
                ey = int(round(hy + dy * 5 + perp_y * side * 7))
                cv2.circle(img, (ex, ey), 5, (255, 255, 255), -1, cv2.LINE_AA)
                cv2.circle(img, (int(round(ex + dx * 1.5)), int(round(ey + dy * 1.5))), 2, (20, 20, 20), -1, cv2.LINE_AA)

    def _draw_crash_marker(self, img: np.ndarray) -> None:
        if not self.game_over or self.death_point is None:
            return
        dx, dy = int(round(self.death_point[0])), int(round(self.death_point[1]))
        pulse = int(round(math.sin(self.elapsed * 10.0) * 5.0))
        cv2.circle(img, (dx, dy), 30 + pulse, (60, 60, 255), 3, cv2.LINE_AA)
        cv2.line(img, (dx - 14, dy - 14), (dx + 14, dy + 14), (80, 90, 255), 4, cv2.LINE_AA)
        cv2.line(img, (dx + 14, dy - 14), (dx - 14, dy + 14), (80, 90, 255), 4, cv2.LINE_AA)

    def _draw_effects(self, img: np.ndarray) -> None:
        for r in self.rings:
            ratio = max(0.0, r.life / r.max_life)
            thickness = max(1, int(round(3.5 * ratio)))
            cv2.circle(img, (int(round(r.x)), int(round(r.y))), int(round(r.radius)), r.color, thickness, cv2.LINE_AA)

        for p in self.particles:
            ratio = max(0.0, p.life / p.max_life)
            radius = max(1, int(round(p.radius * ratio)))
            cv2.circle(img, (int(round(p.x)), int(round(p.y))), radius, p.color, -1, cv2.LINE_AA)

        for pop in self.popups:
            pos = (int(round(pop.x - 20)), int(round(pop.y)))
            cv2.putText(img, pop.text, (pos[0] + 1, pos[1] + 1), cv2.FONT_HERSHEY_SIMPLEX, pop.scale, (20, 20, 20), 4, cv2.LINE_AA)
            cv2.putText(img, pop.text, pos, cv2.FONT_HERSHEY_SIMPLEX, pop.scale, pop.color, 2, cv2.LINE_AA)

        if self.mission_banner_timer > 0.0 and not self.game_over and not self.won:
            font = cv2.FONT_HERSHEY_SIMPLEX
            text = self.mission_banner_text
            (tw, _), _ = cv2.getTextSize(text, font, 1.05, 3)
            bx, by = (self.width - tw) // 2, HUD_TOP_H + 56
            blend_rect(img, bx - 22, by - 36, bx + tw + 22, by + 16, (40, 32, 22), 0.80)
            cv2.rectangle(img, (bx - 22, by - 36), (bx + tw + 22, by + 16), (95, 225, 255), 2, cv2.LINE_AA)
            cv2.putText(img, text, (bx, by), font, 1.05, (95, 235, 255), 3, cv2.LINE_AA)

    def _draw_goal_and_mission_pills(self, img: np.ndarray) -> None:
        if self.game_over or self.won or self.level_menu_open or self.char_menu_open:
            return
        font = cv2.FONT_HERSHEY_SIMPLEX

        # Left pill: clear WIN GOAL progress bar
        gx1, gy1, gx2, gy2 = 34, HUD_TOP_H + 22, 252, HUD_TOP_H + 68
        blend_rect(img, gx1, gy1, gx2, gy2, (28, 36, 26), 0.78)
        cv2.rectangle(img, (gx1, gy1), (gx2, gy2), (120, 255, 175), 1, cv2.LINE_AA)
        goal = self.level.target_score
        cv2.putText(img, f"WIN GOAL: {self.score} / {goal}", (gx1 + 12, gy1 + 22), font, 0.50, (145, 255, 185), 1, cv2.LINE_AA)
        cv2.rectangle(img, (gx1 + 12, gy1 + 31), (gx2 - 12, gy1 + 39), (50, 52, 48), -1)
        gfrac = max(0.0, min(1.0, self.score / float(max(1, goal))))
        gx_fill = gx1 + 12 + int(round((gx2 - gx1 - 24) * gfrac))
        if gx_fill > gx1 + 12:
            cv2.rectangle(img, (gx1 + 12, gy1 + 31), (gx_fill, gy1 + 39), (120, 255, 175), -1)

        # Next pill: active bonus quest
        m = self.mission
        px1, py1, px2, py2 = 266, HUD_TOP_H + 22, 560, HUD_TOP_H + 68
        blend_rect(img, px1, py1, px2, py2, (34, 26, 20), 0.74)
        cv2.rectangle(img, (px1, py1), (px2, py2), (105, 195, 235), 1, cv2.LINE_AA)
        cv2.putText(img, f"QUEST: {m.title} (+{m.reward})", (px1 + 12, py1 + 22), font, 0.46, (235, 240, 250), 1, cv2.LINE_AA)
        cv2.rectangle(img, (px1 + 12, py1 + 31), (px2 - 12, py1 + 39), (55, 50, 48), -1)
        mfrac = max(0.0, min(1.0, m.progress / float(max(1, m.target))))
        mx_fill = px1 + 12 + int(round((px2 - px1 - 24) * mfrac))
        if mx_fill > px1 + 12:
            cv2.rectangle(img, (px1 + 12, py1 + 31), (mx_fill, py1 + 39), (95, 230, 255), -1)

    def _draw_hud(self, img: np.ndarray, fps: float, mode_label: str) -> None:
        blend_rect(img, 0, 0, self.width, HUD_TOP_H, (30, 22, 18), 0.78)
        font = cv2.FONT_HERSHEY_SIMPLEX
        cv2.putText(img, f"SCORE: {self.score}", (20, 40), font, 0.85, (120, 255, 175), 2, cv2.LINE_AA)
        cv2.putText(img, f"BEST: {self.high_score}", (195, 40), font, 0.80, (120, 220, 255), 2, cv2.LINE_AA)

        self._draw_button(img, "levels", f"LV.{self.level_index + 1} {self.level.name}", (350, 12, 540, 48), self.level.accent_bgr, 0.50)
        self._draw_button(img, "chars", f"SKIN: {self.character.name}", (552, 12, 718, 48), self.character.accent_bgr, 0.50)
        self._draw_button(img, "restart", "RESTART (R)", (730, 12, 862, 48), (120, 255, 175), 0.49)
        self._draw_button(img, "pause", "RESUME" if self.paused else "PAUSE", (874, 12, 964, 48), (255, 210, 90), 0.49)

        fps_text = f"FPS: {int(round(fps))}"
        (fps_w, _), _ = cv2.getTextSize(fps_text, font, 0.60, 2)
        fps_x = self.width - fps_w - 20
        cv2.putText(img, fps_text, (fps_x, 39), font, 0.60, (200, 205, 215), 2, cv2.LINE_AA)

        if self.combo_count >= 2 and self.combo_timer > 0.0 and not self.game_over and not self.won:
            ctext = f"COMBO x{self.combo_count}"
            (cw, _), _ = cv2.getTextSize(ctext, font, 0.62, 2)
            cx = fps_x - cw - 22
            cv2.putText(img, ctext, (cx, 33), font, 0.62, (80, 225, 255), 2, cv2.LINE_AA)
            bar_frac = max(0.0, min(1.0, self.combo_timer / self.combo_window))
            cv2.rectangle(img, (cx, 39), (cx + cw, 45), (55, 50, 48), -1)
            cv2.rectangle(img, (cx, 39), (cx + int(cw * bar_frac), 45), (80, 225, 255), -1)

        foot_y = self.height - HUD_BOTTOM_H
        blend_rect(img, 0, foot_y, self.width, self.height, (30, 22, 18), 0.72)
        sound_state = "ON" if self.sound.enabled else "OFF"
        sens_name = self.sensitivity[0]
        hint = (
            f"R: Restart   L/1-4: Levels   C: Skin   P/Space: Pause   "
            f"S: Sens ({sens_name})   M: Sound ({sound_state})   Q/Esc: Quit"
        )
        cv2.putText(img, hint, (20, self.height - 13), font, 0.52, (220, 225, 235), 1, cv2.LINE_AA)

    def _draw_level_menu(self, img: np.ndarray) -> None:
        blend_rect(img, 0, 0, self.width, self.height, (16, 12, 10), 0.68)
        card_w, card_h = min(760, self.width - 80), min(470, self.height - 130)
        cx, cy = self.width // 2, self.height // 2
        x1, y1, x2, y2 = cx - card_w // 2, cy - card_h // 2, cx + card_w // 2, cy + card_h // 2

        cv2.rectangle(img, (x1, y1), (x2, y2), (42, 32, 26), -1, cv2.LINE_AA)
        cv2.rectangle(img, (x1, y1), (x2, y2), (120, 220, 255), 3, cv2.LINE_AA)

        font = cv2.FONT_HERSHEY_SIMPLEX
        title = "SELECT LEVEL"
        (tw, _), _ = cv2.getTextSize(title, font, 1.25, 3)
        cv2.putText(img, title, (cx - tw // 2, y1 + 56), font, 1.25, (120, 220, 255), 3, cv2.LINE_AA)

        gap, pad_x = 20, 34
        tile_w = (card_w - 2 * pad_x - gap) // 2
        tile_h = (card_h - 165 - gap) // 2
        start_y = y1 + 82

        for i, lv in enumerate(LEVELS):
            col, row = i % 2, i // 2
            tx1 = x1 + pad_x + col * (tile_w + gap)
            ty1 = start_y + row * (tile_h + gap)
            tx2, ty2 = tx1 + tile_w, ty1 + tile_h
            btn_id = f"level_{i}"
            self.buttons[btn_id] = (tx1, ty1, tx2, ty2)

            active = i == self.level_index
            hovered = self.hover_button == btn_id
            bg = (68, 52, 42) if hovered else ((56, 46, 38) if active else (46, 36, 30))
            cv2.rectangle(img, (tx1, ty1), (tx2, ty2), bg, -1, cv2.LINE_AA)
            cv2.rectangle(img, (tx1, ty1), (tx2, ty2), lv.accent_bgr, 3 if (active or hovered) else 1, cv2.LINE_AA)

            cv2.putText(img, f"[{i + 1}] {lv.name}", (tx1 + 18, ty1 + 38), font, 0.78, lv.accent_bgr, 2, cv2.LINE_AA)
            cv2.putText(img, lv.tagline, (tx1 + 18, ty1 + 70), font, 0.52, (220, 225, 235), 1, cv2.LINE_AA)
            best_lv = self.level_scores.get(i, 0)
            cleared = "  CLEARED!" if best_lv >= lv.target_score else ""
            cv2.putText(img, f"BEST: {best_lv}{cleared}", (tx1 + 18, ty2 - 18), font, 0.50, (145, 255, 185) if cleared else (165, 215, 255), 1, cv2.LINE_AA)

        self._draw_button(img, "close_levels", "CLOSE (L / ESC)", (cx - 105, y2 - 58, cx + 105, y2 - 18), (200, 210, 225), 0.56)

    def _draw_char_menu(self, img: np.ndarray) -> None:
        blend_rect(img, 0, 0, self.width, self.height, (16, 12, 10), 0.68)
        card_w, card_h = min(760, self.width - 80), min(470, self.height - 130)
        cx, cy = self.width // 2, self.height // 2
        x1, y1, x2, y2 = cx - card_w // 2, cy - card_h // 2, cx + card_w // 2, cy + card_h // 2

        cv2.rectangle(img, (x1, y1), (x2, y2), (42, 32, 26), -1, cv2.LINE_AA)
        cv2.rectangle(img, (x1, y1), (x2, y2), self.character.accent_bgr, 3, cv2.LINE_AA)

        font = cv2.FONT_HERSHEY_SIMPLEX
        title = "SELECT CHARACTER"
        (tw, _), _ = cv2.getTextSize(title, font, 1.2, 3)
        cv2.putText(img, title, (cx - tw // 2, y1 + 56), font, 1.2, self.character.accent_bgr, 3, cv2.LINE_AA)

        gap, pad_x = 20, 34
        tile_w = (card_w - 2 * pad_x - gap) // 2
        tile_h = (card_h - 165 - gap) // 2
        start_y = y1 + 82

        for i, ch in enumerate(CHARACTERS):
            col, row = i % 2, i // 2
            tx1 = x1 + pad_x + col * (tile_w + gap)
            ty1 = start_y + row * (tile_h + gap)
            tx2, ty2 = tx1 + tile_w, ty1 + tile_h
            btn_id = f"char_{i}"
            self.buttons[btn_id] = (tx1, ty1, tx2, ty2)

            active = i == self.character_index
            hovered = self.hover_button == btn_id
            bg = (68, 52, 42) if hovered else ((56, 46, 38) if active else (46, 36, 30))
            cv2.rectangle(img, (tx1, ty1), (tx2, ty2), bg, -1, cv2.LINE_AA)
            cv2.rectangle(img, (tx1, ty1), (tx2, ty2), ch.accent_bgr, 3 if (active or hovered) else 1, cv2.LINE_AA)

            sw_y = ty1 + 42
            cv2.line(img, (tx2 - 96, sw_y), (tx2 - 36, sw_y), ch.outline_bgr, 22, cv2.LINE_AA)
            cv2.line(img, (tx2 - 96, sw_y), (tx2 - 36, sw_y), ch.tail_bgr, 14, cv2.LINE_AA)
            cv2.circle(img, (tx2 - 36, sw_y), 13, ch.outline_bgr, -1, cv2.LINE_AA)
            cv2.circle(img, (tx2 - 36, sw_y), 10, ch.head_bgr, -1, cv2.LINE_AA)

            cv2.putText(img, ch.name, (tx1 + 18, ty1 + 42), font, 0.80, ch.accent_bgr, 2, cv2.LINE_AA)
            cv2.putText(img, ch.perk, (tx1 + 18, ty1 + 76), font, 0.54, (220, 225, 235), 1, cv2.LINE_AA)
            cv2.putText(img, "EQUIPPED" if active else "CLICK TO EQUIP", (tx1 + 18, ty2 - 18), font, 0.50, (175, 220, 255), 1, cv2.LINE_AA)

        self._draw_button(img, "close_chars", "CLOSE (C / ESC)", (cx - 105, y2 - 58, cx + 105, y2 - 18), (200, 210, 225), 0.56)

    def _draw_victory_card(self, img: np.ndarray) -> None:
        blend_rect(img, 0, 0, self.width, self.height, (12, 22, 16), 0.52)
        card_w, card_h = min(600, self.width - 60), 370
        cx, cy = self.width // 2, self.height // 2
        x1, y1, x2, y2 = cx - card_w // 2, cy - card_h // 2, cx + card_w // 2, cy + card_h // 2

        cv2.rectangle(img, (x1, y1), (x2, y2), (38, 46, 32), -1, cv2.LINE_AA)
        cv2.rectangle(img, (x1, y1), (x2, y2), (90, 235, 255), 4, cv2.LINE_AA)

        font = cv2.FONT_HERSHEY_SIMPLEX
        title = "YOU WIN!"
        (tw, _), _ = cv2.getTextSize(title, font, 1.75, 5)
        cv2.putText(img, title, (cx - tw // 2, y1 + 78), font, 1.75, (90, 235, 255), 5, cv2.LINE_AA)

        sub = f"LV.{self.level_index + 1} {self.level.name} CLEARED!"
        (sw, _), _ = cv2.getTextSize(sub, font, 0.85, 2)
        cv2.putText(img, sub, (cx - sw // 2, y1 + 126), font, 0.85, (120, 255, 175), 2, cv2.LINE_AA)

        stats = f"Score: {self.score}   Best: {self.high_score}   Quests: {self.missions_completed}"
        (stw, _), _ = cv2.getTextSize(stats, font, 0.74, 2)
        cv2.putText(img, stats, (cx - stw // 2, y1 + 178), font, 0.74, (240, 245, 250), 2, cv2.LINE_AA)

        if self.new_record:
            rec = "NEW HIGH SCORE!"
            (rw, _), _ = cv2.getTextSize(rec, font, 0.78, 2)
            cv2.putText(img, rec, (cx - rw // 2, y1 + 224), font, 0.78, (120, 255, 175), 2, cv2.LINE_AA)

        btn_y1, btn_y2 = y2 - 84, y2 - 30
        if self.level_index < len(LEVELS) - 1:
            self._draw_button(img, "next_level", "NEXT LEVEL (N)", (cx - 265, btn_y1, cx - 55, btn_y2), (90, 235, 255), 0.56, (44, 68, 52))
            self._draw_button(img, "restart", "REPLAY (R)", (cx - 42, btn_y1, cx + 108, btn_y2), (120, 255, 175), 0.52, (46, 62, 50))
            self._draw_button(img, "levels", "LEVELS (L)", (cx + 120, btn_y1, cx + 265, btn_y2), self.level.accent_bgr, 0.52, (56, 48, 42))
        else:
            self._draw_button(img, "restart", "PLAY AGAIN (R)", (cx - 210, btn_y1, cx - 10, btn_y2), (120, 255, 175), 0.56, (46, 68, 52))
            self._draw_button(img, "levels", "LEVELS (L)", (cx + 10, btn_y1, cx + 210, btn_y2), self.level.accent_bgr, 0.56, (56, 48, 42))

    def _draw_game_over_card(self, img: np.ndarray) -> None:
        blend_rect(img, 0, 0, self.width, self.height, (18, 12, 10), 0.44)
        card_w = min(580, self.width - 60)
        card_h = 370 if self.new_record else 330
        cx, cy = self.width // 2, self.height // 2
        x1, y1, x2, y2 = cx - card_w // 2, cy - card_h // 2, cx + card_w // 2, cy + card_h // 2

        cv2.rectangle(img, (x1, y1), (x2, y2), (46, 34, 28), -1, cv2.LINE_AA)
        cv2.rectangle(img, (x1, y1), (x2, y2), (90, 100, 255), 3, cv2.LINE_AA)

        font = cv2.FONT_HERSHEY_SIMPLEX
        (tw, _), _ = cv2.getTextSize("GAME OVER", font, 1.45, 4)
        cv2.putText(img, "GAME OVER", (cx - tw // 2, y1 + 62), font, 1.45, (90, 100, 255), 4, cv2.LINE_AA)

        # Loud, crystal-clear cause of death banner!
        reason = f"CAUSE: {self.game_over_reason}"
        (rw, _), _ = cv2.getTextSize(reason, font, 0.86, 2)
        blend_rect(img, cx - rw // 2 - 18, y1 + 84, cx + rw // 2 + 18, y1 + 128, (34, 26, 86), 0.90)
        cv2.rectangle(img, (cx - rw // 2 - 18, y1 + 84), (cx + rw // 2 + 18, y1 + 128), (95, 110, 255), 2, cv2.LINE_AA)
        cv2.putText(img, reason, (cx - rw // 2, y1 + 115), font, 0.86, (255, 240, 240), 2, cv2.LINE_AA)

        stats = f"Score: {self.score} / {self.level.target_score}    Best: {self.high_score}"
        (sw, _), _ = cv2.getTextSize(stats, font, 0.78, 2)
        cv2.putText(img, stats, (cx - sw // 2, y1 + 178), font, 0.78, (240, 245, 250), 2, cv2.LINE_AA)

        if self.new_record:
            rec = "NEW HIGH SCORE!"
            (nrw, _), _ = cv2.getTextSize(rec, font, 0.78, 2)
            cv2.putText(img, rec, (cx - nrw // 2, y1 + 220), font, 0.78, (120, 255, 175), 2, cv2.LINE_AA)

        btn_y1, btn_y2 = y2 - 80, y2 - 28
        self._draw_button(img, "restart", "RESTART (R)", (cx - 255, btn_y1, cx - 85, btn_y2), (120, 255, 175), 0.54, (46, 70, 50))
        self._draw_button(img, "levels", "LEVELS (L)", (cx - 75, btn_y1, cx + 80, btn_y2), self.level.accent_bgr, 0.54, (56, 48, 42))
        self._draw_button(img, "chars", "SKINS (C)", (cx + 90, btn_y1, cx + 255, btn_y2), self.character.accent_bgr, 0.54, (56, 48, 42))

    def _draw_paused_card(self, img: np.ndarray) -> None:
        blend_rect(img, 0, 0, self.width, self.height, (18, 12, 10), 0.55)
        card_w, card_h = min(520, self.width - 60), 235
        cx, cy = self.width // 2, self.height // 2
        x1, y1, x2, y2 = cx - card_w // 2, cy - card_h // 2, cx + card_w // 2, cy + card_h // 2

        cv2.rectangle(img, (x1, y1), (x2, y2), (46, 34, 28), -1, cv2.LINE_AA)
        cv2.rectangle(img, (x1, y1), (x2, y2), (80, 200, 255), 3, cv2.LINE_AA)

        font = cv2.FONT_HERSHEY_SIMPLEX
        (tw, _), _ = cv2.getTextSize("PAUSED", font, 1.45, 4)
        cv2.putText(img, "PAUSED", (cx - tw // 2, y1 + 78), font, 1.45, (80, 200, 255), 4, cv2.LINE_AA)
        self._draw_button(img, "pause", "RESUME (P)", (cx - 225, y2 - 78, cx - 80, y2 - 28), (80, 200, 255), 0.52)
        self._draw_button(img, "levels", "LEVELS (L)", (cx - 70, y2 - 78, cx + 75, y2 - 28), self.level.accent_bgr, 0.52)
        self._draw_button(img, "chars", "SKINS (C)", (cx + 85, y2 - 78, cx + 225, y2 - 28), self.character.accent_bgr, 0.52)

    def render(self, frame: np.ndarray, fps: float = 0.0, mode_label: str = "HAND") -> np.ndarray:
        self.buttons = {}
        if frame.shape[1] != self.width or frame.shape[0] != self.height:
            img = cv2.resize(frame, (self.width, self.height), interpolation=cv2.INTER_LINEAR)
        else:
            img = frame.copy()

        self._draw_playfield_frame(img)
        self._draw_obstacles(img)
        self._draw_food(img)
        self._draw_npcs(img)
        self._draw_snake(img)
        self._draw_crash_marker(img)
        self._draw_effects(img)
        self._draw_hud(img, fps=fps, mode_label=mode_label)
        self._draw_goal_and_mission_pills(img)

        if self.level_menu_open:
            self._draw_level_menu(img)
        elif self.char_menu_open:
            self._draw_char_menu(img)
        elif self.won:
            self._draw_victory_card(img)
        elif self.game_over:
            self._draw_game_over_card(img)
        elif self.paused:
            self._draw_paused_card(img)
        elif not self.hand_detected and not self.points:
            tip = "Eat donuts to reach GOAL  |  Dodge orange NPCs & walls!"
            font = cv2.FONT_HERSHEY_SIMPLEX
            (tw, _), _ = cv2.getTextSize(tip, font, 0.72, 2)
            tx = (self.width - tw) // 2
            ty = self.height - HUD_BOTTOM_H - 36
            cv2.putText(img, tip, (tx + 1, ty + 1), font, 0.72, (15, 15, 15), 4, cv2.LINE_AA)
            cv2.putText(img, tip, (tx, ty), font, 0.72, (240, 245, 255), 2, cv2.LINE_AA)

        return img


# ---------------------------------------------------------------------------
# Hand Detector wrapper (compatible with cvzone 2.0 & Unicode Windows paths)
# ---------------------------------------------------------------------------


def ensure_hand_model(
    model_path: Path = MODEL_PATH,
    url: str = HAND_MODEL_URL,
    retries: int = 3,
    min_bytes: int = MIN_HAND_MODEL_BYTES,
) -> Path:
    if model_path.exists() and model_path.stat().st_size >= min_bytes:
        return model_path

    if model_path.exists():
        print(f"[WARN] Removing incomplete model file ({model_path.stat().st_size} bytes): {model_path.name}")
        try:
            model_path.unlink()
        except OSError:
            pass

    tmp_path = Path(tempfile.gettempdir()) / f"{model_path.name}.part"
    last_err: Optional[Exception] = None

    for attempt in range(1, retries + 1):
        try:
            existing = tmp_path.stat().st_size if tmp_path.exists() else 0
            headers = {"Range": f"bytes={existing}-"} if existing > 0 else {}
            req = Request(url, headers=headers)
            print(f"Downloading hand tracking model ({attempt}/{retries})...")
            with urlopen(req, timeout=30) as resp:
                status = getattr(resp, "status", 200)
                if status == 206 and existing > 0:
                    mode = "ab"
                    content_range = resp.headers.get("Content-Range", "")
                    total = (
                        int(content_range.split("/")[-1])
                        if "/" in content_range and content_range.split("/")[-1].isdigit()
                        else None
                    )
                else:
                    mode = "wb"
                    existing = 0
                    cl = resp.headers.get("Content-Length")
                    total = int(cl) if cl and cl.isdigit() else None

                downloaded = existing
                with open(tmp_path, mode) as out:
                    while True:
                        chunk = resp.read(256 * 1024)
                        if not chunk:
                            break
                        out.write(chunk)
                        downloaded += len(chunk)

            if total is not None and downloaded != total:
                raise IOError(f"incomplete download: got {downloaded} / {total} bytes")
            if downloaded < min_bytes:
                raise IOError(f"downloaded file too small: {downloaded} bytes")

            model_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(tmp_path), str(model_path))
            print(f"Model download complete ({downloaded / 1_048_576:.1f} MB).")
            return model_path
        except (OSError, URLError) as err:
            last_err = err
            print(f"[WARN] Download attempt {attempt} failed: {err}")
            if attempt < retries:
                time.sleep(1.5 * attempt)

    raise RuntimeError(f"Failed to download {model_path.name} after {retries} attempts: {last_err}")


def draw_hand_skeleton(
    img: np.ndarray,
    landmarks: list[tuple[float, float]],
    color: tuple[int, int, int] = (235, 210, 120),
) -> None:
    h, w = img.shape[:2]
    pts = [(int(round(x * w)), int(round(y * h))) for x, y in landmarks]
    for a, b in HAND_CONNECTIONS:
        if a < len(pts) and b < len(pts):
            cv2.line(img, pts[a], pts[b], color, 2, cv2.LINE_AA)
    for i, pt in enumerate(pts):
        radius = 6 if i == 8 else 3
        dot_color = (120, 255, 175) if i == 8 else (255, 255, 255)
        cv2.circle(img, pt, radius, dot_color, -1, cv2.LINE_AA)


class SafeHandTracker:
    def __init__(
        self,
        detection_con: float = 0.45,
        min_track_con: float = 0.40,
        detect_max_width: int = 640,
    ) -> None:
        self._cvzone_detector = None
        self._mp_detector = None
        self._mp = None
        self._timestamp_ms = 0
        self.detect_max_width = detect_max_width

        model_path = ensure_hand_model(MODEL_PATH)

        try:
            import mediapipe as mp
            from mediapipe.tasks import python as mp_python
            from mediapipe.tasks.python import vision

            base_options = mp_python.BaseOptions(model_asset_buffer=model_path.read_bytes())
            options = vision.HandLandmarkerOptions(
                base_options=base_options,
                num_hands=1,
                min_hand_detection_confidence=detection_con,
                min_hand_presence_confidence=detection_con,
                min_tracking_confidence=min_track_con,
                running_mode=vision.RunningMode.VIDEO,
            )
            self._mp_detector = vision.HandLandmarker.create_from_options(options)
            self._mp = mp
            return
        except Exception as mp_err:
            from cvzone.HandTrackingModule import HandDetector

            try:
                self._cvzone_detector = HandDetector(
                    detectionCon=detection_con,
                    minTrackCon=min_track_con,
                    maxHands=1,
                )
            except Exception as cvz_err:
                raise RuntimeError(
                    f"Failed to initialize hand detector (mediapipe: {mp_err}; cvzone: {cvz_err})"
                ) from cvz_err

    def detect(
        self, img: np.ndarray
    ) -> tuple[Optional[tuple[float, float]], Optional[list[tuple[float, float]]]]:
        h, w = img.shape[:2]
        if w > self.detect_max_width:
            scale = self.detect_max_width / float(w)
            small = cv2.resize(
                img,
                (self.detect_max_width, max(1, int(round(h * scale)))),
                interpolation=cv2.INTER_AREA,
            )
        else:
            small = img

        if self._cvzone_detector is not None:
            hands, _ = self._cvzone_detector.findHands(small, draw=False, flipType=False)
            if not hands:
                return None, None
            sh, sw = small.shape[:2]
            lms = [(lm[0] / float(sw), lm[1] / float(sh)) for lm in hands[0]["lmList"]]
            return lms[8], lms

        img_rgb = cv2.cvtColor(small, cv2.COLOR_BGR2RGB)
        mp_image = self._mp.Image(image_format=self._mp.ImageFormat.SRGB, data=img_rgb)
        self._timestamp_ms = max(self._timestamp_ms + 1, int(time.monotonic() * 1000))
        result = self._mp_detector.detect_for_video(mp_image, self._timestamp_ms)
        if not result.hand_landmarks:
            return None, None

        lms = [(float(lm.x), float(lm.y)) for lm in result.hand_landmarks[0]]
        return lms[8], lms

    def close(self) -> None:
        if self._mp_detector is not None:
            try:
                self._mp_detector.close()
            except Exception:
                pass


def open_camera(camera_index: int, width: int, height: int) -> Optional[cv2.VideoCapture]:
    backends = []
    if hasattr(cv2, "CAP_DSHOW"):
        backends.append(cv2.CAP_DSHOW)
    if hasattr(cv2, "CAP_MSMF"):
        backends.append(cv2.CAP_MSMF)
    backends.append(cv2.CAP_ANY)

    fallback_cap: Optional[cv2.VideoCapture] = None
    for backend in backends:
        cap = cv2.VideoCapture(camera_index, backend)
        if not cap.isOpened():
            cap.release()
            continue
        if hasattr(cv2, "CAP_DSHOW") and backend == cv2.CAP_DSHOW:
            cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
        cap.set(cv2.CAP_PROP_FPS, 30)
        if hasattr(cv2, "CAP_PROP_BUFFERSIZE"):
            cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)

        ok, frame = False, None
        for _ in range(6):
            ok, frame = cap.read()
            if ok and frame is not None and frame.max() > 0:
                actual_w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
                actual_h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
                print(f"[INFO] Camera opened: {actual_w}x{actual_h} (backend={backend})")
                if fallback_cap is not None:
                    fallback_cap.release()
                return cap

        if ok and frame is not None:
            print(f"[WARN] Camera backend={backend} returned only black frames (may be busy in another app).")
            if fallback_cap is None:
                fallback_cap = cap
                continue
        cap.release()

    return fallback_cap


def make_grid_background(width: int, height: int) -> np.ndarray:
    bg = np.full((height, width, 3), (36, 28, 24), dtype=np.uint8)
    step = 48
    for x in range(0, width, step):
        cv2.line(bg, (x, 0), (x, height), (52, 40, 34), 1)
    for y in range(0, height, step):
        cv2.line(bg, (0, y), (width, y), (52, 40, 34), 1)
    return bg


def parse_args(argv: Optional[list[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="AI Virtual Snake Game (hand or mouse control)")
    parser.add_argument("--camera", type=int, default=0, help="Webcam index (default: 0)")
    parser.add_argument("--width", type=int, default=1280, help="Window width (default: 1280)")
    parser.add_argument("--height", type=int, default=720, help="Window height (default: 720)")
    parser.add_argument("--level", type=int, default=1, help="Starting level 1-4 (default: 1)")
    parser.add_argument("--mouse", action="store_true", help="Use mouse cursor instead of webcam")
    parser.add_argument("--no-sound", action="store_true", help="Disable sound effects")
    return parser.parse_args(argv)


def main(argv: Optional[list[str]] = None) -> int:
    args = parse_args(argv)
    sound = SoundPlayer(enabled=not args.no_sound)
    start_level = max(0, min(len(LEVELS) - 1, args.level - 1))
    game = SnakeGame(width=args.width, height=args.height, sound=sound, level_index=start_level)
    key_poller = WindowsKeyPoller(WINDOW_NAME)

    use_mouse = args.mouse
    cap: Optional[cv2.VideoCapture] = None
    tracker: Optional[SafeHandTracker] = None
    show_skeleton = False

    if not use_mouse:
        cap = open_camera(args.camera, args.width, args.height)
        if cap is None:
            print(f"[INFO] Webcam #{args.camera} unavailable. Falling back to mouse control mode.")
            use_mouse = True
        else:
            try:
                tracker = SafeHandTracker()
            except Exception as err:
                print(f"[INFO] Hand tracking unavailable ({err}). Falling back to mouse mode.")
                cap.release()
                cap = None
                use_mouse = True

    cv2.namedWindow(WINDOW_NAME, cv2.WINDOW_NORMAL)
    cv2.resizeWindow(WINDOW_NAME, args.width, args.height)

    mouse_pos: list[Optional[tuple[float, float]]] = [None]
    pending_clicks: list[tuple[int, int]] = []
    mouse_bg = make_grid_background(args.width, args.height) if use_mouse else None

    def _on_mouse(event: int, x: int, y: int, _flags: int, _param: object) -> None:
        if event == cv2.EVENT_MOUSEMOVE:
            mouse_pos[0] = (float(x), float(y))
            game.handle_hover(x, y)
        elif event == cv2.EVENT_LBUTTONDOWN:
            pending_clicks.append((x, y))

    cv2.setMouseCallback(WINDOW_NAME, _on_mouse)

    mode_label = "MOUSE" if use_mouse else "HAND"
    last_time = time.perf_counter()
    fps = 30.0

    print(
        f"Starting AI Virtual Snake Game in {mode_label} mode "
        f"(LV.{game.level_index + 1} {game.level.name}, GOAL: {game.level.target_score}, SKIN: {game.character.name})."
    )
    print("Controls: R/Enter = Restart, N = Next Level (on Win), L/1-4 = Levels, C = Character, P/Space = Pause, S = Sensitivity, M = Sound, Q/Esc = Quit")

    def _dispatch_action(action: str) -> bool:
        nonlocal show_skeleton
        if action == "q":
            return False
        if action == "esc":
            if game.level_menu_open or game.char_menu_open:
                game.level_menu_open = False
                game.char_menu_open = False
                return True
            return False
        if action == "r":
            game.level_menu_open = False
            game.char_menu_open = False
            game.reset()
        elif action == "n" and game.won and game.level_index < len(LEVELS) - 1:
            lv = game.next_level()
            print(f"[INFO] Switched to LV.{lv.index + 1} {lv.name}")
        elif action == "enter" and (game.game_over or game.won):
            game.level_menu_open = False
            game.char_menu_open = False
            game.reset()
        elif action == "l":
            game.toggle_level_menu()
        elif action == "c":
            game.toggle_char_menu()
        elif action in ("p", "space"):
            game.toggle_pause()
        elif action == "s":
            print(f"[INFO] Sensitivity: {game.cycle_sensitivity()}")
        elif action == "g":
            show_skeleton = not show_skeleton
        elif action == "m":
            sound.toggle()
        elif action in ("1", "2", "3", "4"):
            if game.char_menu_open:
                ch = game.select_character(int(action) - 1)
                print(f"[INFO] Equipped character: {ch.name}")
            else:
                lv = game.select_level(int(action) - 1)
                print(f"[INFO] Switched to LV.{lv.index + 1} {lv.name}")
        return True

    try:
        while True:
            now = time.perf_counter()
            dt = max(1e-3, now - last_time)
            last_time = now
            fps = fps * 0.9 + (1.0 / dt) * 0.1

            while pending_clicks:
                cx, cy = pending_clicks.pop(0)
                clicked = game.handle_click(cx, cy)
                if clicked and (clicked.startswith("level_") or clicked == "next_level"):
                    print(f"[INFO] Switched to LV.{game.level_index + 1} {game.level.name}")
                elif clicked and clicked.startswith("char_"):
                    print(f"[INFO] Equipped character: {game.character.name}")

            if use_mouse:
                frame = mouse_bg
                target = mouse_pos[0]
            else:
                assert cap is not None and tracker is not None
                ok, raw_frame = cap.read()
                if not ok:
                    print("[WARN] Failed to read frame from camera.")
                    break
                frame = cv2.flip(raw_frame, 1)
                if frame.shape[1] != args.width or frame.shape[0] != args.height:
                    frame = cv2.resize(frame, (args.width, args.height), interpolation=cv2.INTER_LINEAR)

                tip_norm, landmarks = tracker.detect(frame)
                if tip_norm is not None:
                    _, (mx, my), _, _ = game.sensitivity
                    target = map_active_zone(tip_norm[0], tip_norm[1], args.width, args.height, mx, my)
                    if show_skeleton and landmarks is not None:
                        draw_hand_skeleton(frame, landmarks)
                else:
                    target = None

            game.update(target, dt=dt)
            canvas = game.render(frame, fps=fps, mode_label=mode_label)
            cv2.imshow(WINDOW_NAME, canvas)

            actions: list[str] = []
            key = cv2.waitKey(1) & 0xFF
            if key != 255:
                if key in (ord("q"), ord("Q")):
                    actions.append("q")
                elif key == 27:
                    actions.append("esc")
                elif key in (ord("r"), ord("R")):
                    actions.append("r")
                elif key in (ord("n"), ord("N")):
                    actions.append("n")
                elif key in (10, 13):
                    actions.append("enter")
                elif key in (ord("l"), ord("L")):
                    actions.append("l")
                elif key in (ord("c"), ord("C")):
                    actions.append("c")
                elif key in (ord("p"), ord("P")):
                    actions.append("p")
                elif key == ord(" "):
                    actions.append("space")
                elif key in (ord("s"), ord("S")):
                    actions.append("s")
                elif key in (ord("g"), ord("G")):
                    actions.append("g")
                elif key in (ord("m"), ord("M")):
                    actions.append("m")
                elif key in (ord("1"), ord("2"), ord("3"), ord("4")):
                    actions.append(chr(key))

            for a in key_poller.poll():
                if a not in actions:
                    actions.append(a)

            keep_running = True
            for a in actions:
                if not _dispatch_action(a):
                    keep_running = False
                    break
            if not keep_running:
                break

            if cv2.getWindowProperty(WINDOW_NAME, cv2.WND_PROP_VISIBLE) < 1:
                break
    finally:
        if tracker is not None:
            tracker.close()
        if cap is not None:
            cap.release()
        cv2.destroyAllWindows()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
