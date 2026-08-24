"""Two config files, deliberately separate.

`calibration.json` is projector-dependent and dies the moment the projector
moves. `posters.json` is wall-dependent and survives until you rearrange the
posters. Keeping them apart is what makes recalibration a two-minute job rather
than a remapping session — and it is the reason poster corners are stored in
wall coordinates rather than screen pixels.

Media paths are resolved relative to the project root and are gitignored. The
repo ships code and an example config; the posters and the audio are yours.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from .geometry import UNIT_SQUARE, Face, GeometryError, Poster, WallMap, quad_area

ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = ROOT / "config"
CALIBRATION_PATH = CONFIG_DIR / "calibration.json"
POSTERS_PATH = CONFIG_DIR / "posters.json"

MIN_POSTER_AREA = 1e-4  # in wall units; catches a stray double-click


class ConfigError(RuntimeError):
    pass


@dataclass
class Settings:
    display: int = 1          # 0 = laptop, 1 = projector
    cursor_radius: int = 9
    show_outlines: bool = True
    fade_ms: int = 400

    # Projector light is additive on the wall, so filling a poster's quad
    # lights the physical card. Grey levels, not alpha: the background is
    # black, so a dim grey already *is* a dim wash and costs one polygon.
    show_fill: bool = True
    fill_hover: int = 45      # enough to find the card, not enough to distract
    fill_playing: int = 210   # neutral white — a tint would recolour the art


# -- calibration -----------------------------------------------------------

def save_calibration(faces: list[Face], path: Path = CALIBRATION_PATH) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "_comment": "Projector-dependent. Regenerate with --calibrate whenever "
                    "the projector moves or its keystone changes. Poster "
                    "positions live in posters.json and are unaffected.",
        "faces": [
            {
                "face_id": f.face_id,
                "screen_quad": [list(p) for p in f.screen_quad],
                "wall_quad": [list(p) for p in f.wall_quad],
            }
            for f in faces
        ],
    }
    path.write_text(json.dumps(payload, indent=2))


def load_calibration(path: Path = CALIBRATION_PATH) -> list[Face]:
    if not path.exists():
        raise ConfigError(
            f"No calibration at {path}. Run with --calibrate first — the app "
            f"cannot tell where the wall is until you show it."
        )
    raw = json.loads(path.read_text())
    faces = []
    for entry in raw.get("faces", []):
        try:
            faces.append(Face(
                face_id=entry["face_id"],
                screen_quad=[tuple(p) for p in entry["screen_quad"]],
                wall_quad=[tuple(p) for p in entry.get("wall_quad", UNIT_SQUARE)],
            ))
        except (KeyError, GeometryError) as exc:
            raise ConfigError(f"bad face in {path}: {exc}") from exc
    if not faces:
        raise ConfigError(f"{path} contains no faces.")
    return faces


# -- posters ---------------------------------------------------------------

def save_posters(posters: list[Poster], path: Path = POSTERS_PATH) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "_comment": "Wall-dependent. Corners are in wall coordinates, so this "
                    "survives moving the projector. Media paths are relative "
                    "to the project root and are gitignored.",
        "posters": [
            {
                "poster_id": p.poster_id,
                "face_id": p.face_id,
                "quad": [list(c) for c in p.quad],
                "media": p.media,
                "title": p.title,
            }
            for p in posters
        ],
    }
    path.write_text(json.dumps(payload, indent=2))


def load_posters(path: Path = POSTERS_PATH) -> list[Poster]:
    if not path.exists():
        return []
    raw = json.loads(path.read_text())
    posters = []
    for entry in raw.get("posters", []):
        try:
            quad = [tuple(c) for c in entry["quad"]]
        except KeyError as exc:
            raise ConfigError(f"poster missing 'quad' in {path}") from exc
        if quad_area(quad) < MIN_POSTER_AREA:
            raise ConfigError(
                f"poster '{entry.get('poster_id')}' has near-zero area — it was "
                f"probably registered from a stray double-click. Remap it."
            )
        posters.append(Poster(
            poster_id=entry["poster_id"],
            face_id=entry["face_id"],
            quad=quad,
            media=entry.get("media", ""),
            title=entry.get("title", entry["poster_id"]),
        ))
    return posters


def load_wall() -> WallMap:
    return WallMap(load_calibration(), load_posters())


def resolve_media(poster: Poster) -> Path | None:
    """Missing audio is normal during setup, so it is not an error — the app
    shows the poster as mapped-but-silent rather than refusing to start."""
    if not poster.media:
        return None
    path = (ROOT / poster.media) if not Path(poster.media).is_absolute() else Path(poster.media)
    return path if path.exists() else None


def missing_media(posters: list[Poster]) -> list[Poster]:
    return [p for p in posters if p.media and resolve_media(p) is None]
