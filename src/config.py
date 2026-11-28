from __future__ import annotations

from copy import deepcopy
from pathlib import Path
from typing import Any

import yaml

DEFAULTS: dict[str, Any] = {
    "interact_key": "f",
    "attack_button": "left",
    "move_forward_key": "w",
    "start_hotkey": "f8",
    "stop_hotkey": "f9",
    "press_interval_ms": 800,
    "attack_interval_ms": 120,
    "scan_interval_ms": 120,
    "wander_turn_pixels": 40,
    "seek_turn_gain": 0.35,
    "approach_ms": 280,
    "interact_stuck_count": 3,
    "patrol_leg_ms": 4500,
    "patrol_step_ms": 220,
    "patrol_turnaround_pixels": 520,
    "patrol_empty_ms": 5000,
    "patrol_arrive_grace_ms": 1800,
    "f_match_threshold": 0.72,
    "oor_match_threshold": 0.70,
    "enemy_red_ratio_min": 0.0010,
    "marker_min_area": 10,
    "marker_max_area": 220,
    "marker_min_center_dist_ratio": 0.10,
    "enable_interact": True,
    "enable_combat": True,
    "enable_seek_markers": False,
    "enable_wander": True,
    "enable_approach_on_oor": True,
    "enable_patrol": True,
    "enable_preview": False,
    "roi_interact": [0.30, 0.30, 0.70, 0.72],
    "roi_out_of_range": [0.55, 0.18, 0.99, 0.62],
    "roi_enemy": [0.25, 0.15, 0.75, 0.55],
    "roi_markers": [0.15, 0.15, 0.85, 0.70],
    "template_interact": "templates/interact_prompt.png",
    "template_oor_dir": "templates/out_of_range",
}


def load_config(path: str | Path | None = None) -> dict[str, Any]:
    cfg = deepcopy(DEFAULTS)
    if path is None:
        return cfg
    path = Path(path)
    if not path.exists():
        return cfg
    with path.open("r", encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    if not isinstance(data, dict):
        raise ValueError(f"配置文件格式错误: {path}")
    cfg.update(data)
    return cfg


def save_config(cfg: dict[str, Any], path: str | Path) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    # 只写已知键，保持可读
    out = {k: cfg.get(k, DEFAULTS.get(k)) for k in DEFAULTS}
    with path.open("w", encoding="utf-8") as f:
        yaml.safe_dump(out, f, allow_unicode=True, sort_keys=False)
