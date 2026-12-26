from __future__ import annotations

import math
import random
from pathlib import Path

import numpy as np

from main import (
    CHARACTERS,
    DEFAULT_FOOD_PATH,
    HUD_BOTTOM_H,
    HUD_TOP_H,
    LEVELS,
    PLAY_PADDING,
    SnakeGame,
    SoundPlayer,
    build_level_obstacles,
    crop_to_alpha,
    load_food_sprite,
    load_high_score,
    map_active_zone,
    overlay_bgra,
    point_in_rect,
    point_to_segment_distance,
    save_high_score,
)


def _make_game(tmp_path: Path) -> SnakeGame:
    sprite = np.zeros((40, 40, 4), dtype=np.uint8)
    sprite[:, :] = (0, 180, 255, 255)
    return SnakeGame(
        width=800,
        height=600,
        food_sprite=sprite,
        high_score_path=tmp_path / "high_score.json",
        sound=SoundPlayer(enabled=False),
        rng=random.Random(0),
        smoothing=1.0,  # direct position updates for deterministic tests
        min_step=2.0,
    )


def test_load_food_sprite_from_project_asset():
    assert DEFAULT_FOOD_PATH.exists()
    sprite = load_food_sprite(DEFAULT_FOOD_PATH, target_size=64)
    assert sprite.ndim == 3
    assert sprite.shape[2] == 4
    assert max(sprite.shape[:2]) == 64
    assert sprite[:, :, 3].max() > 0


def test_crop_to_alpha_removes_empty_border():
    img = np.zeros((100, 100, 4), dtype=np.uint8)
    img[30:50, 40:70, 3] = 255
    cropped = crop_to_alpha(img)
    assert cropped.shape == (20, 30, 4)


def test_overlay_bgra_clips_safely_at_edges():
    canvas = np.zeros((100, 100, 3), dtype=np.uint8)
    sprite = np.full((40, 40, 4), (0, 255, 0, 255), dtype=np.uint8)
    out = overlay_bgra(canvas, sprite, 0, 0)
    assert out.shape == (100, 100, 3)
    assert out[0, 0].tolist() == [0, 255, 0]
    assert out[50, 50].tolist() == [0, 0, 0]


def test_point_to_segment_distance():
    assert math.isclose(point_to_segment_distance(5, 3, 0, 0, 10, 0), 3.0)
    assert math.isclose(point_to_segment_distance(-4, 3, 0, 0, 10, 0), 5.0)
    assert math.isclose(point_to_segment_distance(5, 5, 5, 5, 5, 5), 0.0)


def test_hand_lost_prevents_teleport(tmp_path: Path):
    game = _make_game(tmp_path)
    game.update((100, 100))
    game.update((120, 100))
    prev_len = game.current_length
    game.notify_hand_lost()
    # Re-enter far away; should anchor without adding a huge jump segment
    game.update((600, 500))
    assert math.isclose(game.current_length, prev_len)
    assert game.previous_head == (600.0, 500.0)


def test_eating_food_increments_score_and_persists_high_score(tmp_path: Path):
    game = _make_game(tmp_path)
    game.food_pos = (200, 200)
    old_allowed = game.allowed_length
    game.update((180, 200))
    game.update((200, 200))
    assert game.score == 1
    assert game.high_score == 1
    assert game.new_record is True
    assert game.allowed_length > old_allowed
    assert load_high_score(tmp_path / "high_score.json") == 1


def test_self_collision_triggers_game_over(tmp_path: Path):
    game = _make_game(tmp_path)
    game.allowed_length = 1000.0
    game.spawn_grace = 0.0
    # Draw a closed loop back into the first segment
    waypoints = [
        (200, 200),
        (260, 200),
        (320, 200),
        (380, 200),
        (380, 260),
        (380, 320),
        (320, 320),
        (260, 320),
        (260, 260),
        (260, 200),
    ]
    for pt in waypoints:
        game.update(pt)
    assert game.game_over is True
    assert game.game_over_reason == "BIT YOUR OWN TAIL!"
    assert game.death_segment_idx is not None


def test_open_polyline_straight_line_does_not_false_collide(tmp_path: Path):
    game = _make_game(tmp_path)
    game.allowed_length = 500.0
    for x in range(100, 500, 20):
        game.update((x, 300))
    assert game.game_over is False


def test_reset_keeps_high_score(tmp_path: Path):
    game = _make_game(tmp_path)
    game.food_pos = (150, 150)
    game.update((130, 150))
    game.update((150, 150))
    assert game.high_score == 1
    game.game_over = True
    game.reset()
    assert game.score == 0
    assert game.game_over is False
    assert game.points == []
    assert game.high_score == 1


def test_pause_freezes_gameplay(tmp_path: Path):
    game = _make_game(tmp_path)
    game.update((100, 100))
    game.toggle_pause()
    assert game.paused is True
    game.update((300, 300))
    assert len(game.points) == 1


def test_render_produces_expected_frame(tmp_path: Path):
    game = _make_game(tmp_path)
    game.update((200, 200))
    game.update((240, 210))
    frame = np.zeros((600, 800, 3), dtype=np.uint8)
    rendered = game.render(frame, fps=30.0, mode_label="HAND")
    assert rendered.shape == (600, 800, 3)
    assert rendered.sum() > 0
    game.game_over = True
    rendered_over = game.render(frame, fps=30.0, mode_label="HAND")
    assert rendered_over.shape == (600, 800, 3)


def test_save_and_load_high_score_edge_cases(tmp_path: Path):
    path = tmp_path / "hs.json"
    assert load_high_score(path) == 0
    path.write_text("not json", encoding="utf-8")
    assert load_high_score(path) == 0
    save_high_score(7, path)
    assert load_high_score(path) == 7


def test_map_active_zone_reaches_playfield_edges():
    x_min, y_min = map_active_zone(0.10, 0.12, 1280, 720, 0.10, 0.12)
    x_max, y_max = map_active_zone(0.90, 0.88, 1280, 720, 0.10, 0.12)
    assert math.isclose(x_min, PLAY_PADDING)
    assert math.isclose(y_min, HUD_TOP_H + PLAY_PADDING)
    assert math.isclose(x_max, 1280 - PLAY_PADDING)
    assert math.isclose(y_max, 720 - HUD_BOTTOM_H - PLAY_PADDING)
    # Beyond active box clamps cleanly
    assert map_active_zone(0.0, 0.0, 1280, 720, 0.10, 0.12) == (x_min, y_min)
    assert map_active_zone(1.0, 1.0, 1280, 720, 0.10, 0.12) == (x_max, y_max)


def test_hand_lost_grace_period_avoids_border_freeze(tmp_path: Path):
    game = _make_game(tmp_path)
    game.update((200, 200))
    game.update((240, 200))
    # Brief single-frame drop near border keeps anchor intact
    game.update(None, dt=0.05)
    assert game.previous_head is not None
    # Sustained drop (dt capped at 0.2 per call) clears anchor to avoid teleporting on re-entry
    game.update(None, dt=0.15)
    game.update(None, dt=0.15)
    assert game.previous_head is None


def test_sensitivity_cycles_and_clamps_to_playfield(tmp_path: Path):
    game = _make_game(tmp_path)
    assert game.sensitivity[0] == "MED"
    assert game.cycle_sensitivity() == "HIGH"
    assert game.cycle_sensitivity() == "LOW"
    assert game.cycle_sensitivity() == "MED"

    game.update((-50, -50))
    assert game.previous_head == (float(game.play_left), float(game.play_top))
    game.update((9999, 9999))
    assert game.previous_head == (float(game.play_right), float(game.play_bottom))


def test_level_selection_and_obstacles(tmp_path: Path):
    game = _make_game(tmp_path)
    assert len(LEVELS) == 4
    assert game.obstacles == []

    game.select_level(1)
    assert game.level.name == "TWIN GATES"
    assert len(game.obstacles) == 2

    # Food must never spawn inside any obstacle
    for _ in range(25):
        fx, fy = game._pick_food_position()
        assert not any(point_in_rect(fx, fy, obs, pad=5.0) for obs in game.obstacles)

    # Entering an obstacle after spawn_grace triggers Game Over
    obs = game.obstacles[0]
    cx = (obs[0] + obs[2]) / 2
    cy = (obs[1] + obs[3]) / 2
    game.spawn_grace = 0.0
    game.update((obs[0] - 30, cy))
    game.update((cx, cy))
    assert game.game_over is True
    assert game.game_over_reason == "HIT BARRIER WALL!"
    assert game.death_obstacle == obs
    assert game.death_point is not None


def test_clickable_buttons_restart_and_level_menu(tmp_path: Path):
    game = _make_game(tmp_path)
    frame = np.zeros((600, 800, 3), dtype=np.uint8)
    game.game_over = True
    game.render(frame, fps=30.0, mode_label="HAND")

    assert "restart" in game.buttons
    rx1, ry1, rx2, ry2 = game.buttons["restart"]
    assert game.handle_click((rx1 + rx2) // 2, (ry1 + ry2) // 2) == "restart"
    assert game.game_over is False

    # Open level menu via top button, then click level 3
    lx1, ly1, lx2, ly2 = game.buttons["levels"]
    assert game.handle_click((lx1 + lx2) // 2, (ly1 + ly2) // 2) == "levels"
    assert game.level_menu_open is True
    game.render(frame, fps=30.0, mode_label="HAND")
    assert "level_2" in game.buttons
    bx1, by1, bx2, by2 = game.buttons["level_2"]
    assert game.handle_click((bx1 + bx2) // 2, (by1 + by2) // 2) == "level_2"
    assert game.level_index == 2
    assert game.level_menu_open is False


def test_level_multiplier_and_per_level_best(tmp_path: Path):
    game = _make_game(tmp_path)
    game.select_level(2)  # PILLARS, x2 pts
    game.food_pos = (400, 300)
    game.update((380, 300))
    game.update((400, 300))
    assert game.score == 2
    assert game.level_scores[2] == 2
    assert game.high_score == 2


def test_character_selection_and_perks(tmp_path: Path):
    game = _make_game(tmp_path)
    assert len(CHARACTERS) == 4
    base_eat = game.eat_distance
    base_combo = game.combo_window
    game.select_character(1)  # SAKURA: +12 eat radius
    assert game.character.id == "sakura"
    assert game.eat_distance > base_eat
    game.select_character(2)  # CYBER: +0.8s combo window
    assert game.character.id == "cyber"
    assert game.combo_window > base_combo


def test_combo_golden_food_shield_and_mission_reward(tmp_path: Path):
    game = _make_game(tmp_path)
    # First mission: Eat 3 snacks (+3 bonus on tier 0)
    assert game.mission.kind == "eat"
    for i in range(3):
        fx, fy = 200 + i * 60, 250
        game.food_type = "donut"
        game.food_pos = (fx, fy)
        game.update((fx - 20, fy))
        game.update((fx, fy))
    # 1 (x1) + 2 (x2) + 3 (x3) + 3 (mission reward) = 9
    assert game.combo_count == 3
    assert game.missions_completed == 1
    assert game.score == 9

    # Shield absorbs one wall hit without Game Over
    game.select_level(1)
    game.shield_active = True
    game.spawn_grace = 0.0
    obs = game.obstacles[0]
    cx, cy = (obs[0] + obs[2]) / 2, (obs[1] + obs[3]) / 2
    game.update((obs[0] - 30, cy))
    game.update((cx, cy))
    assert game.game_over is False
    assert game.shield_active is False


def test_victory_screen_and_npc_collision_cause(tmp_path: Path):
    game = _make_game(tmp_path)
    assert game.level.target_score == 10
    assert len(game.npcs) == 1

    # Hitting an NPC clearly reports which NPC and stores crash location
    npc = game.npcs[0]
    game.spawn_grace = 0.0
    game.update((npc.x - 40, npc.y))
    game.update((npc.x, npc.y))
    assert game.game_over is True
    assert "DRONE" in game.game_over_reason
    assert game.death_npc_id == npc.id
    assert game.death_point is not None

    # Reaching target_score triggers Victory screen!
    game.reset()
    game._award_points(10)
    assert game.won is True
    frame = np.zeros((600, 800, 3), dtype=np.uint8)
    game.render(frame, fps=30.0, mode_label="HAND")
    assert "next_level" in game.buttons
    nx1, ny1, nx2, ny2 = game.buttons["next_level"]
    assert game.handle_click((nx1 + nx2) // 2, (ny1 + ny2) // 2) == "next_level"
    assert game.level_index == 1
    assert game.won is False
