"""python -m micro_radar_desktop

Micro Radar Desktop
Copyright (C) 2026 Ken Stephens
SPDX-License-Identifier: GPL-3.0-only
"""

from .app import run_app
from .config import load_runtime_config


def main(argv=None) -> None:
    config = load_runtime_config(argv)
    run_app(config)


if __name__ == "__main__":
    main()
