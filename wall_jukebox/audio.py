"""Audio playback.

Deliberately small. One track at a time, clicking elsewhere stops it, clicking
a different poster swaps. The fade exists because an abrupt cut sounds like a
bug when you are standing in front of a wall demonstrating this to someone.

pygame.mixer handles mp3, ogg and wav. It loads the whole file, which is fine
for songs and would not be for hour-long audio.
"""

from __future__ import annotations

from pathlib import Path


class Player:
    def __init__(self, fade_ms: int = 400):
        self.fade_ms = fade_ms
        self.current: str | None = None
        self._ready = False

    def start(self) -> bool:
        """Initialise the mixer. Returns False if there is no audio device,
        which happens on headless machines — the app should still run and show
        hit detection, just silently."""
        try:
            import pygame
            pygame.mixer.init()
            self._ready = True
        except Exception:
            self._ready = False
        return self._ready

    @property
    def ready(self) -> bool:
        return self._ready

    def play(self, poster_id: str, path: Path) -> None:
        if not self._ready:
            self.current = poster_id
            return
        import pygame
        if self.current == poster_id and pygame.mixer.music.get_busy():
            return  # already playing this one; do not restart it
        try:
            pygame.mixer.music.load(str(path))
            pygame.mixer.music.play(fade_ms=self.fade_ms)
            self.current = poster_id
        except Exception:
            # A corrupt or unsupported file should not take the app down
            # mid-demo. Fail silently and keep the cursor responsive.
            self.current = None

    def stop(self) -> None:
        if self._ready:
            import pygame
            pygame.mixer.music.fadeout(self.fade_ms)
        self.current = None

    def is_playing(self) -> bool:
        if not self._ready:
            return self.current is not None
        import pygame
        return bool(pygame.mixer.music.get_busy())
