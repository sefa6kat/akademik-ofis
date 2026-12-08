import json
import os
import docx
import pandas as pd
from src.config import PipelineConfig
from src.core.llm_client import UniversalLLMClient
from src.core.docx_utils import create_clean_docx


def _read_docx_paragraphs(path: str) -> str:
    if not os.path.isfile(path):
        raise FileNotFoundError(f"Modul 01 Denetim Raporu bulunamadi: {path}")
    doc = docx.Document(path)
    lines = [p.text.strip() for p in doc.paragraphs if p.text and p.text.strip()]
    return "\n\n".join(lines)


def _load_optional_json(path: str) -> dict:
    if os.path.isfile(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {}
    return {}


def _load_optional_changelog(path: str) -> list:
    if os.path.isfile(path):
        try:
            df = pd.read_excel(path)
            return df.head(30).to_dict(orient="records")
        except Exception:
            return []
    return []


def run_module_08(cfg: PipelineConfig, llm: UniversalLLMClient):
    out_dir = cfg.module_dir(8)
    mod1_dir = cfg.module_dir(1)

    audit_text = _read_docx_paragraphs(os.path.join(mod1_dir, "Modul_01_Denetim_Raporu.docx"))
    schema_summary = _load_optional_json(os.path.join(mod1_dir, "Modul_01_Veri_Ozeti.json"))
    changelog_rows = _load_optional_changelog(os.path.join(mod1_dir, "Modul_01_Degisiklik_Gunlugu.xlsx"))
    blueprint = _load_optional_json(os.path.join(cfg.module_dir(3), "Modul_03_Blueprint.json"))

    system_prompt = (
        f"Sen {cfg.language} dilinde yazan titiz bir SCIE makale yazarisin. "
        "Veri denetim raporundaki kisitlari, eksik veri/orneklem sinirlarini ve yontemsel sinirlari durustce isleyen "
        "'Limitations' ve sonraki calismalar icin veri setinin sinirlarina bagli somut bir yol haritasi sunan "
        "'Future Research' alt basliklarini yaz. "
        "Yeni sayisal bulgu, uydurma istatistik veya dis kaynak atfi EKLEME."
    )
    user_prompt = (
        f"Hedef Dergi: {cfg.target_journal}\n"
        f"Yazim Dili: {cfg.language}\n"
        f"Denetim Raporu:\n{audit_text[:9000]}\n\n"
        f"Veri Ozeti (Sema):\n{json.dumps(schema_summary, ensure_ascii=False)[:4000]}\n\n"
        f"Degisiklik Gunlugu Ozeti:\n{json.dumps(changelog_rows, ensure_ascii=False)[:2500]}\n\n"
        f"Blueprint Kapsami:\n{json.dumps(blueprint, ensure_ascii=False)[:2500]}"
    )

    lim_text = llm.generate_text(system_prompt, user_prompt, temperature=0.2)
    paragraphs = [p.strip() for p in lim_text.split("\n\n") if p.strip()]

    heading = "Kisitlar ve Gelecek Arastirmalar" if cfg.language == "Turkish" else "Limitations and Future Research"
    create_clean_docx(
        heading,
        paragraphs,
        os.path.join(out_dir, "Modul_08_Limitations_Future.docx"),
    )
    print("[OK] Modul 08 tamamlandi. Modul_08_Limitations_Future.docx olusturuldu.")
