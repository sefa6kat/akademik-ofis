import json
import os
from src.config import PipelineConfig
from src.core.llm_client import UniversalLLMClient
from src.core.docx_utils import create_clean_docx

def run_module_03(cfg: PipelineConfig, llm: UniversalLLMClient):
    out_dir = cfg.module_dir(3)
    with open(os.path.join(cfg.module_dir(1), "Modul_01_Veri_Ozeti.json"), "r", encoding="utf-8") as f:
        schema = json.load(f)
    with open(os.path.join(cfg.module_dir(2), "Modul_02_Analiz_Kilidi.json"), "r", encoding="utf-8") as f:
        analysis = json.load(f)

    blueprint = llm.generate_json(
        "Makalenin omurga sozlesmesini (Blueprint) olustur. JSON anahtarlari: 'title_candidates', 'research_aim', 'hypotheses', 'specific_objectives', 'gap_matrix', 'beneficiaries_and_impact'.",
        f"Dil: {cfg.language}\nDergi: {cfg.target_journal}\nVeri: {json.dumps(schema)}\nAnaliz: {json.dumps(analysis)}"
    )

    with open(os.path.join(out_dir, "Modul_03_Blueprint.json"), "w", encoding="utf-8") as f:
        json.dump(blueprint, f, ensure_ascii=False, indent=2)

    narrative = llm.generate_text(
        f"Akademik dilde ({cfg.language}) derinlemesine amac, hipotez, hedefler, kapatilan literatur acigi ve etki analizi metni yaz.",
        json.dumps(blueprint, ensure_ascii=False)
    )
    create_clean_docx("MODUL 03: MAKALE OMURGASI, HIPOTEZLER VE ETKI ANALIZI",
                      narrative.split("\n\n"),
                      os.path.join(out_dir, "Modul_03_Makale_Omurgasi.docx"))
    print("[OK] Modul 03 tamamlandi.")
