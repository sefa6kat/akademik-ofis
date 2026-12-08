import json
import os
import re
import docx
from docx.shared import Inches
import pandas as pd
from src.config import PipelineConfig
from src.core.llm_client import UniversalLLMClient
from src.core.docx_utils import clean_editorial_artifacts, create_clean_docx


def _load_key_to_num(ref_map_xlsx: str) -> dict:
    if not os.path.isfile(ref_map_xlsx):
        return {}
    df = pd.read_excel(ref_map_xlsx)
    if df.empty or "Ref_Key" not in df.columns or "Order" not in df.columns:
        return {}
    mapping = {}
    for _, row in df.iterrows():
        k = str(row["Ref_Key"]).strip()
        try:
            order_num = int(row["Order"])
            if k and order_num > 0:
                mapping[k] = order_num
        except (ValueError, TypeError):
            continue
    return mapping


def run_module_11(cfg: PipelineConfig, llm: UniversalLLMClient):
    out_dir = cfg.module_dir(11)
    draft_path = os.path.join(cfg.module_dir(10), "Modul_10_Birlesik_Taslak.docx")
    if not os.path.isfile(draft_path):
        raise FileNotFoundError(f"Modul 10 Birlesik Taslak bulunamadi: {draft_path}")

    draft_doc = docx.Document(draft_path)

    # Atif anahtar haritasini yukle
    ref_map_xlsx = os.path.join(cfg.module_dir(9), "Modul_09_Atif_Dogrulama_Raporu.xlsx")
    key_to_num = _load_key_to_num(ref_map_xlsx)

    full_text = "\n\n".join([p.text.strip() for p in draft_doc.paragraphs if p.text and p.text.strip()])

    unmatched_refs = []

    def replace_ref(match):
        k = match.group(1)
        if k in key_to_num:
            return f"[{key_to_num[k]}]"
        if k not in unmatched_refs:
            unmatched_refs.append(k)
        return ""

    full_text = re.sub(r"\[(REF_[A-Za-z0-9_]+)\]", replace_ref, full_text)
    full_text = re.sub(r"\s+([.,;:])", r"\1", full_text)
    full_text = re.sub(r"\[\s*\]", "", full_text)

    # Abstract sentezi
    abstract = llm.generate_text(
        f"Dil: {cfg.language}. Tamamlanmis makale metnine dayanarak 220-250 kelimelik yapilandirilmis (tek paragraf) SCIE Abstract yaz. "
        "Hicbir marker, baslik etiketi veya uydurma sayi/atif ekleme.",
        full_text[:15000],
        temperature=0.2,
    )
    cleaned_abstract = clean_editorial_artifacts(abstract).strip()

    if "[ABSTRACT_WILL_BE_SYNTHESIZED_IN_MODULE_11]" in full_text:
        full_text = full_text.replace("[ABSTRACT_WILL_BE_SYNTHESIZED_IN_MODULE_11]", cleaned_abstract)
    elif cleaned_abstract:
        full_text = f"{cleaned_abstract}\n\n{full_text}"

    # Bolum bazli dil, gecis ve editoryal kalinti temizligi
    paragraphs = [
        clean_editorial_artifacts(p).strip()
        for p in full_text.split("\n\n")
        if clean_editorial_artifacts(p).strip()
    ]

    final_path = os.path.join(out_dir, "Modul_11_Final_Makale.docx")
    create_clean_docx("", paragraphs, final_path)

    # Modul 02 figurlerini ve altyazilarini final dokumana yeniden ekle
    fig_dir = os.path.join(cfg.module_dir(2), "Modul_02_Figurler")
    analysis_path = os.path.join(cfg.module_dir(2), "Modul_02_Analiz_Kilidi.json")
    fig_meta_by_file = {}
    if os.path.isfile(analysis_path):
        try:
            with open(analysis_path, "r", encoding="utf-8") as f:
                analysis_data = json.load(f)
            for item in analysis_data.get("figures", []) or []:
                if isinstance(item, dict) and item.get("file"):
                    fig_meta_by_file[str(item["file"])] = item
        except Exception:
            pass

    appended_figures = 0
    if os.path.isdir(fig_dir):
        img_files = [
            f for f in sorted(os.listdir(fig_dir))
            if f.lower().endswith((".png", ".jpg", ".jpeg", ".tiff", ".tif"))
        ]
        if img_files:
            final_doc = docx.Document(final_path)
            fig_heading = "Sekiller" if cfg.language == "Turkish" else "Figures"
            final_doc.add_heading(fig_heading, level=1)
            for idx, img_name in enumerate(img_files, start=1):
                img_path = os.path.join(fig_dir, img_name)
                if os.path.isfile(img_path):
                    final_doc.add_picture(img_path, width=Inches(6.0))
                    meta = fig_meta_by_file.get(img_name, {})
                    fig_id = str(meta.get("figure_id") or f"Figure {idx}")
                    caption = str(meta.get("caption") or img_name)
                    final_doc.add_paragraph(f"{fig_id}. {caption}")
                    appended_figures += 1
            final_doc.save(final_path)

    equation_blocks = len(re.findall(r"\$\$.*?\$\$", "\n".join(paragraphs), flags=re.DOTALL))
    qc_notes = [
        f"Hedef Dergi: {cfg.target_journal}",
        f"Yazim Dili: {cfg.language}",
        f"Toplam Paragraf: {len(paragraphs)}",
        f"Eslesen Kaynak Sayisi: {len(key_to_num)}",
        f"Eslesmeyen Referans Anahtari: {len(unmatched_refs)}",
        f"Eklenen Figur Sayisi: {appended_figures}",
        f"LaTeX Denklem Blogu Sayisi: {equation_blocks}",
        "Editoryal ve AI kalinti filtresi: UYGULANDI",
    ]
    create_clean_docx(
        "MODUL 11: NIHAI KALITE KONTROL RAPORU",
        qc_notes,
        os.path.join(out_dir, "Modul_11_Kalite_Kontrol_Raporu.docx"),
    )
    print(f"[OK] Modul 11 tamamlandi. Final makale kaydedildi: {final_path}")
