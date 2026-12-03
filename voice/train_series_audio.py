"""Fit the narrowband series recognizer using local synthetic, labelled speech."""
import subprocess
import tempfile
from pathlib import Path

import numpy as np

from series_audio import MODEL_PATH, features


def train():
    examples = {"AD": ("a de", "ade"), "AA": ("a a", "ikkita a"),
                "AB": ("a be", "abe"), "AE": ("a e", "ae"), "AF": ("a ef", "aef"),
                "": ("a", "de", "a se", "a ka", "bir", "salom", "bilmadim")}
    vectors, labels = [], []
    with tempfile.TemporaryDirectory() as tmp:
        wav = Path(tmp) / "example.wav"
        for code, phrases in examples.items():
            for phrase in phrases:
                for voice, speed in (("uz", 140), ("uz+m2", 160), ("uz+f2", 150), ("uz+f4", 180)):
                    subprocess.run(["espeak-ng", "-v", voice, "-s", str(speed), "-w", str(wav), phrase], check=True)
                    vector = features(wav)
                    if vector is not None:
                        vectors.append(vector)
                        labels.append(code)
    np.savez_compressed(MODEL_PATH, features=np.stack(vectors), labels=np.asarray(labels))
    print(f"Fitted {len(labels)} labelled examples")


if __name__ == "__main__":
    train()
