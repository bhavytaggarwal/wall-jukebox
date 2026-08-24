# Wall Jukebox

A projector points at a wall of printed album cards. Move the cursor onto one,
click, and the song plays.

```bash
pip install -r requirements.txt
python scripts/run.py --calibrate --faces left right   # where is the wall?
python scripts/run.py --map                            # where are the posters?
python scripts/run.py                                  # play
```

---

## The part that isn't obvious

The projector is not doing anything clever. It is a second display; the window
is mostly black, so what lands on the wall is the physical posters plus a cursor
dot. Clicking is a normal mouse click.

The hard question is *which poster is under the cursor*, and the naive answer —
scale screen coordinates to wall position — is wrong for three reasons at once.

The projector sits off to one side, so its output arrives as a trapezoid rather
than a rectangle. Its own keystone correction adds a second distortion on top.
And my posters wrap around a room corner, which is two planes at an angle to
each other, not one surface.

A **homography** handles the first two. Any flat plane viewed from any angle
maps to any other flat plane through a single 3×3 matrix, and four point
correspondences determine it. [`geometry.py`](wall_jukebox/geometry.py) solves it
directly with an 8×8 linear system rather than calling `cv2.getPerspectiveTransform`
— the whole OpenCV dependency is not worth one function, and a solve you can
read is a solve you can debug when a calibration comes out subtly wrong.

The corner needs **two** matrices. A homography maps a plane to a plane, so one
cannot describe two walls at an angle. Each face gets its own, and a click is
resolved to a face before it is transformed.

## Why poster corners are stored in wall coordinates

This is the decision that makes the thing usable rather than a demo.

Wall coordinates are anchored to four physical landmarks you pick once per face
— tape marks, or the outer corners of the poster arrangement. Poster corners are
stored relative to those.

So when the projector gets knocked, you re-click the same four landmarks and
every poster is still valid. Store poster corners in screen pixels instead and
the first bump throws the entire map away. [There is a test for exactly
this](tests/test_geometry.py): move the projector, recalibrate, confirm the
posters still resolve.

It also means `calibration.json` and `posters.json` are separate files with
different lifetimes. One is projector-dependent, the other is wall-dependent.

## Setup

**Calibrate.** Four landmarks per face, clicked in order around the face. Pick
points you can find again, and spread them widely — four points clustered in
the middle give a numerically unstable matrix, and the solve rejects collinear
ones outright rather than returning a transform that maps everything to
nonsense.

Set the projector's keystone correction *before* calibrating, then leave it
alone. Changing it afterwards invalidates the calibration exactly as moving the
projector does.

**Map.** Click the four corners of each poster, in order, then type an id. Four
clicks beats measuring, and it beats detecting poster edges automatically —
edge detection on glossy cards under projector light is a much harder problem
with worse results than a person pointing at corners.

Corners clicked out of order make a bow-tie quad, which silently breaks hit
testing. The mapper rejects those at registration time, along with near-zero
areas from a stray double-click.

**Run.** Hover shows a dim outline and the title; clicking plays and outlines in
accent. Clicking off a poster stops. `SPACE` stops, `O` toggles outlines, `ESC`
quits.

The HUD also prints the wall coordinate under the cursor. That is there because
when a poster does not trigger, "the click landed at (0.42, 0.61) and nothing is
mapped there" separates a mapping mistake from a calibration mistake — without
it, both look identical.

## Media

`media/` and both config files are gitignored. The repo ships code and
[`config/posters.example.json`](config/posters.example.json); the posters and
the audio are yours.

Local audio files only — mp3, ogg or wav, whatever pygame's mixer accepts. If a
file is missing the poster still registers as a hit and reports that it has no
audio, because during setup you will map posters before you have all the tracks.

For a demo video: short clips, and expect platform content-ID to mute segments
regardless of length. The visual carries it.

## Layout

```
wall_jukebox/geometry.py   homography solve, face resolution, hit testing
wall_jukebox/config.py     calibration and poster persistence
wall_jukebox/audio.py      playback with crossfade
wall_jukebox/app.py        pygame app — calibrate, map, run
scripts/run.py             CLI
tests/                     26 tests, almost all geometry
```

Tests are weighted almost entirely toward `geometry.py` because it is the only
part that can be wrong in a way you cannot see. A poster that never triggers
looks like a mapping mistake, a bad click, or a projector that moved — and it is
usually none of those.

## Limitations

- **One flat plane per face.** A curved or bumpy wall is not a projective
  transform and this will be visibly off. Corners are fine; cylinders are not.
- **Convex quads only.** Fine for rectangular posters at any angle.
- **No hover preview or queue.** One track at a time.
- **Calibration dies when the projector moves.** By design — recalibrating is
  four clicks per face and the poster map survives it.
- **`pygame.mixer` loads whole files.** Fine for songs, wrong for long audio.
