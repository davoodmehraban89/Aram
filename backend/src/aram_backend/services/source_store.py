"""Content-addressed source-byte store on disk (D-06, booklet §5, P-01).

Source bytes are immutable once written: the path is derived from the SHA-256 of
the content, writes are atomic and idempotent, and reads re-verify the hash so a
corrupted or tampered store fails loudly (P-09). The database keeps only
metadata (SourceFile); the bytes live here, never in a DB blob.
"""

from __future__ import annotations

import hashlib
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path


class SourceStoreError(ValueError):
    """Raised when stored bytes cannot be trusted."""


@dataclass(frozen=True)
class StoredFile:
    sha256: str
    size: int
    stored_path: str


class SourceStore:
    """A sharded, content-addressed directory of immutable source files."""

    def __init__(self, root: str | Path) -> None:
        self.root = Path(root)

    def _path_for(self, sha256: str) -> Path:
        return self.root / sha256[:2] / sha256

    def put(self, content: bytes) -> StoredFile:
        if not content:
            raise SourceStoreError("source file must not be empty")
        digest = hashlib.sha256(content).hexdigest()
        target = self._path_for(digest)
        if target.exists():
            existing = target.read_bytes()
            if hashlib.sha256(existing).hexdigest() != digest:
                raise SourceStoreError("content-addressed store is corrupted")
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp = tempfile.mkstemp(dir=str(target.parent))
            try:
                with os.fdopen(fd, "wb") as handle:
                    handle.write(content)
                os.replace(tmp, target)
            finally:
                if os.path.exists(tmp):
                    os.unlink(tmp)
        return StoredFile(sha256=digest, size=len(content), stored_path=str(target))

    def get(self, sha256: str) -> bytes:
        target = self._path_for(sha256)
        if not target.exists():
            raise SourceStoreError(f"source file {sha256} is not in the store")
        content = target.read_bytes()
        if hashlib.sha256(content).hexdigest() != sha256:
            raise SourceStoreError("stored bytes do not match their hash")
        return content


__all__ = ["SourceStore", "StoredFile", "SourceStoreError"]
