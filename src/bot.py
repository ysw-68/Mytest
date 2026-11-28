from __future__ import annotations

import threading
import time
from enum import Enum
from typing import Any, Callable

import numpy as np

from src.control import InputController
from src.detect import DetectResult, Detector
from src.screen import ScreenCapture


class BotState(str, Enum):
    IDLE = "空闲"
    INTERACT = "交互"
    ATTACK = "攻击"
    APPROACH = "靠近中"
    SEEK = "寻标"
    WANDER = "搜索"


LogFn = Callable[[str], None]
StatusFn = Callable[[BotState, DetectResult | None], None]
PreviewFn = Callable[[np.ndarray], None]


class GatherBot:
    def __init__(
        self,
        cfg: dict[str, Any],
        detector: Detector,
        controller: InputController | None = None,
        on_log: LogFn | None = None,
        on_status: StatusFn | None = None,
        on_preview: PreviewFn | None = None,
        dry_run: bool = False,
    ) -> None:
        self.cfg = cfg
        self.detector = detector
        self.controller = controller or InputController(dry_run=dry_run)
        self.on_log = on_log or (lambda _m: None)
        self.on_status = on_status or (lambda _s, _r: None)
        self.on_preview = on_preview
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self.state = BotState.IDLE
        self._interact_streak = 0
        self._last_interact_ts = 0.0
        self._last_attack_ts = 0.0
        self._screen: ScreenCapture | None = None

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self) -> None:
        if self.running:
            return
        self._stop.clear()
        self._interact_streak = 0
        self._thread = threading.Thread(target=self._loop, name="GatherBot", daemon=True)
        self._thread.start()
        self.on_log("助手已启动")

    def stop(self) -> None:
        self._stop.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2.5)
        self._thread = None
        self.state = BotState.IDLE
        self.on_status(self.state, None)
        self.on_log("助手已停止")
        if self._screen is not None:
            self._screen.close()
            self._screen = None

    def update_config(self, cfg: dict[str, Any]) -> None:
        self.cfg = cfg
        self.detector.cfg = cfg
        self.detector.reload_templates()

    def _set_state(self, state: BotState, result: DetectResult | None = None) -> None:
        self.state = state
        self.on_status(state, result)

    def _loop(self) -> None:
        try:
            self._screen = ScreenCapture()
        except Exception as exc:
            self.on_log(f"截屏初始化失败: {exc}")
            self._set_state(BotState.IDLE)
            return

        while not self._stop.is_set():
            t0 = time.time()
            try:
                frame = self._screen.grab()
                annotate = bool(self.cfg.get("enable_preview")) and self.on_preview is not None
                result = self.detector.analyze(frame, annotate=annotate)
                if annotate and result.annotated is not None and self.on_preview:
                    self.on_preview(result.annotated)
                self._step(frame, result)
            except Exception as exc:
                self.on_log(f"循环异常: {exc}")
            elapsed = (time.time() - t0) * 1000
            sleep_ms = max(10, int(self.cfg.get("scan_interval_ms", 120)) - int(elapsed))
            self._stop.wait(sleep_ms / 1000.0)

        if self._screen is not None:
            self._screen.close()
            self._screen = None

    def _step(self, frame: np.ndarray, result: DetectResult) -> None:
        cfg = self.cfg
        now = time.time()

        # 1) 超出拾取范围 → 靠近
        if cfg.get("enable_approach_on_oor") and result.out_of_range_found:
            self._set_state(BotState.APPROACH, result)
            self.on_log(f"检测到超距提示(score={result.oor_score:.2f})，靠近中")
            self.controller.approach(cfg["move_forward_key"], int(cfg.get("approach_ms", 280)))
            self._interact_streak = 0
            return

        # 2) 交互提示 [F]
        if cfg.get("enable_interact") and result.interact_found:
            stuck_limit = int(cfg.get("interact_stuck_count", 3))
            if self._interact_streak >= stuck_limit and cfg.get("enable_approach_on_oor"):
                self._set_state(BotState.APPROACH, result)
                self.on_log(f"连续 {self._interact_streak} 次交互后提示仍在，判定距离不足，靠近")
                self.controller.approach(cfg["move_forward_key"], int(cfg.get("approach_ms", 280)))
                self._interact_streak = 0
                return

            interval = int(cfg.get("press_interval_ms", 800)) / 1000.0
            if now - self._last_interact_ts >= interval:
                self._set_state(BotState.INTERACT, result)
                self.controller.tap_key(cfg["interact_key"])
                self._last_interact_ts = now
                self._interact_streak += 1
                self.on_log(
                    f"交互 {cfg['interact_key']} (score={result.interact_score:.2f}, streak={self._interact_streak})"
                )
            else:
                self._set_state(BotState.INTERACT, result)
            return

        self._interact_streak = 0

        # 3) 活怪攻击
        if cfg.get("enable_combat") and result.enemy_found:
            interval = int(cfg.get("attack_interval_ms", 120)) / 1000.0
            if now - self._last_attack_ts >= interval:
                self._set_state(BotState.ATTACK, result)
                self.controller.click_button(cfg["attack_button"])
                self._last_attack_ts = now
                self.on_log(f"攻击 {cfg['attack_button']} (red={result.enemy_red_ratio:.4f})")
            else:
                self._set_state(BotState.ATTACK, result)
            return

        # 4) 白色标记寻标
        if cfg.get("enable_seek_markers") and result.markers:
            self._set_state(BotState.SEEK, result)
            h, w = frame.shape[:2]
            mx, my = result.markers[0]
            self.controller.seek_toward(
                mx, w // 2, float(cfg.get("seek_turn_gain", 0.35)), cfg["move_forward_key"]
            )
            self.on_log(f"寻标 -> ({mx},{my})")
            return

        # 5) 转身搜索
        if cfg.get("enable_wander"):
            self._set_state(BotState.WANDER, result)
            self.controller.wander_turn(int(cfg.get("wander_turn_pixels", 40)))
            return

        self._set_state(BotState.IDLE, result)
