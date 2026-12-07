import json
import os
from src.config import PipelineConfig
from src.core.llm_client import UniversalLLMClient
from src.core.literature_api import VerifiedLiteraturePool
from src.core.docx_utils import create_clean_docx

def run_module_04(cfg: PipelineConfig, llm: UniversalLLMClient):
    out_dir = cfg.module_dir(4)
    with open(os.path.join(cfg.module_dir(1), "Modul_01_Veri_Ozeti.json"), "r", encoding="utf-8") as f:
        schema = json.load(f)
    with open(os.path.join(cfg.module_dir(2), "Modul_02_Analiz_Kilidi.json"), "r", encoding="utf-8") as f:
        analysis = json.load(f)
    with open(os.path.join(cfg.module_dir(3), "Modul_03_Blueprint.json"), "r", encoding="utf-8") as f:
        blueprint = json.load(f)

    pool = VerifiedLiteraturePool()
    keywords = " ".join(blueprint.get("title_candidates", ["quantitative statistical modeling"])[:1])
    pool.search_openalex(keywords, limit=20)

    with open(os.path.join(out_dir, "Modul_04_Ref_Havuzu.json"), "w", encoding="utf-8") as f:
        json.dump(pool.refs, f, ensure_ascii=False, indent=2)

    methods_text = llm.generate_text(
        f"Sen SCIE makale yazarisin. Dil: {cfg.language}. Materials and Methods bolumunu yaz. YALNIZCA verilen [REF_XXX] anahtarlarina atif yap, havuz disi kaynak uydurma. Denklemleri $$...$$ icinde LaTeX ver.",
        f"Blueprint: {json.dumps(blueprint)}\nVeri Semasi: {json.dumps(schema)}\nIstatistikler: {json.dumps(analysis)}\nDogrulanmis Kaynak Havuzu: {json.dumps(pool.refs)}"
    )
    create_clean_docx("2. Materials and Methods", methods_text.split("\n\n"),
                      os.path.join(out_dir, "Modul_04_Materials_Methods.docx"))
    print("[OK] Modul 04 tamamlandi.")
