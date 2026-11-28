import hashlib
import importlib.util
import re
import shutil
import subprocess
from io import BytesIO
from pypdf import PdfReader


def get_ocr_status() -> dict:
    """Return an honest readiness check for the local French/English OCR stack."""
    packages_available = (
        importlib.util.find_spec("pypdfium2") is not None
        and importlib.util.find_spec("pytesseract") is not None
    )
    tesseract_path = shutil.which("tesseract")
    languages: list[str] = []
    version_available = False

    if tesseract_path:
        try:
            result = subprocess.run(
                [tesseract_path, "--list-langs"],
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            )
            output = "\n".join(part for part in (result.stdout, result.stderr) if part)
            version_available = result.returncode == 0
            for line in output.splitlines():
                candidate = line.strip()
                if re.fullmatch(r"[A-Za-z0-9_]+", candidate):
                    languages.append(candidate)
        except (OSError, subprocess.TimeoutExpired):
            version_available = False

    installed_languages = sorted(set(languages))
    required_languages = {"fra", "eng"}
    languages_ready = required_languages.issubset(installed_languages)
    return {
        "available": bool(packages_available and tesseract_path and version_available and languages_ready),
        "python_packages_available": bool(packages_available),
        "tesseract_available": bool(tesseract_path and version_available),
        "languages": installed_languages,
        "required_languages": sorted(required_languages),
        "languages_available": languages_ready,
    }


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _ocr_pages(data: bytes, page_numbers: set[int]) -> dict[int, str]:
    """OCR selected 1-based pages when optional local OCR tools are installed."""
    try:
        import pypdfium2 as pdfium
        import pytesseract
    except ImportError as exc:
        raise ValueError(
            "Ce PDF contient des pages scannées. Installe pypdfium2, pytesseract "
            "et le moteur système Tesseract (langues fra et eng) pour activer l'OCR."
        ) from exc

    extracted: dict[int, str] = {}
    document = pdfium.PdfDocument(data)
    try:
        for page_number in sorted(page_numbers):
            page = document[page_number - 1]
            bitmap = page.render(scale=2.0)
            image = bitmap.to_pil()
            try:
                text = pytesseract.image_to_string(image, lang="fra+eng")
            except Exception as exc:
                raise ValueError(
                    "Le moteur Tesseract n'est pas opérationnel ou les langues fra+eng "
                    f"ne sont pas installées : {exc}"
                ) from exc
            extracted[page_number] = text or ""
            image.close()
            page.close()
    finally:
        document.close()
    return extracted


def extract_pdf_pages(data: bytes) -> list[tuple[int, str]]:
    try:
        reader = PdfReader(BytesIO(data), strict=False)
    except Exception as exc:
        raise ValueError(f"PDF illisible : {exc}") from exc

    pages: list[tuple[int, str]] = []
    empty_pages: set[int] = set()
    for page_number, page in enumerate(reader.pages, start=1):
        text = (page.extract_text() or "").replace("\x00", " ")
        text = re.sub(r"[ \t]+", " ", text)
        text = re.sub(r"\n{3,}", "\n\n", text).strip()
        if text:
            pages.append((page_number, text))
        else:
            empty_pages.add(page_number)

    if empty_pages:
        ocr_text = _ocr_pages(data, empty_pages)
        for page_number, text in ocr_text.items():
            text = (text or "").replace("\x00", " ")
            text = re.sub(r"[ \t]+", " ", text)
            text = re.sub(r"\n{3,}", "\n\n", text).strip()
            if text:
                pages.append((page_number, text))

    pages.sort(key=lambda item: item[0])
    if not pages:
        raise ValueError("Aucun texte extractible après OCR. Vérifie la qualité du scan et la langue du document.")
    return pages


def chunk_page(text: str, chunk_size: int = 1200, overlap: int = 180) -> list[str]:
    if chunk_size < 100 or overlap < 0 or overlap >= chunk_size:
        raise ValueError("Paramètres de découpage invalides : overlap doit être inférieur à chunk_size.")
    text = re.sub(r"\s+", " ", text).strip()
    if not text:
        return []
    chunks: list[str] = []
    start = 0
    while start < len(text):
        end = min(start + chunk_size, len(text))
        if end < len(text):
            boundary = max(text.rfind(". ", start, end), text.rfind("; ", start, end), text.rfind(" ", start, end))
            if boundary > start + chunk_size // 2:
                end = boundary + 1
        value = text[start:end].strip()
        if value:
            chunks.append(value)
        if end >= len(text):
            break
        start = max(end - overlap, start + 1)
    return chunks


def make_chunks(pages: list[tuple[int, str]]) -> list[dict]:
    result = []
    for page_number, text in pages:
        for index, chunk in enumerate(chunk_page(text)):
            result.append({"page_number": page_number, "chunk_index": index, "content": chunk})
    return result
