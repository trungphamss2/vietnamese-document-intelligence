"""Shared helpers for reading uploaded files within the configured size limit."""

from fastapi import HTTPException, UploadFile, status

from app.core.config import settings

_READ_CHUNK_BYTES = 1024 * 1024  # 1 MB


def read_upload_limited(file: UploadFile) -> bytes:
    """Read an upload in 1 MB chunks, aborting as soon as it exceeds ``MAX_FILE_SIZE_BYTES``.

    Reading is synchronous on purpose: route handlers using it are plain ``def`` functions that
    FastAPI runs in a worker thread, so blocking file I/O never stalls the event loop.

    Raises:
        HTTPException: 413 when the upload is too large, 400 when it is empty.
    """
    chunks = []
    total_size = 0

    while True:
        chunk = file.file.read(_READ_CHUNK_BYTES)
        if not chunk:
            break
        total_size += len(chunk)
        if total_size > settings.MAX_FILE_SIZE_BYTES:
            max_mb = settings.MAX_FILE_SIZE_BYTES // (1024 * 1024)
            raise HTTPException(
                status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                detail=f"File size exceeds maximum allowed limit of {max_mb} MB.",
            )
        chunks.append(chunk)

    if total_size == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty (0 bytes).",
        )

    return b"".join(chunks)
