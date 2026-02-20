"""Generate sample office-like files and archives for task 2.

Creates:
- doc, docx, xls, xlsx, pdf files with synthetic content
- nested archives (zip + zip-in-zip)
- demo .rar/.7z containers (zip-compatible payload with custom extension)
"""

from __future__ import annotations

import os
import shutil
import subprocess
import zipfile
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
STORAGE_DIR = BASE_DIR / "storage"

SAMPLE_TEXTS = {
    "finance": "Клиент оформил инвестиционный портфель. Доходность за квартал составила 12%.",
    "risk": "Отчет по рискам: волатильность умеренная, рекомендован ребаланс активов.",
    "loan": "Кредитная заявка одобрена. Ставка 14.3%, срок 36 месяцев.",
}


def run_textutil_convert(src: Path, dst: Path, fmt: str) -> bool:
    try:
        subprocess.run(
            ["/usr/bin/textutil", "-convert", fmt, str(src), "-output", str(dst)],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        return True
    except Exception:
        return False


def write_text_file(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def create_doc_and_docx(root: Path) -> None:
    txt = root / "reports" / "summary_source.txt"
    write_text_file(txt, SAMPLE_TEXTS["finance"] + "\n" + SAMPLE_TEXTS["risk"])

    doc = root / "reports" / "summary.doc"
    docx = root / "reports" / "summary.docx"

    ok_doc = run_textutil_convert(txt, doc, "doc")
    ok_docx = run_textutil_convert(txt, docx, "docx")

    if not ok_doc:
        write_text_file(doc, "[fallback DOC text]\n" + txt.read_text(encoding="utf-8"))
    if not ok_docx:
        write_text_file(
            docx, "[fallback DOCX text]\n" + txt.read_text(encoding="utf-8")
        )


def create_xlsx(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)

    content_types = """<?xml version="1.0" encoding="UTF-8"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
  <Default Extension="xml" ContentType="application/xml"/>
  <Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>
  <Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>
  <Override PartName="/xl/sharedStrings.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sharedStrings+xml"/>
</Types>"""

    rels = """<?xml version="1.0" encoding="UTF-8"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>
</Relationships>"""

    workbook = """<?xml version="1.0" encoding="UTF-8"?>
<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"
 xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
  <sheets>
    <sheet name="Data" sheetId="1" r:id="rId1"/>
  </sheets>
</workbook>"""

    wb_rels = """<?xml version="1.0" encoding="UTF-8"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>
  <Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/sharedStrings" Target="sharedStrings.xml"/>
</Relationships>"""

    shared_strings = [
        "service",
        "notes",
        "portfolio",
        SAMPLE_TEXTS["finance"],
        "credit",
        SAMPLE_TEXTS["loan"],
    ]

    si_xml = "".join([f"<si><t>{s}</t></si>" for s in shared_strings])
    sst = f"""<?xml version="1.0" encoding="UTF-8"?>
<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" count="{len(shared_strings)}" uniqueCount="{len(shared_strings)}">{si_xml}</sst>"""

    sheet = """<?xml version="1.0" encoding="UTF-8"?>
<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
  <sheetData>
    <row r="1"><c r="A1" t="s"><v>0</v></c><c r="B1" t="s"><v>1</v></c></row>
    <row r="2"><c r="A2" t="s"><v>2</v></c><c r="B2" t="s"><v>3</v></c></row>
    <row r="3"><c r="A3" t="s"><v>4</v></c><c r="B3" t="s"><v>5</v></c></row>
  </sheetData>
</worksheet>"""

    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types)
        zf.writestr("_rels/.rels", rels)
        zf.writestr("xl/workbook.xml", workbook)
        zf.writestr("xl/_rels/workbook.xml.rels", wb_rels)
        zf.writestr("xl/worksheets/sheet1.xml", sheet)
        zf.writestr("xl/sharedStrings.xml", sst)


def create_xls(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    rows = [
        "service\tnotes",
        f"risk\t{SAMPLE_TEXTS['risk']}",
        f"loan\t{SAMPLE_TEXTS['loan']}",
    ]
    path.write_text("\n".join(rows), encoding="utf-8")


def create_simple_pdf(path: Path, lines: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)

    escaped = [
        line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        for line in lines
    ]
    stream_text = (
        "BT /F1 12 Tf 72 760 Td " + " T* ".join([f"({t}) Tj" for t in escaped]) + " ET"
    )
    stream_bytes = stream_text.encode("latin-1", errors="replace")

    objs = []
    objs.append(b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n")
    objs.append(b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n")
    objs.append(
        b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>\nendobj\n"
    )
    objs.append(
        b"4 0 obj\n<< /Length "
        + str(len(stream_bytes)).encode("ascii")
        + b" >>\nstream\n"
        + stream_bytes
        + b"\nendstream\nendobj\n"
    )
    objs.append(
        b"5 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n"
    )

    out = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objs:
        offsets.append(len(out))
        out.extend(obj)

    xref_pos = len(out)
    out.extend(f"xref\n0 {len(offsets)}\n".encode("ascii"))
    out.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        out.extend(f"{off:010d} 00000 n \n".encode("ascii"))

    out.extend(
        (
            f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\n"
            f"startxref\n{xref_pos}\n%%EOF\n"
        ).encode("ascii")
    )

    path.write_bytes(bytes(out))


def create_archives(root: Path) -> None:
    archive_dir = root / "archives"
    archive_dir.mkdir(parents=True, exist_ok=True)

    nested_zip = archive_dir / "nested.zip"
    with zipfile.ZipFile(nested_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(
            "nested/note.txt", "Вложенный архив: документ о банковском переводе."
        )
        zf.writestr(
            "nested/report.xls",
            "topic\tdetails\ntransfer\tБанковский перевод подтвержден",
        )

    bundle_zip = archive_dir / "bundle.zip"
    with zipfile.ZipFile(bundle_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.write(root / "reports" / "summary.docx", arcname="docs/summary.docx")
        zf.write(root / "spreadsheets" / "finance.xlsx", arcname="tables/finance.xlsx")
        zf.write(root / "pdf" / "memo.pdf", arcname="pdf/memo.pdf")
        zf.write(nested_zip, arcname="archives/nested.zip")

    # Demo containers with .rar/.7z extensions (zip-compatible payload).
    # This allows crawler testing in environments without unrar/7z.
    shutil.copyfile(bundle_zip, archive_dir / "bundle_compat.rar")
    shutil.copyfile(bundle_zip, archive_dir / "bundle_compat.7z")


def main() -> None:
    if STORAGE_DIR.exists():
        shutil.rmtree(STORAGE_DIR)
    STORAGE_DIR.mkdir(parents=True, exist_ok=True)

    create_doc_and_docx(STORAGE_DIR)
    create_xls(STORAGE_DIR / "spreadsheets" / "finance.xls")
    create_xlsx(STORAGE_DIR / "spreadsheets" / "finance.xlsx")
    create_simple_pdf(
        STORAGE_DIR / "pdf" / "memo.pdf",
        [
            "Financial memo: client risk profile updated.",
            "Payment channel: bank transfer.",
            "Expected revenue growth: 8 percent.",
        ],
    )
    create_archives(STORAGE_DIR)

    print(f"Storage generated at: {STORAGE_DIR}")


if __name__ == "__main__":
    main()
