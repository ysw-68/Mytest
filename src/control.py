from __future__ import annotations

import time
from typing import Any

_CONTROLLER_AVAILABLE = True
try:
    from pynput.keyboard import Controller as KeyController
    from pynput.keyboard import Key
    from pynput.mouse import Button
    from pynput.mouse import Controller as MouseController
except Exception:  # pragma: no cover
    _CONTROLLER_AVAILABLE = False
    KeyController = None  # type: ignore
    MouseController = None  # type: ignore
    Key = None  # type: ignore
    Button = None  # type: ignore


def _parse_key(name: str):
    name = (name or "").strip().lower()
    special = {
        "f1": Key.f1,
        "f2": Key.f2,
        "f3": Key.f3,
        "f4": Key.f4,
        "f5": Key.f5,
        "f6": Key.f6,
        "f7": Key.f7,
        "f8": Key.f8,
        "f9": Key.f9,
        "f10": Key.f10,
        "f11": Key.f11,
        "f12": Key.f12,
        "space": Key.space,
        "enter": Key.enter,
        "shift": Key.shift,
        "ctrl": Key.ctrl,
        "alt": Key.alt,
        "tab": Key.tab,
        "esc": Key.esc,
    }
    if name in special:
        return special[name]
    if len(name) == 1:
        return name
    return name


def _parse_button(name: str):
    name = (name or "left").strip().lower()
    mapping = {
        "left": Button.left,
        "right": Button.right,
        "middle": Button.middle,
        "lmb": Button.left,
        "rmb": Button.right,
    }
    return mapping.get(name)


class InputController:
    """键鼠封装；dry_run=True 时只记录不真正输入（便于 Linux 离线）。"""

    def __init__(self, dry_run: bool = False) -> None:
        self.dry_run = dry_run or not _CONTROLLER_AVAILABLE
        self.last_action: str = ""
        if not self.dry_run:
            self.keyboard = KeyController()
            self.mouse = MouseController()
        else:
            self.keyboard = None
            self.mouse = None

    def tap_key(self, key_name: str) -> None:
        self.last_action = f"tap_key:{key_name}"
        if self.dry_run:
            return
        key = _parse_key(key_name)
        self.keyboard.press(key)
        time.sleep(0.03)
        self.keyboard.release(key)

    def hold_key(self, key_name: str, duration_ms: int) -> None:
        self.last_action = f"hold_key:{key_name}:{duration_ms}"
        if self.dry_run:
            time.sleep(duration_ms / 1000.0)
            return
        key = _parse_key(key_name)
        self.keyboard.press(key)
        time.sleep(max(0.01, duration_ms / 1000.0))
        self.keyboard.release(key)

    def click_button(self, button_name: str) -> None:
        btn = _parse_button(button_name)
        self.last_action = f"click:{button_name}"
        if self.dry_run:
            return
        if btn is None:
            # 当作键盘键
            self.tap_key(button_name)
            return
        self.mouse.click(btn, 1)

    def move_mouse_relative(self, dx: int, dy: int = 0) -> None:
        self.last_action = f"mouse_move:{dx},{dy}"
        if self.dry_run:
            return
        x, y = self.mouse.position
        self.mouse.position = (x + dx, y + dy)

    def approach(self, forward_key: str, duration_ms: int) -> None:
        self.hold_key(forward_key, duration_ms)

    def wander_turn(self, pixels: int) -> None:
        self.move_mouse_relative(int(pixels), 0)

    def seek_toward(self, marker_x: int, screen_cx: int, gain: float, forward_key: str) -> None:
        dx = int((marker_x - screen_cx) * gain)
        # 限制单次转向幅度
        dx = max(-120, min(120, dx))
        if abs(dx) >= 2:
            self.move_mouse_relative(dx, 0)
        self.hold_key(forward_key, 160)
