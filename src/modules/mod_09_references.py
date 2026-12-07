import json
import os
import re
import docx
import pandas as pd
from src.config import PipelineConfig
from src.core.docx_utils import create_clean_docx

def format_citation_entry(ref: dict, style: str, idx: int) -> str:
    authors = ", ".join(ref.get("authors", [])[:6])
    if len(ref.get("authors", [])) > 6:
        authors += " et al."
    year = ref.get("year", "n.d.")
    title = ref.get("title", "")
    journal = ref.get("journal", "")
    doi = ref.get("doi", "")
    if style == "elsevier_numbered":
        return f"[{idx}] {authors} ({year}). {title}. {journal}. https://doi.org/{doi}"
    return f"{authors} ({year}). {title}. {journal}. https://doi.org/{doi}"

def run_module_09(cfg: PipelineConfig):
    out_dir = cfg.module_dir(9)
    with open(os.path.join(cfg.module_dir(6), "Modul_06_Ref_Havuzu.json"), "r", encoding="utf-8") as f:
        ref_pool = json.load(f)

    # Tum uretilen bolumlerde gecen [REF_XXX] anahtarlarini sirayla topla
    used_keys = []
    for mod_idx, fname in [(5, "Modul_05_Introduction.docx"), (4, "Modul_04_Materials_Methods.docx"),
                           (6, "Modul_06_Results_Discussion.docx"), (8, "Modul_08_Limitations_Future.docx")]:
        fpath = os.path.join(cfg.module_dir(mod_idx), fname)
        if os.path.exists(fpath):
            d = docx.Document(fpath)
            full_t = "\n".join([p.text for p in d.paragraphs])
            for k in re.findall(r"\[(REF_\d+)\]", full_t):
                if k not in used_keys and k in ref_pool:
                    used_keys.append(k)

    ref_lines = []
    audit_rows = []
    for idx, k in enumerate(used_keys, start=1):
        entry = ref_pool[k]
        formatted = format_citation_entry(entry, cfg.citation_style, idx)
        ref_lines.append(formatted)
        audit_rows.append({"Ref_Key": k, "Order": idx, "DOI": entry["doi"], "Year": entry["year"], "Title": entry["title"]})

    create_clean_docx("References", ref_lines, os.path.join(out_dir, "Modul_09_References.docx"))
    pd.DataFrame(audit_rows).to_excel(os.path.join(out_dir, "Modul_09_Atif_Dogrulama_Raporu.xlsx"), index=False)
    print(f"[OK] Modul 09 tamamlandi. {len(ref_lines)} DOI dogrulanmis kaynak listelendi.")
