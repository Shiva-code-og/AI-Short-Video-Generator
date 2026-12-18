"""Writes the app's background music tracks, built entirely from sound waves.

Run from backend/:  python scripts/make_music.py
Writes app/music/epic.mp3, calm.mp3 and upbeat.mp3. The tracks are original, so they
need no licence. Needs FFmpeg to turn the WAV files into MP3.
"""

import subprocess
import tempfile
import wave
from pathlib import Path

import numpy as np

RATE = 44_100
OUT_DIR = Path(__file__).resolve().parent.parent / "app" / "music"
rng = np.random.default_rng(1)


def freq(midi: float) -> float:
    return 440.0 * 2 ** ((midi - 69) / 12)


def times(seconds: float) -> np.ndarray:
    return np.arange(int(seconds * RATE)) / RATE


def envelope(seconds: float, attack: float, release: float) -> np.ndarray:
    t = times(seconds)
    env = np.minimum(1.0, t / max(attack, 1e-3))
    tail = np.clip((seconds - t) / max(release, 1e-3), 0, 1)
    return env * tail


def additive(midi: float, seconds: float, harmonics: int, detune: float = 0.0) -> np.ndarray:
    """A warm, saw-like tone: a few harmonics with falling strength."""
    t = times(seconds)
    f = freq(midi) * (1 + detune)
    wave_ = np.zeros_like(t)
    for n in range(1, harmonics + 1):
        if f * n > RATE / 2:
            break
        wave_ += np.sin(2 * np.pi * f * n * t) / n
    return wave_


def bell(midi: float, seconds: float) -> np.ndarray:
    t = times(seconds)
    f = freq(midi)
    tone = sum(
        weight * np.sin(2 * np.pi * f * ratio * t) * np.exp(-t * decay)
        for ratio, weight, decay in ((1, 1.0, 2.2), (2.76, 0.4, 3.5), (5.4, 0.15, 6))
    )
    return tone * np.minimum(1, t / 0.005)


def pluck(midi: float, seconds: float, harmonics: int = 10) -> np.ndarray:
    t = times(seconds)
    return additive(midi, seconds, harmonics) * np.exp(-t * 9) * np.minimum(1, t / 0.003)


def drum(start_hz: float, end_hz: float, seconds: float, decay: float) -> np.ndarray:
    """A pitched thump: a falling sine plus a short click."""
    t = times(seconds)
    sweep = end_hz + (start_hz - end_hz) * np.exp(-t * 18)
    phase = 2 * np.pi * np.cumsum(sweep) / RATE
    body = np.sin(phase) * np.exp(-t * decay)
    click = rng.standard_normal(len(t)) * np.exp(-t * 300) * 0.08
    return body + click


def noise_hit(seconds: float, decay: float, bright: bool) -> np.ndarray:
    t = times(seconds)
    noise = rng.standard_normal(len(t))
    if bright:
        noise = np.diff(noise, prepend=0)  # removes the low end, leaving a hiss
    return noise * np.exp(-t * decay)


class Track:
    def __init__(self, seconds: float):
        self.left = np.zeros(int(seconds * RATE) + RATE)
        self.right = np.zeros_like(self.left)

    def add(self, sound: np.ndarray, at: float, volume: float, pan: float = 0.0) -> None:
        start = int(at * RATE)
        end = min(len(self.left), start + len(sound))
        part = sound[: end - start] * volume
        self.left[start:end] += part * (1 - pan) / 2 * 2 ** 0.5
        self.right[start:end] += part * (1 + pan) / 2 * 2 ** 0.5

    def finish(self, path: Path, reverb_seconds: float, wet: float, length: float) -> None:
        mix = []
        for channel, seed in ((self.left, 3), (self.right, 4)):
            ir_times = times(reverb_seconds)
            ir = np.random.default_rng(seed).standard_normal(len(ir_times))
            ir *= np.exp(-ir_times * 6 / reverb_seconds)
            size = len(channel) + len(ir)
            wet_part = np.fft.irfft(np.fft.rfft(channel, size) * np.fft.rfft(ir, size), size)
            wet_part = wet_part[: len(channel)]
            wet_part *= np.abs(channel).max() / max(np.abs(wet_part).max(), 1e-9)
            mix.append(channel + wet * wet_part)
        stereo = np.column_stack(mix)[: int(length * RATE)]
        # Soften everything above about 7 kHz, so the mix sounds warm instead of hissy.
        spectrum = np.fft.rfft(stereo, axis=0)
        hz = np.fft.rfftfreq(len(stereo), 1 / RATE)
        stereo = np.fft.irfft(spectrum / (1 + (hz / 7000) ** 4)[:, None], len(stereo), axis=0)
        stereo = np.tanh(stereo / np.abs(stereo).max() * 1.4)  # gentle limiting
        stereo *= 0.89 / np.abs(stereo).max()
        fade = int(0.05 * RATE)
        stereo[:fade] *= np.linspace(0, 1, fade)[:, None]
        stereo[-fade:] *= np.linspace(1, 0, fade)[:, None]
        write_mp3(stereo, path)


def write_mp3(stereo: np.ndarray, path: Path) -> None:
    with tempfile.TemporaryDirectory() as folder:
        wav = Path(folder) / "track.wav"
        with wave.open(str(wav), "wb") as file:
            file.setnchannels(2)
            file.setsampwidth(2)
            file.setframerate(RATE)
            file.writeframes((stereo * 32767).astype("<i2").tobytes())
        subprocess.run(
            ["ffmpeg", "-v", "error", "-y", "-i", str(wav), "-b:a", "160k", str(path)], check=True
        )


def epic(path: Path) -> None:
    """Strings, a low brass bass, driving eighth notes and deep drums. 80 BPM, A minor."""
    beat = 60 / 80
    bar = 4 * beat
    chords = [([57, 60, 64], 45), ([53, 57, 60], 41), ([55, 60, 64], 36), ([55, 59, 62], 43)]
    track = Track(16 * bar)
    for index in range(16):
        notes, bass = chords[(index // 2) % 4]
        at = index * bar
        if index % 2 == 0:
            for note in notes:
                for detune, pan in ((-0.003, -0.6), (0.003, 0.6)):
                    pad = additive(note, 2 * bar + 1, 8, detune) * envelope(2 * bar + 1, 1.2, 1.2)
                    track.add(pad, at, 0.07, pan)
            low = additive(bass, 2 * bar, 5) * envelope(2 * bar, 0.3, 0.8)
            track.add(low, at, 0.22)
        if index >= 4:  # the rhythm joins after the opening, then builds
            for step in range(8):
                note = bass + 12 + (7 if step % 4 == 3 else 0)
                track.add(pluck(note, 0.3, 12), at + step * beat / 2, 0.10 + 0.03 * (index >= 8),
                          -0.3 if step % 2 else 0.3)
        track.add(drum(110, 45, 1.2, 4), at, 0.45 if index % 4 == 0 else 0.3)
        if index % 2 == 1:
            track.add(drum(110, 45, 1.2, 4), at + 2 * beat, 0.25)
        if index in (7, 15):  # a drum roll into the next section
            for hit in range(8):
                track.add(drum(130, 55, 0.5, 7), at + 2 * beat + hit * beat / 4, 0.1 + 0.03 * hit)
    track.finish(path, reverb_seconds=2.5, wet=0.25, length=16 * bar)


def calm(path: Path) -> None:
    """Soft pads and a slow bell melody. 70 BPM, C major."""
    beat = 60 / 70
    bar = 4 * beat
    chords = [([60, 64, 67, 71], 48), ([57, 60, 64, 67], 45), ([53, 57, 60, 64], 41),
              ([55, 59, 62, 64], 43)]
    track = Track(16 * bar)
    for index in range(16):
        notes, bass = chords[(index // 2) % 4]
        at = index * bar
        if index % 2 == 0:
            for note in notes:
                pad = additive(note, 2 * bar + 1.5, 3) * envelope(2 * bar + 1.5, 1.5, 1.5)
                track.add(pad, at, 0.06, rng.uniform(-0.5, 0.5))
            track.add(additive(bass, 2 * bar, 2) * envelope(2 * bar, 0.5, 1.0), at, 0.18)
        if index >= 2:
            for step in range(4):
                note = notes[(step + index) % len(notes)] + 12
                track.add(bell(note, 2.5), at + step * beat, 0.09, -0.4 if step % 2 else 0.4)
    track.finish(path, reverb_seconds=3.5, wet=0.5, length=16 * bar)


def upbeat(path: Path) -> None:
    """A plucked arpeggio over a light dance beat. 112 BPM, C major."""
    beat = 60 / 112
    bar = 4 * beat
    chords = [([60, 64, 67], 48), ([59, 62, 67], 43), ([57, 60, 64], 45), ([57, 60, 65], 41)]
    pattern = [0, 1, 2, 1, 0, 2, 1, 2]
    track = Track(16 * bar)
    for index in range(16):
        notes, bass = chords[(index // 2) % 4]
        at = index * bar
        for step in range(16):
            note = notes[pattern[step % 8] % 3] + (12 if step % 8 >= 4 else 0)
            track.add(pluck(note, 0.35), at + step * beat / 4, 0.09, -0.35 if step % 2 else 0.35)
        for step in range(8):
            track.add(pluck(bass - 12, 0.4, 6), at + step * beat / 2, 0.2)
        if index >= 2:
            for step in range(4):
                track.add(drum(150, 50, 0.4, 9), at + step * beat, 0.4)
                if step in (1, 3):
                    track.add(noise_hit(0.15, 25, False), at + step * beat, 0.04)
                track.add(noise_hit(0.05, 80, True), at + step * beat + beat / 2, 0.012)
    track.finish(path, reverb_seconds=1.2, wet=0.15, length=16 * bar)


if __name__ == "__main__":
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for name, make in (("epic", epic), ("calm", calm), ("upbeat", upbeat)):
        make(OUT_DIR / f"{name}.mp3")
        print("wrote", OUT_DIR / f"{name}.mp3")
