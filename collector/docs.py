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


def _text_start(file: Path, chars: int) -> str:
    """The first `chars` characters of readable text in a document ('' if unreadable)."""
    ext = file.suffix.lower()
    try:
        if ext == ".pdf":
            import fitz  # PyMuPDF
            with fitz.open(file) as doc:
                out = ""
                for page in doc:
                    out += page.get_text()
                    if len(out) >= chars:
                        break
                return out[:chars]
        if ext in (".html", ".htm", ".txt", ".csv"):
            raw = file.read_text(encoding="utf-8", errors="ignore")
            if ext in (".html", ".htm"):
                raw = re.sub(r"(?is)<(script|style).*?</\1>", " ", raw)
                raw = re.sub(r"<[^>]+>", " ", raw)
            return " ".join(raw.split())[:chars]
        if ext in (".xlsx", ".xlsm", ".xls"):
            import pandas as pd
            sheets = pd.read_excel(file, sheet_name=None, header=None, dtype=str, nrows=15)
            return " ".join(" ".join(df.fillna("").astype(str).values.ravel()) for df in sheets.values())[:chars]
    except Exception:
        return ""
    return ""


def _matches(word: str, text: str) -> bool:
    w = re.escape(word.lower())
    pattern = rf"\b{w}\b" if len(word) <= 4 else rf"\b{w}"   # short words must be whole words
    return re.search(pattern, text) is not None


def doc_type(file: Path, original_name: str | None = None) -> str:
    cfg = load_yaml("doc_types.yaml")
    name = (original_name or file.name).lower().replace("_", " ")
    text = _text_start(file, cfg.get("scan_chars", 1500)).lower()
    for kind, words in (cfg.get("types") or {}).items():
        if any(_matches(w, name) for w in words):
            return kind
    for kind, words in (cfg.get("types") or {}).items():
        if any(_matches(w, text) for w in words):
            return kind
    return cfg.get("default", "Other")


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

    Returns [{path, doc_type, original_name}] for the documents table.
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
        saved.append({"path": final, "doc_type": kind, "original_name": original})
    return saved
