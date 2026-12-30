import json
import base64
import hmac
import hashlib
import shutil
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from unittest.mock import patch, MagicMock

from app.core.config import get_settings
from app.core.exceptions import TranscriptionError
from app.services.whisper import _download_audio, notify_transcription_failed, upload_vtt_file


def _verify_token(token_str: str, expected_secret: str, expected_scope: str):
    parts = token_str.split(".")
    assert len(parts) == 2, "Token should be <payload_b64>.<signature>"
    payload_b64, signature = parts

    expected_sig = hmac.new(
        expected_secret.encode("utf-8"),
        payload_b64.encode("ascii"),
        hashlib.sha256,
    ).hexdigest()
    assert signature == expected_sig, "HMAC signature mismatch"

    padding_needed = (-len(payload_b64)) % 4
    payload_bytes = base64.urlsafe_b64decode((payload_b64 + "=" * padding_needed).encode("ascii"))
    payload = json.loads(payload_bytes.decode("utf-8"))

    assert payload["purpose"] == "mampfsearch_api"
    assert payload["scope"] == expected_scope
    assert "expires_at" in payload
    assert "nonce" in payload


@pytest.mark.offline
def test_download_audio_attaches_bearer_header(monkeypatch, tmp_path):
    settings = get_settings()
    monkeypatch.setattr(settings, "MAMPF_API_SECRET", "test-secret-key-12345678901234567890")
    monkeypatch.setattr(settings, "DEVELOPMENT", True)

    audio_path = tmp_path / "audio.wav"
    video_url = "http://mampf:3000/media/42/video/transcription_stream?token=abc"

    with patch("subprocess.run") as mock_run:
        mock_run.return_value = MagicMock(returncode=0)
        _download_audio(video_url, audio_path)

        assert mock_run.called
        cmd = mock_run.call_args[0][0]

        assert cmd[cmd.index("-protocol_whitelist") + 1] == "http,https,tcp,tls"
        assert "-tls_verify" not in cmd

        assert "-headers" in cmd
        headers_idx = cmd.index("-headers")
        headers_val = cmd[headers_idx + 1]

        assert headers_val.startswith("Authorization: Bearer ")
        assert headers_val.endswith("\r\n")

        token = headers_val[len("Authorization: Bearer ") : -2]
        _verify_token(token, "test-secret-key-12345678901234567890", "/media/42/video/transcription_stream")


@pytest.mark.offline
def test_download_audio_allows_only_verified_https_in_production(monkeypatch, tmp_path):
    settings = get_settings()
    monkeypatch.setattr(settings, "DEVELOPMENT", False)
    video_url = "https://mampf.example/media/42/video/transcription_stream?token=abc"

    with patch("subprocess.run") as mock_run:
        _download_audio(video_url, tmp_path / "audio.wav")
        cmd = mock_run.call_args.args[0]
        assert cmd[cmd.index("-protocol_whitelist") + 1] == "https,tcp,tls"
        assert cmd[cmd.index("-tls_verify") + 1] == "1"


@pytest.mark.offline
@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="needs ffmpeg")
def test_download_audio_fails_when_the_download_breaks_off(monkeypatch, tmp_path):
    settings = get_settings()
    monkeypatch.setattr(settings, "MAMPF_API_SECRET", "test-secret-key-12345678901234567890")
    monkeypatch.setattr(settings, "DEVELOPMENT", True)

    source = tmp_path / "source.wav"
    subprocess.run(
        ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=duration=5", str(source)],
        check=True,
    )
    video = source.read_bytes()

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Length", str(len(video)))
            self.end_headers()
            self.wfile.write(video if self.path == "/complete" else video[: len(video) // 2])

        def log_message(self, *args):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        base_url = f"http://127.0.0.1:{server.server_port}"
        try:
            _download_audio(f"{base_url}/complete", tmp_path / "complete.wav")
            with pytest.raises(TranscriptionError):
                _download_audio(f"{base_url}/broken-off", tmp_path / "broken-off.wav")
        finally:
            server.shutdown()


@pytest.mark.offline
def test_upload_vtt_attaches_bearer_header(monkeypatch, tmp_path):
    settings = get_settings()
    monkeypatch.setattr(settings, "MAMPF_API_SECRET", "test-secret-key-12345678901234567890")

    vtt_file = tmp_path / "transcript.vtt"
    vtt_file.write_text("WEBVTT\n\n00:00:00.000 --> 00:00:01.000\nHello")
    upload_url = "http://mampf:3000/api/webhooks/media/42/transcripts?token=xyz"

    with patch("httpx.post") as mock_post:
        mock_response = MagicMock()
        mock_response.raise_for_status.return_value = None
        mock_post.return_value = mock_response

        upload_vtt_file(vtt_file, upload_url)

        assert mock_post.called
        _, kwargs = mock_post.call_args

        assert "headers" in kwargs
        assert "Authorization" in kwargs["headers"]
        auth_header = kwargs["headers"]["Authorization"]
        assert auth_header.startswith("Bearer ")

        token = auth_header[len("Bearer ") :]
    _verify_token(token, "test-secret-key-12345678901234567890", "/api/webhooks/media/42/transcripts")


@pytest.mark.offline
def test_notify_transcription_failed_attaches_bearer_header(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "MAMPF_API_SECRET", "test-secret-key-12345678901234567890")
    failed_url = "http://mampf:3000/api/webhooks/media/42/transcription_failed?token=xyz"

    with patch("httpx.post") as mock_post:
        mock_response = MagicMock()
        mock_response.raise_for_status.return_value = None
        mock_post.return_value = mock_response

        notify_transcription_failed(failed_url, "Whisper unavailable")

        _, kwargs = mock_post.call_args
        assert kwargs["json"] == {"error": "Whisper unavailable"}
        auth_header = kwargs["headers"]["Authorization"]
        _verify_token(
            auth_header[len("Bearer "):],
            "test-secret-key-12345678901234567890",
            "/api/webhooks/media/42/transcription_failed",
        )


@pytest.mark.offline
def test_download_audio_raises_when_secret_missing(monkeypatch, tmp_path):
    from app.core.exceptions import TranscriptionError

    settings = get_settings()
    monkeypatch.setattr(settings, "MAMPF_API_SECRET", "")

    audio_path = tmp_path / "audio.wav"
    video_url = "http://mampf:3000/media/42/video/transcription_stream?token=abc"

    with pytest.raises(TranscriptionError, match="MAMPF_API_SECRET is not configured"):
        _download_audio(video_url, audio_path)


@pytest.mark.offline
def test_upload_vtt_raises_when_secret_missing(monkeypatch, tmp_path):
    from app.core.exceptions import TranscriptUploadError

    settings = get_settings()
    monkeypatch.setattr(settings, "MAMPF_API_SECRET", "")

    vtt_file = tmp_path / "transcript.vtt"
    vtt_file.write_text("WEBVTT\n\n00:00:00.000 --> 00:00:01.000\nHello")
    upload_url = "http://mampf:3000/api/webhooks/media/42/transcripts?token=xyz"

    with pytest.raises(TranscriptUploadError, match="MAMPF_API_SECRET is not configured"):
        upload_vtt_file(vtt_file, upload_url)
