import json
import os
from typing import Any

import docx
from docx.document import Document as DocxDocument
from docx.shared import Inches
from docx.text.paragraph import Paragraph

from src.config import PipelineConfig


def _load_json_safe(path: str, label: str, default: Any) -> Any:
    if not os.path.isfile(path):
        if label == "Modul 03 Blueprint":
            raise FileNotFoundError(f"{label} bulunamadi: {path}")
        return default
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    return data if data is not None else default


def _resolve_article_title(blueprint: dict) -> str:
    candidates = blueprint.get("title_candidates")
    if isinstance(candidates, list) and candidates:
        first = str(candidates[0]).strip()
        if first:
            return first
    elif isinstance(candidates, str) and candidates.strip():
        return candidates.strip()
    aim = str(blueprint.get("research_aim") or "").strip()
    return aim[:180] if aim else "Research Article"


def _copy_paragraph_safe(master: DocxDocument, p: Paragraph, is_first_non_empty: bool) -> None:
    text = p.text.strip()
    if not text:
        return

    style_name = p.style.name if p.style and p.style.name else "Normal"
    if is_first_non_empty and style_name == "Normal":
        style_name = "Heading 1"

    new_p = master.add_paragraph(text)
    if style_name in master.styles:
        try:
            new_p.style = master.styles[style_name]
        except Exception:
            pass


def run_module_10(cfg: PipelineConfig):
    out_dir = cfg.module_dir(10)
    os.makedirs(out_dir, exist_ok=True)

    blueprint = _load_json_safe(
        os.path.join(cfg.module_dir(3), "Modul_03_Blueprint.json"),
        "Modul 03 Blueprint",
        {},
    )
    analysis = _load_json_safe(
        os.path.join(cfg.module_dir(2), "Modul_02_Analiz_Kilidi.json"),
        "Modul 02 Analiz Kilidi",
        {},
    )

    master: DocxDocument = docx.Document()
    title = _resolve_article_title(blueprint)
    master.add_heading(title, level=0)

    abstract_heading = "Ozet" if cfg.language == "Turkish" else "Abstract"
    master.add_heading(abstract_heading, level=1)
    master.add_paragraph("[ABSTRACT_WILL_BE_SYNTHESIZED_IN_MODULE_11]")

    section_files = [
        (5, "Modul_05_Introduction.docx"),
        (4, "Modul_04_Materials_Methods.docx"),
        (6, "Modul_06_Results_Discussion.docx"),
        (7, "Modul_07_Conclusion.docx"),
        (8, "Modul_08_Limitations_Future.docx"),
        (9, "Modul_09_References.docx"),
    ]

    for mod_idx, fname in section_files:
        fpath = os.path.join(cfg.module_dir(mod_idx), fname)
        if os.path.isfile(fpath):
            sub_doc: DocxDocument = docx.Document(fpath)
            seen_first = False
            for p in sub_doc.paragraphs:
                if p.text and p.text.strip():
                    _copy_paragraph_safe(master, p, is_first_non_empty=not seen_first)
                    seen_first = True

    # Figurleri ve altyazilarini ekle
    fig_dir = os.path.join(cfg.module_dir(2), "Modul_02_Figurler")
    if os.path.isdir(fig_dir):
        fig_meta_by_file = {}
        for item in analysis.get("figures", []) or []:
            if isinstance(item, dict) and item.get("file"):
                fig_meta_by_file[str(item["file"])] = item

        img_files = [
            f for f in sorted(os.listdir(fig_dir))
            if f.lower().endswith((".png", ".jpg", ".jpeg", ".tiff", ".tif"))
        ]
        if img_files:
            fig_section_title = "Sekiller" if cfg.language == "Turkish" else "Figures"
            master.add_heading(fig_section_title, level=1)
            for idx, img_name in enumerate(img_files, start=1):
                img_path = os.path.join(fig_dir, img_name)
                if os.path.isfile(img_path):
                    master.add_picture(img_path, width=Inches(6.0))
                    meta = fig_meta_by_file.get(img_name, {})
                    fig_id = str(meta.get("figure_id") or f"Figure {idx}")
                    caption = str(meta.get("caption") or img_name)
                    cap_p = master.add_paragraph(f"{fig_id}. {caption}")
                    if "Caption" in master.styles:
                        try:
                            cap_p.style = master.styles["Caption"]
                        except Exception:
                            pass

    out_path = os.path.join(out_dir, "Modul_10_Birlesik_Taslak.docx")
    master.save(out_path)
    print(f"[OK] Modul 10 tamamlandi. Birlesik taslak kaydedildi: {out_path}")
