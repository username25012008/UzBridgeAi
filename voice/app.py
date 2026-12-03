import asyncio
import os
from contextlib import asynccontextmanager
import logging
import time
import tempfile
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import HTMLResponse, Response
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from passport_standard import STANDARD
from spoken_identity import normalized_field
from series_audio import recognize_series
from rag_engine import MAX_QUERY_CHARS, UzbekLegalRAG
from tts_uz import synthesize_uzbek_audio

BASE_DIR = Path(__file__).resolve().parent
MAX_AUDIO_BYTES = 20 * 1024 * 1024
logger = logging.getLogger("uvicorn.error")
rag = UzbekLegalRAG()


def warm_models():
    from stt_uz import warm_recognizer

    def warm_voice():
        from ovoz_tts import synthesize
        synthesize("Assalomu alaykum.")

    steps = [("STT", warm_recognizer)]
    if os.getenv("UZBRIDGE_TTS_BACKEND", "ovoz") == "ovoz":
        steps.append(("TTS", warm_voice))
    steps.append(("RAG", lambda: rag.search("Iste’molchi huquqlari", top_k=1)))
    for name, prepare in steps:
        try:
            prepare()
            logger.info("%s model ready", name)
        except Exception:
            logger.exception("%s warmup failed", name)


@asynccontextmanager
async def lifespan(_app):
    warmup = asyncio.create_task(asyncio.to_thread(warm_models))
    try:
        yield
    finally:
        warmup.cancel()


app = FastAPI(title="UzBridge AI", version="1.1.0", lifespan=lifespan)


class TextQuery(BaseModel):
    text: str = Field(min_length=1, max_length=MAX_QUERY_CHARS)


class AdviceQuery(TextQuery):
    include_cases: bool = True


@app.get("/api/passport-series")
async def passport_standard():
    return STANDARD


@app.get("/", response_class=HTMLResponse)
async def index():
    return (BASE_DIR / "index.html").read_text(encoding="utf-8")


@app.post("/api/stt")
async def speech_to_text(audio: UploadFile = File(...), field: Literal["passport", "passport_series", "passport_number", "birth_date"] | None = Form(None)):
    started = time.perf_counter()
    suffix = Path(audio.filename or "audio.webm").suffix.lower()
    if suffix not in {".webm", ".wav", ".mp3", ".m4a", ".ogg", ".mp4", ".mpeg"}:
        suffix = ".webm"
    temp_path = None
    size = 0
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
            temp_path = tmp.name
            while chunk := await audio.read(1024 * 1024):
                size += len(chunk)
                if size > MAX_AUDIO_BYTES:
                    raise HTTPException(status_code=413, detail="Audio file is too large (20 MB maximum)")
                tmp.write(chunk)
        if size == 0:
            raise HTTPException(status_code=400, detail="Audio file is empty")
        from stt_uz import transcribe_uzbek
        text = await run_in_threadpool(transcribe_uzbek, temp_path, field)
        canonical = {"normalized_text": normalized_field(field, text)} if field else {}
        if field == "passport_series" and not canonical["normalized_text"] and 0 < len(text.split()) <= 3:
            canonical["normalized_text"] = await run_in_threadpool(recognize_series, temp_path)
        return {**canonical, "recognized_text": text, "stt_time_sec": round(time.perf_counter() - started, 2)}
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Speech recognition failed")
        raise HTTPException(status_code=502, detail=f"STT failed: {type(exc).__name__}: {exc}") from exc
    finally:
        await audio.close()
        if temp_path and os.path.exists(temp_path):
            os.remove(temp_path)


@app.post("/api/ask")
async def ask_legal(payload: AdviceQuery):
    started = time.perf_counter()
    try:
        result = await run_in_threadpool(rag.answer, payload.text, include_cases=payload.include_cases)
        result["ai_time_sec"] = round(time.perf_counter() - started, 2)
        return result
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"RAG/LLM unavailable: {type(exc).__name__}") from exc


@app.post("/api/tts")
async def text_to_speech(payload: TextQuery):
    started = time.perf_counter()
    try:
        audio_bytes, media_type = await synthesize_uzbek_audio(payload.text)
        return Response(content=audio_bytes, media_type=media_type,
                        headers={"X-TTS-Time": str(round(time.perf_counter() - started, 2))})
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"TTS unavailable: {type(exc).__name__}") from exc
