"""Private atomic storage and redaction. No token cache."""
from __future__ import annotations

import json
import os
import re
import stat
import tempfile
from pathlib import Path
from urllib.parse import quote

SECRETS = {"xsectoken", "cookie", "cookies", "authorization"}
SECRET_PARAMETER = re.compile(
    # Header values can contain whitespace, quoted strings and several cookie pairs.
    r"""(?:cookies?|authorization)["']?\s*(?:=|:|：|%3[ad])\s*[^\r\n]*"""
    r"""|\bBearer[ \t]+[A-Za-z0-9._~+/=-]+"""
    r"""|xsec(?:[_-]|%5f)?token["']?\s*(?:=|:|：|%3[ad])\s*["']?[^&\s"'<>,;)]+""",
    re.IGNORECASE,
)
NOTE_ID = re.compile(r"[A-Za-z0-9_-]{1,128}")


def valid_id(value):
    return isinstance(value, str) and NOTE_ID.fullmatch(value) is not None


def secret_key(key):
    normalized = key.replace("_", "").replace("-", "").lower()
    return normalized if normalized in SECRETS else None


def collect_secrets(value, secrets):
    if isinstance(value, dict):
        for key, item in value.items():
            kind = secret_key(key)
            if kind and isinstance(item, str) and item:
                secrets.add(item)
                # Other notes may echo just a credential, without its header or cookie name.
                if kind == "authorization":
                    parts = item.split(None, 1)
                    if len(parts) == 2 and parts[0].lower() in {"bearer", "basic"}:
                        secrets.add(parts[1].strip())
                elif kind in {"cookie", "cookies"}:
                    for pair in item.split(";"):
                        component = pair.partition("=")[2].strip().strip("\"'")
                        if component:
                            secrets.add(pair.strip())
                            # Short flags such as mode=1 must not mask every ID containing "1".
                            if len(component) >= 8:
                                secrets.add(component)
            else:
                collect_secrets(item, secrets)
    elif isinstance(value, list):
        for item in value:
            collect_secrets(item, secrets)


def redact(value, secrets):
    pattern = None
    if secrets:
        variants = secrets | {quote(item, safe="") for item in secrets}
        pattern = re.compile("|".join(re.escape(item) for item in sorted(variants, key=len, reverse=True)))

    def clean(item):
        if isinstance(item, dict):
            return {key: clean(child) for key, child in item.items() if not secret_key(key)}
        if isinstance(item, list):
            return [clean(child) for child in item]
        if isinstance(item, str):
            stripped = re.sub(r"https?://[^\s]+", "[link]", item, flags=re.I)
            stripped = SECRET_PARAMETER.sub("[redacted]", stripped)
            return pattern.sub("[redacted]", stripped) if pattern else stripped
        return item

    return clean(value)


def atomic_write(path: Path, data: bytes) -> None:
    descriptor, temporary = tempfile.mkstemp(prefix=".xhs-write-", dir=path.parent)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(data)
        os.replace(temporary, path)
    finally:
        Path(temporary).unlink(missing_ok=True)


def write_text(path, text):
    atomic_write(path, text.encode("utf-8"))


def write_json(path, value):
    write_text(path, json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def read_private_json(path):
    try:
        descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(descriptor, encoding="utf-8") as stream:
            info = os.fstat(stream.fileno())
            if (not stat.S_ISREG(info.st_mode) or stat.S_IMODE(info.st_mode) != 0o600
                    or info.st_size > 4 * 1024 * 1024 or info.st_uid != os.getuid() or info.st_nlink != 1):
                raise ValueError
            return json.load(stream)
    except (OSError, ValueError):
        raise ValueError("私密缓存缺失、格式无效或权限需要为 0600") from None
