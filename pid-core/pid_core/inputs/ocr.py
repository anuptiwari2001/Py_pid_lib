"""OCR for raster drawings / scanned PDFs (optional: pytesseract or easyocr)."""
from __future__ import annotations

from ..geometry import TextItem


def ocr_image(path: str, engine: str = "pytesseract", min_conf: float = 40.0) -> list[TextItem]:
    """Return TextItems in image pixel units (y flipped so +y is up)."""
    if engine == "pytesseract":
        import pytesseract
        from PIL import Image
        img = Image.open(path)
        H = img.height
        d = pytesseract.image_to_data(img, output_type=pytesseract.Output.DICT)
        out = []
        for i, txt in enumerate(d["text"]):
            if txt.strip() and float(d["conf"][i]) >= min_conf:
                out.append(TextItem(txt.strip(), (d["left"][i], H - d["top"][i] - d["height"][i]),
                                    float(d["height"][i])))
        return out
    if engine == "easyocr":
        import easyocr
        from PIL import Image
        H = Image.open(path).height
        reader = easyocr.Reader(["en"], gpu=False)
        out = []
        for box, txt, conf in reader.readtext(path):
            if conf * 100 >= min_conf:
                xs, ys = [p[0] for p in box], [p[1] for p in box]
                out.append(TextItem(txt.strip(), (min(xs), H - max(ys)), max(ys) - min(ys)))
        return out
    raise ValueError(f"Unknown OCR engine {engine!r}")
