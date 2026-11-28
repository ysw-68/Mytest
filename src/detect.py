from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from src.image_io import imread_unicode


@dataclass
class DetectResult:
    interact_found: bool = False
    interact_score: float = 0.0
    interact_box: tuple[int, int, int, int] | None = None  # x,y,w,h in full image
    out_of_range_found: bool = False
    oor_score: float = 0.0
    oor_box: tuple[int, int, int, int] | None = None
    enemy_found: bool = False
    enemy_red_ratio: float = 0.0
    markers: list[tuple[int, int]] = field(default_factory=list)  # (cx, cy)
    annotated: np.ndarray | None = None


def _roi_slice(img: np.ndarray, roi: list[float]) -> tuple[np.ndarray, int, int]:
    h, w = img.shape[:2]
    x0 = max(0, int(w * roi[0]))
    y0 = max(0, int(h * roi[1]))
    x1 = min(w, int(w * roi[2]))
    y1 = min(h, int(h * roi[3]))
    return img[y0:y1, x0:x1], x0, y0


def _match_template_multiscale(
    haystack: np.ndarray,
    needle: np.ndarray,
    threshold: float,
    scales: list[float] | None = None,
) -> tuple[float, tuple[int, int, int, int] | None]:
    if haystack.size == 0 or needle.size == 0:
        return 0.0, None
    if len(haystack.shape) == 3:
        gray_h = cv2.cvtColor(haystack, cv2.COLOR_BGR2GRAY)
    else:
        gray_h = haystack
    if len(needle.shape) == 3:
        gray_n = cv2.cvtColor(needle, cv2.COLOR_BGR2GRAY)
    else:
        gray_n = needle

    if scales is None:
        # 覆盖 1080p/1440p 模板到更低分辨率窗口的缩放
        scales = [
            0.30, 0.34, 0.38, 0.42, 0.46, 0.50, 0.55, 0.60, 0.65, 0.72,
            0.80, 0.88, 1.0, 1.12, 1.25, 1.4, 1.6, 1.85, 2.2,
        ]

    best_score = -1.0
    best_box: tuple[int, int, int, int] | None = None
    nh, nw = gray_n.shape[:2]
    hh, hw = gray_h.shape[:2]

    for scale in scales:
        tw = max(8, int(nw * scale))
        th = max(8, int(nh * scale))
        if tw >= hw or th >= hh:
            continue
        resized = cv2.resize(gray_n, (tw, th), interpolation=cv2.INTER_AREA if scale < 1 else cv2.INTER_LINEAR)
        res = cv2.matchTemplate(gray_h, resized, cv2.TM_CCOEFF_NORMED)
        _, max_val, _, max_loc = cv2.minMaxLoc(res)
        if max_val > best_score:
            best_score = float(max_val)
            best_box = (max_loc[0], max_loc[1], tw, th)

    if best_score >= threshold and best_box is not None:
        return best_score, best_box
    return best_score if best_score > 0 else 0.0, best_box if best_score >= threshold else None


class Detector:
    def __init__(self, cfg: dict[str, Any], root: Path | None = None) -> None:
        self.cfg = cfg
        self.root = root or Path.cwd()
        self.interact_tmpls = self._load_interact_templates(cfg["template_interact"])
        self.oor_tmpls = self._load_dir_templates(cfg["template_oor_dir"])

    def _resolve(self, rel: str | Path) -> Path:
        p = Path(rel)
        return p if p.is_absolute() else self.root / p

    def _load_image(self, rel: str) -> np.ndarray | None:
        path = self._resolve(rel)
        if not path.exists():
            return None
        return imread_unicode(path, cv2.IMREAD_COLOR)

    def _load_interact_templates(self, primary: str) -> list[np.ndarray]:
        """加载主模板，并附带 templates/interact_prompt*.png 以提高多分辨率命中率。"""
        tmpls: list[np.ndarray] = []
        seen: set[str] = set()
        primary_path = self._resolve(primary)
        candidates = [primary_path]
        candidates.extend(sorted((self.root / "templates").glob("interact_prompt*.png")))
        candidates.extend(sorted((self.root / "templates").glob("interact_prompt*.jpg")))
        for path in candidates:
            key = str(path.resolve()) if path.exists() else ""
            if not key or key in seen:
                continue
            seen.add(key)
            img = imread_unicode(path, cv2.IMREAD_COLOR)
            if img is not None:
                tmpls.append(img)
        return tmpls

    def _load_dir_templates(self, rel_dir: str) -> list[np.ndarray]:
        d = self._resolve(rel_dir)
        if not d.is_dir():
            return []
        tmpls: list[np.ndarray] = []
        for path in sorted(d.glob("*.png")) + sorted(d.glob("*.jpg")):
            img = imread_unicode(path, cv2.IMREAD_COLOR)
            if img is not None:
                tmpls.append(img)
        return tmpls

    def reload_templates(self) -> None:
        self.interact_tmpls = self._load_interact_templates(self.cfg["template_interact"])
        self.oor_tmpls = self._load_dir_templates(self.cfg["template_oor_dir"])

    def detect_interact(self, frame: np.ndarray) -> tuple[bool, float, tuple[int, int, int, int] | None]:
        if not self.interact_tmpls:
            return False, 0.0, None
        roi, ox, oy = _roi_slice(frame, self.cfg["roi_interact"])
        thr = float(self.cfg["f_match_threshold"])
        best_score = 0.0
        best_box = None
        for tmpl in self.interact_tmpls:
            score, box = _match_template_multiscale(roi, tmpl, thr)
            if score > best_score:
                best_score = score
                if box is not None and score >= thr:
                    x, y, w, h = box
                    best_box = (x + ox, y + oy, w, h)
        return best_box is not None, best_score, best_box

    def detect_out_of_range(self, frame: np.ndarray) -> tuple[bool, float, tuple[int, int, int, int] | None]:
        if not self.oor_tmpls:
            return False, 0.0, None
        roi, ox, oy = _roi_slice(frame, self.cfg["roi_out_of_range"])
        best = 0.0
        best_box = None
        thr = float(self.cfg["oor_match_threshold"])
        for tmpl in self.oor_tmpls:
            score, box = _match_template_multiscale(
                roi,
                tmpl,
                thr,
                scales=[0.55, 0.7, 0.85, 1.0, 1.15, 1.35, 1.6],
            )
            if score > best:
                best = score
                if box is not None and score >= thr:
                    x, y, w, h = box
                    best_box = (x + ox, y + oy, w, h)
        return best_box is not None, best, best_box

    def detect_enemy(self, frame: np.ndarray) -> tuple[bool, float]:
        """用中上部细长红色区域近似活怪头顶血条。"""
        roi, _, _ = _roi_slice(frame, self.cfg["roi_enemy"])
        if roi.size == 0:
            return False, 0.0
        hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
        # 红色两段
        m1 = cv2.inRange(hsv, (0, 80, 80), (10, 255, 255))
        m2 = cv2.inRange(hsv, (170, 80, 80), (180, 255, 255))
        mask = cv2.bitwise_or(m1, m2)
        # 去掉过大块（玩家底栏等不在此 ROI 内），保留细长连通域
        n, labels, stats, _ = cv2.connectedComponentsWithStats(mask)
        good = 0
        for i in range(1, n):
            x, y, w, h, area = stats[i]
            if area < 12 or area > 8000:
                continue
            aspect = w / max(h, 1)
            if aspect >= 2.2 and h <= 18:
                good += area
        ratio = good / float(roi.shape[0] * roi.shape[1])
        # 也参考整体红像素，避免连通域过严
        raw_ratio = float(cv2.countNonZero(mask)) / float(roi.shape[0] * roi.shape[1])
        score = max(ratio, raw_ratio * 0.35)
        found = score >= float(self.cfg["enemy_red_ratio_min"])
        return found, score

    def detect_markers(self, frame: np.ndarray) -> list[tuple[int, int]]:
        roi, ox, oy = _roi_slice(frame, self.cfg["roi_markers"])
        if roi.size == 0:
            return []
        hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
        # 近白高亮小点（菱形标）；阈值略收紧，减少草地反光误检
        mask = cv2.inRange(hsv, (0, 0, 215), (180, 45, 255))
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel)
        n, labels, stats, cents = cv2.connectedComponentsWithStats(mask)
        markers: list[tuple[int, int]] = []
        min_a = int(self.cfg["marker_min_area"])
        max_a = int(self.cfg["marker_max_area"])
        fh, fw = frame.shape[:2]
        min_dist_ratio = float(self.cfg.get("marker_min_center_dist_ratio", 0.10))
        for i in range(1, n):
            x, y, w, h, area = stats[i]
            if area < min_a or area > max_a:
                continue
            if max(w, h) / max(min(w, h), 1) > 2.8:
                continue
            # 菱形标通常接近方形小斑
            if w < 3 or h < 3 or w > 28 or h > 28:
                continue
            cx = int(cents[i][0]) + ox
            cy = int(cents[i][1]) + oy
            # 忽略贴角色中心的高光（会一直“寻标”原地/往前冲）
            dist = ((cx - fw / 2) ** 2 + (cy - fh / 2) ** 2) ** 0.5
            if dist < min(fw, fh) * min_dist_ratio:
                continue
            # 忽略底部 UI 区
            if cy > fh * 0.78:
                continue
            markers.append((cx, cy))
        markers.sort(key=lambda p: (p[0] - fw / 2) ** 2 + (p[1] - fh / 2) ** 2)
        return markers[:5]

    def analyze(self, frame: np.ndarray, annotate: bool = False) -> DetectResult:
        inter_ok, inter_score, inter_box = self.detect_interact(frame)
        oor_ok, oor_score, oor_box = self.detect_out_of_range(frame)
        enemy_ok, red_ratio = self.detect_enemy(frame)
        markers = self.detect_markers(frame)
        result = DetectResult(
            interact_found=inter_ok,
            interact_score=inter_score,
            interact_box=inter_box,
            out_of_range_found=oor_ok,
            oor_score=oor_score,
            oor_box=oor_box,
            enemy_found=enemy_ok,
            enemy_red_ratio=red_ratio,
            markers=markers,
        )
        if annotate:
            vis = frame.copy()
            if inter_box:
                x, y, w, h = inter_box
                cv2.rectangle(vis, (x, y), (x + w, y + h), (0, 255, 0), 2)
                cv2.putText(vis, f"F {inter_score:.2f}", (x, y - 6), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 0), 1)
            if oor_box:
                x, y, w, h = oor_box
                cv2.rectangle(vis, (x, y), (x + w, y + h), (0, 165, 255), 2)
                cv2.putText(vis, f"OOR {oor_score:.2f}", (x, max(12, y - 6)), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 165, 255), 1)
            if enemy_ok:
                cv2.putText(vis, f"ENEMY {red_ratio:.4f}", (20, 40), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 255), 2)
            for cx, cy in markers:
                cv2.drawMarker(vis, (cx, cy), (255, 255, 0), markerType=cv2.MARKER_DIAMOND, markerSize=12, thickness=2)
            result.annotated = vis
        return result
