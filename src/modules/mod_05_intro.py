import json
import os
from src.config import PipelineConfig
from src.core.llm_client import UniversalLLMClient
from src.core.literature_api import VerifiedLiteraturePool
from src.core.docx_utils import create_clean_docx

def run_module_05(cfg: PipelineConfig, llm: UniversalLLMClient):
    out_dir = cfg.module_dir(5)
    with open(os.path.join(cfg.module_dir(3), "Modul_03_Blueprint.json"), "r", encoding="utf-8") as f:
        blueprint = json.load(f)
    with open(os.path.join(cfg.module_dir(4), "Modul_04_Ref_Havuzu.json"), "r", encoding="utf-8") as f:
        prev_refs = json.load(f)

    pool = VerifiedLiteraturePool()
    pool.refs.update(prev_refs)

    # En az 35 dogrulanmis literatur hedefi icin coklu sorgu
    queries = blueprint.get("title_candidates", []) + [blueprint.get("research_aim", "")]
    for q in queries[:3]:
        if q:
            pool.search_openalex(q[:120], limit=25)

    with open(os.path.join(out_dir, "Modul_05_Ref_Havuzu.json"), "w", encoding="utf-8") as f:
        json.dump(pool.refs, f, ensure_ascii=False, indent=2)

    intro_text = llm.generate_text(
        f"Sen SCIE makale yazarisin. Dil: {cfg.language}. Introduction bolumunu genelden ozele huni kurgusuyla yaz. "
        f"Havuzdaki dogrulanmis kaynaklardan en az {cfg.min_intro_refs} farkli [REF_XXX] anahtarini dogal akademik akista kullan. "
        f"Son paragrafta Modul 3'teki gap, amac ve hipotezleri tekrarsiz entegre et. Havuz disi kaynak UYDURMA.",
        f"Blueprint: {json.dumps(blueprint)}\nDogrulanmis Kaynak Havuzu ({len(pool.refs)} kaynak): {json.dumps(pool.refs)}"
    )
    create_clean_docx("1. Introduction", intro_text.split("\n\n"),
                      os.path.join(out_dir, "Modul_05_Introduction.docx"))
    print("[OK] Modul 05 tamamlandi.")
