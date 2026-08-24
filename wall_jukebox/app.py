"""The app: three modes over one fullscreen window on the projector.

    calibrate  click four physical landmarks per wall face
    map        click the four corners of each poster
    run        move the cursor, click a poster, hear it

The projector is not doing anything clever — it is a second display. The window
is mostly black, so what lands on the wall is the physical posters plus a
cursor dot and, when something is playing, an outline. The interesting work is
deciding which poster is under the cursor, which lives in geometry.py.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass, field
from pathlib import Path

import pygame

from .audio import Player
from .config import (
    Settings, load_calibration, load_posters, missing_media, resolve_media,
    save_calibration, save_posters,
)
from .geometry import (
    UNIT_SQUARE, Face, GeometryError, Poster, WallMap, quad_area, quad_is_convex,
)

BLACK = (0, 0, 0)
WHITE = (245, 245, 245)
DIM = (110, 110, 110)
ACCENT = (87, 196, 174)
WARN = (224, 138, 84)

CALIBRATION_LABELS = [
    "TOP-LEFT landmark", "TOP-RIGHT landmark",
    "BOTTOM-RIGHT landmark", "BOTTOM-LEFT landmark",
]


@dataclass
class Hud:
    """Text drawn on the projector. Kept to a couple of lines: this is
    projected onto a wall of posters, and anything longer is unreadable from
    across the room."""

    font: pygame.font.Font
    small: pygame.font.Font
    lines: list[tuple[str, tuple[int, int, int]]] = field(default_factory=list)

    def set(self, *lines: tuple[str, tuple[int, int, int]]) -> None:
        self.lines = list(lines)

    def draw(self, surface: pygame.Surface) -> None:
        y = 28
        for text, colour in self.lines:
            font = self.font if y == 28 else self.small
            surface.blit(font.render(text, True, colour), (32, y))
            y += font.get_height() + 8


class App:
    def __init__(self, settings: Settings | None = None):
        self.settings = settings or Settings()
        pygame.init()
        pygame.font.init()

        displays = pygame.display.get_num_displays()
        display = self.settings.display
        if display >= displays:
            print(f"! display {display} not found ({displays} attached); "
                  f"falling back to display 0. Plug the projector in, or pass "
                  f"--display 0 to work on the laptop screen.")
            display = 0

        self.screen = pygame.display.set_mode(
            (0, 0), pygame.FULLSCREEN, display=display
        )
        pygame.display.set_caption("wall jukebox")
        self.w, self.h = self.screen.get_size()
        self.clock = pygame.time.Clock()
        self.hud = Hud(pygame.font.SysFont("menlo,dejavusansmono,monospace", 26),
                       pygame.font.SysFont("menlo,dejavusansmono,monospace", 18))
        self.player = Player(self.settings.fade_ms)
        self.player.start()

    # -- calibrate ---------------------------------------------------------

    def calibrate(self, face_ids: list[str]) -> None:
        """Click four physical landmarks per face.

        Pick landmarks you can find again: tape marks, or the outer corners of
        the poster arrangement. Recalibration after moving the projector means
        re-clicking these exact points, and every poster stays valid — which is
        the entire reason poster corners are stored in wall coordinates.
        """
        faces: list[Face] = []
        for face_id in face_ids:
            points: list[tuple[float, float]] = []
            while len(points) < 4:
                self.screen.fill(BLACK)
                self.hud.set(
                    (f"CALIBRATE  face '{face_id}'  ({len(points) + 1}/4)", ACCENT),
                    (f"Move the cursor onto the {CALIBRATION_LABELS[len(points)]} "
                     f"and click.", WHITE),
                    ("Pick landmarks you can find again. "
                     "BACKSPACE undoes, ESC aborts.", DIM),
                )
                self.hud.draw(self.screen)
                for i, pt in enumerate(points):
                    self._marker(pt, ACCENT, str(i + 1))
                if len(points) > 1:
                    pygame.draw.lines(self.screen, ACCENT, False,
                                      [(int(x), int(y)) for x, y in points], 1)
                self._cursor()
                pygame.display.flip()

                for event in pygame.event.get():
                    if event.type == pygame.QUIT:
                        return
                    if event.type == pygame.KEYDOWN:
                        if event.key == pygame.K_ESCAPE:
                            print("calibration aborted; nothing saved")
                            return
                        if event.key == pygame.K_BACKSPACE and points:
                            points.pop()
                    if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                        points.append(event.pos)
                self.clock.tick(60)

            try:
                faces.append(Face(face_id, points, list(UNIT_SQUARE)))
            except GeometryError as exc:
                self._message(f"face '{face_id}': {exc}", WARN, 3500)
                return

        save_calibration(faces)
        self._message(f"calibration saved · {len(faces)} face(s)", ACCENT, 1800)
        print(f"saved calibration for {len(faces)} face(s)")

    # -- map ---------------------------------------------------------------

    def map_posters(self) -> None:
        """Click the four corners of each poster, then name it.

        Four clicks per poster beats measuring, and beats detecting poster
        boundaries automatically — edge detection on a wall of glossy cards
        under projector light is a much harder problem with worse results than
        a person pointing at corners.
        """
        try:
            faces = load_calibration()
        except Exception as exc:
            self._message(str(exc), WARN, 4000)
            return

        wall = WallMap(faces, load_posters())
        corners: list[tuple[float, float]] = []
        running = True

        while running:
            self.screen.fill(BLACK)
            self.hud.set(
                (f"MAP  {len(wall.posters)} poster(s)  ·  corner "
                 f"{len(corners) + 1}/4", ACCENT),
                ("Click the four corners of a poster, in order around it.", WHITE),
                ("BACKSPACE undoes · ESC saves and exits", DIM),
            )
            self.hud.draw(self.screen)

            for poster in wall.posters:
                quad = wall.poster_screen_quad(poster)
                if quad:
                    self._outline(quad, DIM)

            for i, pt in enumerate(corners):
                self._marker(pt, ACCENT, str(i + 1))
            if len(corners) > 1:
                pygame.draw.lines(self.screen, ACCENT, False,
                                  [(int(x), int(y)) for x, y in corners], 1)
            self._cursor()
            pygame.display.flip()

            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    running = False
                if event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_ESCAPE:
                        running = False
                    if event.key == pygame.K_BACKSPACE and corners:
                        corners.pop()
                if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                    corners.append(event.pos)

            if len(corners) == 4:
                self._register(wall, corners)
                corners = []
            self.clock.tick(60)

        save_posters(wall.posters)
        print(f"saved {len(wall.posters)} poster(s)")

    def _register(self, wall: WallMap, corners: list[tuple[float, float]]) -> None:
        face = wall.face_at(corners[0])
        if face is None:
            self._message("those corners are outside every calibrated face", WARN, 2200)
            return
        if not quad_is_convex(corners):
            self._message("corners are out of order — go around the poster", WARN, 2200)
            return

        wall_quad = [face.to_wall(pt) for pt in corners]
        if quad_area(wall_quad) < 1e-4:
            self._message("that poster has near-zero area — clicks too close", WARN, 2200)
            return

        poster_id = self._prompt(f"poster id (face '{face.face_id}')")
        if not poster_id:
            return
        media = self._prompt(f"media path for '{poster_id}'") or f"media/{poster_id}.mp3"

        wall.posters.append(Poster(
            poster_id=poster_id, face_id=face.face_id, quad=wall_quad,
            media=media, title=poster_id.replace("-", " ").title(),
        ))
        save_posters(wall.posters)
        self._message(f"registered '{poster_id}' on {face.face_id}", ACCENT, 1200)

    # -- run ---------------------------------------------------------------

    def run(self) -> None:
        try:
            wall = WallMap(load_calibration(), load_posters())
        except Exception as exc:
            self._message(str(exc), WARN, 4000)
            return

        if not wall.posters:
            self._message("no posters mapped yet — run with --map", WARN, 3000)
            return

        gaps = missing_media(wall.posters)
        if gaps:
            print(f"! {len(gaps)} poster(s) have no audio file: "
                  f"{', '.join(p.poster_id for p in gaps[:5])}")

        hover: Poster | None = None
        running = True

        while running:
            self.screen.fill(BLACK)
            pos = pygame.mouse.get_pos()
            hit, face, wall_pt = wall.poster_at(pos)
            hover = hit

            for poster in wall.posters:
                playing = poster.poster_id == self.player.current
                hovered = hover is not None and poster.poster_id == hover.poster_id
                if not (playing or hovered):
                    continue
                quad = wall.poster_screen_quad(poster)
                if not quad:
                    continue
                # Fill first, outline on top of it.
                if self.settings.show_fill:
                    level = (self.settings.fill_playing if playing
                             else self.settings.fill_hover)
                    self._fill(quad, (level, level, level))
                if self.settings.show_outlines:
                    self._outline(quad, ACCENT if playing else DIM,
                                  width=3 if playing else 2)

            label = hover.title if hover else ""
            coords = (f"({wall_pt[0]:.2f}, {wall_pt[1]:.2f}) on {face.face_id}"
                      if wall_pt else "off-wall")
            self.hud.set(
                (label or "—", ACCENT if hover else DIM),
                (coords, DIM),
            )
            self.hud.draw(self.screen)
            self._cursor()
            pygame.display.flip()

            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    running = False
                if event.type == pygame.KEYDOWN:
                    if event.key in (pygame.K_ESCAPE, pygame.K_q):
                        running = False
                    if event.key == pygame.K_o:
                        self.settings.show_outlines = not self.settings.show_outlines
                    if event.key == pygame.K_f:
                        self.settings.show_fill = not self.settings.show_fill
                    if event.key == pygame.K_SPACE:
                        self.player.stop()
                if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                    if hit is None:
                        self.player.stop()
                    else:
                        path = resolve_media(hit)
                        if path:
                            self.player.play(hit.poster_id, path)
                        else:
                            self._message(f"no audio file for '{hit.poster_id}'",
                                          WARN, 1200)
            self.clock.tick(60)

        self.player.stop()

    # -- drawing helpers ---------------------------------------------------

    def _cursor(self) -> None:
        pos = pygame.mouse.get_pos()
        r = self.settings.cursor_radius
        pygame.draw.circle(self.screen, WHITE, pos, r, 2)
        pygame.draw.circle(self.screen, WHITE, pos, 2)

    def _marker(self, pt, colour, label: str = "") -> None:
        x, y = int(pt[0]), int(pt[1])
        pygame.draw.line(self.screen, colour, (x - 12, y), (x + 12, y), 1)
        pygame.draw.line(self.screen, colour, (x, y - 12), (x, y + 12), 1)
        pygame.draw.circle(self.screen, colour, (x, y), 5, 1)
        if label:
            self.screen.blit(self.hud.small.render(label, True, colour), (x + 14, y - 8))

    def _fill(self, quad, colour) -> None:
        """Solid, not alpha-blended. The window is black, so a dim grey is
        already the dim wash — and on the wall this is not a highlight over
        artwork, it is the light that makes the printed card visible."""
        pygame.draw.polygon(self.screen, colour,
                            [(int(x), int(y)) for x, y in quad])

    def _outline(self, quad, colour, width: int = 2) -> None:
        pygame.draw.polygon(self.screen, colour,
                            [(int(x), int(y)) for x, y in quad], width)

    def _message(self, text: str, colour, ms: int) -> None:
        self.screen.fill(BLACK)
        self.hud.set((text, colour))
        self.hud.draw(self.screen)
        pygame.display.flip()
        pygame.time.wait(ms)
        # Clicks made during the flash are not corners of the next poster.
        # time.wait blocks without draining, so they would arrive later with
        # the position the cursor had while you were walking to the wall.
        pygame.event.clear(pygame.MOUSEBUTTONDOWN)

    def _prompt(self, label: str) -> str:
        """Typed on the projector rather than in the terminal, because during
        mapping you are standing at the wall, not at the laptop."""
        text = ""
        while True:
            self.screen.fill(BLACK)
            self.hud.set((label, ACCENT), (text + "_", WHITE),
                         ("ENTER confirms · ESC cancels", DIM))
            self.hud.draw(self.screen)
            pygame.display.flip()
            for event in pygame.event.get():
                if event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_RETURN:
                        pygame.event.clear(pygame.MOUSEBUTTONDOWN)
                        return text.strip()
                    if event.key == pygame.K_ESCAPE:
                        pygame.event.clear(pygame.MOUSEBUTTONDOWN)
                        return ""
                    if event.key == pygame.K_BACKSPACE:
                        text = text[:-1]
                    elif event.unicode and event.unicode.isprintable():
                        text += event.unicode
            self.clock.tick(60)

    def quit(self) -> None:
        pygame.quit()
