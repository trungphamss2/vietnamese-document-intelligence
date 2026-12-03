"""API route handlers for document processing."""

import logging
from pathlib import Path

from fastapi import APIRouter, File, HTTPException, Query, UploadFile, status

from app.api.uploads import read_upload_limited
from app.core.config import settings
from app.core.exceptions import (
    CorruptedDocumentError,
    EmptyFileError,
    EncryptedDocumentError,
    OCREngineError,
    UnsupportedFileTypeError,
)
from app.schemas.document import DocumentParseResponse
from app.services.document_parser import DocumentParser

logger = logging.getLogger(__name__)

router = APIRouter(tags=["Documents"])


@router.post(
    "/documents/parse",
    response_model=DocumentParseResponse,
    status_code=status.HTTP_200_OK,
    summary="Parse document content",
    description=(
        "Upload and parse a document (PDF, DOCX, or XLSX), returning structured "
        "text, tables, and metadata."
    ),
    responses={
        200: {
            "description": "Document parsed successfully",
            "model": DocumentParseResponse,
        },
        400: {"description": "Corrupted, unreadable, or empty document"},
        413: {"description": "File size exceeds maximum allowed limit (20 MB)"},
        415: {"description": "Unsupported document format"},
        500: {"description": "Internal OCR processing or parsing error"},
    },
)
def parse_document_endpoint(
    file: UploadFile = File(
        ...,
        description="Document file to parse (.pdf, .docx, or .xlsx)",
    ),
    enable_ocr: bool = Query(
        default=True,
        description="Enable OCR for scanned/image pages in PDF documents",
    ),
) -> DocumentParseResponse:
    """Handle document upload, perform validation, and return parsed structure.

    Declared as a plain ``def`` so FastAPI runs it in a worker thread: parsing (and above all OCR)
    is CPU-bound and must not block the event loop.
    """
    filename = file.filename or ""

    # 1. Validate file extension
    ext = Path(filename).suffix.lower()
    if not ext or ext not in settings.SUPPORTED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=(
                f"Unsupported file format '{ext}'. "
                f"Supported formats are: {', '.join(sorted(settings.SUPPORTED_EXTENSIONS))}"
            ),
        )

    # 2. Read in chunks, enforcing the size limit and rejecting empty files
    content = read_upload_limited(file)

    # 3. Process document via DocumentParser service
    try:
        return DocumentParser.parse(
            filename=filename,
            content=content,
            enable_ocr=enable_ocr,
        )
    except (CorruptedDocumentError, EmptyFileError, EncryptedDocumentError) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=exc.message,
        )
    except UnsupportedFileTypeError as exc:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=exc.message,
        )
    except OCREngineError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=exc.message,
        )
    except Exception:
        # Log the full traceback server-side; never leak internals to the client
        logger.exception("Unexpected failure while parsing document '%s'", filename)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to parse document due to an internal error.",
        )
