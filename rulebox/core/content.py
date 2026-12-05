"""Look inside files: text of PDF/TXT/DOCX and photo EXIF metadata. 100% offline."""
from __future__ import annotations

import codecs
import logging
import re
import threading
import zipfile
from collections import OrderedDict
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

log = logging.getLogger(__name__)

TEXT_EXTENSIONS = {
    ".txt", ".md", ".csv", ".log", ".json", ".xml", ".html", ".htm", ".rtf", ".ini", ".yaml", ".yml",
    ".py", ".js", ".ts", ".java", ".c", ".cpp", ".cs", ".go", ".rs", ".sql", ".sh", ".tex",
}
EXIF_EXTENSIONS = {".jpg", ".jpeg", ".tif", ".tiff", ".heic", ".heif", ".png", ".webp"}
MAX_TEXT_CHARS = 200_000
MAX_PDF_PAGES = 30
MAX_READ_BYTES = 2 * 1024 * 1024
MAX_PDF_BYTES = 60 * 1024 * 1024
MAX_XML_BYTES = 8 * 1024 * 1024

_EXIF_IFD = 0x8769
_TAG_MAKE, _TAG_MODEL, _TAG_DATETIME = 0x010F, 0x0110, 0x0132
_TAG_DATETIME_ORIGINAL = 0x9003


@dataclass
class PhotoInfo:
    camera: str = ""            # "Apple iPhone 15 Pro"
    taken: datetime | None = None


class _Cache:
    """Tiny LRU keyed by (path, size, mtime) so a file is parsed at most once per version."""

    def __init__(self, size: int = 256):
        self._data: OrderedDict = OrderedDict()
        self._size = size
        self._lock = threading.Lock()

    def get_or(self, path: Path, compute):
        try:
            st = path.stat()
        except OSError:
            return compute()
        key = (str(path), st.st_size, st.st_mtime_ns)
        with self._lock:
            if key in self._data:
                self._data.move_to_end(key)
                return self._data[key]
        value = compute()
        with self._lock:
            self._data[key] = value
            while len(self._data) > self._size:
                self._data.popitem(last=False)
        return value


_text_cache = _Cache()
_photo_cache = _Cache()


# --------------------------------------------------------------------------- #
# Text
# --------------------------------------------------------------------------- #
def extract_text(path: Path) -> str:
    """Searchable text of a PDF, DOCX/ODT or plain-text file ('' if unsupported or unreadable)."""
    return _text_cache.get_or(path, lambda: _extract_text(path))


def _extract_text(path: Path) -> str:
    suffix = path.suffix.lower()
    try:
        if suffix == ".pdf":
            return _pdf_text(path)
        if suffix in (".docx", ".docm"):
            return _office_xml_text(path, "word/document.xml")
        if suffix == ".odt":
            return _office_xml_text(path, "content.xml")
        if suffix in TEXT_EXTENSIONS:
            with open(path, "rb") as f:
                raw = f.read(MAX_READ_BYTES)
            return _decode_text(raw)[:MAX_TEXT_CHARS]
    except Exception:
        log.info("Couldn't read the content of %s", path.name, exc_info=True)
    return ""


def _decode_text(raw: bytes) -> str:
    if raw.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return raw.decode("utf-16", errors="ignore")
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        # The read limit may cut the last character in half: that is still UTF-8.
        if exc.start >= len(raw) - 3:
            return raw[:exc.start].decode("utf-8")
    return raw.decode("cp1252", errors="replace")


def _pdf_text(path: Path) -> str:
    from pypdf import PdfReader

    if path.stat().st_size > MAX_PDF_BYTES:
        return ""

    logging.getLogger("pypdf").setLevel(logging.ERROR)
    reader = PdfReader(str(path))
    if reader.is_encrypted:
        try:
            reader.decrypt("")
        except Exception:
            return ""
    chunks, total = [], 0
    for page in reader.pages[:MAX_PDF_PAGES]:
        text = page.extract_text() or ""
        chunks.append(text)
        total += len(text)
        if total >= MAX_TEXT_CHARS:
            break
    return "\n".join(chunks)[:MAX_TEXT_CHARS]


def _office_xml_text(path: Path, member: str) -> str:
    with zipfile.ZipFile(path) as zf:
        with zf.open(member) as f:  # bounded read: a zip bomb can't exhaust memory
            xml = f.read(MAX_XML_BYTES).decode("utf-8", errors="ignore")
    xml = re.sub(r"</w:p>|</text:p>|<w:br/>|<w:tab/>", "\n", xml)
    text = re.sub(r"<[^>]+>", "", xml)
    for entity, char in (("&amp;", "&"), ("&lt;", "<"), ("&gt;", ">"), ("&quot;", '"'), ("&apos;", "'")):
        text = text.replace(entity, char)
    return text[:MAX_TEXT_CHARS]


# --------------------------------------------------------------------------- #
# Photos
# --------------------------------------------------------------------------- #
def photo_info(path: Path) -> PhotoInfo:
    if path.suffix.lower() not in EXIF_EXTENSIONS:
        return PhotoInfo()
    return _photo_cache.get_or(path, lambda: _photo_info(path))


def _parse_exif_date(value) -> datetime | None:
    if not value:
        return None
    text = str(value).strip().replace("\x00", "")
    for fmt in ("%Y:%m:%d %H:%M:%S", "%Y-%m-%d %H:%M:%S", "%Y:%m:%d"):
        try:
            return datetime.strptime(text[:19], fmt)
        except ValueError:
            continue
    return None


def _photo_info(path: Path) -> PhotoInfo:
    try:
        from PIL import Image

        with Image.open(path) as img:
            exif = img.getexif()
            make = str(exif.get(_TAG_MAKE, "") or "").strip("\x00 ")
            model = str(exif.get(_TAG_MODEL, "") or "").strip("\x00 ")
            sub = exif.get_ifd(_EXIF_IFD) if exif else {}
            taken = _parse_exif_date(sub.get(_TAG_DATETIME_ORIGINAL)) or _parse_exif_date(exif.get(_TAG_DATETIME))
    except Exception:
        log.info("No EXIF data in %s", path.name, exc_info=True)
        return PhotoInfo()
    camera = model if make and model.lower().startswith(make.lower().split()[0]) else f"{make} {model}".strip()
    return PhotoInfo(camera=camera, taken=taken)
