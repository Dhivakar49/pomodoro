import io
import os
import re
from typing import BinaryIO, Union
import PyPDF2
import docx

class TextExtractionError(Exception):
    """Custom exception raised when text extraction encounters an error."""
    pass

class UnsupportedFileFormatError(TextExtractionError):
    """Raised when the uploaded file extension is not supported."""
    pass

class EmptyFileError(TextExtractionError):
    """Raised when the uploaded file has zero bytes."""
    pass

class NoExtractableTextError(TextExtractionError):
    """Raised when a valid file contains no extractable text."""
    pass

def clean_text(text: str) -> str:
    """
    Cleans raw extracted text:
    - Normalizes null bytes and carriage returns
    - Collapses consecutive spaces/tabs
    - Reduces 3+ consecutive newlines to at most 2
    - Strips leading and trailing whitespace
    """
    if not text:
        return ""
    text = text.replace("\x00", "")
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    # Replace horizontal whitespace sequences (excluding newlines) with a single space
    text = re.sub(r'[^\S\n]+', ' ', text)
    # Collapse 3 or more consecutive newlines down to 2
    text = re.sub(r'\n{3,}', '\n\n', text)
    return text.strip()

def _read_file_bytes(file_obj: Union[BinaryIO, any]) -> bytes:
    """Helper to safely read bytes from a file-like object or path without consuming stream permanently."""
    if hasattr(file_obj, "read"):
        if hasattr(file_obj, "seek"):
            file_obj.seek(0)
        content = file_obj.read()
        if hasattr(file_obj, "seek"):
            file_obj.seek(0)
        if isinstance(content, str):
            content = content.encode("utf-8")
        return content
    elif isinstance(file_obj, (str, bytes, os.PathLike)):
        with open(file_obj, "rb") as f:
            return f.read()
    return b""

def extract_text_from_pdf(file_obj) -> str:
    """Extract text from a PDF file stream using PyPDF2."""
    try:
        if hasattr(file_obj, "seek"):
            file_obj.seek(0)
        reader = PyPDF2.PdfReader(file_obj)
        pages_text = []
        for i, page in enumerate(reader.pages):
            page_text = page.extract_text()
            if page_text:
                pages_text.append(page_text)
        return "\n\n".join(pages_text)
    except Exception as e:
        raise TextExtractionError(f"Failed to extract text from PDF: {str(e)}") from e

def extract_text_from_docx(file_obj) -> str:
    """Extract text from a DOCX file stream using python-docx."""
    try:
        file_bytes = _read_file_bytes(file_obj)
        doc_stream = io.BytesIO(file_bytes)
        doc = docx.Document(doc_stream)
        
        paragraphs = [p.text for p in doc.paragraphs if p.text.strip()]
        
        # Also extract table text if present
        table_texts = []
        for table in doc.tables:
            for row in table.rows:
                row_text = " | ".join(cell.text.strip() for cell in row.cells if cell.text.strip())
                if row_text:
                    table_texts.append(row_text)
        
        all_chunks = paragraphs + table_texts
        return "\n\n".join(all_chunks)
    except Exception as e:
        raise TextExtractionError(f"Failed to extract text from DOCX: {str(e)}") from e

def extract_text_from_txt(file_obj) -> str:
    """Extract text from a TXT file stream trying UTF-8 and fallback encodings."""
    raw_bytes = _read_file_bytes(file_obj)
    
    encodings = ["utf-8", "utf-8-sig", "latin-1", "cp1252", "iso-8859-1"]
    for enc in encodings:
        try:
            return raw_bytes.decode(enc)
        except (UnicodeDecodeError, LookupError):
            continue
            
    # Final fallback with replace
    return raw_bytes.decode("utf-8", errors="replace")

def extract_text(file) -> str:
    """
    Main extraction interface for Django uploads and general file streams.
    
    Supports:
    - .pdf
    - .docx
    - .txt
    
    Validates:
    - Unsupported file formats
    - Empty files (0 bytes)
    - Files containing no extractable text
    
    Returns:
    - Cleaned string content
    """
    file_name = getattr(file, "name", "")
    if not file_name and isinstance(file, str):
        file_name = file

    name_lower = file_name.lower().strip()
    ext = os.path.splitext(name_lower)[1]

    supported_extensions = {".pdf", ".docx", ".txt"}
    if ext not in supported_extensions:
        raise UnsupportedFileFormatError(
            f"Unsupported file format '{ext or 'unknown'}'. FocusAI currently supports PDF (.pdf), Word (.docx), and Text (.txt) files."
        )

    # Check for empty file
    file_size = getattr(file, "size", None)
    if file_size == 0:
        raise EmptyFileError(f"Uploaded file '{file_name}' is empty (0 bytes).")
    
    # If size attribute is not present, check bytes length directly
    if file_size is None:
        raw_preview = _read_file_bytes(file)
        if len(raw_preview) == 0:
            raise EmptyFileError(f"Uploaded file '{file_name}' is empty (0 bytes).")

    # Extract based on extension
    if ext == ".pdf":
        raw_text = extract_text_from_pdf(file)
    elif ext == ".docx":
        raw_text = extract_text_from_docx(file)
    elif ext == ".txt":
        raw_text = extract_text_from_txt(file)
    else:
        raise UnsupportedFileFormatError(f"Unsupported format '{ext}'.")

    cleaned = clean_text(raw_text)
    if not cleaned:
        raise NoExtractableTextError(
            f"No extractable text found in '{file_name}'. The document may be empty, image-only (scanned), or encrypted."
        )

    return cleaned
