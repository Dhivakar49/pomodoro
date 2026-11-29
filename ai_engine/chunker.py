"""
Document text chunking module for FocusAI RAG pipeline.
Splits extracted document text into manageable, semantically coherent chunks
suitable for vector embedding and retrieval.
"""

import re
from typing import List


class ChunkingError(ValueError):
    """Raised when chunking parameters are invalid."""
    pass


def chunk_text(text: str, chunk_size: int = 1000, overlap: int = 150) -> List[str]:
    """
    Splits text into chunks of approximately `chunk_size` characters with `overlap`
    character overlap between consecutive chunks.

    Guarantees:
    - Preserves paragraph and sentence boundaries wherever feasible.
    - Avoids mid-word splitting.
    - Preserves original chronological text order.
    - Uses sliding window overlap between consecutive chunks.
    - Filters out empty or whitespace-only chunks.

    Args:
        text: The raw or cleaned extracted document string.
        chunk_size: Target maximum character length for each chunk (default: 1000).
        overlap: Character overlap between consecutive chunks (default: 150).

    Returns:
        List of non-empty string chunks.

    Raises:
        ChunkingError: If chunk_size <= 0, overlap < 0, or overlap >= chunk_size.
    """
    if not isinstance(chunk_size, int) or chunk_size <= 0:
        raise ChunkingError(f"chunk_size must be a positive integer, got {chunk_size}")

    if not isinstance(overlap, int) or overlap < 0:
        raise ChunkingError(f"overlap must be a non-negative integer, got {overlap}")

    if overlap >= chunk_size:
        raise ChunkingError(
            f"overlap ({overlap}) must be strictly less than chunk_size ({chunk_size})"
        )

    if not text or not text.strip():
        return []

    # Normalize carriage returns
    clean = text.replace("\r\n", "\n").replace("\r", "\n").strip()

    if len(clean) <= chunk_size:
        return [clean]

    chunks: List[str] = []
    start = 0
    text_len = len(clean)

    while start < text_len:
        end = start + chunk_size

        if end >= text_len:
            # Reached the end of text
            final_chunk = clean[start:].strip()
            if final_chunk and (not chunks or chunks[-1] != final_chunk):
                chunks.append(final_chunk)
            break

        # Seek a clean break boundary in the window [start + overlap, end]
        # Priority 1: Paragraph boundary (\n\n)
        paragraph_break = clean.rfind("\n\n", start + overlap, end)
        if paragraph_break != -1:
            split_pos = paragraph_break
            next_start = paragraph_break + 2
        else:
            # Priority 2: Sentence boundary (.!? followed by space or newline)
            sentence_match = list(re.finditer(r'[.!?](?:\s|\n)', clean[start + overlap:end]))
            if sentence_match:
                last_m = sentence_match[-1]
                split_pos = start + overlap + last_m.end()
                next_start = split_pos
            else:
                # Priority 3: Word boundary (space or newline)
                space_break = clean.rfind(" ", start + overlap, end)
                newline_break = clean.rfind("\n", start + overlap, end)
                word_break = max(space_break, newline_break)
                if word_break != -1:
                    split_pos = word_break
                    next_start = word_break + 1
                else:
                    # Priority 4: Fallback hard split at chunk_size
                    split_pos = end
                    next_start = end

        chunk = clean[start:split_pos].strip()
        if chunk:
            chunks.append(chunk)

        # Apply overlap: step back `overlap` characters from split_pos for the next chunk
        new_start = max(start + 1, split_pos - overlap)

        # If stepping back lands inside a word, forward to next word boundary to prevent word chop
        if new_start < text_len and not clean[new_start].isspace():
            next_space = clean.find(" ", new_start, min(text_len, new_start + 50))
            if next_space != -1 and next_space < split_pos:
                new_start = next_space + 1

        # Strict progression check to prevent infinite loops
        if new_start <= start:
            start = split_pos
        else:
            start = new_start

    return chunks
