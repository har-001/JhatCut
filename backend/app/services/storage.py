"""Private object storage abstraction with path-traversal protection and HMAC signed URLs."""

from pathlib import Path, PurePosixPath
import hashlib
import os
import shutil
from typing import BinaryIO, Optional
import uuid

from app.core.config import get_settings
from app.core.security import sign_storage_token, verify_storage_token


class StorageService:
    """Private disk-vault storage with S3-compatible interface boundaries."""

    def __init__(self, root: Optional[Path] = None) -> None:
        self.settings = get_settings()
        self.root = (root or self.settings.storage_root_path).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def sanitize_key(storage_key: str) -> str:
        """Validate a relative storage key and block path traversal."""
        cleaned = storage_key.replace("\\", "/").lstrip("/")
        if not cleaned or ".." in PurePosixPath(cleaned).parts:
            raise ValueError("Invalid storage key")
        return cleaned

    def resolve_path(self, storage_key: str) -> Path:
        """Resolve a safe path strictly inside the configured private storage root."""
        safe_key = self.sanitize_key(storage_key)
        candidate = (self.root / safe_key).resolve()
        try:
            candidate.relative_to(self.root)
        except ValueError as exc:
            raise ValueError("Storage path escape detected") from exc
        return candidate

    def build_key(self, workspace_id: str, category: str, filename: str) -> str:
        """Construct an isolated tenant-scoped private object key."""
        safe_name = os.path.basename(filename).replace(" ", "_")
        safe_name = "".join(c for c in safe_name if c.isalnum() or c in "._-") or "file.bin"
        return f"workspaces/{workspace_id}/{category}/{uuid.uuid4().hex}_{safe_name}"

    def put_bytes(self, storage_key: str, data: bytes) -> Path:
        dest = self.resolve_path(storage_key)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
        return dest

    def put_fileobj(self, storage_key: str, fileobj: BinaryIO) -> int:
        dest = self.resolve_path(storage_key)
        dest.parent.mkdir(parents=True, exist_ok=True)
        total = 0
        with dest.open("wb") as out:
            while True:
                chunk = fileobj.read(1024 * 1024)
                if not chunk:
                    break
                out.write(chunk)
                total += len(chunk)
        return total

    def append_chunk(self, storage_key: str, offset: int, chunk: bytes) -> int:
        """Write chunk at exact byte offset for resumable uploads."""
        dest = self.resolve_path(storage_key)
        dest.parent.mkdir(parents=True, exist_ok=True)
        mode = "r+b" if dest.exists() else "wb"
        with dest.open(mode) as fh:
            fh.seek(offset)
            fh.write(chunk)
        return dest.stat().st_size

    def exists(self, storage_key: str) -> bool:
        try:
            return self.resolve_path(storage_key).is_file()
        except ValueError:
            return False

    def size_bytes(self, storage_key: str) -> int:
        path = self.resolve_path(storage_key)
        return path.stat().st_size if path.is_file() else 0

    def sha256_file(self, storage_key: str) -> str:
        path = self.resolve_path(storage_key)
        h = hashlib.sha256()
        with path.open("rb") as fh:
            while True:
                block = fh.read(1024 * 1024)
                if not block:
                    break
                h.update(block)
        return h.hexdigest()

    def delete(self, storage_key: str) -> None:
        try:
            path = self.resolve_path(storage_key)
            if path.is_file():
                path.unlink()
        except ValueError:
            return

    def delete_workspace_prefix(self, workspace_id: str) -> None:
        prefix_path = self.resolve_path(f"workspaces/{workspace_id}")
        if prefix_path.exists():
            shutil.rmtree(prefix_path, ignore_errors=True)

    def create_signed_url(
        self,
        storage_key: str,
        user_id: str,
        ttl_seconds: Optional[int] = None,
        download: bool = False,
    ) -> str:
        """Generate a short-lived signed URL served via `/api/v1/storage/signed/{token}`."""
        safe_key = self.sanitize_key(storage_key)
        token = sign_storage_token(safe_key, user_id=user_id, ttl_seconds=ttl_seconds)
        suffix = "?download=1" if download else ""
        return f"{self.settings.API_V1_PREFIX}/storage/signed/{token}{suffix}"

    @staticmethod
    def verify_signed_token(token: str) -> Optional[dict]:
        return verify_storage_token(token)


def get_storage_service() -> StorageService:
    return StorageService()
