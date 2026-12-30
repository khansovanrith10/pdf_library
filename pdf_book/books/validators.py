"""File validators for uploaded PDF books and cover images."""

from pathlib import Path

from django.core.exceptions import ValidationError
from django.utils.translation import gettext_lazy as _

MAX_PDF_SIZE_BYTES = 100 * 1024 * 1024  # 100 MB
MAX_COVER_SIZE_BYTES = 10 * 1024 * 1024  # 10 MB


def validate_pdf_file(uploaded_file):
    """Ensure uploaded file is a valid PDF under the maximum size limit."""
    ext = Path(uploaded_file.name).suffix.lower()
    if ext != '.pdf':
        raise ValidationError(_('Only .pdf files are allowed.'))

    if uploaded_file.size > MAX_PDF_SIZE_BYTES:
        raise ValidationError(_('PDF file size must not exceed 100 MB.'))

    # Verify PDF magic header (%PDF-) without leaking file handles or advancing active streams.
    was_closed = getattr(uploaded_file, 'closed', False)
    if was_closed:
        uploaded_file.open('rb')
        try:
            header = uploaded_file.read(5)
        finally:
            uploaded_file.close()
    else:
        current_pos = uploaded_file.tell() if hasattr(uploaded_file, 'tell') else 0
        try:
            uploaded_file.seek(0)
            header = uploaded_file.read(5)
        finally:
            uploaded_file.seek(current_pos)

    if header != b'%PDF-':
        raise ValidationError(_('The uploaded file does not appear to be a valid PDF document.'))


def validate_cover_image(uploaded_file):
    """Ensure cover image size does not exceed 10 MB."""
    if uploaded_file.size > MAX_COVER_SIZE_BYTES:
        raise ValidationError(_('Cover image size must not exceed 10 MB.'))
