"""Tests verifying cloud configuration normalization and S3/R2 object storage adapter."""

from io import BytesIO
from pathlib import Path

from app.core.config import Settings, get_settings
from app.services.storage import StorageService


class _FakePaginator:
    def __init__(self, store: dict[str, bytes]):
        self.store = store

    def paginate(self, Bucket: str, Prefix: str):
        keys = [{"Key": k} for k in self.store if k.startswith(Prefix)]
        yield {"Contents": keys}


class _FakeS3Client:
    def __init__(self):
        self.objects: dict[str, bytes] = {}

    def put_object(self, Bucket: str, Key: str, Body: bytes, **_kwargs):
        self.objects[Key] = Body

    def upload_fileobj(self, Fileobj, Bucket: str, Key: str, **_kwargs):
        self.objects[Key] = Fileobj.read()

    def upload_file(self, Filename: str, Bucket: str, Key: str, **_kwargs):
        self.objects[Key] = Path(Filename).read_bytes()

    def download_file(self, Bucket: str, Key: str, Filename: str):
        Path(Filename).write_bytes(self.objects[Key])

    def head_object(self, Bucket: str, Key: str):
        if Key not in self.objects:
            raise KeyError(Key)
        return {"ContentLength": len(self.objects[Key])}

    def delete_object(self, Bucket: str, Key: str):
        self.objects.pop(Key, None)

    def get_paginator(self, name: str):
        assert name == "list_objects_v2"
        return _FakePaginator(self.objects)

    def delete_objects(self, Bucket: str, Delete: dict):
        for item in Delete.get("Objects", []):
            self.objects.pop(item["Key"], None)

    def generate_presigned_url(self, ClientMethod: str, Params: dict, ExpiresIn: int):
        assert ClientMethod == "get_object"
        disp = "&download=1" if "ResponseContentDisposition" in Params else ""
        return f"https://r2.example.com/{Params['Bucket']}/{Params['Key']}?X-Amz-Expires={ExpiresIn}{disp}"


def test_cloud_postgres_url_and_cors_normalization():
    s1 = Settings(
        ENVIRONMENT="production",
        SECRET_KEY="a" * 40,
        DATABASE_URL="postgres://user:pass@db.example.com:5432/clipforge",
        FRONTEND_URL="https://app.clipforge.ai/",
        CORS_ORIGINS="https://app.clipforge.ai,https://www.clipforge.ai",
    )
    assert s1.DATABASE_URL == "postgresql+psycopg2://user:pass@db.example.com:5432/clipforge"
    assert s1.effective_cors_origins == ["https://app.clipforge.ai", "https://www.clipforge.ai"]

    s2 = Settings(
        ENVIRONMENT="development",
        DATABASE_URL="postgresql://user:pass@neon.tech/neondb?sslmode=require",
    )
    assert s2.DATABASE_URL == "postgresql+psycopg2://user:pass@neon.tech/neondb?sslmode=require"

    # Supabase Session Pooler automatically receives psycopg2 driver + sslmode=require
    s3 = Settings(
        ENVIRONMENT="production",
        SECRET_KEY="b" * 40,
        DATABASE_URL="postgresql://postgres.projref:pass@aws-0-ap-south-1.pooler.supabase.com:5432/postgres",
    )
    assert (
        s3.DATABASE_URL
        == "postgresql+psycopg2://postgres.projref:pass@aws-0-ap-south-1.pooler.supabase.com:5432/postgres?sslmode=require"
    )
    assert s3.WORKER_MAX_CONCURRENCY >= 1


def test_s3_storage_lifecycle_and_presigned_urls(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("STORAGE_BACKEND", "s3")
    monkeypatch.setenv("S3_BUCKET", "clipforge-private")
    monkeypatch.setenv("S3_ACCESS_KEY", "test-ak")
    monkeypatch.setenv("S3_SECRET_KEY", "test-sk")
    monkeypatch.setenv("STORAGE_LOCAL_ROOT", str(tmp_path / "staging"))
    get_settings.cache_clear()

    svc = StorageService()
    fake_s3 = _FakeS3Client()
    svc._s3_client = fake_s3

    key = "workspaces/ws-cloud/media/video.mp4"
    written = svc.put_fileobj(key, BytesIO(b"cloud-video-bytes"))
    assert written == 17
    assert svc.exists(key) is True
    assert svc.size_bytes(key) == 17

    # Chunked upload stages locally then finalizes to S3
    chunk_key = "workspaces/ws-cloud/media/chunked.mp4"
    svc.append_chunk(chunk_key, 0, b"part1-")
    svc.append_chunk(chunk_key, 6, b"part2")
    assert svc.staging_size_bytes(chunk_key) == 11
    final_sz = svc.finalize_chunked_upload(chunk_key)
    assert final_sz == 11
    assert fake_s3.objects[chunk_key] == b"part1-part2"

    # Worker downloads local copy and stages output upload cleanly
    with svc.open_local_copy(chunk_key) as local_in:
        assert local_in.read_bytes() == b"part1-part2"

    out_key = "workspaces/ws-cloud/renders/final.mp4"
    with svc.stage_output_path(out_key) as local_out:
        local_out.write_bytes(b"rendered-mp4")
    assert fake_s3.objects[out_key] == b"rendered-mp4"

    url = svc.create_signed_url(out_key, user_id="u1", download=True)
    assert url.startswith("https://r2.example.com/clipforge-private/")
    assert "&download=1" in url

    svc.delete_workspace_prefix("ws-cloud")
    assert fake_s3.objects == {}
    get_settings.cache_clear()
