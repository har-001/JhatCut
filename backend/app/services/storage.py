"""Private object storage abstraction supporting both S3/R2 cloud buckets and local disk vault."""

from contextlib import contextmanager
import hashlib
import mimetypes
import os
from pathlib import Path, PurePosixPath
import shutil
import tempfile
from typing import Any, BinaryIO, Iterator, Optional
import uuid

from app.core.config import get_settings
from app.core.security import sign_storage_token, verify_storage_token


class StorageService:
    """Unified private storage for local dev (disk vault + HMAC URLs) and cloud (S3/R2 + presigned URLs)."""

    def __init__(self, root: Optional[Path] = None) -> None:
        self.settings = get_settings()
        self.root = (root or self.settings.storage_root_path).resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self._s3_client: Any = None

    @property
    def is_s3(self) -> bool:
        return self.settings.is_s3_backend

    def _get_s3(self):
        if self._s3_client is None:
            import boto3
            from botocore.config import Config

            if not (self.settings.S3_BUCKET and self.settings.S3_ACCESS_KEY and self.settings.S3_SECRET_KEY):
                raise RuntimeError(
                    "STORAGE_BACKEND=s3 requires S3_BUCKET, S3_ACCESS_KEY, and S3_SECRET_KEY."
                )
            s3_config = (
                Config(signature_version="s3v4", s3={"addressing_style": "path"})
                if self.settings.S3_ENDPOINT_URL
                else Config(signature_version="s3v4")
            )
            kwargs: dict[str, Any] = {
                "aws_access_key_id": self.settings.S3_ACCESS_KEY,
                "aws_secret_access_key": self.settings.S3_SECRET_KEY,
                "region_name": self.settings.S3_REGION or "auto",
                "config": s3_config,
            }
            if self.settings.S3_ENDPOINT_URL:
                kwargs["endpoint_url"] = self.settings.S3_ENDPOINT_URL
            self._s3_client = boto3.client("s3", **kwargs)
        return self._s3_client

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

    def _staging_path(self, storage_key: str) -> Path:
        safe_key = self.sanitize_key(storage_key)
        return self.resolve_path(f"_staging/{safe_key}")

    def build_key(self, workspace_id: str, category: str, filename: str) -> str:
        """Construct an isolated tenant-scoped private object key."""
        safe_name = os.path.basename(filename).replace(" ", "_")
        safe_name = "".join(c for c in safe_name if c.isalnum() or c in "._-") or "file.bin"
        return f"workspaces/{workspace_id}/{category}/{uuid.uuid4().hex}_{safe_name}"

    def put_bytes(self, storage_key: str, data: bytes) -> None:
        safe_key = self.sanitize_key(storage_key)
        if self.is_s3:
            mime_type, _ = mimetypes.guess_type(safe_key)
            self._get_s3().put_object(
                Bucket=self.settings.S3_BUCKET,
                Key=safe_key,
                Body=data,
                ContentType=mime_type or "application/octet-stream",
            )
            return
        dest = self.resolve_path(safe_key)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)

    def put_fileobj(self, storage_key: str, fileobj: BinaryIO) -> int:
        safe_key = self.sanitize_key(storage_key)
        if self.is_s3:
            fileobj.seek(0, os.SEEK_END)
            total = fileobj.tell()
            fileobj.seek(0)
            mime_type, _ = mimetypes.guess_type(safe_key)
            self._get_s3().upload_fileobj(
                fileobj,
                self.settings.S3_BUCKET,
                safe_key,
                ExtraArgs={"ContentType": mime_type or "application/octet-stream"},
            )
            return total

        dest = self.resolve_path(safe_key)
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
        """Write chunk at exact byte offset for resumable uploads (staged locally until complete)."""
        dest = self._staging_path(storage_key) if self.is_s3 else self.resolve_path(storage_key)
        dest.parent.mkdir(parents=True, exist_ok=True)
        mode = "r+b" if dest.exists() else "wb"
        with dest.open(mode) as fh:
            fh.seek(offset)
            fh.write(chunk)
        return dest.stat().st_size

    def staging_size_bytes(self, storage_key: str) -> int:
        path = self._staging_path(storage_key) if self.is_s3 else self.resolve_path(storage_key)
        return path.stat().st_size if path.is_file() else 0

    def finalize_chunked_upload(self, storage_key: str) -> int:
        """Push finalized chunked upload from staging to S3/R2 when using cloud object storage."""
        safe_key = self.sanitize_key(storage_key)
        if not self.is_s3:
            return self.size_bytes(safe_key)
        staged = self._staging_path(safe_key)
        if not staged.is_file():
            raise FileNotFoundError("Staged upload file missing")
        size = staged.stat().st_size
        mime_type, _ = mimetypes.guess_type(safe_key)
        try:
            self._get_s3().upload_file(
                str(staged),
                self.settings.S3_BUCKET,
                safe_key,
                ExtraArgs={"ContentType": mime_type or "application/octet-stream"},
            )
        finally:
            staged.unlink(missing_ok=True)
        return size

    def exists(self, storage_key: str) -> bool:
        try:
            safe_key = self.sanitize_key(storage_key)
        except ValueError:
            return False
        if self.is_s3:
            try:
                self._get_s3().head_object(Bucket=self.settings.S3_BUCKET, Key=safe_key)
                return True
            except Exception:
                return False
        return self.resolve_path(safe_key).is_file()

    def size_bytes(self, storage_key: str) -> int:
        safe_key = self.sanitize_key(storage_key)
        if self.is_s3:
            try:
                head = self._get_s3().head_object(Bucket=self.settings.S3_BUCKET, Key=safe_key)
                return int(head.get("ContentLength", 0))
            except Exception:
                return 0
        path = self.resolve_path(safe_key)
        return path.stat().st_size if path.is_file() else 0

    @staticmethod
    def sha256_path(path: Path) -> str:
        h = hashlib.sha256()
        with path.open("rb") as fh:
            while True:
                block = fh.read(1024 * 1024)
                if not block:
                    break
                h.update(block)
        return h.hexdigest()

    def sha256_file(self, storage_key: str) -> str:
        with self.open_local_copy(storage_key) as path:
            return self.sha256_path(path)

    @contextmanager
    def open_local_copy(self, storage_key: str) -> Iterator[Path]:
        """Yield a readable local file path (zero-copy locally; temp download from S3/R2 in cloud)."""
        safe_key = self.sanitize_key(storage_key)
        if not self.is_s3:
            yield self.resolve_path(safe_key)
            return

        ext = Path(safe_key).suffix or ".bin"
        with tempfile.TemporaryDirectory(prefix="cf_in_") as tmp_dir:
            local_path = Path(tmp_dir) / f"input{ext}"
            self._get_s3().download_file(self.settings.S3_BUCKET, safe_key, str(local_path))
            yield local_path

    @contextmanager
    def stage_output_path(self, storage_key: str) -> Iterator[Path]:
        """Yield a writable local path and persist to S3/R2 upon normal exit when in cloud mode."""
        safe_key = self.sanitize_key(storage_key)
        if not self.is_s3:
            dest = self.resolve_path(safe_key)
            dest.parent.mkdir(parents=True, exist_ok=True)
            yield dest
            return

        ext = Path(safe_key).suffix or ".bin"
        with tempfile.TemporaryDirectory(prefix="cf_out_") as tmp_dir:
            local_path = Path(tmp_dir) / f"output{ext}"
            yield local_path
            if local_path.is_file() and local_path.stat().st_size > 0:
                mime_type, _ = mimetypes.guess_type(safe_key)
                self._get_s3().upload_file(
                    str(local_path),
                    self.settings.S3_BUCKET,
                    safe_key,
                    ExtraArgs={"ContentType": mime_type or "application/octet-stream"},
                )

    def delete(self, storage_key: str) -> None:
        try:
            safe_key = self.sanitize_key(storage_key)
        except ValueError:
            return
        if self.is_s3:
            try:
                self._get_s3().delete_object(Bucket=self.settings.S3_BUCKET, Key=safe_key)
            except Exception:
                pass
            return
        path = self.resolve_path(safe_key)
        if path.is_file():
            path.unlink()

    def delete_workspace_prefix(self, workspace_id: str) -> None:
        prefix = self.sanitize_key(f"workspaces/{workspace_id}")
        if self.is_s3:
            s3 = self._get_s3()
            paginator = s3.get_paginator("list_objects_v2")
            for page in paginator.paginate(Bucket=self.settings.S3_BUCKET, Prefix=prefix):
                objs = [{"Key": obj["Key"]} for obj in page.get("Contents", [])]
                if objs:
                    s3.delete_objects(Bucket=self.settings.S3_BUCKET, Delete={"Objects": objs})
            return
        prefix_path = self.resolve_path(prefix)
        if prefix_path.exists():
            shutil.rmtree(prefix_path, ignore_errors=True)

    def create_signed_url(
        self,
        storage_key: str,
        user_id: str,
        ttl_seconds: Optional[int] = None,
        download: bool = False,
    ) -> str:
        """Generate a presigned S3/R2 HTTPS URL in cloud mode or expiring HMAC URL locally."""
        safe_key = self.sanitize_key(storage_key)
        if self.is_s3:
            params: dict[str, Any] = {
                "Bucket": self.settings.S3_BUCKET,
                "Key": safe_key,
            }
            if download:
                fname = os.path.basename(safe_key)
                params["ResponseContentDisposition"] = f'attachment; filename="{fname}"'
            ttl = ttl_seconds or self.settings.SIGNED_URL_TTL_CLOUD_SECONDS
            return str(
                self._get_s3().generate_presigned_url(
                    "get_object",
                    Params=params,
                    ExpiresIn=ttl,
                )
            )

        token = sign_storage_token(safe_key, user_id=user_id, ttl_seconds=ttl_seconds)
        suffix = "?download=1" if download else ""
        return f"{self.settings.API_V1_PREFIX}/storage/signed/{token}{suffix}"

    @staticmethod
    def verify_signed_token(token: str) -> Optional[dict]:
        return verify_storage_token(token)


def get_storage_service() -> StorageService:
    return StorageService()
