"""离线用样例截图验证检测，不模拟键鼠。"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import cv2

from src.config import load_config
from src.detect import Detector
from src.image_io import imread_unicode


def main() -> int:
    cfg = load_config(ROOT / "config.yaml")
    det = Detector(cfg, root=ROOT)
    samples = [
        ("gather", ROOT / "assets/sample_gather.jpg"),
        ("butcher", ROOT / "assets/sample_butcher.jpg"),
        ("enemy", ROOT / "assets/sample_enemy.jpg"),
        ("out_of_range", ROOT / "assets/sample_out_of_range.jpg"),
    ]
    ok = True
    for name, path in samples:
        if not path.exists():
            print(f"[SKIP] {name}: missing {path}")
            continue
        img = imread_unicode(path, cv2.IMREAD_COLOR)
        if img is None:
            print(f"[SKIP] {name}: failed to read {path}")
            ok = False
            continue
        result = det.analyze(img)
        print(f"=== {name} ({path.name}) {img.shape[1]}x{img.shape[0]} ===")
        print(
            f"  F={result.interact_found} score={result.interact_score:.3f} "
            f"OOR={result.out_of_range_found} oor_score={result.oor_score:.3f} "
            f"enemy={result.enemy_found} red={result.enemy_red_ratio:.5f} "
            f"markers={len(result.markers)}"
        )
        if name in ("gather", "butcher", "out_of_range") and not result.interact_found:
            print("  [WARN] expected interact prompt")
            ok = False
        if name == "enemy" and result.interact_found:
            print("  [WARN] unexpected interact on live enemy")
            ok = False
        if name == "enemy" and not result.enemy_found:
            print("  [WARN] expected enemy red bar")
            ok = False
        if name == "out_of_range" and not result.out_of_range_found:
            print("  [WARN] expected out-of-range toast")
            ok = False
        if name == "gather" and not result.markers:
            print("  [INFO] no white markers (optional)")
    print("RESULT:", "PASS" if ok else "CHECK WARNINGS")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
