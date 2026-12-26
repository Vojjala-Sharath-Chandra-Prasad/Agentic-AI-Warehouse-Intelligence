"""Zero-dependency valid PDF 1.4 generator for platform analytical reports."""


def _escape_pdf_text(text: str) -> str:
    normalized = (
        text.replace("\u20b9", "Rs. ")
        .replace("\u2014", "-")
        .replace("\u2013", "-")
        .replace("\u00b2", "2")
    )
    ascii_safe = normalized.encode("latin-1", "replace").decode("latin-1")
    return ascii_safe.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def build_pdf_report(
    *,
    title: str,
    meta_lines: list[str],
    columns: list[str],
    rows: list[list[str]],
    notes: list[str] | None = None,
) -> bytes:
    """Render structured report rows cleanly to multi-page valid PDF 1.4 bytes."""
    lines: list[tuple[str, bool]] = [(title, True), ("", False)]
    for m in meta_lines:
        lines.append((m, False))
    lines.append(("", False))
    lines.append((" | ".join(columns), True))
    lines.append(("-" * 92, False))

    if rows:
        for row in rows[:200]:
            formatted = " | ".join(str(cell)[:28] for cell in row)
            lines.append((formatted, False))
    else:
        lines.append(("No records available for the selected report scope.", False))

    if notes:
        lines.append(("", False))
        lines.append(("Notes & Data Limitations:", True))
        for n in notes:
            lines.append((f"- {n}"[:110], False))

    # Paginate cleanly at 46 lines per US Letter page
    page_size = 46
    pages_lines = [lines[i : i + page_size] for i in range(0, max(1, len(lines)), page_size)]

    objects: list[bytes] = []

    def add_obj(content: bytes) -> int:
        objects.append(content)
        return len(objects)

    # 1: Catalog, 2: Pages placeholder, 3: Regular Font, 4: Bold Font
    add_obj(b"<< /Type /Catalog /Pages 2 0 R >>")
    add_obj(b"")  # Placeholder updated after page creation
    add_obj(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    add_obj(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>")

    page_ids: list[int] = []
    for pg in pages_lines:
        cmds = ["BT", "/F2 12 Tf", "42 750 Td", "14 TL"]
        for text, bold in pg:
            font = "/F2 10 Tf" if bold else "/F1 9 Tf"
            cmds.append(font)
            cmds.append(f"({_escape_pdf_text(text)}) Tj T*")
        cmds.append("ET")
        stream_data = "\n".join(cmds).encode("latin-1", "replace")
        content_id = add_obj(
            f"<< /Length {len(stream_data)} >>\nstream\n".encode("ascii")
            + stream_data
            + b"\nendstream"
        )
        page_id = add_obj(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            f"/Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> "
            f"/Contents {content_id} 0 R >>".encode("ascii")
        )
        page_ids.append(page_id)

    kids = " ".join(f"{pid} 0 R" for pid in page_ids)
    objects[1] = f"<< /Type /Pages /Kids [{kids}] /Count {len(page_ids)} >>".encode("ascii")

    out = bytearray(b"%PDF-1.4\n")
    offsets: list[int] = [0]
    for idx, obj_body in enumerate(objects, start=1):
        offsets.append(len(out))
        out.extend(f"{idx} 0 obj\n".encode("ascii"))
        out.extend(obj_body)
        out.extend(b"\nendobj\n")

    xref_pos = len(out)
    out.extend(f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode("ascii"))
    for off in offsets[1:]:
        out.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    out.extend(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode(
            "ascii"
        )
    )
    return bytes(out)
