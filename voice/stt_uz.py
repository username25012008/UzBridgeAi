"""Lazy-loaded Uzbek Whisper pipeline; model weights download on first STT use."""
import os
from functools import lru_cache
from threading import Lock

_load_lock = Lock()


@lru_cache(maxsize=1)
def _pipeline():
    import torch
    from transformers import pipeline

    device = "cuda:0" if torch.cuda.is_available() else "cpu"
    dtype = torch.float16 if torch.cuda.is_available() else torch.float32
    return pipeline(
        "automatic-speech-recognition",
        model=os.getenv("ASR_MODEL", "navai-uz/whisper-medium-uzbek"),
        dtype=dtype,
        device=device,
    )


def recognizer():
    with _load_lock:
        return _pipeline()


def warm_recognizer():
    import numpy as np

    model = recognizer()
    if model.device.type == "cuda":
        model(np.zeros(8000, dtype=np.float32),
              generate_kwargs={"language": "uzbek", "task": "transcribe", "max_new_tokens": 2})


FIELD_PROMPTS = {
    "passport": "Pasport seriyasi ikki harfdan iborat. Hujjat raqami raqamlar yoki sonlar bilan aytiladi.",
    "birth_date": "Tug‘ilgan sana. Kun, oy nomi va yil o‘zbek tilida aytiladi.",
}


def transcribe_uzbek(audio_path: str, field: str | None = None) -> str:
    model = recognizer()
    options = {"language": "uzbek", "task": "transcribe"}
    if field in ("passport_series", "passport_number"):
        field = "passport"
    if field in FIELD_PROMPTS:
        options["prompt_ids"] = model.tokenizer.get_prompt_ids(
            FIELD_PROMPTS[field], return_tensors="pt").to(model.device)
        options["num_beams"] = 3
    result = model(audio_path, chunk_length_s=30, generate_kwargs=options)
    return result["text"].strip()
