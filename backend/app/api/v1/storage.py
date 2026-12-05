"""Signed private storage serving endpoint with HTTP Range streaming support."""

import mimetypes
import os
from typing import Iterator

from fastapi import APIRouter, HTTPException, Query, Request, status
from fastapi.responses import FileResponse, StreamingResponse

from app.services.storage import get_storage_service

router = APIRouter(prefix="/storage", tags=["storage"])


def _iter_file_range(path: str, start: int, end: int, chunk_size: int = 262144) -> Iterator[bytes]:
    with open(path, "rb") as fh:
        fh.seek(start)
        remaining = end - start + 1
        while remaining > 0:
            read_size = min(chunk_size, remaining)
            chunk = fh.read(read_size)
            if not chunk:
                break
            remaining -= len(chunk)
            yield chunk


@router.get("/signed/{token}")
def serve_signed_file(
    token: str,
    request: Request,
    download: int = Query(default=0),
):
    storage = get_storage_service()
    verified = storage.verify_signed_token(token)
    if not verified:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Signed URL invalid or expired",
        )
    try:
        file_path = storage.resolve_path(verified["storage_key"])
    except ValueError:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid storage key")

    if not file_path.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Asset not found")

    mime_type, _ = mimetypes.guess_type(str(file_path))
    media_type = mime_type or "application/octet-stream"
    file_size = file_path.stat().st_size
    filename = os.path.basename(file_path.name)

    if download:
        return FileResponse(
            path=str(file_path),
            media_type=media_type,
            filename=filename,
            headers={"Cache-Control": "private, max-age=120"},
        )

    range_header = request.headers.get("range")
    if range_header and range_header.startswith("bytes="):
        try:
            range_spec = range_header.replace("bytes=", "").split(",")[0].strip()
            start_str, end_str = range_spec.split("-", 1)
            start = int(start_str) if start_str else 0
            end = int(end_str) if end_str else file_size - 1
            end = min(end, file_size - 1)
            if start < 0 or start > end or start >= file_size:
                raise ValueError("Range out of bounds")
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_416_REQUESTED_RANGE_NOT_SATISFIABLE,
                detail="Invalid byte range",
            )
        headers = {
            "Content-Range": f"bytes {start}-{end}/{file_size}",
            "Accept-Ranges": "bytes",
            "Content-Length": str(end - start + 1),
            "Cache-Control": "private, max-age=120",
        }
        return StreamingResponse(
            _iter_file_range(str(file_path), start, end),
            status_code=status.HTTP_206_PARTIAL_CONTENT,
            media_type=media_type,
            headers=headers,
        )

    return FileResponse(
        path=str(file_path),
        media_type=media_type,
        headers={
            "Accept-Ranges": "bytes",
            "Cache-Control": "private, max-age=120",
        },
    )
