"""JSON cache for company research evidence."""

from __future__ import annotations

import json
import threading
from pathlib import Path

from pipeline.models import ResearchEvidence


class ResearchCache:
    """Small durable cache keyed by canonical company name."""

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self._data: dict[str, dict] | None = None
        self._lock = threading.Lock()

    def _load(self) -> dict[str, dict]:
        if self._data is not None:
            return self._data
        if not self.path.exists():
            self._data = {}
            return self._data
        try:
            self._data = json.loads(self.path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            self._data = {}
        return self._data

    def get(self, key: str) -> ResearchEvidence | None:
        """Return cached evidence if present and valid."""

        raw = self._load().get(key)
        if not raw:
            return None
        try:
            return ResearchEvidence.model_validate(raw)
        except Exception:
            return None

    def set(self, key: str, evidence: ResearchEvidence) -> None:
        """Persist evidence for a canonical key."""

        with self._lock:
            data = self._load()
            data[key] = evidence.model_dump()
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
