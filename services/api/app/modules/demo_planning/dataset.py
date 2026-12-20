"""The committed attraction catalogue file: the one place that reads and verifies it."""

import hashlib
import json
from functools import lru_cache
from pathlib import Path
from typing import Any

VERIFIED_BATCH = "adora-national-attractions-v2"
VERIFIED_FILE = (
    Path(__file__).resolve().parents[5] / "data/verified-attractions/attractions-v2.json"
)


def canonical_sha256(value: Any) -> str:
    """Digest parsed content, so line endings and formatting never change the identity."""
    body = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(body.encode()).hexdigest()


@lru_cache(maxsize=1)
def verified_document() -> dict[str, Any]:
    """Read the committed attraction catalogue and refuse it if its content was altered."""
    document: dict[str, Any] = json.loads(VERIFIED_FILE.read_text(encoding="utf-8"))
    expected = document["content_sha256"]
    content = {k: v for k, v in document.items() if k != "content_sha256"}
    if document["batch"] != VERIFIED_BATCH or canonical_sha256(content) != expected:
        raise ValueError("verified_catalog_integrity")
    return document
