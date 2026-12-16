"""Fabrique les fichiers proposés par Indravo (PDF et ZIP). Rien n'est enregistré sur le serveur."""
import io
import re
import unicodedata
import zipfile
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, Preformatted, SimpleDocTemplate, Spacer, Table, TableStyle

REPLACEMENTS = {"\u2192": "->", "\u2190": "<-", "\u2264": "<=", "\u2265": ">=", "\u2260": "!=", "\u202f": " ", "\u2011": "-"}


def safe_name(name, default="fichier.txt"):
    """Chemin relatif sans « .. », pour ne jamais sortir de l'archive."""
    parts = []
    for part in str(name).replace("\\", "/").split("/"):
        part = "".join(c for c in part if c.isalnum() or c in " ._-()").strip()
        if part.strip("."):
            parts.append(part[:100])
    return "/".join(parts[-8:]) or default


def latin(text):
    """Les polices PDF de base ne couvrent que l'alphabet latin."""
    for old, new in REPLACEMENTS.items():
        text = text.replace(old, new)
    return unicodedata.normalize("NFC", text).encode("cp1252", "replace").decode("cp1252")


def inline(text):
    text = escape(latin(text))
    text = re.sub(r"`([^`]+)`", r'<font face="Courier">\1</font>', text)
    return re.sub(r"\*\*([^*<>]+)\*\*", r"<b>\1</b>", text)


def paragraph(text, style, **extra):
    try:
        return Paragraph(inline(text), style, **extra)
    except ValueError:  # balises mal imbriquées : texte brut
        return Paragraph(escape(latin(text)), style, **extra)


def story(markdown):
    styles = getSampleStyleSheet()
    body, code = styles["BodyText"], styles["Code"]
    lines, i, flow = markdown.split("\n"), 0, []
    while i < len(lines):
        line = lines[i]
        if line.startswith("```"):
            block = []
            i += 1
            while i < len(lines) and not lines[i].startswith("```"):
                block.append(lines[i])
                i += 1
            flow.append(Preformatted(latin("\n".join(block)), code, maxLineLength=80))
        elif line.startswith("|"):
            rows = []
            while i < len(lines) and lines[i].startswith("|"):
                if not re.fullmatch(r"[\s|:-]+", lines[i]):
                    rows.append([c.strip() for c in lines[i].strip().strip("|").split("|")])
                i += 1
            if rows:
                width = max(len(r) for r in rows)
                table = Table([[paragraph(c, body) for c in r + [""] * (width - len(r))] for r in rows],
                              colWidths=[470 / width] * width, repeatRows=1)
                table.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.5, colors.grey), ("VALIGN", (0, 0), (-1, -1), "TOP")]))
                flow += [table, Spacer(1, 8)]
            continue
        elif heading := re.match(r"(#{1,4}) (.*)", line):
            flow.append(paragraph(heading[2], styles[f"Heading{len(heading[1])}"]))
        elif bullet := re.match(r"\s*(?:[-*]|(\d+)\.) (.*)", line):
            flow.append(paragraph(bullet[2], body, bulletText=f"{bullet[1]}." if bullet[1] else "\u2022"))
        elif line.strip():
            flow.append(paragraph(line, body))
        else:
            flow.append(Spacer(1, 6))
        i += 1
    return flow or [Spacer(1, 1)]


def make_pdf(markdown, title="Indravo"):
    buffer = io.BytesIO()
    try:
        SimpleDocTemplate(buffer, title=latin(title), author="Indravo").build(story(markdown))
    except Exception:  # mise en page impossible (cellule géante, etc.) : version texte
        buffer = io.BytesIO()
        SimpleDocTemplate(buffer).build([Preformatted(latin(markdown), getSampleStyleSheet()["Code"], maxLineLength=80)])
    return buffer.getvalue()


def make_zip(files):
    buffer, seen = io.BytesIO(), set()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for item in files[:50]:
            name = safe_name(item["name"])
            while name in seen:
                name = "copie-" + name
            seen.add(name)
            content = str(item["content"])
            archive.writestr(name, make_pdf(content) if name.lower().endswith(".pdf") else content)
    return buffer.getvalue()
