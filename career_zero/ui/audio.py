"""Procedural sound effects (no audio files, no numpy)."""
import math
import random
from array import array

import pygame

RATE = 22050


class Audio:
    def __init__(self, enabled: bool = True):
        self.enabled = False
        self.sounds = {}
        if not enabled:
            return
        try:
            pygame.mixer.init(RATE, -16, 1, 512)
            init = pygame.mixer.get_init()
            if not init:
                return
            self.channels = init[2]
            self.enabled = True
        except pygame.error:
            return
        self.sounds = {
            "click": self._tone([(880, 0.03)], vol=0.25),
            "hover": self._tone([(1320, 0.015)], vol=0.08),
            "correct": self._tone([(660, 0.07), (990, 0.12)], vol=0.35),
            "wrong": self._tone([(180, 0.18), (120, 0.22)], vol=0.4, wave="saw"),
            "tick": self._tone([(1600, 0.02)], vol=0.12),
            "boss_hit": self._tone([(220, 0.05), (440, 0.05), (110, 0.15)], vol=0.4, wave="square"),
            "level": self._tone([(523, 0.1), (659, 0.1), (784, 0.1), (1046, 0.25)], vol=0.35),
            "win": self._tone([(392, 0.12), (523, 0.12), (659, 0.12), (784, 0.35)], vol=0.35, wave="square"),
            "lose": self._tone([(330, 0.2), (262, 0.2), (196, 0.45)], vol=0.35, wave="saw"),
            "glitch": self._noise(0.15, vol=0.2),
            "start": self._tone([(110, 0.08), (220, 0.08), (440, 0.08), (880, 0.2)], vol=0.3, wave="square"),
        }

    def _tone(self, notes, vol=0.3, wave="sine"):
        buf = array("h")
        for freq, dur in notes:
            n = int(RATE * dur)
            for i in range(n):
                t = i / RATE
                ph = (freq * t) % 1.0
                if wave == "square":
                    v = 1.0 if ph < 0.5 else -1.0
                elif wave == "saw":
                    v = 2.0 * ph - 1.0
                else:
                    v = math.sin(2 * math.pi * ph)
                env = min(1.0, i / 200) * (1 - i / n) ** 1.5
                buf.append(int(v * env * vol * 32767))
        return self._make(buf)

    def _noise(self, dur, vol=0.2):
        n = int(RATE * dur)
        buf = array("h", (int(random.uniform(-1, 1) * (1 - i / n) * vol * 32767) for i in range(n)))
        return self._make(buf)

    def _make(self, buf):
        if self.channels == 2:
            stereo = array("h")
            for s in buf:
                stereo.extend((s, s))
            buf = stereo
        return pygame.mixer.Sound(buffer=buf.tobytes())

    def play(self, name: str):
        if self.enabled and name in self.sounds:
            self.sounds[name].play()
