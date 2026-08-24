# Audio Transcription Service

A small FastAPI-based transcription service built as part of the Volga Partners AI & Software Engineer assessment.

The service accepts common audio formats, creates an asynchronous transcription job, transcribes speech using OpenAI Whisper, returns segment-level timestamps, and includes basic retry/recovery handling.

## What it demonstrates

- Audio upload through a REST API
- WAV, MP3, M4A, FLAC, OGG and WebM validation
- Speech-to-text using Whisper
- Segment-level timestamps
- Long-audio chunking
- Asynchronous background processing
- Bounded concurrency
- Job status tracking
- Retry handling
- Basic persistent job metadata using SQLite
- Clear separation between API, worker, database and transcription logic

## Architecture

```text
                    Client
                      |
                      v
                 FastAPI API
                      |
              Validate audio
                      |
                      v
                Local storage
                      |
                      v
                  Job record
                      |
                      v
              Background worker
                      |
              +-------+-------+
              |               |
        Short audio       Long audio
              |               |
              |          FFmpeg chunks
              |               |
              +-------+-------+
                      |
                    Whisper
                      |
                      v
             Timestamped segments
                      |
                      v
                  SQLite
```

For a production deployment, I would replace the local components with managed infrastructure such as S3 for audio storage, SQS for the job queue, PostgreSQL for metadata/transcripts, and ECS or another container platform for workers.

## Why Whisper?

I chose Whisper because it is an established open-source speech-to-text model and fits the requirement that the focus should be on engineering rather than training a model from scratch.

The model is loaded once when the worker process starts. Loading it for every request would add unnecessary latency and resource usage.

## API

### Health check

```http
GET /health
```

Example:

```json
{
  "status": "ok"
}
```

### Create transcription job

```http
POST /transcriptions
Content-Type: multipart/form-data
```

Example using curl:

```bash
curl -X POST "http://localhost:8000/transcriptions" \
  -F "file=@sample.mp3"
```

Response:

```json
{
  "job_id": "8a8f...",
  "status": "queued",
  "message": "Audio accepted for transcription."
}
```

The API returns immediately rather than keeping the HTTP request open while the audio is transcribed.

### Check transcription status

```http
GET /transcriptions/{job_id}
```

While processing:

```json
{
  "job_id": "8a8f...",
  "filename": "sample.mp3",
  "status": "processing",
  "attempts": 1
}
```

When completed:

```json
{
  "job_id": "8a8f...",
  "filename": "sample.mp3",
  "status": "completed",
  "attempts": 1,
  "language": "en",
  "text": "Hello, welcome to the meeting.",
  "segments": [
    {
      "start": 0.0,
      "end": 3.4,
      "text": "Hello, welcome to the meeting."
    }
  ]
}
```

## Handling different audio formats

The API validates the file extension before accepting the upload.

Whisper uses FFmpeg internally for many common formats. For a production system, I would additionally validate the actual MIME/file signature rather than relying only on the filename extension.

If a deployment receives a format that is not supported by the transcription runtime, I would normalize it using FFmpeg to a consistent format such as mono 16 kHz WAV before transcription.

## Handling long audio

Long recordings should not block an HTTP request.

The current implementation:

1. Accepts the audio.
2. Creates a background transcription job.
3. Checks the audio duration.
4. Splits long recordings into fixed-size chunks.
5. Transcribes each chunk.
6. Adds the chunk's start offset to Whisper's timestamps.
7. Combines all segments into the final transcript.

For example, if a chunk starts at 600 seconds and Whisper reports a segment from 4 to 8 seconds, the final timestamps become 604 to 608 seconds.

For a production system, I would make the chunking job distributed and track individual chunk status so a failed chunk can be retried without retranscribing the entire recording.

## Concurrent uploads

I use a bounded worker pool instead of starting an unlimited number of transcription operations.

This prevents a sudden number of uploads from consuming all CPU/GPU resources.

For production, I would use a durable queue such as AWS SQS and scale workers based on queue depth and available compute resources.

The API would remain lightweight while workers perform the expensive transcription work.

## Storage

The current assessment implementation uses local storage and SQLite so it can be run easily without external infrastructure.

For production I would use:

- **S3** for original audio files
- **PostgreSQL** for job metadata and transcripts
- **SQS** for asynchronous transcription jobs

I would not store large audio binaries directly inside PostgreSQL.

A production data model could look like:

```text
AudioFile
---------
id
filename
s3_key
format
size
status
created_at

Transcript
----------
id
audio_file_id
language
created_at

TranscriptSegment
-----------------
id
transcript_id
start_time
end_time
text
```

## Retry and recovery

The worker retries failed transcription jobs up to a configured limit.

Not every failure should be retried. For example:

- Temporary service/network failure -> retry
- Rate limit -> retry with backoff
- Invalid/corrupt audio -> fail
- Unsupported format -> fail

The current local implementation keeps the retry mechanism intentionally simple. In production I would use queue-level retries with exponential backoff and a dead-letter queue.

Jobs should also be idempotent so retrying a job does not create duplicate transcripts.

## Security considerations

For a production API I would additionally add:

- Authentication and authorization
- MIME/file signature validation
- File size limits
- Rate limiting
- Malware scanning where required
- Secure object-storage permissions
- Encryption at rest and in transit
- Secrets management
- Audit logging

The API should not trust user-provided filenames or paths.

## Observability

For production, I would monitor:

- Upload failures
- Transcription failures
- Job queue depth
- Transcription latency
- API latency
- Worker utilization
- Average audio processing time
- Retry counts
- Model/API errors
- Cost per transcription

I would use centralized logging and metrics so failures can be investigated without manually inspecting individual servers.

## Production AWS design

A possible AWS deployment would be:

```text
                    Client
                      |
                      v
               API Gateway / ALB
                      |
                      v
                 FastAPI on ECS
                      |
             +--------+---------+
             |                  |
             v                  v
             S3                SQS
        Audio storage      Transcription jobs
                                |
                         +------+------+
                         |             |
                         v             v
                     Worker 1       Worker 2
                         |             |
                         +------+------+
                                |
                              Whisper
                                |
                                v
                         PostgreSQL / RDS
```

The important design decision is to keep the API layer separate from the expensive transcription workers. This allows the API to remain responsive while transcription workloads can scale independently.

## Trade-offs and future improvements

This implementation intentionally keeps infrastructure simple so it can be run locally.

For a production deployment I would improve it by:

1. Moving audio storage to S3.
2. Replacing the local executor with SQS and distributed workers.
3. Moving SQLite to PostgreSQL.
4. Adding exponential backoff and a dead-letter queue.
5. Adding authentication and rate limiting.
6. Adding structured logging and metrics.
7. Tracking individual long-audio chunks.
8. Adding automated evaluation using a representative transcription dataset.
9. Considering GPU-enabled workers for higher throughput.
10. Adding idempotency keys to prevent duplicate jobs.

## Running locally

### 1. Install FFmpeg

Whisper requires FFmpeg for audio processing.

On Ubuntu/Debian:

```bash
sudo apt update
sudo apt install ffmpeg
```

On macOS:

```bash
brew install ffmpeg
```

On Windows, install FFmpeg and make sure `ffmpeg` and `ffprobe` are available on PATH.

Verify:

```bash
ffmpeg -version
ffprobe -version
```

### 2. Create a virtual environment

```bash
python -m venv .venv
```

Activate it.

Linux/macOS:

```bash
source .venv/bin/activate
```

Windows:

```bash
.venv\Scripts\activate
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Start the API

```bash
uvicorn app.main:app --reload
```

The API will be available at:

```text
http://localhost:8000
```

Swagger documentation:

```text
http://localhost:8000/docs
```

### 5. Submit an audio file

```bash
curl -X POST "http://localhost:8000/transcriptions" \
  -F "file=@sample.mp3"
```

Then use the returned `job_id`:

```bash
curl "http://localhost:8000/transcriptions/YOUR_JOB_ID"
```

## Testing

Run:

```bash
pytest
```

The tests cover the basic health endpoint and unsupported file validation.

## Notes

This implementation is intentionally designed as a small assessment project rather than a complete production platform. The README separates what is implemented locally from what I would use in a production AWS environment.
