"""Safe bounded streaming downloads for external media assets."""
from pathlib import Path
import subprocess


def safe_file_suffix(filename, allowed_suffixes, default_suffix):
    """Return a known-safe extension for a user-supplied filename."""
    suffix = Path(str(filename)).suffix.lower()
    allowed = {str(item).lower() for item in allowed_suffixes}
    fallback = str(default_suffix).lower()
    if fallback not in allowed:
        raise ValueError("default_suffix must be included in allowed_suffixes")
    return suffix if suffix in allowed else fallback


def save_bounded_fileobj(source, destination, max_bytes, chunk_size=1024 * 1024):
    """Copy a seekable uploaded file in bounded chunks and remove partial output on failure."""
    if max_bytes <= 0 or chunk_size <= 0:
        raise ValueError("max_bytes and chunk_size must be positive")
    path = Path(destination)
    original_position = source.tell()
    total = 0
    try:
        source.seek(0)
        with path.open("wb") as output:
            while True:
                chunk = source.read(chunk_size)
                if not chunk:
                    break
                total += len(chunk)
                if total > max_bytes:
                    raise DownloadTooLargeError(
                        f"Uploaded media exceeds the {max_bytes}-byte limit."
                    )
                output.write(chunk)
        if total == 0:
            raise ValueError("Uploaded media is empty.")
        return total
    except Exception:
        path.unlink(missing_ok=True)
        raise
    finally:
        source.seek(original_position)


class DownloadTooLargeError(ValueError):
    """Raised when a streamed asset exceeds its configured byte limit."""


def save_streaming_response(response, destination, max_bytes, chunk_size=1024 * 1024):
    """Write a streamed HTTP response without allowing unbounded disk usage."""
    if max_bytes <= 0 or chunk_size <= 0:
        raise ValueError("max_bytes and chunk_size must be positive")
    path = Path(destination)
    total = 0
    try:
        with path.open("wb") as output:
            for chunk in response.iter_content(chunk_size=chunk_size):
                if not chunk:
                    continue
                total += len(chunk)
                if total > max_bytes:
                    raise DownloadTooLargeError(
                        f"Downloaded media exceeds the {max_bytes}-byte limit."
                    )
                output.write(chunk)
        if total == 0:
            raise ValueError("Downloaded media is empty.")
        return total
    except Exception:
        path.unlink(missing_ok=True)
        raise


def probe_media_duration(ffmpeg, path, timeout=90):
    """Return media duration only when FFmpeg successfully probes the complete input."""
    import math
    import re

    result = subprocess.run(
        [ffmpeg, "-i", str(path), "-f", "null", "-"],
        capture_output=True,
        text=True,
        timeout=timeout,
    )
    diagnostic = (result.stderr or "") + "\n" + (result.stdout or "")
    if result.returncode != 0:
        detail = diagnostic[-1200:].strip() or "FFmpeg returned a non-zero exit status."
        raise ValueError(f"Media probe failed: {detail}")
    match = re.search(r"Duration: (\d+):(\d+):(\d+(?:\.\d+)?)", diagnostic)
    if not match:
        raise ValueError("Media duration could not be detected.")
    hours, minutes, seconds = match.groups()
    duration = int(hours) * 3600 + int(minutes) * 60 + float(seconds)
    if not math.isfinite(duration) or duration <= 0:
        raise ValueError("Media duration must be a positive finite value.")
    return duration


def validate_audio_input(ffmpeg, path, timeout=60):
    """Reject uploaded audio files that do not expose a readable audio stream."""
    import re

    result = subprocess.run(
        [str(ffmpeg), "-hide_banner", "-i", str(path)],
        capture_output=True,
        text=True,
        timeout=timeout,
    )
    diagnostic = (result.stderr or "") + "\n" + (result.stdout or "")
    has_audio = any(
        "Stream #" in line and re.search(r"\\bAudio:", line, re.IGNORECASE)
        for line in diagnostic.splitlines()
    )
    if not has_audio:
        raise ValueError(f"Uploaded file has no detectable audio stream: {Path(path).name}")
    return True


def validate_output_file(path, ffmpeg=None, timeout=900):
    """Reject missing, empty, or undecodable render artifacts before preview/download."""
    output = Path(path)
    if not output.is_file():
        raise FileNotFoundError(f"Render output was not created: {output.name}")
    size = output.stat().st_size
    if size <= 0:
        raise ValueError("Render output is empty.")
    if ffmpeg is not None:
        try:
            result = subprocess.run(
                [str(ffmpeg), "-hide_banner", "-v", "error", "-xerror", "-i", str(output),
                 "-map", "0:v:0", "-map", "0:a?", "-f", "null", "-"],
                capture_output=True, text=True, timeout=timeout,
            )
        except subprocess.TimeoutExpired as error:
            raise RuntimeError("Rendered output validation timed out.") from error
        if result.returncode:
            detail = (result.stderr or result.stdout or "FFmpeg could not decode the rendered output.")[-1800:]
            raise ValueError(f"Rendered output is not valid or fully decodable: {detail}")
    return size


def validate_image_file(path, max_pixels=20_000_000):
    """Validate an uploaded image header without fully decoding large pixel buffers."""
    from PIL import Image, UnidentifiedImageError

    image_path = Path(path)
    try:
        with Image.open(image_path) as image:
            width, height = image.size
            if width <= 0 or height <= 0 or width * height > int(max_pixels):
                raise ValueError(
                    f"Image dimensions {width}x{height} exceed the {int(max_pixels):,}-pixel safety limit."
                )
            image.verify()
    except (UnidentifiedImageError, OSError) as error:
        raise ValueError("Uploaded image is invalid or cannot be safely inspected.") from error
    return width, height


def validate_image_fileobj(source, max_pixels=20_000_000):
    """Validate an uploaded image stream while preserving its current position."""
    from PIL import Image, UnidentifiedImageError

    try:
        original_position = source.tell()
    except (AttributeError, OSError):
        original_position = 0
    try:
        source.seek(0)
        with Image.open(source) as image:
            width, height = image.size
            if width <= 0 or height <= 0 or width * height > int(max_pixels):
                raise ValueError(
                    f"Image dimensions {width}x{height} exceed the {int(max_pixels):,}-pixel safety limit."
                )
            image.verify()
        return width, height
    except (UnidentifiedImageError, OSError) as error:
        raise ValueError("Uploaded image is invalid or cannot be safely inspected.") from error
    finally:
        try:
            source.seek(original_position)
        except (AttributeError, OSError):
            pass


MAX_INLINE_VIDEO_PREVIEW_BYTES = 100 * 1024 * 1024
MAX_INLINE_AUDIO_PREVIEW_BYTES = 32 * 1024 * 1024


def should_inline_preview(file_size, max_bytes):
    """Avoid duplicating large uploaded/rendered media in Streamlit's preview manager."""
    if isinstance(file_size, bool) or isinstance(max_bytes, bool):
        return False
    try:
        size = int(file_size)
        limit = int(max_bytes)
    except (TypeError, ValueError, OverflowError):
        return False
    return 0 <= size <= limit and limit > 0


def uploaded_file_identity(upload):
    """Return a stable identity for one Streamlit upload, not merely its filename."""
    file_id = getattr(upload, "file_id", None)
    if file_id:
        return "upload:" + str(file_id)
    name = str(getattr(upload, "name", "") or "")
    size = getattr(upload, "size", None)
    modified = getattr(upload, "last_modified", None)
    return f"metadata:{name}:{size}:{modified}"
