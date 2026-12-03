import asyncio
import os
import subprocess
import tempfile
import time
import wave
from pathlib import Path

import numpy as np

from uuid import uuid4
from intake import identify, login, submit
from rag_engine import UzbekLegalRAG
from stt_uz import transcribe_uzbek
from tts_uz import synthesize_uzbek_audio

SOURCE_DEVICE = os.getenv("AI_IN_SOURCE", "ai_in.monitor")
SINK_DEVICE = os.getenv("AI_OUT_SINK", "ai_out")
SAMPLE_RATE = int(os.getenv("BRIDGE_RATE", "16000"))
CHANNELS = 1
FRAME_MS = 30
FRAME_SAMPLES = int(SAMPLE_RATE * FRAME_MS / 1000)
FRAME_BYTES = FRAME_SAMPLES * 2  # int16 mono

RMS_THRESHOLD = float(os.getenv("VAD_RMS_THRESHOLD", "350"))
SILENCE_SEC = float(os.getenv("VAD_SILENCE_SEC", "0.9"))
MIN_SPEECH_SEC = float(os.getenv("VAD_MIN_SPEECH_SEC", "0.5"))
MAX_SPEECH_SEC = float(os.getenv("VAD_MAX_SPEECH_SEC", "15.0"))


def save_wav(pcm_bytes: bytes, path: Path) -> None:
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(CHANNELS)
        wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE)
        wf.writeframes(pcm_bytes)


def play_audio_to_sink(audio_bytes: bytes, media_type: str, sink: str) -> None:
    suffix = ".mp3" if "mpeg" in media_type or "mp3" in media_type else ".wav"
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        tmp.write(audio_bytes)
        tmp_path = Path(tmp.name)
    try:
        env = os.environ.copy()
        env["PULSE_SINK"] = sink
        if subprocess.run(["which", "ffplay"], capture_output=True).returncode == 0:
            subprocess.run(
                ["ffplay", "-nodisp", "-autoexit", "-loglevel", "quiet", str(tmp_path)],
                env=env,
                check=True,
            )
        elif subprocess.run(["which", "mpv"], capture_output=True).returncode == 0:
            subprocess.run(
                ["mpv", "--no-video", "--really-quiet", f"--audio-device=pulse/{sink}", str(tmp_path)],
                check=True,
            )
        elif suffix == ".wav":
            subprocess.run(["paplay", f"--device={sink}", str(tmp_path)], check=True)
        else:
            raise RuntimeError("Install ffmpeg (ffplay) or mpv to play MP3 from Edge TTS into ai_out")
    finally:
        tmp_path.unlink(missing_ok=True)


async def bridge_loop(phone: str) -> None:
    token = await asyncio.to_thread(login)
    identity = await asyncio.to_thread(identify, token)
    call_id = str(uuid4())
    transcript = []
    rag = UzbekLegalRAG()
    proc = await asyncio.create_subprocess_exec(
        "parec",
        f"--device={SOURCE_DEVICE}",
        "--format=s16le",
        f"--rate={SAMPLE_RATE}",
        f"--channels={CHANNELS}",
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    assert proc.stdout is not None

    speaking = False
    voiced_frames: list[bytes] = []
    silence_chunks = 0
    max_silence_chunks = max(1, int(SILENCE_SEC * 1000 / FRAME_MS))
    min_voiced_chunks = max(1, int(MIN_SPEECH_SEC * 1000 / FRAME_MS))
    max_voiced_chunks = max(min_voiced_chunks + 1, int(MAX_SPEECH_SEC * 1000 / FRAME_MS))

    print(f"[bridge] Listening on {SOURCE_DEVICE} -> speaking to {SINK_DEVICE} at {SAMPLE_RATE} Hz")

    try:
        while True:
            chunk = await proc.stdout.readexactly(FRAME_BYTES)
            samples = np.frombuffer(chunk, dtype=np.int16)
            rms = float(np.sqrt(np.mean(samples.astype(np.float32) ** 2))) if samples.size else 0.0

            if rms >= RMS_THRESHOLD:
                if not speaking:
                    speaking = True
                    voiced_frames = []
                    silence_chunks = 0
                    print("[vad] Speech started")
                voiced_frames.append(chunk)
                silence_chunks = 0
            elif speaking:
                voiced_frames.append(chunk)
                silence_chunks += 1
            if speaking:
                if silence_chunks >= max_silence_chunks or len(voiced_frames) >= max_voiced_chunks:
                    speaking = False
                    frames_to_process = voiced_frames
                    voiced_frames = []
                    speech_length = len(frames_to_process) - silence_chunks
                    silence_chunks = 0

                    if speech_length < min_voiced_chunks:
                        continue

                    with tempfile.NamedTemporaryFile(delete=False, suffix=".wav") as tmp_wav:
                        wav_path = Path(tmp_wav.name)
                    save_wav(b"".join(frames_to_process), wav_path)

                    try:
                        t0 = time.perf_counter()
                        user_text = await asyncio.to_thread(transcribe_uzbek, str(wav_path))
                        print(f"[stt] ({time.perf_counter() - t0:.2f}s): {user_text!r}")
                        if not user_text.strip():
                            continue

                        transcript.append(user_text.strip())
                        t1 = time.perf_counter()
                        rag_out = await asyncio.to_thread(rag.answer, user_text)
                        reply_text = (rag_out.get("response") or "").strip()
                        print(f"[rag] ({time.perf_counter() - t1:.2f}s): {reply_text}")
                        if not reply_text:
                            continue

                        t2 = time.perf_counter()
                        audio_bytes, media_type = await synthesize_uzbek_audio(reply_text)
                        await asyncio.to_thread(play_audio_to_sink, audio_bytes, media_type, SINK_DEVICE)
                        print(f"[tts+play] ({time.perf_counter() - t2:.2f}s) sent to {SINK_DEVICE}")
                    finally:
                        wav_path.unlink(missing_ok=True)
    except asyncio.IncompleteReadError:
        print("[bridge] parec stream closed")
    finally:
        if proc.returncode is None:
            proc.terminate()
            await proc.wait()
        content = " ".join(transcript)
        if len(content) >= 5:
            with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", encoding="utf-8", delete=False) as pending:
                pending.write(content)
            try:
                receipt = await asyncio.to_thread(submit, phone, content, token, identity, call_id)
            except Exception:
                print(f"[intake] Yetkazish tasdiqlanmadi. Transkript: {pending.name}")
                raise
            Path(pending.name).unlink()
            print("[intake]", receipt["complaint_number"])


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--phone", required=True)
    args = parser.parse_args()
    try:
        asyncio.run(bridge_loop(args.phone))
    except KeyboardInterrupt:
        pass