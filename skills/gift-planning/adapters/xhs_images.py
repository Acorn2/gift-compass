"""Local-only image preparation using the vendored CDN reader."""
from __future__ import annotations

import os
import re
import ssl
import time
from contextlib import nullcontext
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPSHandler, Request, build_opener

if __package__:
    from .xhs_core.storage import atomic_write
    from .xhs_core.xhs_client import NoRedirect, XhsError, failure
else:
    from xhs_core.storage import atomic_write
    from xhs_core.xhs_client import NoRedirect, XhsError, failure

MAX_IMAGES = 3
MAX_BYTES = 8 * 1024 * 1024
CACHE_SECONDS = 1200


def approved_url(value):
    if not isinstance(value, str) or any(character.isspace() for character in value):
        return None
    try:
        parsed = urlsplit(value)
        if (parsed.scheme in {"http", "https"} and (parsed.hostname or "").endswith(".xhscdn.com")
                and parsed.username is None and parsed.password is None and parsed.port is None and parsed.path):
            return parsed._replace(scheme="https", fragment="").geturl()
    except ValueError:
        pass
    return None


def image_url(row):
    return approved_url(row.get("urlDefault")) or approved_url(row.get("urlPre"))


CA_BUNDLE_CANDIDATES = (
    "/etc/ssl/cert.pem",
    "/etc/ssl/certs/ca-certificates.crt",
    "/etc/pki/tls/certs/ca-bundle.crt",
)


def _ssl_context():
    ca_file = os.getenv("GIFT_COMPASS_CA_FILE")
    if ca_file:
        return ssl.create_default_context(cafile=ca_file)
    context = ssl.create_default_context()
    if not context.get_ca_certs():
        for candidate in CA_BUNDLE_CANDIDATES:
            if Path(candidate).is_file():
                context.load_verify_locations(cafile=candidate)
                break
    return context


def fetch_image(url, timeout=15):
    if not approved_url(url):
        raise ValueError("unapproved image source")
    context = _ssl_context()
    opener = build_opener(NoRedirect(), HTTPSHandler(context=context))
    request = Request(approved_url(url), headers={"Accept": "image/*", "Referer": "https://www.xiaohongshu.com/"})
    try:
        with opener.open(request, timeout=timeout) as response:
            length = response.headers.get("Content-Length")
            if length is not None and int(length) > MAX_BYTES:
                raise ValueError("image_too_large")
            data = response.read(MAX_BYTES + 1)
    except HTTPError as error:
        with error:
            if error.code in {401, 403}:
                raise XhsError("image_access_denied") from None
            if error.code == 429:
                raise XhsError("image_rate_limited") from None
        raise
    if len(data) > MAX_BYTES:
        raise ValueError("image_too_large")
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        extension = "png"
    elif data.startswith(b"\xff\xd8\xff"):
        extension = "jpg"
    elif data.startswith(b"RIFF") and data[8:12] == b"WEBP":
        extension = "webp"
    elif data.startswith((b"GIF87a", b"GIF89a")):
        extension = "gif"
    else:
        raise failure(data[:2048].decode(errors="ignore"), "image_access_denied")
    return data, extension


def expire_images(root):
    """Remove expired files managed by this cache only, under the account lock."""
    if not root.is_dir() or root.is_symlink():
        return
    for directory in root.iterdir():
        if not re.fullmatch(r"[0-9a-f]{64}", directory.name) or directory.is_symlink() or not directory.is_dir():
            continue
        for path in directory.iterdir():
            if (re.fullmatch(r"image-[0-9]+\.(png|jpg|webp|gif)", path.name)
                    and not path.is_symlink() and path.is_file() and time.time() - path.stat().st_mtime >= CACHE_SECONDS):
                path.unlink(missing_ok=True)
        if not any(directory.iterdir()):
            directory.rmdir()


def local_image(root, index):
    for extension in ("png", "jpg", "webp", "gif"):
        path = root / f"image-{index}.{extension}"
        if path.is_file() and not path.is_symlink():
            info = path.stat()
            if (info.st_uid == os.getuid() and info.st_mode & 0o777 == 0o600
                    and 0 < info.st_size <= MAX_BYTES and 0 <= time.time() - info.st_mtime < CACHE_SECONDS):
                return str(path.resolve())
    return None


def validate_indices(count, indices):
    if (not isinstance(indices, list) or not 1 <= len(indices) <= MAX_IMAGES
            or any(type(index) is not int or not 1 <= index <= count for index in indices)
            or len(set(indices)) != len(indices)):
        raise ValueError("choose 1 to 3 unique image indices within this note")


def prepare_images(rows, indices, root, *, request=None):
    validate_indices(len(rows), indices)
    files = []
    for index in indices:
        row = rows[index - 1]
        url = image_url(row) if isinstance(row, dict) else None
        item = {"image_index": index, "status": "unavailable"}
        if url:
            try:
                with request("read_images") if request else nullcontext():
                    try:
                        data, extension = fetch_image(url)
                    except (TimeoutError, URLError) as error:
                        if isinstance(getattr(error, "reason", error), TimeoutError):
                            raise XhsError("request_timeout") from None
                        raise
                root.mkdir(parents=True, mode=0o700, exist_ok=True)
                path = root / f"image-{index}.{extension}"
                atomic_write(path, data)
                item.update(status="ready_for_reading", local_path=str(path.resolve()), cache_hit=False)
            except XhsError:
                raise
            except (OSError, ValueError, RuntimeError):
                item["reason"] = "图片读取失败或格式不支持，尚未查看图片内容。"
        else:
            item["reason"] = "没有可读取的小红书 CDN 图片。"
        files.append(item)
    return files
