from contextlib import nullcontext
from unittest.mock import MagicMock

from rq.job import JobStatus

from app.endpoints.ingest import ingest_media
from app.models.schemas import IngestMediaRequest


def payload(video_version="version-a"):
    return IngestMediaRequest(
        media_rails_id=42,
        course_rails_id=7,
        video_url="http://mampf/video",
        transcript_upload_url="http://mampf/transcript",
        video_version=video_version,
    )


def queue(existing_job=None):
    q = MagicMock()
    q.connection.lock.return_value = nullcontext()
    q.fetch_job.return_value = existing_job
    q.enqueue.return_value.id = "ingest-42-version-a"
    return q


def test_ingest_enqueues_one_job_per_video_version():
    q = queue()

    assert ingest_media(payload(), q=q) == {
        "status": "queued", "job_id": "ingest-42-version-a"
    }
    assert q.enqueue.call_args.kwargs["job_id"] == "ingest-42-version-a"
    assert q.enqueue.call_args.kwargs["unique"] is True
    assert q.enqueue.call_args.kwargs["result_ttl"] == 0
    assert "failure_ttl" not in q.enqueue.call_args.kwargs
    assert "retry" not in q.enqueue.call_args.kwargs

    ingest_media(payload("version-b"), q=q)
    assert q.enqueue.call_args.kwargs["job_id"] == "ingest-42-version-b"


def test_ingest_returns_existing_active_job():
    existing_job = MagicMock(id="ingest-42-version-a")
    existing_job.get_status.return_value = JobStatus.STARTED
    q = queue(existing_job)

    assert ingest_media(payload(), q=q) == {
        "status": "queued", "job_id": existing_job.id
    }
    existing_job.delete.assert_not_called()
    q.enqueue.assert_not_called()


def test_ingest_replaces_stale_scheduled_job():
    existing_job = MagicMock(id="ingest-42-version-a")
    existing_job.get_status.return_value = JobStatus.SCHEDULED
    q = queue(existing_job)

    ingest_media(payload(), q=q)

    existing_job.delete.assert_called_once_with()
    q.enqueue.assert_called_once()


def test_ingest_replaces_terminally_failed_job_on_new_dispatch():
    existing_job = MagicMock(id="ingest-42-version-a")
    existing_job.get_status.return_value = JobStatus.FAILED
    q = queue(existing_job)

    ingest_media(payload(), q=q)

    existing_job.delete.assert_called_once_with()
    q.enqueue.assert_called_once()
    assert q.enqueue.call_args.kwargs["job_id"] == existing_job.id
