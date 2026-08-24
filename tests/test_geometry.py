"""Geometry tests.

The homography is the only part of this project that can be wrong in a way you
cannot see. A poster that never triggers looks like a mapping mistake, a bad
click, or a projector that moved — and it is usually none of those. So this is
tested harder than everything else combined.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from wall_jukebox.geometry import (  # noqa: E402
    UNIT_SQUARE, Face, GeometryError, Poster, WallMap, homography,
    point_in_quad, quad_area, quad_is_convex, transform,
)

SQUARE = [(0.0, 0.0), (10.0, 0.0), (10.0, 10.0), (0.0, 10.0)]


def approx(a, b, tol=1e-9):
    return math.isclose(a[0], b[0], abs_tol=tol) and math.isclose(a[1], b[1], abs_tol=tol)


# -- the transform itself -------------------------------------------------

def test_identity_mapping():
    H = homography(SQUARE, SQUARE)
    for pt in [(0, 0), (5, 5), (10, 10), (3.2, 7.8)]:
        assert approx(transform(H, pt), pt)


def test_pure_scale():
    dst = [(0, 0), (20, 0), (20, 20), (0, 20)]
    H = homography(SQUARE, dst)
    assert approx(transform(H, (5, 5)), (10, 10))


def test_translation():
    dst = [(3, 7), (13, 7), (13, 17), (3, 17)]
    H = homography(SQUARE, dst)
    assert approx(transform(H, (0, 0)), (3, 7))
    assert approx(transform(H, (5, 5)), (8, 12))


def test_corners_map_exactly():
    """Whatever else is true, the four calibration points must land on their
    targets. If this fails the solve is wrong, not the input."""
    screen = [(120, 80), (900, 140), (860, 620), (150, 560)]
    H = homography(screen, UNIT_SQUARE)
    for src, dst in zip(screen, UNIT_SQUARE):
        assert approx(transform(H, src), dst, tol=1e-7)


def test_perspective_is_not_affine():
    """The real test of a projective transform: a trapezoid maps to a square,
    which no affine transform can do. If the midpoint of a slanted edge landed
    at the midpoint of the square's edge, we would only have an affine map."""
    trapezoid = [(0, 0), (100, 0), (80, 50), (20, 50)]
    H = homography(trapezoid, UNIT_SQUARE)
    for src, dst in zip(trapezoid, UNIT_SQUARE):
        assert approx(transform(H, src), dst, tol=1e-7)

    # Centre of the trapezoid does not sit at the centre of the square.
    cx = sum(p[0] for p in trapezoid) / 4
    cy = sum(p[1] for p in trapezoid) / 4
    mapped = transform(H, (cx, cy))
    assert not approx(mapped, (0.5, 0.5), tol=1e-3)


def test_round_trip_through_inverse():
    screen = [(100, 100), (800, 120), (820, 600), (90, 580)]
    H = homography(screen, UNIT_SQUARE)
    H_inv = np.linalg.inv(H)
    for pt in [(300, 300), (500, 200), (700, 500)]:
        assert approx(transform(H_inv, transform(H, pt)), pt, tol=1e-6)


def test_collinear_points_rejected():
    """Four points on a line carry no information about the plane. Better to
    fail loudly at calibration than to produce a matrix that silently maps
    everything to nonsense."""
    with pytest.raises(GeometryError):
        homography([(0, 0), (1, 1), (2, 2), (3, 3)], UNIT_SQUARE)


def test_wrong_number_of_points():
    with pytest.raises(GeometryError):
        homography([(0, 0), (1, 0), (1, 1)], UNIT_SQUARE)


# -- hit testing ----------------------------------------------------------

def test_point_in_square():
    assert point_in_quad((5, 5), SQUARE)
    assert not point_in_quad((15, 5), SQUARE)
    assert not point_in_quad((-1, 5), SQUARE)


def test_point_on_edge_counts_as_inside():
    assert point_in_quad((0, 5), SQUARE)
    assert point_in_quad((10, 10), SQUARE)


def test_winding_order_does_not_matter():
    """Posters get clicked in whatever order feels natural. Both orders must
    behave the same."""
    reversed_square = list(reversed(SQUARE))
    assert point_in_quad((5, 5), reversed_square)
    assert not point_in_quad((20, 20), reversed_square)


def test_tilted_quad():
    """Every poster on this wall is tilted, which is exactly why quads are
    stored rather than bounding boxes: a box around this shape would overlap
    its neighbours."""
    tilted = [(5, 0), (10, 5), (5, 10), (0, 5)]  # diamond
    assert point_in_quad((5, 5), tilted)
    assert not point_in_quad((0.5, 0.5), tilted)  # inside the box, outside the quad


def test_convexity_check_catches_bowtie():
    bowtie = [(0, 0), (10, 0), (0, 10), (10, 10)]  # clicked out of order
    assert not quad_is_convex(bowtie)
    assert quad_is_convex(SQUARE)


def test_quad_area():
    assert math.isclose(quad_area(SQUARE), 100.0)
    assert math.isclose(quad_area([(0, 0), (4, 0), (4, 3), (0, 3)]), 12.0)


# -- faces and the wall map ----------------------------------------------

def make_wall() -> WallMap:
    """Two faces meeting at a corner, as in the real setup. The left face is
    projected onto more obliquely, so its screen quad is more distorted."""
    left = Face("left",
                screen_quad=[(60, 120), (600, 60), (620, 660), (80, 600)],
                wall_quad=UNIT_SQUARE)
    right = Face("right",
                 screen_quad=[(660, 60), (1200, 130), (1180, 610), (680, 660)],
                 wall_quad=UNIT_SQUARE)
    posters = [
        Poster("havana", "right", [(0.1, 0.1), (0.4, 0.1), (0.4, 0.5), (0.1, 0.5)],
               "media/havana.mp3", "Havana"),
        Poster("shape", "left", [(0.5, 0.5), (0.9, 0.5), (0.9, 0.9), (0.5, 0.9)],
               "media/shape.mp3", "Shape of You"),
    ]
    return WallMap([left, right], posters)


def test_face_resolution():
    wall = make_wall()
    assert wall.face_at((300, 300)).face_id == "left"
    assert wall.face_at((900, 300)).face_id == "right"
    assert wall.face_at((640, 400)) is None  # the seam between them


def test_poster_hit_on_correct_face():
    wall = make_wall()
    havana = next(p for p in wall.posters if p.poster_id == "havana")
    quad = wall.poster_screen_quad(havana)
    cx = sum(p[0] for p in quad) / 4
    cy = sum(p[1] for p in quad) / 4

    hit, face, wall_pt = wall.poster_at((cx, cy))
    assert hit is not None and hit.poster_id == "havana"
    assert face.face_id == "right"
    assert 0.0 <= wall_pt[0] <= 1.0


def test_same_wall_coords_on_different_faces_do_not_collide():
    """Both faces use unit-square coordinates, so (0.2, 0.2) exists on each.
    A click on the left face must never match a poster registered on the right
    — the single most likely bug in a two-plane setup."""
    wall = make_wall()
    havana = next(p for p in wall.posters if p.poster_id == "havana")
    quad = wall.poster_screen_quad(havana)
    cx = sum(p[0] for p in quad) / 4
    cy = sum(p[1] for p in quad) / 4
    hit, face, _ = wall.poster_at((cx, cy))
    assert face.face_id == "right" and hit.poster_id == "havana"

    # The mirrored wall position on the left face holds a different poster.
    left = next(f for f in wall.faces if f.face_id == "left")
    H_inv = np.linalg.inv(left.H)
    left_screen = transform(H_inv, (0.25, 0.3))
    hit_left, face_left, _ = wall.poster_at(left_screen)
    assert face_left.face_id == "left"
    assert hit_left is None  # nothing registered there on the left face


def test_miss_still_reports_wall_position():
    """A miss has to be diagnosable. Without the wall coordinate, 'nothing
    happened' could be a bad map or a bad calibration and you cannot tell."""
    wall = make_wall()
    hit, face, wall_pt = wall.poster_at((100, 150))
    assert hit is None
    assert face is not None
    assert wall_pt is not None


def test_click_outside_every_face():
    wall = make_wall()
    hit, face, wall_pt = wall.poster_at((5, 5))
    assert (hit, face, wall_pt) == (None, None, None)


def test_face_rejects_out_of_order_reference_points():
    with pytest.raises(GeometryError):
        Face("bad", screen_quad=[(0, 0), (10, 0), (0, 10), (10, 10)],
             wall_quad=UNIT_SQUARE)


def test_recalibration_preserves_poster_map():
    """The reason wall coordinates exist at all.

    Move the projector, re-click the same four physical landmarks, and every
    poster must still resolve — without touching posters.json.
    """
    wall = make_wall()
    havana = next(p for p in wall.posters if p.poster_id == "havana")

    before = wall.poster_screen_quad(havana)
    cx = sum(p[0] for p in before) / 4
    cy = sum(p[1] for p in before) / 4
    assert wall.poster_at((cx, cy))[0].poster_id == "havana"

    # Projector shifted and skewed. Same landmarks, new screen positions.
    moved = Face("right",
                 screen_quad=[(700, 40), (1240, 160), (1150, 640), (690, 600)],
                 wall_quad=UNIT_SQUARE)
    wall2 = WallMap([wall.faces[0], moved], wall.posters)

    after = wall2.poster_screen_quad(havana)
    assert after != before  # it genuinely moved on screen

    cx2 = sum(p[0] for p in after) / 4
    cy2 = sum(p[1] for p in after) / 4
    hit, _, _ = wall2.poster_at((cx2, cy2))
    assert hit is not None and hit.poster_id == "havana"


def test_real_measurements_instead_of_unit_square():
    """Wall coordinates can be centimetres if you measured the landmarks."""
    face = Face("left",
                screen_quad=[(60, 120), (600, 60), (620, 660), (80, 600)],
                wall_quad=[(0, 0), (180, 0), (180, 140), (0, 140)])
    assert approx(face.to_wall((60, 120)), (0, 0), tol=1e-7)
    assert approx(face.to_wall((600, 60)), (180, 0), tol=1e-7)


# -- config round-trip ----------------------------------------------------

def test_config_round_trip(tmp_path):
    """Save and reload must preserve hit behaviour exactly. A rounding error
    here would show up as posters that work before a restart and not after."""
    from wall_jukebox import config as cfg

    wall = make_wall()
    cal = tmp_path / "calibration.json"
    pos = tmp_path / "posters.json"
    cfg.save_calibration(wall.faces, cal)
    cfg.save_posters(wall.posters, pos)

    wall2 = WallMap(cfg.load_calibration(cal), cfg.load_posters(pos))
    havana = next(p for p in wall2.posters if p.poster_id == "havana")
    quad = wall2.poster_screen_quad(havana)
    cx = sum(p[0] for p in quad) / 4
    cy = sum(p[1] for p in quad) / 4
    assert wall2.poster_at((cx, cy))[0].poster_id == "havana"


def test_missing_calibration_is_a_clear_error(tmp_path):
    from wall_jukebox import config as cfg
    with pytest.raises(cfg.ConfigError, match="--calibrate"):
        cfg.load_calibration(tmp_path / "nope.json")


def test_degenerate_poster_rejected_on_load(tmp_path):
    """A stray double-click registers a zero-area poster that can never be hit.
    Better to refuse at load than to leave a dead spot on the wall."""
    import json
    from wall_jukebox import config as cfg
    path = tmp_path / "posters.json"
    path.write_text(json.dumps({"posters": [{
        "poster_id": "oops", "face_id": "left",
        "quad": [[0.5, 0.5], [0.5001, 0.5], [0.5001, 0.5001], [0.5, 0.5001]],
        "media": "", "title": "oops",
    }]}))
    with pytest.raises(cfg.ConfigError, match="near-zero area"):
        cfg.load_posters(path)


def test_missing_posters_file_is_empty_not_an_error(tmp_path):
    from wall_jukebox import config as cfg
    assert cfg.load_posters(tmp_path / "none.json") == []
