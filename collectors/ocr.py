"""OCR for scanned anchor PDFs using the OCR engine built into Windows 10/11
(via the winocr package) - no extra software to install. Pages are rendered
with pypdfium2. OCR output is less reliable than real PDF text, so rows are
only kept if they pass the shares x price = amount check (see anchor_reports)."""
import asyncio
import io


def available() -> bool:
    try:
        import pypdfium2  # noqa: F401
        import winocr  # noqa: F401
        return True
    except ImportError:
        return False


def _ocr_lines(result) -> str:
    # Rebuild lines from word boxes: winocr's own lines can split a table row.
    words = []
    for line in result.lines:
        for w in line.words:
            r = w.bounding_rect
            words.append((r.y + r.height / 2, r.x, r.height, w.text))
    words.sort()
    rows, cur, cur_y, cur_h = [], [], None, None
    for y, x, h, t in words:
        if cur and abs(y - cur_y) > 0.6 * cur_h:
            rows.append(" ".join(t for _, t in sorted(cur)))
            cur = []
        if not cur:
            cur_y, cur_h = y, h
        cur.append((x, t))
    if cur:
        rows.append(" ".join(t for _, t in sorted(cur)))
    return "\n".join(rows)


def pdf_ocr_text(data: bytes, scale: float = 3.0, lang: str = "en-US") -> str:
    import pypdfium2 as pdfium
    import winocr

    pdf = pdfium.PdfDocument(io.BytesIO(data))
    out = []

    async def run(img):
        return await winocr.recognize_pil(img, lang)

    for i in range(len(pdf)):
        img = pdf[i].render(scale=scale).to_pil().convert("RGB")
        res = asyncio.run(run(img))
        out.append(_ocr_lines(res))
    return "\n".join(out)
