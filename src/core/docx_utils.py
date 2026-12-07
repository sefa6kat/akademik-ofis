import re
import docx
from docx.shared import Pt, Inches, RGBColor
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls

FORBIDDEN_AI_PATTERNS = [
    r"(?i)^here is .*?:\s*",
    r"(?i)^sure, .*?:\s*",
    r"(?i)in conclusion, it is worth noting that\s*",
    r"\[TODO.*?\]",
    r"\*\*(.*?)\*\*",
]

def clean_editorial_artifacts(text: str) -> str:
    """Editoryal kalintilari, gizli markerlari ve AI sablon cumlelerini temizler."""
    cleaned = text
    for pat in FORBIDDEN_AI_PATTERNS:
        if pat == r"\*\*(.*?)\*\*":
            cleaned = re.sub(pat, r"\1", cleaned)
        else:
            cleaned = re.sub(pat, "", cleaned, flags=re.MULTILINE)
    cleaned = re.sub(r" {2,}", " ", cleaned)
    return cleaned.strip()

def add_latex_as_omml_placeholder_or_math(paragraph, latex_expr: str):
    """
    LaTeX ifadesini Word icinde bozulmayacak OMML yapisina veya standart denklem kutusuna donusturur.
    Tam XSLT donusumu (MML2OMML.XSL) mevcutsa yerel OMML XML enjekte eder.
    """
    omml_xml = f"""
    <m:oMath xmlns:m="http://schemas.openxmlformats.org/officeDocument/2006/math">
      <m:r>
        <m:t>{latex_expr}</m:t>
      </m:r>
    </m:oMath>
    """
    paragraph._p.append(parse_xml(omml_xml))

def create_clean_docx(title: str, body_paragraphs: list, output_path: str):
    doc = docx.Document()
    style = doc.styles["Normal"]
    style.font.name = "Times New Roman"
    style.font.size = Pt(12)
    style.paragraph_format.line_spacing = 1.5

    if title:
        h = doc.add_heading(title, level=1)
        h.runs[0].font.color.rgb = RGBColor(0, 0, 0)

    for para in body_paragraphs:
        clean_p = clean_editorial_artifacts(para)
        if not clean_p:
            continue
        p = doc.add_paragraph()
        # Denklem bloklarini ($$ ... $$) yakala ve OMML olarak ekle
        parts = re.split(r"(\$\$.*?\$\$)", clean_p)
        for part in parts:
            if part.startswith("$$") and part.endswith("$$"):
                expr = part[2:-2].strip()
                add_latex_as_omml_placeholder_or_math(p, expr)
            else:
                p.add_run(part)

    doc.save(output_path)
