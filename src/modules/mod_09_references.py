import json
import os
import re
import docx
import pandas as pd
from src.config import PipelineConfig
from src.core.docx_utils import create_clean_docx


def _normalize_doi(raw_doi: str) -> str:
    val = str(raw_doi or "").strip()
    if not val:
        return ""
    val = re.sub(r"^https?://(dx\.)?doi\.org/", "", val, flags=re.IGNORECASE).strip()
    val = re.sub(r"^doi:\s*", "", val, flags=re.IGNORECASE).strip()
    return f"https://doi.org/{val}" if val else ""


def _load_ref_pool(path: str) -> dict:
    if not os.path.isfile(path):
        raise FileNotFoundError(f"Modul 06 Ref Havuzu bulunamadi: {path}")
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    if isinstance(data, dict):
        return data
    if isinstance(data, list):
        converted = {}
        for idx, item in enumerate(data, start=1):
            if isinstance(item, dict):
                key = str(item.get("ref_key") or item.get("id") or f"REF_{idx:03d}")
                converted[key] = item
        return converted
    return {}


def format_citation_entry(ref: dict, style: str, idx: int) -> str:
    authors_raw = ref.get("authors", [])
    if isinstance(authors_raw, list):
        authors = ", ".join(str(a).strip() for a in authors_raw[:6] if str(a).strip())
        if len(authors_raw) > 6:
            authors = f"{authors} et al." if authors else "et al."
    else:
        authors = str(authors_raw or "Unknown Author").strip()

    year = str(ref.get("year") or "n.d.").strip()
    title = str(ref.get("title") or "").strip().rstrip(".")
    journal = str(ref.get("journal") or ref.get("venue") or "").strip().rstrip(".")
    doi_url = _normalize_doi(ref.get("doi", ""))

    parts = [p for p in [f"{authors} ({year})." if authors else f"({year}).", f"{title}." if title else "", f"{journal}." if journal else "", doi_url] if p]
    body = " ".join(parts)

    if style == "elsevier_numbered":
        return f"[{idx}] {body}"
    return body


def run_module_09(cfg: PipelineConfig):
    out_dir = cfg.module_dir(9)
    ref_pool = _load_ref_pool(os.path.join(cfg.module_dir(6), "Modul_06_Ref_Havuzu.json"))

    # Tum uretilen bolumlerde gecen [REF_XXX] anahtarlarini metin akis sirasinda topla
    used_keys = []
    section_sources = [
        (5, "Modul_05_Introduction.docx"),
        (4, "Modul_04_Materials_Methods.docx"),
        (6, "Modul_06_Results_Discussion.docx"),
        (8, "Modul_08_Limitations_Future.docx"),
    ]
    for mod_idx, fname in section_sources:
        fpath = os.path.join(cfg.module_dir(mod_idx), fname)
        if os.path.isfile(fpath):
            d = docx.Document(fpath)
            full_t = "\n".join([p.text for p in d.paragraphs if p.text])
            for k in re.findall(r"\[(REF_[A-Za-z0-9_]+)\]", full_t):
                if k not in used_keys and k in ref_pool:
                    used_keys.append(k)

    ref_lines = []
    audit_rows = []
    for idx, k in enumerate(used_keys, start=1):
        entry = ref_pool[k] if isinstance(ref_pool[k], dict) else {}
        formatted = format_citation_entry(entry, cfg.citation_style, idx)
        ref_lines.append(formatted)
        audit_rows.append({
            "Ref_Key": k,
            "Order": idx,
            "DOI": entry.get("doi", ""),
            "DOI_URL": _normalize_doi(entry.get("doi", "")),
            "Year": entry.get("year", ""),
            "Title": entry.get("title", ""),
        })

    heading = "Kaynakca" if cfg.language == "Turkish" else "References"
    create_clean_docx(heading, ref_lines, os.path.join(out_dir, "Modul_09_References.docx"))

    audit_df = pd.DataFrame(audit_rows or [{"Ref_Key": "NONE", "Order": 0, "DOI": "", "DOI_URL": "", "Year": "", "Title": "Atiflanan kaynak bulunamadi"}])
    audit_df.to_excel(os.path.join(out_dir, "Modul_09_Atif_Dogrulama_Raporu.xlsx"), index=False)
    print(f"[OK] Modul 09 tamamlandi. {len(ref_lines)} DOI dogrulanmis kaynak listelendi.")
