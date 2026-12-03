import asyncio
import logging
import os
import re
import subprocess

import edge_tts

VOICE = "uz-UZ-MadinaNeural"
MAX_TTS_CHARS = 4000


def _clean_text(text: str) -> str:
    text = re.sub(r"[*#_`«»\"()\[\]]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _offline_speech(text: str) -> tuple[bytes, str]:
    normalized = text.replace("o‘", "o'").replace("g‘", "g'").replace("’", "'")
    proc = subprocess.run(
        ["espeak-ng", "-v", "uz", "-s", "145", "--stdout", normalized],
        capture_output=True,
        check=True,
        timeout=30,
    )
    if not proc.stdout:
        raise RuntimeError("Offline speech engine returned no audio")
    return proc.stdout, "audio/wav"


async def synthesize_uzbek_audio(text: str) -> tuple[bytes, str]:
    clean = _clean_text(text)
    if len(clean) > MAX_TTS_CHARS:
        raise ValueError(f"Text is too long (max {MAX_TTS_CHARS} characters)")
    if not clean:
        raise ValueError("Text cannot be empty")

    if os.getenv("UZBRIDGE_TTS_BACKEND", "ovoz") == "ovoz":
        try:
            from ovoz_tts import synthesize
            return await asyncio.to_thread(synthesize, clean)
        except Exception as exc:
            # ONNX provider failures use provider-specific exception classes.
            logging.getLogger("uvicorn.error").warning("Local TTS inference failed: %s", type(exc).__name__)
    try:
        chunks = []
        communicate = edge_tts.Communicate(clean, VOICE, rate="+0%")
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                chunks.append(chunk["data"])
        if chunks:
            return b"".join(chunks), "audio/mpeg"
    except Exception:
        # Edge TTS is a network service; use the local engine if it is unavailable.
        pass
    return await asyncio.to_thread(_offline_speech, clean)
