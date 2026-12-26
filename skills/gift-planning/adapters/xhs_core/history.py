"""Per-runtime public snapshots. Call only while holding the account lock."""
from __future__ import annotations

import hashlib
import json
import re
import time
import unicodedata
from datetime import datetime, timezone

from .storage import read_private_json, valid_id, write_json


def normalize(query):
    return " ".join(unicodedata.normalize("NFKC", query).split()).casefold()


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def valid_snapshot(value):
    if isinstance(value, list):
        return all(isinstance(card, dict) and valid_id(card.get("id"))
                   and all(isinstance(card.get(k), str) for k in ("title", "author", "publisher"))
                   for card in value)
    return (isinstance(value, dict) and value.get("type") in ("text", "image", "video")
            and all(isinstance(value.get(k), str) for k in ("title", "desc", "image_digest"))
            and type(value.get("image_count")) is int and value["image_count"] >= 0)


class History:
    def __init__(self, runtime):
        self.root = runtime.state / "history"
        if self.root.is_symlink():
            raise ValueError("invalid history directory")
        try:
            cookie = (runtime.state / "cookies.json").stat()
            epoch = (cookie.st_ino, cookie.st_mtime_ns)
        except FileNotFoundError:
            epoch = None
        self.scope = digest([runtime.endpoint, epoch])

    def key(self, *parts):
        return digest([self.scope, *parts])

    def read(self, key):
        path = self.root / (key + ".json")
        try:
            entry = read_private_json(path)
            age = time.time() - entry["created"]
            if 0 <= age < min(entry["ttl"], 86400) and valid_snapshot(entry["value"]):
                return entry["value"], datetime.fromtimestamp(entry["created"], timezone.utc).isoformat()
        except (ValueError, TypeError, KeyError, OverflowError):
            pass
        return None, None

    def store(self, key, value, ttl):
        self.root.mkdir(mode=0o700, exist_ok=True)
        now = time.time()
        write_json(self.root / (key + ".json"), {"created": now, "ttl": ttl, "value": value})
        # Bound local history even when users continually change keywords.
        managed = (path for path in self.root.iterdir() if re.fullmatch(r"[0-9a-f]{64}\.json", path.name)
                   and path.is_file() and not path.is_symlink())
        paths = sorted(managed, key=lambda path: path.stat().st_mtime, reverse=True)
        for i, path in enumerate(paths):
            if i >= 512 or now - path.lstat().st_mtime > 86400:
                path.unlink(missing_ok=True)
        return datetime.fromtimestamp(now, timezone.utc).isoformat()
