"""Few-word recognizer for isolated Uzbek passport series on narrowband calls."""
from functools import lru_cache
from pathlib import Path
import subprocess

import numpy as np

MODEL_PATH = Path(__file__).resolve().parent / "data" / "series_audio.npz"


def features(audio_file):
    pcm = subprocess.check_output(["ffmpeg", "-nostdin", "-v", "error", "-i", str(audio_file),
                                   "-t", "26", "-ar", "8000", "-ac", "1", "-f", "s16le", "-"])
    audio = np.frombuffer(pcm, dtype="<i2").astype(np.float32)
    if len(audio) < 200:
        return None
    frames = np.lib.stride_tricks.sliding_window_view(audio, 200)[::80]
    energy = np.mean(frames ** 2, axis=1)
    active = np.flatnonzero(energy > max(64, energy.max() * 0.006))
    if not len(active):
        return None
    frames = frames[active[0]:active[-1] + 1]
    if not 10 <= len(frames) <= 180:
        return None
    power = abs(np.fft.rfft(frames * np.hanning(200), n=256)) ** 2
    edges = np.geomspace(150, 3900, 18)
    freqs = np.fft.rfftfreq(256, 1 / 8000)
    filters = [np.maximum(0, np.minimum((freqs-a)/(b-a), (c-freqs)/(c-b)))
               for a, b, c in zip(edges, edges[1:], edges[2:])]
    bands = power @ np.asarray(filters).T
    spec = np.log(bands + max(bands.max() * 1e-5, 1))
    spec -= spec.mean(axis=1, keepdims=True)
    times = np.linspace(0, len(frames) - 1, 20)
    vector = np.stack([np.interp(times, np.arange(len(frames)), band) for band in spec.T]).ravel()
    return (vector / max(np.linalg.norm(vector), 1e-8)).astype(np.float32)


@lru_cache(maxsize=1)
def _model():
    with np.load(MODEL_PATH, allow_pickle=False) as model:
        return model["features"], model["labels"]


def recognize_series(audio_file):
    vector = features(audio_file)
    if vector is None:
        return ""
    training, labels = _model()
    similarity = training @ vector
    ranks = sorted(((float(np.max(similarity[labels == code])), code) for code in set(labels)), reverse=True)
    (score, code), (runner_up, _) = ranks[:2]
    margin = 0.012 if score >= 0.94 else 0.035
    return str(code) if score >= 0.88 and score - runner_up >= margin else ""
