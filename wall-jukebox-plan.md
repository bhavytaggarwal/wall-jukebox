# Wall Jukebox — Build Plan

Click a poster on the wall with the projected cursor, the song plays.

The projector is just a second display, so the app is a fullscreen window on it.
The only genuinely hard part is that the wall is not a flat rectangle: the
posters wrap around a corner and the projector adds keystone distortion. That
means screen coordinates do not map linearly to wall positions, and solving that
is both the interesting engineering and the thing worth writing about.

---

## Stack

**Python + OpenCV + Pygame.** OpenCV gives you `findHomography` and
`perspectiveTransform` for free, which is the whole geometry problem solved by a
library that has solved it well. Pygame handles the fullscreen window, mouse
events, and audio playback in about thirty lines.

Alternative if you'd rather it be a web app: Electron, and do the homography by
hand with a small matrix library. More portable, more code. Not worth it for v1.

**Audio:** local files via `pygame.mixer`. Spotify support is a v2 flag, not a
v1 dependency — it needs Premium, an OAuth flow, and an active device, none of
which should block a demo.

---

## The geometry, in plain terms

A homography is a 3x3 matrix mapping one plane to another. Given four
corresponding point pairs, OpenCV solves for it. You need one per **flat wall
face** — your corner means two faces, so two homographies.

The mapping you want is: **screen pixel → wall coordinate**. You calibrate by
projecting a crosshair at a known screen position and clicking where it actually
lands relative to the wall. Four points per face, and you have the transform.

Why per-face: a homography maps a plane to a plane. Your corner is two planes
meeting at an angle, so one matrix cannot describe both. Deciding which face a
click belongs to is a simple test — a click is on face A if its screen x is left
of the corner seam, face B if right.

Practical notes that will save you an evening:

- Pick the four calibration points **far apart** and not collinear. Four points
  clustered in the middle give a numerically unstable matrix.
- Wall coordinates can be any unit you like. Easiest is to define the origin at
  the corner seam and measure in centimetres.
- The projector must not move after calibration. If it does, recalibrate. Save
  the matrices to disk so you only do this once per setup.
- Keystone correction in the projector's own menu changes the mapping. Set it
  once, then calibrate, then don't touch it.

---

## Data model

Two files, deliberately separate, because they change on different schedules.

**`calibration.json`** — projector-dependent. Regenerated whenever the projector
moves.

```json
{
  "faces": [
    { "id": "left",  "screen_x_range": [0, 960],    "homography": [[...]] },
    { "id": "right", "screen_x_range": [960, 1920], "homography": [[...]] }
  ]
}
```

**`posters.json`** — wall-dependent. Stays valid until you rearrange the wall.

```json
{
  "posters": [
    {
      "id": "havana",
      "face": "right",
      "quad": [[x1,y1],[x2,y2],[x3,y3],[x4,y4]],
      "media": "media/havana.mp3",
      "title": "Havana"
    }
  ]
}
```

`quad` is four corners in **wall coordinates**, not screen coordinates. That is
what makes the poster map survive a projector move.

**`media/`** is gitignored. The repo ships code and an example config; the user
supplies their own posters and audio.

---

## Hit testing

Click arrives in screen coordinates. Then:

1. Decide which face, from the screen x ranges.
2. Apply that face's homography to get wall coordinates.
3. Test the wall point against each poster quad on that face.
4. First hit wins; play its media.

Point-in-quadrilateral: use `cv2.pointPolygonTest`, or write the cross-product
sign check yourself — it is six lines and worth understanding.

Posters are tilted, which is exactly why you store quads rather than
axis-aligned rectangles. A bounding box would overlap its neighbours badly at
these angles.

---

## Build order

**Step 1 — Fullscreen on the projector.** A Pygame window on display 1, black
background, a dot following the cursor. Confirms the projector is addressable as
a second display and that clicks register. Half an hour.

**Step 2 — Calibration mode.** Press `c`, and the app projects a crosshair at
four known screen positions in turn. For each, you click where the crosshair
actually appears relative to your measured wall origin. Solve with
`cv2.findHomography`, write `calibration.json`. Do this twice, once per face.

**Step 3 — Verify the transform.** Click anywhere; the app prints the wall
coordinate. Walk to the wall with a tape measure and check a few points. If
they are within a couple of centimetres, the geometry is right. **Do not skip
this** — every later bug will look like a hit-testing bug and actually be a
calibration bug.

**Step 4 — Poster mapping mode.** Press `m`, click the four corners of a poster,
type an id, and it appends to `posters.json`. Faster and far more accurate than
measuring 30 posters by hand.

**Step 5 — Playback.** Hit test on click, `pygame.mixer` plays the file. Click
elsewhere to stop. One track at a time.

**Step 6 — Visual feedback.** Project a subtle outline on the poster that is
playing, and a small cursor dot. This is what makes the demo video look
intentional rather than like a script with sound.

---

## Scope discipline

**In scope for v1:** the six steps above.

**Explicitly not v1:** Spotify integration, a playlist queue, hover previews,
gesture control, a phone remote, auto-detecting posters with computer vision.

That last one is the tempting trap. Detecting poster boundaries automatically
with edge detection sounds better than clicking corners, and it is a
significantly harder problem that will eat the whole weekend and produce worse
results than four clicks per poster.

---

## The write-up

The post is not "I built a wall jukebox." It is the corner problem.

Structure that works: show the wall, state the naive assumption (screen
coordinates map to wall positions), show why it breaks (the corner is two planes
and the projector adds keystone), then the fix (one homography per face, four
clicks to calibrate). Finish with the demo video.

It lands because it is visual, the problem is non-obvious, and the solution is a
real technique rather than a trick. Most people have never had a reason to think
about homographies.

**Media:** short clips only in the video, and expect platform content-ID to mute
segments regardless. The visual carries it. Royalty-free audio for the recording
sidesteps the issue entirely if it bothers you.

---

## Honest positioning

This is a content project, not a job-application project. It is fun, visual, and
demonstrates real problem-solving, and it will do well as a post.

It does not demonstrate what Forward Deployed and Solutions roles hire for:
integrating with systems you do not control, handling auth and rate limits and
bad data in someone else's environment. The filings-diff tool does that.

Build this one because you want to. Keep the filings tool as the project that
supports the applications going out this week.
