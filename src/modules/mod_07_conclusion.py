import json
import os
import docx
from src.config import PipelineConfig
from src.core.llm_client import UniversalLLMClient
from src.core.docx_utils import create_clean_docx


def _load_blueprint(path: str) -> dict:
    if not os.path.isfile(path):
        raise FileNotFoundError(f"Modul 03 Blueprint bulunamadi: {path}")
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def _read_docx_text(path: str) -> str:
    if not os.path.isfile(path):
        raise FileNotFoundError(f"Modul 06 Results/Discussion dokumani bulunamadi: {path}")
    doc = docx.Document(path)
    lines = [p.text.strip() for p in doc.paragraphs if p.text and p.text.strip()]
    return "\n\n".join(lines)


def run_module_07(cfg: PipelineConfig, llm: UniversalLLMClient):
    out_dir = cfg.module_dir(7)
    blueprint = _load_blueprint(os.path.join(cfg.module_dir(3), "Modul_03_Blueprint.json"))
    rd_text = _read_docx_text(os.path.join(cfg.module_dir(6), "Modul_06_Results_Discussion.docx"))

    system_prompt = (
        f"Sen {cfg.language} dilinde yazan titiz bir SCIE makale yazarisin. "
        "Yeni sayi, yeni istatistik veya yeni atif ([REF_XXX] ya da dis kaynak) KESINLIKLE eklemeden, "
        "Blueprint'teki hipotezlerin dogrulanma durumunu ve Bulgular/Tartisma'daki temel cikarimlari "
        "ozetleyen, tekrar icermeyen ve akademik tonlu bir Conclusion bolumu yaz."
    )
    user_prompt = (
        f"Hedef Dergi: {cfg.target_journal}\n"
        f"Yazim Dili: {cfg.language}\n"
        f"Blueprint:\n{json.dumps(blueprint, ensure_ascii=False)}\n\n"
        f"Bulgular ve Tartisma:\n{rd_text[:12000]}"
    )

    conc_text = llm.generate_text(system_prompt, user_prompt, temperature=0.2)
    paragraphs = [p.strip() for p in conc_text.split("\n\n") if p.strip()]

    heading = "Sonuc" if cfg.language == "Turkish" else "Conclusion"
    create_clean_docx(
        heading,
        paragraphs,
        os.path.join(out_dir, "Modul_07_Conclusion.docx"),
    )
    print("[OK] Modul 07 tamamlandi. Modul_07_Conclusion.docx olusturuldu.")
