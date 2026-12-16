"""Extrait le texte des fichiers joints. Rien n'est écrit sur le disque."""
import io
import re
import zipfile
from xml.etree import ElementTree

from pypdf import PdfReader

PART_LIMIT = 8_000_000  # taille décompressée maximale lue dans une archive
SKIP = re.compile(r"(^|/)(node_modules|\.git|__pycache__|\.venv|venv|dist|build|__MACOSX)/")


def decode(data):
    """Texte brut, ou ValueError si le fichier est binaire."""
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return data.decode("utf-16", "replace")
    if b"\x00" in data[:4096]:
        raise ValueError("binaire")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp1252", "replace")


def part(archive, name):
    with archive.open(name) as handle:
        data = handle.read(PART_LIMIT + 1)
    if len(data) > PART_LIMIT:
        raise ValueError("trop volumineux")
    return data


def xml_texts(data, paragraph="p", text="t"):
    """Une ligne par paragraphe (formats Office)."""
    lines = []
    for node in ElementTree.fromstring(data).iter():
        if node.tag.split("}")[-1] == paragraph:
            line = "".join(x.text or "" for x in node.iter() if x.tag.split("}")[-1] == text)
            if line:
                lines.append(line)
    return "\n".join(lines)


def natural(name):
    return [int(x) if x.isdigit() else x for x in re.split(r"(\d+)", name)]


def xlsx(archive):
    names = archive.namelist()
    shared = []
    if "xl/sharedStrings.xml" in names:
        for item in ElementTree.fromstring(part(archive, "xl/sharedStrings.xml")):
            shared.append("".join(x.text or "" for x in item.iter() if x.tag.endswith("}t")))
    out, total = [], 0
    for sheet in sorted((n for n in names if re.fullmatch(r"xl/worksheets/[^/]+\.xml", n)), key=natural):
        out.append(f"--- {sheet.split('/')[-1][:-4]} ---")
        for row in ElementTree.fromstring(part(archive, sheet)).iter():
            if not row.tag.endswith("}row"):
                continue
            cells = []
            for cell in row:
                kind = cell.get("t")
                value = "".join(x.text or "" for x in cell.iter() if x.tag.split("}")[-1] in ("v", "t"))
                if kind == "s" and value.isdigit() and int(value) < len(shared):
                    value = shared[int(value)]
                cells.append(f"{cell.get('r', '')}={value}" if value else "")
            line = " | ".join(filter(None, cells))
            if line:
                out.append(line)
                total += len(line)
            if total > 200_000:
                return "\n".join(out)
    return "\n".join(out)


def pdf(data):
    pages, total = [], 0
    for number, page in enumerate(PdfReader(io.BytesIO(data)).pages[:200], 1):
        text = (page.extract_text() or "").strip()
        if text:
            pages.append(f"--- page {number} ---\n{text}")
            total += len(text)
        if total > 200_000:
            break
    if not pages:
        return "(PDF sans texte, probablement scanné : envoyez des captures des pages en images.)"
    return "\n".join(pages)


def archive_text(archive, limit):
    files = [i for i in archive.infolist() if not i.is_dir() and not SKIP.search(i.filename)]
    out = ["Contenu de l'archive :"] + [f"- {i.filename} ({i.file_size} octets)" for i in files[:200]]
    total = sum(map(len, out))
    for info in files[:200]:
        if total >= limit:
            break
        if info.filename.lower().endswith((".zip", ".png", ".jpg", ".jpeg", ".gif", ".webp", ".mp3", ".mp4")):
            continue
        try:
            text = extract(info.filename, part(archive, info.filename), limit - total)
        except Exception:  # binaire, chiffré ou abîmé : seul le nom reste
            continue
        out.append(f"\n=== {info.filename} ===\n{text}")
        total += len(text)
    return "\n".join(out)


def extract(name, data, limit):
    extension = name.lower().rsplit(".", 1)[-1]
    if extension == "pdf":
        return pdf(data)
    if extension in ("zip", "docx", "xlsx", "pptx", "odt", "ods", "odp", "jar", "apk", "epub"):
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            if extension == "docx":
                return xml_texts(part(archive, "word/document.xml"))
            if extension == "xlsx":
                return xlsx(archive)
            if extension == "pptx":
                slides = sorted((n for n in archive.namelist() if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)), key=natural)
                return "\n".join(f"--- diapo {i} ---\n{xml_texts(part(archive, n))}" for i, n in enumerate(slides[:200], 1))
            if extension in ("odt", "ods", "odp"):
                root = ElementTree.fromstring(part(archive, "content.xml"))
                return "\n".join(filter(None, ("".join(n.itertext()) for n in root.iter() if n.tag.split("}")[-1] in ("p", "h"))))
            return archive_text(archive, limit)
    return decode(data)


def read_file(name, data, limit):
    """Retourne au plus « limit » caractères (+1 pour signaler la coupure)."""
    try:
        return extract(name, data, limit)[:limit + 1]
    except Exception as error:
        raise ValueError(str(error)) from None
