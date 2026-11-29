"""Safe bounded streaming downloads for external media assets."""
from pathlib import Path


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
