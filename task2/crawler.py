"""Crawl office documents and archive payloads, then export parsed text to CSV.

Supported file types:
- doc, docx, xls, xlsx, pdf
- zip + nested zip
- .rar/.7z only if payload is zip-compatible (signature PK..)

No third-party dependencies required.
"""

from __future__ import annotations

import argparse
import csv
import io
import os
import re
import subprocess
import tempfile
import zipfile
from pathlib import Path
from typing import Iterable
from xml.etree import ElementTree as ET


ZIP_MAGIC = b"PK\x03\x04"
RAR_MAGIC = b"Rar!\x1a\x07"
SEVENZ_MAGIC = b"7z\xbc\xaf\x27\x1c"


def guess_archive_type(header: bytes, ext: str) -> str | None:
    archive_exts = {".zip", ".rar", ".7z"}

    # Only treat explicit archive extensions as archive containers.
    # This avoids misclassifying DOCX/XLSX (ZIP-based formats) as generic archives.
    if ext not in archive_exts:
        return None

    if header.startswith(ZIP_MAGIC):
        return "zip"
    if header.startswith(RAR_MAGIC):
        return "rar"
    if header.startswith(SEVENZ_MAGIC):
        return "7z"
    if ext in archive_exts:
        return "unknown"
    return None


def normalize_text(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def parse_doc_with_textutil(path: Path) -> str:
    try:
        proc = subprocess.run(
            ["/usr/bin/textutil", "-convert", "txt", "-stdout", str(path)],
            check=True,
            capture_output=True,
        )
        return proc.stdout.decode("utf-8", errors="replace")
    except Exception:
        return ""


def parse_docx_xml(path: Path) -> str:
    try:
        with zipfile.ZipFile(path, "r") as zf:
            data = zf.read("word/document.xml")
        root = ET.fromstring(data)
        ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
        chunks = [node.text for node in root.findall(".//w:t", ns) if node.text]
        return "\n".join(chunks)
    except Exception:
        return ""


def parse_xlsx(path: Path) -> str:
    try:
        with zipfile.ZipFile(path, "r") as zf:
            shared = []
            if "xl/sharedStrings.xml" in zf.namelist():
                sroot = ET.fromstring(zf.read("xl/sharedStrings.xml"))
                ns = {"x": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
                for si in sroot.findall("x:si", ns):
                    text = "".join(t.text or "" for t in si.findall(".//x:t", ns))
                    shared.append(text)

            lines: list[str] = []
            ns = {"x": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
            for name in sorted(
                n
                for n in zf.namelist()
                if n.startswith("xl/worksheets/") and n.endswith(".xml")
            ):
                wroot = ET.fromstring(zf.read(name))
                for row in wroot.findall(".//x:row", ns):
                    values = []
                    for c in row.findall("x:c", ns):
                        ctype = c.attrib.get("t")
                        v = c.find("x:v", ns)
                        if v is None or v.text is None:
                            values.append("")
                            continue
                        raw = v.text
                        if ctype == "s":
                            idx = int(raw)
                            values.append(
                                shared[idx] if 0 <= idx < len(shared) else raw
                            )
                        else:
                            values.append(raw)
                    lines.append("\t".join(values))
            return "\n".join(lines)
    except Exception:
        return ""


def parse_xls_text(path: Path) -> str:
    data = path.read_bytes()
    for enc in ("utf-8", "cp1251", "latin-1"):
        try:
            text = data.decode(enc)
            # Simple heuristic: enough printable chars means likely text payload
            printable = sum(ch.isprintable() or ch in "\n\t" for ch in text)
            if printable / max(len(text), 1) > 0.85:
                return text
        except Exception:
            continue
    return ""


def _extract_pdf_strings(stream_text: str) -> list[str]:
    chunks = []
    for m in re.finditer(r"\((?:\\.|[^\\)])*\)", stream_text):
        token = m.group(0)[1:-1]
        token = token.replace(r"\\(", "(").replace(r"\\)", ")").replace(r"\\\\", "\\")
        chunks.append(token)
    return chunks


def parse_pdf_basic(path: Path) -> str:
    data = path.read_bytes()
    texts: list[str] = []
    for m in re.finditer(rb"stream\r?\n(.*?)\r?\nendstream", data, flags=re.DOTALL):
        raw = m.group(1)
        try:
            s = raw.decode("latin-1", errors="ignore")
        except Exception:
            continue
        texts.extend(_extract_pdf_strings(s))
    return "\n".join(texts)


def parse_text_from_file(path: Path, ext: str) -> str:
    ext = ext.lower()

    if ext in {".txt", ".csv"}:
        data = path.read_bytes()
        for enc in ("utf-8", "cp1251", "latin-1"):
            try:
                return normalize_text(data.decode(enc))
            except Exception:
                continue
        return ""

    if ext == ".doc":
        return normalize_text(parse_doc_with_textutil(path))

    if ext == ".docx":
        txt = parse_doc_with_textutil(path)
        if not txt:
            txt = parse_docx_xml(path)
        return normalize_text(txt)

    if ext == ".xlsx":
        return normalize_text(parse_xlsx(path))

    if ext == ".xls":
        return normalize_text(parse_xls_text(path))

    if ext == ".pdf":
        return normalize_text(parse_pdf_basic(path))

    return ""


def as_temp_file(data: bytes, suffix: str) -> Path:
    fd, tmp = tempfile.mkstemp(suffix=suffix)
    os.close(fd)
    path = Path(tmp)
    path.write_bytes(data)
    return path


def iter_archive_members(
    data: bytes, virtual_prefix: str, depth: int, max_depth: int
) -> Iterable[dict]:
    if depth > max_depth:
        return

    with zipfile.ZipFile(io.BytesIO(data), "r") as zf:
        for name in zf.namelist():
            info = zf.getinfo(name)
            if info.is_dir():
                continue
            payload = zf.read(name)
            vpath = f"{virtual_prefix}::{name}"
            ext = Path(name).suffix.lower()
            header = payload[:8]
            archive_type = guess_archive_type(header, ext)

            if archive_type == "zip":
                yield from iter_archive_members(payload, vpath, depth + 1, max_depth)
                continue

            if archive_type in {"rar", "7z", "unknown"}:
                # Unsupported archive formats in stdlib-only mode.
                yield {
                    "source_path": vpath,
                    "file_name": Path(name).name,
                    "file_ext": ext,
                    "size_bytes": len(payload),
                    "parse_status": f"unsupported_archive:{archive_type}",
                    "content": "",
                }
                continue

            tmp = as_temp_file(payload, ext)
            try:
                text = parse_text_from_file(tmp, ext)
            finally:
                tmp.unlink(missing_ok=True)

            yield {
                "source_path": vpath,
                "file_name": Path(name).name,
                "file_ext": ext,
                "size_bytes": len(payload),
                "parse_status": "ok" if text else "empty_or_unparsed",
                "content": text,
            }


def crawl(root: Path, max_depth: int) -> list[dict]:
    rows: list[dict] = []

    for dirpath, _, files in os.walk(root):
        for fname in files:
            fpath = Path(dirpath) / fname
            ext = fpath.suffix.lower()
            data = fpath.read_bytes()
            header = data[:8]
            archive_type = guess_archive_type(header, ext)

            if archive_type == "zip":
                rows.extend(
                    iter_archive_members(
                        data, str(fpath.relative_to(root)), 1, max_depth
                    )
                )
                continue

            if archive_type in {"rar", "7z", "unknown"}:
                # We still record archive file itself for traceability.
                rows.append(
                    {
                        "source_path": str(fpath.relative_to(root)),
                        "file_name": fpath.name,
                        "file_ext": ext,
                        "size_bytes": fpath.stat().st_size,
                        "parse_status": f"unsupported_archive:{archive_type}",
                        "content": "",
                    }
                )
                continue

            text = parse_text_from_file(fpath, ext)
            rows.append(
                {
                    "source_path": str(fpath.relative_to(root)),
                    "file_name": fpath.name,
                    "file_ext": ext,
                    "size_bytes": fpath.stat().st_size,
                    "parse_status": "ok" if text else "empty_or_unparsed",
                    "content": text,
                }
            )

    return rows


def write_csv(rows: list[dict], out_csv: Path) -> None:
    out_csv.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "source_path",
        "file_name",
        "file_ext",
        "size_bytes",
        "parse_status",
        "content",
    ]
    with out_csv.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Crawl office docs and export parsed text to CSV"
    )
    parser.add_argument("--root", default="storage", help="Root folder to scan")
    parser.add_argument(
        "--out", default="output/crawled_data.csv", help="Output CSV path"
    )
    parser.add_argument(
        "--max-archive-depth", type=int, default=5, help="Max nested archive depth"
    )
    args = parser.parse_args()

    root = Path(args.root).resolve()
    out_csv = Path(args.out).resolve()

    rows = crawl(root, args.max_archive_depth)
    write_csv(rows, out_csv)

    ok = sum(1 for r in rows if r["parse_status"] == "ok")
    print(f"Scanned rows: {len(rows)}")
    print(f"Parsed rows: {ok}")
    print(f"CSV saved to: {out_csv}")


if __name__ == "__main__":
    main()
