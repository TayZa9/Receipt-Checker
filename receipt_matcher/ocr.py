from __future__ import annotations

from pathlib import Path

try:
    import cv2
except ImportError as exc:  # pragma: no cover - dependency guard
    raise SystemExit(
        "Missing dependency: opencv-python. Install it with `pip install opencv-python`."
    ) from exc

try:
    import pytesseract
except ImportError as exc:  # pragma: no cover - dependency guard
    raise SystemExit(
        "Missing dependency: pytesseract. Install it with `pip install pytesseract`."
    ) from exc


def set_tesseract_command(tesseract_cmd: str | None) -> None:
    if tesseract_cmd:
        pytesseract.pytesseract.tesseract_cmd = tesseract_cmd


def ensure_tesseract_available() -> None:
    try:
        pytesseract.get_tesseract_version()
    except Exception as exc:  # pragma: no cover - depends on system package
        raise SystemExit(
            "Tesseract OCR binary was not found. Install `tesseract-ocr` or pass --tesseract-cmd."
        ) from exc


def extract_text(image_path: str | Path) -> str:
    image = cv2.imread(str(image_path))
    if image is None:
        raise ValueError(f"Unable to read image: {image_path}")

    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    scale_factor = 2.0 if max(gray.shape[:2]) < 1800 else 1.25
    gray = cv2.resize(gray, None, fx=scale_factor, fy=scale_factor, interpolation=cv2.INTER_CUBIC)
    denoised = cv2.fastNlMeansDenoising(gray, None, 15, 7, 21)
    otsu = cv2.threshold(denoised, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)[1]
    adaptive = cv2.adaptiveThreshold(
        denoised,
        255,
        cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
        cv2.THRESH_BINARY,
        31,
        11,
    )

    extracted: list[str] = []
    for variant in (denoised, otsu, adaptive):
        text = pytesseract.image_to_string(variant, config="--oem 3 --psm 6")
        cleaned = text.strip()
        if cleaned:
            extracted.append(cleaned)

    return "\n".join(extracted)
