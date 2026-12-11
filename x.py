"""Publishes carousels to X (Twitter) as an image thread.

X has no swipe carousel: a post holds up to 4 images, so slides go out as a
thread (4 per post). Auth is OAuth 1.0a user context, which suits a bot that
posts to its own account. Needs X_API_KEY, X_API_SECRET, X_ACCESS_TOKEN,
X_ACCESS_TOKEN_SECRET from an app with Read and Write permission; optional
X_HANDLE (your X username) for the "Follow @..." line.
"""
import os
import re

import requests
from requests_oauthlib import OAuth1

import config

API = "https://api.x.com/2"
UPLOAD_V1 = "https://upload.twitter.com/1.1/media/upload.json"
MAX_IMAGES = 4
MAX_CHARS = 275  # X counts some characters double; stay under 280


def is_configured():
    return all(config.get(k) for k in ("X_API_KEY", "X_API_SECRET", "X_ACCESS_TOKEN", "X_ACCESS_TOKEN_SECRET"))


def _auth():
    return OAuth1(config.require("X_API_KEY"), config.require("X_API_SECRET"),
                  config.require("X_ACCESS_TOKEN"), config.require("X_ACCESS_TOKEN_SECRET"))


def _upload(path):
    """Upload one image; returns its media id. Tries the v2 endpoint, then v1.1."""
    mime = "image/png" if path.lower().endswith(".png") else "image/jpeg"
    with open(path, "rb") as f:
        data = f.read()
    r = requests.post(f"{API}/media/upload", auth=_auth(), timeout=120,
                      files={"media": (os.path.basename(path), data, mime)},
                      data={"media_category": "tweet_image", "media_type": mime})
    if r.ok:
        body = r.json()
        mid = (body.get("data") or {}).get("id") or body.get("media_id_string")
        if mid:
            return str(mid)
    v2_error = f"{r.status_code} {r.text[:200]}"
    r = requests.post(UPLOAD_V1, auth=_auth(), timeout=120,
                      files={"media": (os.path.basename(path), data, mime)})
    if not r.ok:
        raise RuntimeError(f"X media upload failed (v2: {v2_error}; v1.1: {r.status_code} {r.text[:200]})")
    return str(r.json()["media_id_string"])


def _post(text, media_ids, reply_to=None):
    body = {"text": text, "media": {"media_ids": media_ids}}
    if reply_to:
        body["reply"] = {"in_reply_to_tweet_id": reply_to}
    r = requests.post(f"{API}/tweets", auth=_auth(), json=body, timeout=60)
    if not r.ok:
        raise RuntimeError(f"X post failed: {r.status_code} {r.text[:300]}")
    return r.json()["data"]["id"]


def _clip(text, limit=MAX_CHARS):
    text = text.strip()
    if len(text) <= limit:
        return text
    cut = text[:limit - 1].rsplit(" ", 1)[0].rstrip(" ,;:-")
    return cut + "…"


def thread_texts(caption, n_posts):
    """First post = the caption's hook; last post = follow line + a few hashtags."""
    lines = [l.strip() for l in caption.split("\n") if l.strip()]
    tags = re.findall(r"#\w+", caption)[:3]
    prose = [l for l in lines if not l.startswith("#") and not l.lower().startswith(("source:", "story:", "topic:"))]
    hook = prose[0] if prose else ""
    if n_posts == 1:
        return [_clip(f"{hook}\n\n{' '.join(tags)}".strip())]
    second = prose[1] if len(prose) > 1 else ""
    texts = [_clip(f"{hook}\n\n🧵 1/{n_posts}")]
    for i in range(2, n_posts):
        texts.append(f"{i}/{n_posts}")
    # X usernames differ from Instagram ones (no dots), so only mention one if X_HANDLE is set
    handle = (config.get("X_HANDLE") or "").strip()
    follow = f"Follow @{handle.lstrip('@')} for more." if handle else "Follow for more."
    texts.append(_clip(f"{second}\n\n{follow}\n{' '.join(tags)}".strip()))
    return texts


def publish_carousel(image_paths, caption):
    """Posts slides as a thread of up to 4 images per post. Returns the first post's id."""
    chunks = [image_paths[i:i + MAX_IMAGES] for i in range(0, len(image_paths), MAX_IMAGES)]
    texts = thread_texts(caption, len(chunks))
    first_id, reply_to = None, None
    for chunk, text in zip(chunks, texts):
        media_ids = [_upload(p) for p in chunk]
        reply_to = _post(text, media_ids, reply_to)
        first_id = first_id or reply_to
    return first_id
