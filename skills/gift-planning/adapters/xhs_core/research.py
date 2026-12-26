"""Shared retrieval for selection, batch research and image preparation."""
from __future__ import annotations

import secrets
import time
from contextlib import contextmanager
from urllib.parse import urlsplit

from .history import History, digest, normalize
from .progress import Progress
from .storage import collect_secrets, redact, valid_id
from .xhs_client import MCPClient, XhsError

LOGIN_TTL = 300
HANDLE_TTL = 600
SEARCH_TTL = 1800
DETAIL_TTL = 86400


def first(row, *keys):
    return next((row[k] for k in keys if row.get(k)), None)


def remember(store, key, value, limit=128):
    now = time.monotonic()
    for old in list(store):
        if now - store[old][0] >= HANDLE_TTL:
            del store[old]
    store.pop(key, None)
    store[key] = (now, value)
    while len(store) > limit:
        store.pop(next(iter(store)))


def recall(store, key):
    stamp, value = store.get(key, (0, None))
    if time.monotonic() - stamp < HANDLE_TTL:
        return value
    store.pop(key, None)
    return None


def image_digest(images):
    # Bind the index to this exact ordering. Never store the source URLs.
    paths = []
    for row in images:
        url = first(row, "urlDefault", "urlPre") if isinstance(row, dict) else None
        try:
            paths.append(urlsplit(url).path if isinstance(url, str) else "")
        except ValueError:
            paths.append("")
    return digest(paths)


class Research:
    def __init__(self, runtime, timeout, transport):
        self.runtime = runtime
        self.client = MCPClient(runtime.endpoint, timeout, transport, auth_file=runtime.auth_file)
        self._scope = None
        self._logged_in_until = 0
        self._searched = {}
        self._tokens = {}
        self._images = {}
        self.run_id = secrets.token_hex(16)

    @contextmanager
    def batch(self, *, recheck=False, run_id=None):
        with self.runtime.access(recheck=recheck) as pause:
            history = History(self.runtime)
            if self._scope != history.scope or recheck or pause:
                self._logged_in_until = 0
                self._searched.clear()
                self._tokens.clear()
                self._images.clear()
                self.client.session = self.client.protocol = None
                self._scope = history.scope
            try:
                progress = Progress(self.runtime, run_id or self.run_id)
                yield Batch(self, history, pause, progress)
            except XhsError:
                if time.monotonic() >= self._logged_in_until:
                    self.client.session = self.client.protocol = None
                raise


class Batch:
    """Login lazily, after checking history inside the cross-process lock."""
    def __init__(self, session, history, pause, progress):
        self.progress = progress
        self.session = session
        self.history = history
        self.pause = pause
        self.calls = []
        self.hits = 0
        self.cached_searches = 0

    @contextmanager
    def request(self, operation):
        if self.pause:
            raise self.pause
        try:
            with self.progress.attempt(operation, self.calls):
                yield
        except XhsError as error:
            if error.status not in {"empty_detail", "note_unavailable"}:
                self.session._logged_in_until = 0
            error.operation = operation
            raise

    def login(self):
        if self.pause:
            raise self.pause
        self.progress.check()
        if time.monotonic() >= self.session._logged_in_until:
            with self.progress.attempt("probe", self.calls):
                self.session.client.probe()
            with self.request("check_login_status"):
                self.session.client.require_login()
                self.session._logged_in_until = time.monotonic() + LOGIN_TTL

    def search(self, query, filters=None, *, refresh=False):
        key = self.history.key("query", normalize(query), filters or {})
        rows, stamp = self.history.read(key)
        # An explicit refresh is useful only for cached cards missing live access.
        if isinstance(rows, list) and (not refresh or not rows or recall(self.session._searched, key)
                                      or all(recall(self.session._tokens, row["id"]) for row in rows)):
            self.hits += 1
            self.cached_searches += 1
            return rows, stamp, True
        self.login()
        with self.request("search_feeds"):
            raw = self.session.client.search(query, filters)
            secrets = {value for _, value in self.session._tokens.values()}
            collect_secrets(raw, secrets)
            rows = {}
            for item in raw:
                note_id = first(item, "feed_id", "feedId", "note_id", "noteId", "id")
                if not valid_id(note_id):
                    continue
                token = first(item, "xsecToken", "xsec_token")
                if isinstance(token, str) and token:
                    remember(self.session._tokens, note_id, token)
                card = first(item, "noteCard", "note_card") or item
                if not isinstance(card, dict):
                    continue
                user = card.get("user") if isinstance(card.get("user"), dict) else {}
                publisher = str(user.get("nickname") or "作者未取得")[:120]
                title = first(card, "displayTitle", "title") or first(item, "title", "display_title", "note_title")
                rows[note_id] = redact({
                    "id": note_id, "title": str(title or "小红书公开笔记")[:200],
                    "publisher": publisher, "author": str(first(user, "userId", "user_id") or publisher)[:128],
                }, secrets)
            if raw and not rows:
                raise XhsError("invalid_response")
            remember(self.session._searched, key, True)
            cards = list(rows.values())
            stamp = self.history.store(key, cards, SEARCH_TTL if cards else 120)
            return cards, stamp, False

    def detail(self, item, *, refresh_images=False):
        note_id = item["id"]
        key = self.history.key("detail", note_id)
        note, stamp = self.history.read(key)
        if isinstance(note, dict) and (not refresh_images or not note["image_count"]
                                      or recall(self.session._images, note_id) is not None):
            self.hits += 1
            return note, stamp, True
        if self.pause:
            raise self.pause
        self.progress.check()
        token = recall(self.session._tokens, note_id)
        if not token:
            raise XhsError("candidate_expired")
        self.login()
        with self.request("get_feed_detail"):
            raw = self.session.client.detail(note_id, token)
            images = first(raw, "imageList", "image_list") or []
            images = images if isinstance(images, list) else []
            body = first(raw, "desc", "body", "content")
            body = body.strip() if isinstance(body, str) else ""
            if not body and not images:
                raise XhsError("empty_detail")
            # A note can echo a credential belonging to a different search row.
            secrets = {value for _, value in self.session._tokens.values()}
            secrets.add(token)
            collect_secrets(raw, secrets)
            published = raw.get("time")
            note = redact({
                "title": str(raw.get("title") or "")[:200], "desc": body[:8001],
                "time": published if isinstance(published, (str, int, float)) else None,
                "type": "video" if raw.get("type") == "video" else "image" if images else "text",
                "image_count": len(images), "image_digest": image_digest(images),
            }, secrets)
            remember(self.session._images, note_id, images, 40)
            return note, self.history.store(key, note, DETAIL_TTL), False

    def image_rows(self, note_id, note):
        # Missing images never imply consent to execute a new search or note read.
        if self.pause:
            raise self.pause
        self.progress.check()
        images = recall(self.session._images, note_id)
        if images is None:
            raise XhsError("image_context_expired")
        if image_digest(images) != note["image_digest"]:
            raise XhsError("invalid_response")
        return images
