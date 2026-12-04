"""Unpack a tender's downloaded documents, decide each file's type (BOQ, TechSpec, ...) and rename it.

File names become <Category>_<Source>_<ID>_<Type>[_2].<ext>; rules are in config/doc_types.yaml.
"""
from __future__ import annotations

import re
import shutil
import zipfile
from pathlib import Path

from common import load_yaml, safe_name

MAX_UNZIP_BYTES = 500 * 1024 * 1024  # refuse absurd archives


def _clean(text: str, cfg: dict) -> str:
    """Lower-case, one space, and remove stamps/headers listed under ignore_text."""
    t = " ".join(text.split()).lower()
    for pat in cfg.get("ignore_text") or []:
        t = re.sub(pat, " ", t, flags=re.IGNORECASE)
    return " ".join(t.split())


def _tessdata() -> str | None:
    for d in ("/usr/share/tesseract-ocr/5/tessdata", "/usr/share/tesseract-ocr/4.00/tessdata",
              "/usr/share/tessdata", "/usr/local/share/tessdata"):
        if Path(d).is_dir():
            return d
    return None


def _languages(wanted: str) -> str:
    """Keep only the OCR languages that are installed (e.g. 'eng+hin+mar' -> 'eng' if only English is)."""
    have = {p.stem for p in Path(_tessdata() or ".").glob("*.traineddata")}
    keep = [lang for lang in wanted.split("+") if lang in have]
    return "+".join(keep) or "eng"


def _ocr_page(page, ocr: dict) -> str:
    import os
    # Tesseract prints harmless warnings straight to the terminal; hide them while it runs.
    saved = os.dup(2)
    with open(os.devnull, "w") as null:
        os.dup2(null.fileno(), 2)
        try:
            tp = page.get_textpage_ocr(dpi=ocr.get("dpi", 200), full=True,
                                       language=_languages(ocr.get("language", "eng")), tessdata=_tessdata())
            return page.get_text(textpage=tp)
        finally:
            os.dup2(saved, 2)
            os.close(saved)


def pdf_pages(file: Path, cfg: dict, max_ocr_pages: int, stop_chars: int | None = None) -> tuple[list[str], int]:
    """Text of each page; pages without real text are OCR'd (up to max_ocr_pages). Returns (pages, n_scanned)."""
    import fitz  # PyMuPDF
    ocr = cfg.get("ocr") or {}
    use_ocr = ocr.get("enabled", True) and _tessdata() is not None
    min_chars = ocr.get("min_chars_per_page", 40)
    pages, scanned, ocr_done, total = [], 0, 0, 0
    with fitz.open(file) as doc:
        for page in doc:
            raw = page.get_text()
            if len(_clean(raw, cfg)) < min_chars and page.get_images():
                scanned += 1
                if use_ocr and ocr_done < max_ocr_pages:
                    try:
                        raw = _ocr_page(page, ocr)
                    except Exception as e:  # OCR trouble must not stop filing
                        print(f"    ! OCR failed on {file.name} p{page.number + 1}: {str(e)[:80]}")
                    ocr_done += 1
            pages.append(raw)
            total += len(raw)
            if stop_chars and total >= stop_chars:
                break
    return pages, scanned


def _text_start(file: Path, chars: int, cfg: dict | None = None) -> str:
    """The first `chars` characters of readable text in a document ('' if unreadable); stamps removed."""
    cfg = cfg if cfg is not None else load_yaml("doc_types.yaml")
    ext = file.suffix.lower()
    raw = ""
    try:
        if ext == ".pdf":
            pages, _ = pdf_pages(file, cfg, (cfg.get("ocr") or {}).get("pages_for_type", 2), stop_chars=chars * 2)
            raw = " ".join(pages)
        elif ext in (".html", ".htm", ".txt", ".csv"):
            raw = file.read_text(encoding="utf-8", errors="ignore")
            if ext in (".html", ".htm"):
                raw = re.sub(r"(?is)<(script|style).*?</\1>", " ", raw)
                raw = re.sub(r"<[^>]+>", " ", raw)
        elif ext in (".xlsx", ".xlsm", ".xls"):
            import pandas as pd
            sheets = pd.read_excel(file, sheet_name=None, header=None, dtype=str, nrows=15)
            raw = " ".join(" ".join(df.fillna("").astype(str).values.ravel()) for df in sheets.values())
    except Exception:
        return ""
    return _clean(raw, cfg)[:chars]


def _matches(word: str, text: str) -> bool:
    w = re.escape(word.lower())
    pattern = rf"\b{w}\b" if len(word) <= 4 else rf"\b{w}"   # short words must be whole words
    return re.search(pattern, text) is not None


def doc_type(file: Path, original_name: str | None = None) -> str:
    cfg = load_yaml("doc_types.yaml")
    name = (original_name or file.name).lower().replace("_", " ")
    types = cfg.get("types") or {}
    for kind, words in types.items():
        if any(_matches(w, name) for w in words):
            return kind
    text = _text_start(file, cfg.get("scan_chars", 3000), cfg)
    for kind, words in types.items():
        if any(_matches(w, text) for w in words):
            return kind
    return cfg.get("default", "Other")


def save_ocr_text(file: Path) -> Path | None:
    """For a PDF with scanned pages, write <file>.ocr.txt holding the text of every page (OCR where needed)."""
    if file.suffix.lower() != ".pdf":
        return None
    cfg = load_yaml("doc_types.yaml")
    ocr = cfg.get("ocr") or {}
    if not ocr.get("enabled", True) or _tessdata() is None:
        return None
    try:
        pages, scanned = pdf_pages(file, cfg, ocr.get("max_pages_full_text", 40))
    except Exception:
        return None
    if not scanned:
        return None
    out = file.with_name(file.name + ".ocr.txt")
    out.write_text("\n\n".join(f"--- page {i} ---\n{t.strip()}" for i, t in enumerate(pages, 1)), encoding="utf-8")
    return out


def _unzip(archive: Path, into: Path) -> list[tuple[Path, str]]:
    """Extract files flat into `into` (no sub-folders, no paths from the archive). Returns (path, original name)."""
    out = []
    with zipfile.ZipFile(archive) as z:
        if sum(i.file_size for i in z.infolist()) > MAX_UNZIP_BYTES:
            raise ValueError(f"{archive.name} is too large to unpack")
        for i, info in enumerate(z.infolist()):
            if info.is_dir():
                continue
            original = Path(info.filename).name
            dest = into / f"_raw_{i}_{safe_name(original)}"
            with z.open(info) as src, open(dest, "wb") as dst:
                shutil.copyfileobj(src, dst)
            out.append((dest, original))
    return out


def file_documents(downloads: list[Path], folder: Path, prefix: str) -> list[dict]:
    """Move downloaded files into `folder`, unpacking ZIPs, and rename each by type.

    Returns [{path, doc_type, original_name, ocr_text}] for the documents table
    (ocr_text = path of <file>.ocr.txt when the PDF had scanned pages, else None).
    """
    folder.mkdir(parents=True, exist_ok=True)
    staged: list[tuple[Path, str]] = []
    for f in downloads:
        if f.suffix.lower() == ".zip":
            try:
                staged += _unzip(f, folder)
                f.unlink()
                continue
            except (zipfile.BadZipFile, ValueError) as e:
                print(f"    ! could not unpack {f.name}: {e}")
        dest = folder / f"_raw_{safe_name(f.name)}"
        shutil.move(str(f), dest)
        staged.append((dest, f.name))

    used: dict[str, int] = {}
    saved = []
    for raw, original in staged:
        kind = doc_type(raw, original)
        ext = raw.suffix.lower() or ".bin"
        used[kind] = used.get(kind, 0) + 1
        n = used[kind]
        final = folder / f"{prefix}_{kind}{'' if n == 1 else f'_{n}'}{ext}"
        while final.exists():
            n += 1
            final = folder / f"{prefix}_{kind}_{n}{ext}"
        raw.rename(final)
        txt = save_ocr_text(final)
        saved.append({"path": final, "doc_type": kind, "original_name": original, "ocr_text": txt})
    return saved
