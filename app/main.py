import json
import uuid
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile, status

from .config import ALLOWED_EXTENSIONS, MAX_FILE_SIZE_MB, UPLOAD_DIR
from .db import create_job, get_job, init_db
from .worker import submit_transcription

app = FastAPI(
    title="Audio Transcription Service",
    version="1.0.0",
    description="Asynchronous audio transcription with segment timestamps.",
)


@app.on_event("startup")
def startup():
    init_db()


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/transcriptions", status_code=status.HTTP_202_ACCEPTED)
async def create_transcription(file: UploadFile = File(...)):
    if not file.filename:
        raise HTTPException(status_code=400, detail="Filename is required")

    extension = Path(file.filename).suffix.lower()

    if extension not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported audio format: {extension}",
        )

    # Read with a size limit instead of accepting an unbounded upload.
    max_bytes = MAX_FILE_SIZE_MB * 1024 * 1024
    content = await file.read(max_bytes + 1)

    if len(content) > max_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"File is larger than {MAX_FILE_SIZE_MB} MB",
        )

    job_id = str(uuid.uuid4())
    safe_name = f"{job_id}{extension}"
    file_path = UPLOAD_DIR / safe_name
    file_path.write_bytes(content)

    create_job(
        job_id=job_id,
        filename=file.filename,
        file_path=str(file_path),
    )

    submit_transcription(job_id)

    return {
        "job_id": job_id,
        "status": "queued",
        "message": "Audio accepted for transcription.",
    }


@app.get("/transcriptions/{job_id}")
def get_transcription(job_id: str):
    job = get_job(job_id)

    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    response = {
        "job_id": job["id"],
        "filename": job["filename"],
        "status": job["status"],
        "attempts": job["attempts"],
        "created_at": job["created_at"],
        "updated_at": job["updated_at"],
    }

    if job["status"] == "completed":
        response.update(
            {
                "language": job["language"],
                "text": job["transcript"],
                "segments": json.loads(job["segments_json"] or "[]"),
            }
        )

    if job["status"] == "failed":
        response["error"] = job["error"]

    return response
