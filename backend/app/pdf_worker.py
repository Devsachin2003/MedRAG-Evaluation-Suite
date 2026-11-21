"""Isolated PDF extraction process. No provider credentials or network are needed."""

import io
import json
import math
import sys


def main():
    max_pages, max_chars, max_bytes, seconds, memory_mb = map(int, sys.argv[1:])
    # Linux containers enforce address-space and CPU ceilings. macOS/Windows
    # still get process isolation and the parent's hard wall-clock timeout.
    if sys.platform.startswith("linux"):
        import resource

        resource.setrlimit(resource.RLIMIT_AS, (memory_mb * 1024**2,) * 2)
        resource.setrlimit(resource.RLIMIT_CPU, (math.ceil(seconds), math.ceil(seconds) + 1))
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    from pypdf import PdfReader

    raw = sys.stdin.buffer.read(max_bytes + 1)
    if len(raw) > max_bytes or not raw.startswith(b"%PDF-"):
        raise ValueError("Invalid or oversized PDF")
    reader = PdfReader(io.BytesIO(raw))
    if reader.is_encrypted:
        raise ValueError("Encrypted PDFs are not supported")
    if len(reader.pages) > max_pages:
        raise ValueError("PDF exceeds configured page limit")
    parts, size = [], 0
    for page in reader.pages:
        text = page.extract_text() or ""
        size += len(text) + (2 if parts else 0)
        if size > max_chars:
            raise ValueError("Extracted text exceeds configured limit")
        parts.append(text)
    print(json.dumps({"text": "\n\n".join(parts)}, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except Exception:
        # Do not echo document contents or arbitrary parser exception messages.
        sys.exit(2)
