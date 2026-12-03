"""Local Uzbek neural speech synthesis (Ovoz TTS, Apache-2.0)."""
import io
import json
import os
import subprocess
import wave
import torch
from functools import lru_cache
from pathlib import Path
from threading import Lock

import numpy as np

MODEL = "ali10x/ovoz-tts-v1"
REVISION = "6db443b3c1984bcdf5a8f026af08c02c19206851"
FRONTEND = Path(__file__).with_name("ovoz_frontend.mjs")
INFERENCE_LOCK = Lock()


@lru_cache(maxsize=1)
def load_voice():
    import onnxruntime as ort
    from huggingface_hub import snapshot_download

    folder = Path(os.environ["OVOZ_MODEL_DIR"]) if os.getenv("OVOZ_MODEL_DIR") else Path(
        snapshot_download(MODEL, revision=REVISION, allow_patterns=[
            "ovoz-tts-v1.onnx", "ovoz-tts-v1.json", "uz-frontend.mjs", "LICENSE"]))
    providers = ["CPUExecutionProvider"]
    if torch.cuda.is_available() and "CUDAExecutionProvider" in ort.get_available_providers():
        ort.preload_dlls(cuda=False, cudnn=True, directory="")
        providers.insert(0, ("CUDAExecutionProvider", {"arena_extend_strategy": "kSameAsRequested",
                                                       "cudnn_conv_algo_search": "HEURISTIC"}))
    options = ort.SessionOptions()
    options.intra_op_num_threads = 2
    session = ort.InferenceSession(str(folder / "ovoz-tts-v1.onnx"), sess_options=options, providers=providers)
    rate = json.loads((folder / "ovoz-tts-v1.json").read_text())["sample_rate"]
    return session, folder / "uz-frontend.mjs", rate


def synthesize(text):
    with INFERENCE_LOCK:
        session, tokenizer, rate = load_voice()
        process = subprocess.run([os.getenv("OVOZ_NODE", "node"), str(FRONTEND), str(tokenizer)], input=text, text=True,
                                 capture_output=True, check=True, timeout=15)
        sentences = json.loads(process.stdout)
        if not sentences:
            raise ValueError("No pronounceable text")
        out = io.BytesIO()
        with wave.open(out, "wb") as wav:
            wav.setparams((1, 2, rate, 0, "NONE", ""))
            for i, sentence in enumerate(sentences):
                inputs = {"tokens": np.asarray([sentence["ids"]], dtype=np.int64),
                          "stress": np.asarray([sentence["stress"]], dtype=np.int64),
                          "voice": np.array([0], dtype=np.int64), "speed": np.array([1], dtype=np.float32),
                          "pitch_shift": np.array([0], dtype=np.float32), "pitch_range": np.array([1], dtype=np.float32)}
                audio, = session.run(["audio"], inputs)
                if i:
                    wav.writeframes(bytes(2 * rate // 6))
                wav.writeframes((np.clip(audio, -1, 1) * 32767).astype("<i2").tobytes())
        return out.getvalue(), "audio/wav"
