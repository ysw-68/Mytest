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
    PATROL = "折返巡逻"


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
        # 折返巡逻：单向走一段 → 掉头 → 走回，避免采空后一直冲出区域
        self._patrol_sign = 1
        self._leg_started_ts = 0.0
        self._no_harvest_since = 0.0
        self._last_seek_ts = 0.0

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self) -> None:
        if self.running:
            return
        self._stop.clear()
        self._interact_streak = 0
        self._patrol_sign = 1
        now = time.time()
        self._leg_started_ts = now
        self._no_harvest_since = now
        self._last_seek_ts = 0.0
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

    def _mark_harvest_activity(self) -> None:
        self._no_harvest_since = time.time()

    def _reverse_patrol(self, reason: str) -> None:
        pixels = int(self.cfg.get("patrol_turnaround_pixels", 520)) * self._patrol_sign
        self.on_log(f"折返掉头 ({reason})")
        self.controller.turnaround(pixels)
        self._patrol_sign *= -1
        self._leg_started_ts = time.time()
        self._no_harvest_since = time.time()

    def _in_seek_grace(self, now: float) -> bool:
        grace_ms = int(self.cfg.get("patrol_arrive_grace_ms", 1800))
        if self._last_seek_ts <= 0:
            return False
        return (now - self._last_seek_ts) * 1000 < grace_ms

    def _do_patrol_step(self, result: DetectResult) -> None:
        cfg = self.cfg
        now = time.time()
        leg_ms = int(cfg.get("patrol_leg_ms", 4500))
        step_ms = int(cfg.get("patrol_step_ms", 220))
        if self._leg_started_ts <= 0:
            self._leg_started_ts = now
        # 刚寻标到位：宽限等待 F 提示，不立刻因单程到期掉头
        if self._in_seek_grace(now):
            self._set_state(BotState.PATROL, result)
            self.controller.approach(cfg["move_forward_key"], min(step_ms, 120))
            return
        if (now - self._leg_started_ts) * 1000 >= leg_ms:
            self._set_state(BotState.PATROL, result)
            self._reverse_patrol("单程到达")
            return
        self._set_state(BotState.PATROL, result)
        self.controller.approach(cfg["move_forward_key"], step_ms)

    def _step(self, frame: np.ndarray, result: DetectResult) -> None:
        cfg = self.cfg
        now = time.time()
        if self._no_harvest_since <= 0:
            self._no_harvest_since = now
        if self._leg_started_ts <= 0:
            self._leg_started_ts = now

        # 1) 超出拾取范围 → 靠近（刷新计时，避免靠近后立刻被折返掉头拆掉）
        if cfg.get("enable_approach_on_oor") and result.out_of_range_found:
            self._mark_harvest_activity()
            self._leg_started_ts = now
            self._set_state(BotState.APPROACH, result)
            self.on_log(f"检测到超距提示(score={result.oor_score:.2f})，靠近中")
            self.controller.approach(cfg["move_forward_key"], int(cfg.get("approach_ms", 280)))
            self._interact_streak = 0
            return

        # 2) 交互提示 [F]
        if cfg.get("enable_interact") and result.interact_found:
            self._mark_harvest_activity()
            self._leg_started_ts = now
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
            self._mark_harvest_activity()
            self._leg_started_ts = now
            interval = int(cfg.get("attack_interval_ms", 120)) / 1000.0
            if now - self._last_attack_ts >= interval:
                self._set_state(BotState.ATTACK, result)
                self.controller.click_button(cfg["attack_button"])
                self._last_attack_ts = now
                self.on_log(f"攻击 {cfg['attack_button']} (red={result.enemy_red_ratio:.4f})")
            else:
                self._set_state(BotState.ATTACK, result)
            return

        empty_ms = int(cfg.get("patrol_empty_ms", 5000))
        # 仅在「启用寻标」时：跟着白标走太久却采不到 → 掉头（关寻标时白点不应打断折返单程）
        if (
            cfg.get("enable_seek_markers")
            and result.markers
            and (now - self._no_harvest_since) * 1000 >= empty_ms
        ):
            self._set_state(BotState.PATROL if cfg.get("enable_patrol") else BotState.WANDER, result)
            self._reverse_patrol("寻标过久无收获")
            return

        # 4) 白色标记寻标：记录最近寻标时间，供标记消失后的到位宽限使用
        if cfg.get("enable_seek_markers") and result.markers:
            self._last_seek_ts = now
            self._set_state(BotState.SEEK, result)
            h, w = frame.shape[:2]
            mx, my = result.markers[0]
            # 标记已接近准星：只微调转向，少按/不按前进，避免假中心点一直冲
            dist = ((mx - w / 2) ** 2 + (my - h / 2) ** 2) ** 0.5
            near = dist < min(w, h) * 0.12
            if near:
                dx = int((mx - w / 2) * float(cfg.get("seek_turn_gain", 0.35)))
                dx = max(-40, min(40, dx))
                if abs(dx) >= 2:
                    self.controller.move_mouse_relative(dx, 0)
                self.on_log(f"寻标近距微调 -> ({mx},{my})")
            else:
                self.controller.seek_toward(
                    mx, w // 2, float(cfg.get("seek_turn_gain", 0.35)), cfg["move_forward_key"]
                )
                self.on_log(f"寻标 -> ({mx},{my})")
            return

        # 5) 折返巡逻：单程由 patrol_leg_ms 控制掉头，不受 empty 超时抢断
        if cfg.get("enable_patrol"):
            self._do_patrol_step(result)
            return

        # 6) 未开折返时：长时间无目标则原地大幅转向，避免瞎冲
        if (now - self._no_harvest_since) * 1000 >= empty_ms:
            self._set_state(BotState.WANDER, result)
            self.controller.turnaround(int(cfg.get("patrol_turnaround_pixels", 520)))
            self._no_harvest_since = now
            self.on_log("无目标过久，大幅转向")
            return

        # 7) 原地转身搜索
        if cfg.get("enable_wander"):
            self._set_state(BotState.WANDER, result)
            self.controller.wander_turn(int(cfg.get("wander_turn_pixels", 40)))
            return

        self._set_state(BotState.IDLE, result)
