"""Output-file identity: decide which output file belongs to which book.

Output filenames are derived from the book title, so two different books with
the same title (e.g. several translations of *The Odyssey*) would collide.
Each output file records a ``source_id`` (the ASIN when available, otherwise
the Kindle filename stem). On a filename collision:

- existing file has the same source_id   -> overwrite it in place
- existing file has a different source_id -> try the next ``-N`` slot
- existing file has no source_id (written before this scheme) -> overwrite it
  if its author line matches this book's authors (and adopt it), else skip

CSV output has nowhere to store an identifier, so CSV files are always
treated as legacy files.

Stdlib only: imported by both the orchestrator and the kfxlib extractor.
"""

import json
import re
from pathlib import Path

_ASIN_RE = re.compile(r'_([A-Z0-9]{10,})$')
_DEVICE_HASH_RE = re.compile(r'[0-9a-f]{32}$')
_COPY_SUFFIX_RE = re.compile(r' \d+$')

_MD_ID_RE = re.compile(r'^source_id:\s*"?([^"\n]+?)"?\s*$', re.M)
_MD_AUTHORS_RE = re.compile(r'^\*\*(.+)\*\*$', re.M)
_HTML_ID_RE = re.compile(r"<meta name='source-id' content='([^']*)'")
_HTML_AUTHORS_RE = re.compile(r"<div class='authors'>(.*?)</div>")


def kindle_stem_from_annotation(annotation_file):
    """'The Odyssey_B06XKNHGN1b915...650 2.yjr' -> 'The Odyssey_B06XKNHGN1'."""
    stem = Path(annotation_file).stem
    stem = _COPY_SUFFIX_RE.sub('', stem)
    return _DEVICE_HASH_RE.sub('', stem)


def derive_source_id(book_file, annotation_file):
    """Stable identifier for a book: ASIN if found, else the Kindle stem."""
    ann_stem = kindle_stem_from_annotation(annotation_file)
    for stem in (ann_stem, Path(book_file).stem):
        m = _ASIN_RE.search(stem)
        if m:
            return m.group(1)
    return ann_stem or Path(book_file).stem


def _norm_authors(authors):
    if isinstance(authors, (list, tuple)):
        authors = ", ".join(authors)
    return re.sub(r'\s+', ' ', authors or '').strip().casefold()


def read_identity(path):
    """Return (source_id, authors_string) recorded in an output file.

    Either value may be None if it can't be determined.
    """
    path = Path(path)
    try:
        if path.suffix == ".json":
            data = json.loads(path.read_text(encoding="utf-8"))
            return data.get("source_id"), ", ".join(data.get("authors") or [])
        head = path.read_text(encoding="utf-8", errors="replace")[:8192]
    except (OSError, ValueError):
        return None, None

    if path.suffix == ".md":
        source_id = None
        if head.startswith("---\n"):
            end = head.find("\n---", 4)
            if end != -1:
                m = _MD_ID_RE.search(head[4:end])
                source_id = m.group(1) if m else None
        m = _MD_AUTHORS_RE.search(head)
        return source_id, (m.group(1) if m else None)
    if path.suffix == ".html":
        from html import unescape
        m = _HTML_ID_RE.search(head)
        a = _HTML_AUTHORS_RE.search(head)
        return (unescape(m.group(1)) if m else None,
                unescape(a.group(1)) if a else None)
    return None, None  # csv


def _candidates(output_dir, safe_title, ext):
    """Existing files for this title: base first, then -2, -3, ... in order."""
    found = []
    base = output_dir / f"{safe_title}{ext}"
    if base.exists():
        found.append((1, base))
    pattern = re.compile(re.escape(safe_title) + r'-([2-9]|[1-9]\d+)' + re.escape(ext) + '$')
    if output_dir.is_dir():
        for p in output_dir.iterdir():
            m = pattern.match(p.name)
            if m:
                found.append((int(m.group(1)), p))
    return [p for _, p in sorted(found)]


def resolve_output_path(output_dir, safe_title, ext, source_id, authors,
                        quiet=False, log=None):
    """Pick the output file for this book (see module docstring)."""
    import sys
    log = log or sys.stderr
    output_dir = Path(output_dir)
    existing = _candidates(output_dir, safe_title, ext)
    identities = [(p, *read_identity(p)) for p in existing]

    # 1. A file already owned by this book
    for p, sid, _ in identities:
        if source_id and sid == source_id:
            return p

    # 2. A legacy file (no id) whose authors match -> adopt it
    want = _norm_authors(authors)
    for p, sid, file_authors in identities:
        if sid is None and (source_id is None or file_authors is None
                            or _norm_authors(file_authors) == want):
            if not quiet:
                print(f"Note: adopting existing {p.name}", file=log)
            return p

    # 3. First free slot
    path = output_dir / f"{safe_title}{ext}"
    n = 2
    while path.exists():
        path = output_dir / f"{safe_title}-{n}{ext}"
        n += 1
    if existing and not quiet:
        print(f"Note: {safe_title}{ext} belongs to another book; using {path.name}",
              file=log)
    return path


def md_frontmatter(source_id):
    if not source_id:
        return []
    return ["---", f'source_id: "{source_id}"', "---", ""]


def html_meta(source_id):
    if not source_id:
        return []
    from html import escape
    return [f"<meta name='source-id' content='{escape(source_id, quote=True)}' />"]
