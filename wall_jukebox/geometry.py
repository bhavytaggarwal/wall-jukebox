"""Screen coordinates to wall coordinates, and back.

The problem this solves is not obvious until you try it.

A projector throws a rectangle of pixels onto a wall. If the wall were flat and
the projector perfectly square-on, screen position would map to wall position by
a simple scale — and none of this file would exist. In practice the projector
sits off to one side, its own keystone correction adds a second distortion, and
in my case the posters wrap around a room corner, which is two planes meeting at
an angle rather than one surface.

A projective transform (homography) handles the first two: any flat plane viewed
from any angle maps to any other flat plane through a single 3x3 matrix. Four
point correspondences determine it.

The corner needs two of them. A homography maps *a* plane to *a* plane, so one
matrix cannot describe two walls at an angle to each other. Each face gets its
own, and a click is resolved to a face before it is transformed.

Wall coordinates are arbitrary units anchored to four physical reference points
you pick once — tape marks, or the outer corners of the poster arrangement. That
is what makes the poster map survive moving the projector: recalibrating means
re-clicking the same four physical landmarks, and every poster stays where it
was. Store poster corners in screen coordinates instead and the first knock to
the projector throws the whole map away.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

Point = tuple[float, float]
Quad = list[Point]


class GeometryError(ValueError):
    """Bad correspondences — usually collinear or duplicated points."""


def homography(src: Quad, dst: Quad) -> np.ndarray:
    """Solve the 3x3 projective transform mapping four src points to four dst.

    Direct linear transform. Each correspondence (x,y) -> (u,v) gives two rows,
    fixing h33 = 1 to leave eight unknowns for eight equations:

        x·h11 + y·h12 + h13 - u·x·h31 - u·y·h32 = u
        x·h21 + y·h22 + h23 - v·x·h31 - v·y·h32 = v

    Done by hand rather than via cv2.getPerspectiveTransform because the whole
    dependency is not worth one function, and because a solve you can read is a
    solve you can debug when a calibration comes out subtly wrong.
    """
    if len(src) != 4 or len(dst) != 4:
        raise GeometryError("need exactly four point correspondences")

    A = np.zeros((8, 8), dtype=float)
    b = np.zeros(8, dtype=float)
    for i, ((x, y), (u, v)) in enumerate(zip(src, dst)):
        A[2 * i] = [x, y, 1, 0, 0, 0, -u * x, -u * y]
        A[2 * i + 1] = [0, 0, 0, x, y, 1, -v * x, -v * y]
        b[2 * i] = u
        b[2 * i + 1] = v

    try:
        h = np.linalg.solve(A, b)
    except np.linalg.LinAlgError as exc:
        raise GeometryError(
            "could not solve — the four points are probably collinear or "
            "duplicated. Pick points spread widely across the face."
        ) from exc

    return np.append(h, 1.0).reshape(3, 3)


def transform(H: np.ndarray, pt: Point) -> Point:
    """Apply a homography to one point.

    The divide by w is the projective part: it is what lets a transform
    represent perspective rather than only rotation, scale and shear.
    """
    x, y = pt
    vec = H @ np.array([x, y, 1.0])
    w = vec[2]
    if abs(w) < 1e-12:
        raise GeometryError("point maps to infinity under this homography")
    return float(vec[0] / w), float(vec[1] / w)


def point_in_quad(pt: Point, quad: Quad) -> bool:
    """Is the point inside the quadrilateral?

    Cross-product sign test around the edges. All same sign means inside. Works
    for any convex quad in any winding order, which matters because posters on
    this wall are tilted and clicked in whatever order felt natural.

    Convexity is the real assumption. A poster photographed at a sane angle is
    convex; one whose corners were clicked out of order is not, and would fail
    here in a way that looks like a calibration bug. `quad_is_convex` exists to
    catch that at mapping time instead.
    """
    if len(quad) != 4:
        raise GeometryError("a quad needs four corners")

    x, y = pt
    signs = []
    for i in range(4):
        x1, y1 = quad[i]
        x2, y2 = quad[(i + 1) % 4]
        cross = (x2 - x1) * (y - y1) - (y2 - y1) * (x - x1)
        if abs(cross) < 1e-9:
            continue  # exactly on an edge — treat as inside
        signs.append(cross > 0)
    return len(set(signs)) <= 1


def quad_is_convex(quad: Quad) -> bool:
    """Corners clicked out of order produce a bow-tie, which silently breaks
    hit testing. Cheaper to reject at mapping time than to debug later."""
    if len(quad) != 4:
        return False
    signs = []
    for i in range(4):
        x0, y0 = quad[i]
        x1, y1 = quad[(i + 1) % 4]
        x2, y2 = quad[(i + 2) % 4]
        cross = (x1 - x0) * (y2 - y1) - (y1 - y0) * (x2 - x1)
        if abs(cross) > 1e-9:
            signs.append(cross > 0)
    return len(set(signs)) <= 1


def quad_area(quad: Quad) -> float:
    """Shoelace. Used to reject degenerate poster quads from a stray click."""
    total = 0.0
    for i in range(4):
        x1, y1 = quad[i]
        x2, y2 = quad[(i + 1) % 4]
        total += x1 * y2 - x2 * y1
    return abs(total) / 2.0


@dataclass
class Face:
    """One flat plane of the wall.

    `screen_quad` is where the face's four reference landmarks appear on the
    projector's output. `wall_quad` is where they are in wall coordinates —
    a unit square by default, or real measurements if you took them.
    """

    face_id: str
    screen_quad: Quad
    wall_quad: Quad
    _H: np.ndarray | None = field(default=None, repr=False, compare=False)

    def __post_init__(self) -> None:
        if not quad_is_convex(self.screen_quad):
            raise GeometryError(
                f"face '{self.face_id}': reference points are not in order "
                f"around the face. Click them clockwise or anticlockwise."
            )

    @property
    def H(self) -> np.ndarray:
        if self._H is None:
            self._H = homography(self.screen_quad, self.wall_quad)
        return self._H

    def contains_screen_point(self, pt: Point) -> bool:
        return point_in_quad(pt, self.screen_quad)

    def to_wall(self, pt: Point) -> Point:
        return transform(self.H, pt)


@dataclass
class Poster:
    poster_id: str
    face_id: str
    quad: Quad          # wall coordinates
    media: str
    title: str = ""

    def contains(self, wall_pt: Point) -> bool:
        return point_in_quad(wall_pt, self.quad)


class WallMap:
    """Faces plus posters. Answers the only question the app actually asks:
    the cursor is at this screen pixel — which poster is under it?"""

    def __init__(self, faces: list[Face], posters: list[Poster]):
        self.faces = faces
        self.posters = posters

    def face_at(self, screen_pt: Point) -> Face | None:
        for face in self.faces:
            if face.contains_screen_point(screen_pt):
                return face
        return None

    def poster_at(self, screen_pt: Point) -> tuple[Poster | None, Face | None, Point | None]:
        """Returns (poster, face, wall_point).

        The wall point comes back even when no poster is hit, because during
        setup 'the click landed at (0.42, 0.61) and nothing is there' is the
        diagnostic you need — otherwise a mapping error and a calibration error
        look identical.
        """
        face = self.face_at(screen_pt)
        if face is None:
            return None, None, None
        wall_pt = face.to_wall(screen_pt)
        for poster in self.posters:
            if poster.face_id == face.face_id and poster.contains(wall_pt):
                return poster, face, wall_pt
        return None, face, wall_pt

    def poster_screen_quad(self, poster: Poster) -> Quad | None:
        """Wall coords back to screen, for drawing an outline on the poster
        that is playing. The inverse homography, hence the guard on singular
        matrices — a degenerate calibration should say so rather than crash
        somewhere unrelated."""
        face = next((f for f in self.faces if f.face_id == poster.face_id), None)
        if face is None:
            return None
        try:
            H_inv = np.linalg.inv(face.H)
        except np.linalg.LinAlgError as exc:
            raise GeometryError(
                f"face '{face.face_id}' has a singular transform; recalibrate."
            ) from exc
        return [transform(H_inv, pt) for pt in poster.quad]


UNIT_SQUARE: Quad = [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]
