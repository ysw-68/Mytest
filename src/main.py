from __future__ import annotations

import sys
from pathlib import Path


def _ensure_root_on_path() -> Path:
    root = Path(__file__).resolve().parents[1]
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    return root


def main() -> None:
    root = _ensure_root_on_path()
    from src.gui import run_app

    run_app(root)


if __name__ == "__main__":
    main()
