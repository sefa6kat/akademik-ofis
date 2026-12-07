import json
import os
import docx
from src.config import PipelineConfig
from src.core.llm_client import UniversalLLMClient
from src.core.docx_utils import create_clean_docx

def run_module_07(cfg: PipelineConfig, llm: UniversalLLMClient):
    out_dir = cfg.module_dir(7)
    with open(os.path.join(cfg.module_dir(3), "Modul_03_Blueprint.json"), "r", encoding="utf-8") as f:
        blueprint = json.load(f)
    rd_doc = docx.Document(os.path.join(cfg.module_dir(6), "Modul_06_Results_Discussion.docx"))
    rd_text = "\n".join([p.text for p in rd_doc.paragraphs])

    conc_text = llm.generate_text(
        f"Dil: {cfg.language}. Yeni sayi veya yeni atif eklemeden, hipotezlerin dogrulanma durumunu ve temel cikarimlari sentezleyen Conclusion bolumunu yaz.",
        f"Blueprint: {json.dumps(blueprint)}\nBulgular ve Tartisma:\n{rd_text[:12000]}"
    )
    create_clean_docx("Conclusion", conc_text.split("\n\n"),
                      os.path.join(out_dir, "Modul_07_Conclusion.docx"))
    print("[OK] Modul 07 tamamlandi.")
