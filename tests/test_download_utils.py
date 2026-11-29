from download_utils import (
    MAX_INLINE_AUDIO_PREVIEW_BYTES,
    MAX_INLINE_VIDEO_PREVIEW_BYTES,
    should_inline_preview,
    uploaded_file_identity,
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
