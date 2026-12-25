"""Streaming APK download with resume support."""

from __future__ import annotations

import contextlib
import os
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from .api import USER_AGENT, ApkInfo

CHUNK_SIZE = 64 * 1024
_SAFE_NAME_RE = re.compile(r"[^A-Za-z0-9._() -]+")

ProgressCallback = Callable[[int, int], None]


@dataclass
class DownloadResult:
    path: Path
    bytes_written: int
    total_bytes: int = 0
    skipped: bool = False
    resumed: bool = False


class DownloadError(RuntimeError):
    """Raised when the APK file cannot be downloaded."""


def safe_filename(name: str) -> str:
    cleaned = _SAFE_NAME_RE.sub("_", name).strip(" .")
    return cleaned or "download.apk"


def _unique_path(path: Path) -> Path:
    if not path.exists():
        return path
    stem, suffix = path.stem, path.suffix
    for index in range(1, 1000):
        candidate = path.with_name(f"{stem} ({index}){suffix}")
        if not candidate.exists():
            return candidate
    raise DownloadError(f"Could not find a free filename next to {path}.")


def _human_error(exc: Exception) -> str:
    if isinstance(exc, HTTPError):
        if exc.code in (401, 403):
            return "Samsung refused the download (HTTP 403). The URL may have expired."
        if exc.code == 404:
            return "The APK file is no longer on Samsung's server (HTTP 404)."
        if exc.code == 416:
            return "Samsung rejected the resume request (HTTP 416)."
        return f"Samsung returned HTTP {exc.code} for the download."
    if isinstance(exc, URLError):
        return f"Could not reach the download server: {exc.reason}"
    return str(exc)


def download_apk(
    info: ApkInfo,
    dest_dir: Path,
    *,
    resume: bool = False,
    overwrite: bool = False,
    rename: bool = False,
    timeout: float = 60.0,
    progress: Optional[ProgressCallback] = None,
) -> DownloadResult:
    """Download an APK into ``dest_dir``.

    Existing files are skipped unless ``overwrite`` or ``rename`` is set.
    ``resume`` continues from a ``.part`` file using HTTP Range requests.
    """
    dest_dir = Path(dest_dir).expanduser()
    dest_dir.mkdir(parents=True, exist_ok=True)
    target = dest_dir / safe_filename(info.filename)

    if target.exists():
        if overwrite:
            pass
        elif rename:
            target = _unique_path(target)
        else:
            return DownloadResult(
                path=target,
                bytes_written=target.stat().st_size,
                total_bytes=target.stat().st_size,
                skipped=True,
            )

    part = target.with_name(target.name + ".part")
    if overwrite and not resume:
        with contextlib.suppress(FileNotFoundError):
            part.unlink()

    offset = 0
    if resume and part.exists():
        offset = part.stat().st_size
        expected = info.content_size
        if expected and offset == expected:
            os.replace(part, target)
            return DownloadResult(
                path=target, bytes_written=offset, total_bytes=expected, resumed=True
            )
        if expected and offset > expected:
            with contextlib.suppress(OSError):
                part.unlink()
            offset = 0

    headers = {"User-Agent": USER_AGENT, "Accept": "*/*"}
    if offset:
        headers["Range"] = f"bytes={offset}-"

    request = Request(info.download_uri, headers=headers, method="GET")

    try:
        response = urlopen(request, timeout=timeout)
    except HTTPError as exc:
        if exc.code == 416 and offset:
            # Stale or corrupt partial file: start over once.
            with contextlib.suppress(OSError):
                part.unlink()
            return download_apk(
                info,
                dest_dir,
                resume=False,
                overwrite=overwrite,
                rename=rename,
                timeout=timeout,
                progress=progress,
            )
        raise DownloadError(_human_error(exc)) from exc
    except (URLError, OSError) as exc:
        raise DownloadError(_human_error(exc)) from exc

    with response:
        status = getattr(response, "status", None) or response.getcode()
        content_length = response.headers.get("Content-Length")
        try:
            length = int(content_length) if content_length is not None else 0
        except ValueError:
            length = 0

        mode = "wb"
        resumed = False
        if offset:
            if status == 206:
                mode = "ab"
                resumed = True
                total = offset + length if length else (info.content_size or offset)
            else:
                # Server ignored the Range header; rewrite from the start.
                offset = 0
                total = length or info.content_size or 0
        else:
            total = length or info.content_size or 0

        downloaded = offset
        try:
            with part.open(mode) as handle:
                while True:
                    chunk = response.read(CHUNK_SIZE)
                    if not chunk:
                        break
                    handle.write(chunk)
                    downloaded += len(chunk)
                    if progress is not None:
                        progress(downloaded, total)
                handle.flush()
                os.fsync(handle.fileno())
        except (OSError, HTTPError) as exc:
            raise DownloadError(
                f"Download interrupted after {downloaded} bytes. "
                f"Re-run with --resume to continue. ({_human_error(exc)})"
            ) from exc

    # Prefer the HTTP-reported total over the API's contentSize when both exist.
    expected = total or info.content_size
    if expected and downloaded < expected:
        raise DownloadError(
            f"Download stopped early ({downloaded} of {expected} bytes). "
            "Re-run with --resume to continue."
        )

    os.replace(part, target)
    try:
        timestamp = time.time()
        os.utime(target, (timestamp, timestamp))
    except OSError:
        pass

    return DownloadResult(
        path=target,
        bytes_written=downloaded,
        total_bytes=max(expected, downloaded),
        resumed=resumed,
    )
