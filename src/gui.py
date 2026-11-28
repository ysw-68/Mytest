from __future__ import annotations

import threading
import tkinter as tk
from pathlib import Path
from typing import Any

import customtkinter as ctk
import cv2
import numpy as np
from PIL import Image

from src.bot import BotState, GatherBot
from src.config import load_config, save_config
from src.control import InputController
from src.detect import DetectResult, Detector

try:
    from pynput import keyboard as pynput_keyboard
except Exception:  # pragma: no cover
    pynput_keyboard = None


ctk.set_appearance_mode("System")
ctk.set_default_color_theme("blue")


class App(ctk.CTk):
    def __init__(self, root_dir: Path) -> None:
        super().__init__()
        self.root_dir = root_dir
        self.config_path = root_dir / "config.yaml"
        self.cfg = load_config(self.config_path)
        self.title("识屏挂机助手")
        self.geometry("980x720")
        self.minsize(860, 640)

        self.detector = Detector(self.cfg, root=root_dir)
        self.bot = GatherBot(
            self.cfg,
            self.detector,
            controller=InputController(dry_run=False),
            on_log=self._append_log,
            on_status=self._on_status,
            on_preview=self._on_preview,
        )
        self._hotkey_listener = None
        self._preview_imgtk = None
        self._build()
        self._load_fields_from_cfg()
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.after(200, self._start_hotkeys)

    def _build(self) -> None:
        self.grid_columnconfigure(0, weight=1)
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(2, weight=1)

        header = ctk.CTkFrame(self)
        header.grid(row=0, column=0, columnspan=2, sticky="ew", padx=12, pady=(12, 6))
        ctk.CTkLabel(header, text="识屏挂机助手", font=ctk.CTkFont(size=20, weight="bold")).pack(
            side="left", padx=10, pady=8
        )
        self.status_var = tk.StringVar(value="状态：空闲")
        ctk.CTkLabel(header, textvariable=self.status_var).pack(side="left", padx=16)
        self.btn_start = ctk.CTkButton(header, text="开始", width=90, command=self.start_bot)
        self.btn_start.pack(side="right", padx=6, pady=8)
        self.btn_stop = ctk.CTkButton(header, text="停止", width=90, fg_color="#8B3A3A", command=self.stop_bot)
        self.btn_stop.pack(side="right", padx=6, pady=8)

        left = ctk.CTkScrollableFrame(self, label_text="参数")
        left.grid(row=1, column=0, sticky="nsew", padx=(12, 6), pady=6)
        right = ctk.CTkFrame(self)
        right.grid(row=1, column=1, sticky="nsew", padx=(6, 12), pady=6)
        right.grid_rowconfigure(1, weight=1)
        right.grid_columnconfigure(0, weight=1)

        self.vars: dict[str, Any] = {}
        self._add_entry(left, "交互键", "interact_key")
        self._add_entry(left, "攻击键/按钮", "attack_button")
        self._add_entry(left, "前进键", "move_forward_key")
        self._add_entry(left, "开始热键", "start_hotkey")
        self._add_entry(left, "停止热键", "stop_hotkey")
        self._add_entry(left, "交互间隔(ms)", "press_interval_ms")
        self._add_entry(left, "攻击间隔(ms)", "attack_interval_ms")
        self._add_entry(left, "扫描间隔(ms)", "scan_interval_ms")
        self._add_entry(left, "靠近时长(ms)", "approach_ms")
        self._add_entry(left, "卡住重试次数", "interact_stuck_count")
        self._add_entry(left, "折返单程(ms)", "patrol_leg_ms")
        self._add_entry(left, "折返每步(ms)", "patrol_step_ms")
        self._add_entry(left, "折返掉头像素", "patrol_turnaround_pixels")
        self._add_entry(left, "寻标无收获折返(ms)", "patrol_empty_ms")
        self._add_entry(left, "寻标到位宽限(ms)", "patrol_arrive_grace_ms")
        self._add_entry(left, "搜索转向像素", "wander_turn_pixels")
        self._add_entry(left, "寻标转向增益", "seek_turn_gain")
        self._add_entry(left, "F匹配阈值", "f_match_threshold")
        self._add_entry(left, "超距匹配阈值", "oor_match_threshold")
        self._add_entry(left, "红血条阈值", "enemy_red_ratio_min")

        switches = ctk.CTkFrame(left)
        switches.pack(fill="x", padx=4, pady=8)
        for label, key in [
            ("启用交互(F)", "enable_interact"),
            ("启用打怪", "enable_combat"),
            ("启用寻白色标记(易误检)", "enable_seek_markers"),
            ("启用折返巡逻", "enable_patrol"),
            ("启用转身搜索", "enable_wander"),
            ("超距/卡住自动靠近", "enable_approach_on_oor"),
            ("预览识屏画面", "enable_preview"),
        ]:
            var = tk.BooleanVar(value=bool(self.cfg.get(key)))
            self.vars[key] = var
            ctk.CTkCheckBox(switches, text=label, variable=var).pack(anchor="w", padx=6, pady=3)

        btns = ctk.CTkFrame(left)
        btns.pack(fill="x", padx=4, pady=8)
        ctk.CTkButton(btns, text="保存配置", command=self.save_fields).pack(side="left", padx=4)
        ctk.CTkButton(btns, text="应用(不保存)", command=self.apply_fields).pack(side="left", padx=4)

        ctk.CTkLabel(right, text="识屏预览").grid(row=0, column=0, sticky="w", padx=8, pady=(8, 4))
        self.preview_label = ctk.CTkLabel(right, text="预览关闭", width=420, height=240)
        self.preview_label.grid(row=1, column=0, sticky="nsew", padx=8, pady=4)

        log_frame = ctk.CTkFrame(self)
        log_frame.grid(row=2, column=0, columnspan=2, sticky="nsew", padx=12, pady=(6, 12))
        log_frame.grid_columnconfigure(0, weight=1)
        log_frame.grid_rowconfigure(0, weight=1)
        self.log_box = ctk.CTkTextbox(log_frame, height=180)
        self.log_box.grid(row=0, column=0, sticky="nsew", padx=8, pady=8)
        self.log_box.insert("end", "就绪。游戏建议无边框窗口；开始前请点到游戏画面。\n")
        self.log_box.configure(state="disabled")

    def _add_entry(self, parent: ctk.CTkScrollableFrame, label: str, key: str) -> None:
        row = ctk.CTkFrame(parent)
        row.pack(fill="x", padx=4, pady=3)
        ctk.CTkLabel(row, text=label, width=140, anchor="w").pack(side="left")
        var = tk.StringVar(value=str(self.cfg.get(key, "")))
        self.vars[key] = var
        ctk.CTkEntry(row, textvariable=var).pack(side="left", fill="x", expand=True, padx=4)

    def _load_fields_from_cfg(self) -> None:
        for key, var in self.vars.items():
            val = self.cfg.get(key)
            if isinstance(var, tk.BooleanVar):
                var.set(bool(val))
            else:
                var.set("" if val is None else str(val))

    def _collect_cfg(self) -> dict[str, Any]:
        cfg = dict(self.cfg)
        float_keys = {
            "seek_turn_gain",
            "f_match_threshold",
            "oor_match_threshold",
            "enemy_red_ratio_min",
        }
        int_keys = {
            "press_interval_ms",
            "attack_interval_ms",
            "scan_interval_ms",
            "approach_ms",
            "interact_stuck_count",
            "patrol_leg_ms",
            "patrol_step_ms",
            "patrol_turnaround_pixels",
            "patrol_empty_ms",
            "patrol_arrive_grace_ms",
            "wander_turn_pixels",
            "marker_min_area",
            "marker_max_area",
        }
        for key, var in self.vars.items():
            if isinstance(var, tk.BooleanVar):
                cfg[key] = bool(var.get())
                continue
            raw = var.get().strip()
            if key in float_keys:
                cfg[key] = float(raw)
            elif key in int_keys:
                cfg[key] = int(float(raw))
            else:
                cfg[key] = raw
        return cfg

    def apply_fields(self) -> None:
        try:
            self.cfg = self._collect_cfg()
            self.bot.update_config(self.cfg)
            self._restart_hotkeys()
            self._append_log("已应用配置")
        except Exception as exc:
            self._append_log(f"应用失败: {exc}")

    def save_fields(self) -> None:
        try:
            self.apply_fields()
            save_config(self.cfg, self.config_path)
            self._append_log(f"已保存到 {self.config_path.name}")
        except Exception as exc:
            self._append_log(f"保存失败: {exc}")

    def start_bot(self) -> None:
        try:
            self.apply_fields()
        except Exception as exc:
            self._append_log(f"无法启动: {exc}")
            return
        self.bot.start()

    def stop_bot(self) -> None:
        self.bot.stop()

    def _append_log(self, msg: str) -> None:
        def _do() -> None:
            self.log_box.configure(state="normal")
            self.log_box.insert("end", msg + "\n")
            self.log_box.see("end")
            self.log_box.configure(state="disabled")

        if threading.current_thread() is threading.main_thread():
            _do()
        else:
            self.after(0, _do)

    def _on_status(self, state: BotState, result: DetectResult | None) -> None:
        extra = ""
        if result is not None:
            extra = (
                f" | F={result.interact_score:.2f} "
                f"OOR={result.oor_score:.2f} "
                f"红={result.enemy_red_ratio:.4f} "
                f"标={len(result.markers)}"
            )
        text = f"状态：{state.value}{extra}"

        def _do() -> None:
            self.status_var.set(text)

        self.after(0, _do)

    def _on_preview(self, frame_bgr: np.ndarray) -> None:
        def _do() -> None:
            rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
            h, w = rgb.shape[:2]
            max_w, max_h = 440, 260
            scale = min(max_w / w, max_h / h, 1.0)
            nw, nh = max(1, int(w * scale)), max(1, int(h * scale))
            resized = cv2.resize(rgb, (nw, nh))
            img = Image.fromarray(resized)
            ctk_img = ctk.CTkImage(light_image=img, dark_image=img, size=(nw, nh))
            self._preview_imgtk = ctk_img
            self.preview_label.configure(image=ctk_img, text="")

        self.after(0, _do)

    def _hotkey_for(self, name: str):
        if pynput_keyboard is None:
            return None
        name = (name or "").strip().lower()
        special = {
            "f8": pynput_keyboard.Key.f8,
            "f9": pynput_keyboard.Key.f9,
            "f10": pynput_keyboard.Key.f10,
            "f11": pynput_keyboard.Key.f11,
            "f12": pynput_keyboard.Key.f12,
        }
        if name in special:
            return special[name]
        if len(name) == 1:
            return pynput_keyboard.KeyCode.from_char(name)
        return None

    @staticmethod
    def _key_matches(pressed, target) -> bool:
        if target is None:
            return False
        if pressed == target:
            return True
        # 字母热键：KeyCode 与 char 兼容比较
        try:
            pressed_char = getattr(pressed, "char", None)
            target_char = getattr(target, "char", None)
            if pressed_char and target_char and pressed_char.lower() == target_char.lower():
                return True
            if isinstance(target, str) and pressed_char and pressed_char.lower() == target.lower():
                return True
        except Exception:
            return False
        return False

    def _start_hotkeys(self) -> None:
        if pynput_keyboard is None:
            self._append_log("当前环境无 pynput，全局热键不可用（按钮仍可用）")
            return
        self._restart_hotkeys()

    def _restart_hotkeys(self) -> None:
        if pynput_keyboard is None:
            return
        if self._hotkey_listener is not None:
            try:
                self._hotkey_listener.stop()
            except Exception:
                pass
            self._hotkey_listener = None

        start_key = self._hotkey_for(str(self.cfg.get("start_hotkey", "f8")))
        stop_key = self._hotkey_for(str(self.cfg.get("stop_hotkey", "f9")))
        if start_key is None or stop_key is None:
            self._append_log("热键无效，请使用 f8/f9 或单字母")
            return

        def on_press(key):
            try:
                if App._key_matches(key, start_key):
                    self.after(0, self.start_bot)
                elif App._key_matches(key, stop_key):
                    self.after(0, self.stop_bot)
            except Exception:
                pass

        self._hotkey_listener = pynput_keyboard.Listener(on_press=on_press)
        self._hotkey_listener.daemon = True
        self._hotkey_listener.start()
        self._append_log(
            f"热键：开始={self.cfg.get('start_hotkey')} 停止={self.cfg.get('stop_hotkey')}"
        )

    def _on_close(self) -> None:
        try:
            self.stop_bot()
        except Exception:
            pass
        if self._hotkey_listener is not None:
            try:
                self._hotkey_listener.stop()
            except Exception:
                pass
        self.destroy()


def run_app(root_dir: Path) -> None:
    app = App(root_dir)
    app.mainloop()
