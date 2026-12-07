import json
import os
import docx
from docx.shared import Inches
from src.config import PipelineConfig

def run_module_10(cfg: PipelineConfig):
    out_dir = cfg.module_dir(10)
    with open(os.path.join(cfg.module_dir(3), "Modul_03_Blueprint.json"), "r", encoding="utf-8") as f:
        blueprint = json.load(f)

    master = docx.Document()
    title = (blueprint.get("title_candidates") or ["Research Article"])[0]
    master.add_heading(title, level=0)
    master.add_heading("Abstract", level=1)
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
        if os.path.exists(fpath):
            sub_doc = docx.Document(fpath)
            for p in sub_doc.paragraphs:
                if p.text.strip():
                    new_p = master.add_paragraph(p.text)
                    new_p.style = p.style.name if p.style.name in master.styles else "Normal"

    # Figurleri ekle
    fig_dir = os.path.join(cfg.module_dir(2), "Modul_02_Figurler")
    if os.path.exists(fig_dir):
        for img_name in sorted(os.listdir(fig_dir)):
            if img_name.lower().endswith((".png", ".jpg", ".tiff")):
                master.add_picture(os.path.join(fig_dir, img_name), width=Inches(6.0))

    master.save(os.path.join(out_dir, "Modul_10_Birlesik_Taslak.docx"))
    print("[OK] Modul 10 tamamlandi.")
