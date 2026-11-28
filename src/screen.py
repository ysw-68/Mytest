from __future__ import annotations

import numpy as np

try:
    import mss
except ImportError:  # pragma: no cover
    mss = None  # type: ignore


class ScreenCapture:
    """全屏截取，返回 BGR ndarray（与 OpenCV 一致）。"""

    def __init__(self, monitor_index: int = 1) -> None:
        if mss is None:
            raise RuntimeError("未安装 mss，请先 pip install -r requirements.txt")
        self._sct = mss.mss()
        monitors = self._sct.monitors
        if monitor_index < 0 or monitor_index >= len(monitors):
            monitor_index = 1 if len(monitors) > 1 else 0
        self.monitor_index = monitor_index

    def grab(self) -> np.ndarray:
        mon = self._sct.monitors[self.monitor_index]
        shot = self._sct.grab(mon)
        # BGRA -> BGR
        frame = np.asarray(shot, dtype=np.uint8)
        return frame[:, :, :3].copy()

    def close(self) -> None:
        try:
            self._sct.close()
        except Exception:
            pass
