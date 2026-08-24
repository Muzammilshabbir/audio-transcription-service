import json
import logging
from concurrent.futures import ThreadPoolExecutor

from .config import MAX_RETRIES, MAX_WORKERS
from .db import get_job, update_job
from .transcription import transcribe_audio

logger = logging.getLogger(__name__)

# A bounded pool prevents an unlimited number of expensive transcription
# operations from running at the same time.
executor = ThreadPoolExecutor(max_workers=MAX_WORKERS)


def submit_transcription(job_id: str):
    executor.submit(process_job, job_id)


def process_job(job_id: str):
    job = get_job(job_id)
    if not job:
        logger.error("Job %s was not found", job_id)
        return

    attempts = int(job["attempts"]) + 1
    update_job(job_id, status="processing", attempts=attempts, error=None)

    try:
        result = transcribe_audio(job["file_path"], job_id)

        update_job(
            job_id,
            status="completed",
            language=result["language"],
            transcript=result["text"],
            segments_json=json.dumps(result["segments"]),
        )

    except Exception as exc:
        logger.exception("Transcription failed for job %s", job_id)

        if attempts < MAX_RETRIES:
            update_job(
                job_id,
                status="retrying",
                error=str(exc),
            )
            # A real distributed system would use queue-level delayed
            # retries/exponential backoff. This local example resubmits.
            submit_transcription(job_id)
        else:
            update_job(
                job_id,
                status="failed",
                error=str(exc),
            )
