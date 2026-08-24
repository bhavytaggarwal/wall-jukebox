#!/usr/bin/env python3
"""Wall jukebox.

    python scripts/run.py --calibrate --faces left right
    python scripts/run.py --map
    python scripts/run.py

Order matters: calibrate defines where the wall is, map defines where the
posters sit on it, run plays them. Calibration comes first because the app has
no idea where anything is until you show it.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from wall_jukebox.app import App          # noqa: E402
from wall_jukebox.config import Settings  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description="Click a poster on the wall, hear the song.")
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--calibrate", action="store_true",
                      help="Click four physical landmarks per wall face.")
    mode.add_argument("--map", action="store_true",
                      help="Click the four corners of each poster.")
    ap.add_argument("--faces", nargs="+", default=["left", "right"],
                    help="Face names. One for a flat wall, two for a corner.")
    ap.add_argument("--display", type=int, default=1,
                    help="1 is usually the projector; 0 is the laptop screen.")
    ap.add_argument("--no-outlines", action="store_true")
    ap.add_argument("--no-fill", action="store_true",
                    help="Do not light up the poster under the cursor.")
    args = ap.parse_args()

    settings = Settings(display=args.display, show_outlines=not args.no_outlines,
                        show_fill=not args.no_fill)
    app = App(settings)
    try:
        if args.calibrate:
            app.calibrate(args.faces)
        elif args.map:
            app.map_posters()
        else:
            app.run()
    finally:
        app.quit()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
