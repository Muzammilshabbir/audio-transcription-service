import json
import subprocess
import tempfile
from pathlib import Path
from typing import List, Dict

import whisper

from .config import CHUNK_SECONDS, CHUNK_DIR, MODEL_NAME

# The model is loaded once when the worker process starts.
# Loading it for every request would be unnecessarily expensive.
model = whisper.load_model(MODEL_NAME)


def get_duration_seconds(file_path: str) -> float:
    """Read audio duration using ffprobe."""
    result = subprocess.run(
        [
            "ffprobe",
            "-v", "error",
            "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1",
            file_path,
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    return float(result.stdout.strip())


def split_audio(file_path: str, job_id: str) -> List[tuple[Path, float]]:
    """
    Split long audio into fixed-duration WAV chunks.

    Returns (chunk_path, start_offset_seconds).
    """
    duration = get_duration_seconds(file_path)

    if duration <= CHUNK_SECONDS:
        return [(Path(file_path), 0.0)]

    job_chunk_dir = CHUNK_DIR / job_id
    job_chunk_dir.mkdir(parents=True, exist_ok=True)

    chunks = []
    start = 0.0
    index = 0

    while start < duration:
        output = job_chunk_dir / f"chunk_{index:04d}.wav"

        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-ss", str(start),
                "-i", file_path,
                "-t", str(CHUNK_SECONDS),
                "-ac", "1",
                "-ar", "16000",
                str(output),
            ],
            capture_output=True,
            check=True,
        )

        chunks.append((output, start))
        start += CHUNK_SECONDS
        index += 1

    return chunks


def transcribe_audio(file_path: str, job_id: str) -> Dict:
    """
    Transcribe audio and return segment-level timestamps.

    For long recordings, each chunk is transcribed independently and
    the chunk's start offset is added to Whisper's local timestamps.
    """
    chunks = split_audio(file_path, job_id)

    all_segments = []
    detected_language = None

    try:
        for chunk_path, offset in chunks:
            result = model.transcribe(str(chunk_path))

            detected_language = detected_language or result.get("language")

            for segment in result.get("segments", []):
                all_segments.append(
                    {
                        "start": round(float(segment["start"]) + offset, 3),
                        "end": round(float(segment["end"]) + offset, 3),
                        "text": segment["text"].strip(),
                    }
                )

        transcript = " ".join(
            segment["text"] for segment in all_segments
        ).strip()

        return {
            "language": detected_language,
            "text": transcript,
            "segments": all_segments,
        }

    finally:
        # Do not keep temporary chunks after a successful or failed job.
        job_chunk_dir = CHUNK_DIR / job_id
        if job_chunk_dir.exists() and job_chunk_dir != Path(file_path).parent:
            for child in job_chunk_dir.iterdir():
                child.unlink(missing_ok=True)
            job_chunk_dir.rmdir()
