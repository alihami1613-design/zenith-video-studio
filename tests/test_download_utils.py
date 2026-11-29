import io

import pytest

from download_utils import (
    MAX_INLINE_AUDIO_PREVIEW_BYTES,
    MAX_INLINE_VIDEO_PREVIEW_BYTES,
    should_inline_preview,
    save_bounded_fileobj,
    save_streaming_response,
    DownloadTooLargeError,
    uploaded_file_identity,
    probe_media_duration,
    validate_output_file,
)


def test_inline_preview_limits_accept_values_at_or_below_boundary():
    assert should_inline_preview(0, MAX_INLINE_VIDEO_PREVIEW_BYTES)
    assert should_inline_preview(MAX_INLINE_VIDEO_PREVIEW_BYTES, MAX_INLINE_VIDEO_PREVIEW_BYTES)
    assert should_inline_preview(MAX_INLINE_AUDIO_PREVIEW_BYTES, MAX_INLINE_AUDIO_PREVIEW_BYTES)


def test_inline_preview_limits_reject_oversized_media():
    assert not should_inline_preview(MAX_INLINE_VIDEO_PREVIEW_BYTES + 1, MAX_INLINE_VIDEO_PREVIEW_BYTES)
    assert not should_inline_preview(MAX_INLINE_AUDIO_PREVIEW_BYTES + 1, MAX_INLINE_AUDIO_PREVIEW_BYTES)


def test_inline_preview_limits_reject_invalid_sizes_and_limits():
    for size, limit in ((-1, 100), (100, 0), (None, 100), ("invalid", 100), (True, 100), (100, False)):
        assert not should_inline_preview(size, limit)


class FakeUpload:
    def __init__(self, name, size, file_id=None, last_modified=None):
        self.name = name
        self.size = size
        self.file_id = file_id
        self.last_modified = last_modified


def test_uploaded_file_identity_distinguishes_same_name_different_uploads():
    first = FakeUpload("scene.mp4", 1024, "upload-a")
    second = FakeUpload("scene.mp4", 1024, "upload-b")
    assert uploaded_file_identity(first) != uploaded_file_identity(second)
    assert uploaded_file_identity(first) == uploaded_file_identity(FakeUpload("scene.mp4", 1024, "upload-a"))


def test_uploaded_file_identity_has_metadata_fallback():
    first = FakeUpload("voice.wav", 2048, last_modified="2026-11-29")
    same = FakeUpload("voice.wav", 2048, last_modified="2026-11-29")
    different = FakeUpload("voice.wav", 2048, last_modified="2026-11-30")
    assert uploaded_file_identity(first) == uploaded_file_identity(same)
    assert uploaded_file_identity(first) != uploaded_file_identity(different)


def test_save_bounded_fileobj_streams_upload_and_restores_position(tmp_path):
    source = io.BytesIO(b"0123456789")
    source.seek(3)
    destination = tmp_path / "asset.bin"
    written = save_bounded_fileobj(source, destination, max_bytes=10, chunk_size=2)
    assert written == 10
    assert destination.read_bytes() == b"0123456789"
    assert source.tell() == 3


def test_save_bounded_fileobj_removes_partial_output_when_too_large(tmp_path):
    source = io.BytesIO(b"0123456789")
    source.seek(4)
    destination = tmp_path / "oversized.bin"
    with pytest.raises(DownloadTooLargeError):
        save_bounded_fileobj(source, destination, max_bytes=5, chunk_size=2)
    assert not destination.exists()
    assert source.tell() == 4


def test_save_bounded_fileobj_rejects_empty_upload_and_cleans_output(tmp_path):
    destination = tmp_path / "empty.bin"
    with pytest.raises(ValueError, match="empty"):
        save_bounded_fileobj(io.BytesIO(b""), destination, max_bytes=5)
    assert not destination.exists()


class FakeStreamingResponse:
    def __init__(self, chunks):
        self.chunks = chunks

    def iter_content(self, chunk_size):
        for chunk in self.chunks:
            if isinstance(chunk, Exception):
                raise chunk
            yield chunk


def test_save_streaming_response_writes_chunks_within_limit(tmp_path):
    destination = tmp_path / "download.bin"
    written = save_streaming_response(
        FakeStreamingResponse([b"abc", b"", b"def"]),
        destination,
        max_bytes=6,
        chunk_size=3,
    )
    assert written == 6
    assert destination.read_bytes() == b"abcdef"


def test_save_streaming_response_removes_partial_output_when_too_large(tmp_path):
    destination = tmp_path / "oversized-download.bin"
    with pytest.raises(DownloadTooLargeError):
        save_streaming_response(
            FakeStreamingResponse([b"1234", b"5678"]),
            destination,
            max_bytes=5,
            chunk_size=4,
        )
    assert not destination.exists()


def test_save_streaming_response_removes_partial_output_on_stream_error(tmp_path):
    destination = tmp_path / "interrupted-download.bin"
    with pytest.raises(OSError, match="connection lost"):
        save_streaming_response(
            FakeStreamingResponse([b"partial", OSError("connection lost")]),
            destination,
            max_bytes=100,
        )
    assert not destination.exists()


def test_save_streaming_response_rejects_empty_response_and_cleans_output(tmp_path):
    destination = tmp_path / "empty-download.bin"
    with pytest.raises(ValueError, match="empty"):
        save_streaming_response(
            FakeStreamingResponse([b"", b""]),
            destination,
            max_bytes=100,
        )
    assert not destination.exists()


def test_probe_media_duration_returns_duration_after_successful_ffmpeg_probe(monkeypatch):
    from types import SimpleNamespace
    import download_utils

    monkeypatch.setattr(
        download_utils.subprocess,
        "run",
        lambda *args, **kwargs: SimpleNamespace(
            returncode=0, stderr="Duration: 00:01:02.500", stdout=""
        ),
    )
    assert probe_media_duration("ffmpeg", "valid.mp4") == 62.5


def test_probe_media_duration_rejects_nonzero_ffmpeg_even_if_duration_is_printed(monkeypatch):
    from types import SimpleNamespace
    import download_utils

    monkeypatch.setattr(
        download_utils.subprocess,
        "run",
        lambda *args, **kwargs: SimpleNamespace(
            returncode=1, stderr="Duration: 00:01:02.500\\ncorrupt packet", stdout=""
        ),
    )
    with pytest.raises(ValueError, match="Media probe failed"):
        probe_media_duration("ffmpeg", "corrupt.mp4")


def test_probe_media_duration_rejects_missing_duration(monkeypatch):
    from types import SimpleNamespace
    import download_utils

    monkeypatch.setattr(
        download_utils.subprocess,
        "run",
        lambda *args, **kwargs: SimpleNamespace(
            returncode=0, stderr="Input opened but duration is unknown", stdout=""
        ),
    )
    with pytest.raises(ValueError, match="could not be detected"):
        probe_media_duration("ffmpeg", "unknown-duration.mp4")


def test_probe_media_duration_rejects_zero_duration(monkeypatch):
    from types import SimpleNamespace
    import download_utils

    monkeypatch.setattr(
        download_utils.subprocess,
        "run",
        lambda *args, **kwargs: SimpleNamespace(
            returncode=0, stderr="Duration: 00:00:00.000", stdout=""
        ),
    )
    with pytest.raises(ValueError, match="positive finite"):
        probe_media_duration("ffmpeg", "empty.mp4")


def test_validate_output_file_rejects_missing_file(tmp_path):
    with pytest.raises(FileNotFoundError, match="was not created"):
        validate_output_file(tmp_path / "missing.mp4")


def test_validate_output_file_rejects_empty_file(tmp_path):
    output = tmp_path / "empty.mp4"
    output.write_bytes(b"")
    with pytest.raises(ValueError, match="empty"):
        validate_output_file(output)


def test_validate_output_file_checks_full_ffmpeg_decode(tmp_path, monkeypatch):
    from types import SimpleNamespace
    import download_utils

    output = tmp_path / "render.mp4"
    output.write_bytes(b"synthetic-video")
    calls = []

    def fake_run(command, **kwargs):
        calls.append((command, kwargs))
        return SimpleNamespace(returncode=0, stderr="", stdout="")

    monkeypatch.setattr(download_utils.subprocess, "run", fake_run)
    assert validate_output_file(output, ffmpeg="ffmpeg") == len(b"synthetic-video")
    assert calls[0][0][:5] == ["ffmpeg", "-hide_banner", "-v", "error", "-xerror"]
    assert calls[0][1]["timeout"] == 900


def test_validate_output_file_rejects_ffmpeg_decode_failure(tmp_path, monkeypatch):
    from types import SimpleNamespace
    import download_utils

    output = tmp_path / "broken.mp4"
    output.write_bytes(b"not-a-real-video")
    monkeypatch.setattr(
        download_utils.subprocess,
        "run",
        lambda *args, **kwargs: SimpleNamespace(
            returncode=1, stderr="corrupt packet", stdout=""
        ),
    )
    with pytest.raises(ValueError, match="not valid or fully decodable"):
        validate_output_file(output, ffmpeg="ffmpeg")


def test_validate_output_file_reports_decode_timeout(tmp_path, monkeypatch):
    import download_utils

    output = tmp_path / "slow.mp4"
    output.write_bytes(b"synthetic-video")

    def timeout(*args, **kwargs):
        raise download_utils.subprocess.TimeoutExpired(cmd="ffmpeg", timeout=1)

    monkeypatch.setattr(download_utils.subprocess, "run", timeout)
    with pytest.raises(RuntimeError, match="validation timed out"):
        validate_output_file(output, ffmpeg="ffmpeg", timeout=1)
