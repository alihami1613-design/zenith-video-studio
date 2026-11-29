from download_utils import (
    MAX_INLINE_AUDIO_PREVIEW_BYTES,
    MAX_INLINE_VIDEO_PREVIEW_BYTES,
    should_inline_preview,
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
