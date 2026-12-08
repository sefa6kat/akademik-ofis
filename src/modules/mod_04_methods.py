import json
import os
from src.config import PipelineConfig
from src.core.llm_client import UniversalLLMClient
from src.core.literature_api import VerifiedLiteraturePool
from src.core.docx_utils import create_clean_docx


def _load_json(path: str, label: str) -> dict:
    if not os.path.isfile(path):
        raise FileNotFoundError(f"{label} bulunamadi: {path}")
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def _build_query_terms(blueprint: dict, cfg: PipelineConfig) -> str:
    candidates = blueprint.get("title_candidates") or []
    if isinstance(candidates, list) and candidates:
        base = str(candidates[0]).strip()
    elif isinstance(candidates, str) and candidates.strip():
        base = candidates.strip()
    else:
        base = str(blueprint.get("research_aim") or cfg.target_journal).strip()

    words = [w for w in base.replace("/", " ").replace("-", " ").split() if len(w) > 2]
    return " ".join(words[:10]) if words else "agricultural environmental statistical modeling"


def run_module_04(cfg: PipelineConfig, llm: UniversalLLMClient):
    out_dir = cfg.module_dir(4)
    schema = _load_json(
        os.path.join(cfg.module_dir(1), "Modul_01_Veri_Ozeti.json"),
        "Modul 01 Veri Ozeti",
    )
    analysis = _load_json(
        os.path.join(cfg.module_dir(2), "Modul_02_Analiz_Kilidi.json"),
        "Modul 02 Analiz Kilidi",
    )
    blueprint = _load_json(
        os.path.join(cfg.module_dir(3), "Modul_03_Blueprint.json"),
        "Modul 03 Blueprint",
    )

    pool = VerifiedLiteraturePool()
    query = _build_query_terms(blueprint, cfg)
    try:
        pool.search_openalex(query, limit=20)
    except Exception as e:
        print(f"[UYARI] OpenAlex aramasi sirasinda hata olustu ({query}): {e}")
        try:
            pool.search_openalex(cfg.target_journal, limit=15)
        except Exception as e2:
            print(f"[UYARI] Yedek OpenAlex aramasi da basarisiz: {e2}")

    refs_data = getattr(pool, "refs", [])
    with open(os.path.join(out_dir, "Modul_04_Ref_Havuzu.json"), "w", encoding="utf-8") as f:
        json.dump(refs_data, f, ensure_ascii=False, indent=2)

    locked_stats_only = {
        "sheet": analysis.get("sheet"),
        "descriptive": analysis.get("descriptive", {}),
        "correlations": analysis.get("correlations", {}),
        "group_tests": analysis.get("group_tests", []),
        "figures": analysis.get("figures", []),
    }

    system_prompt = (
        f"Sen {cfg.language} dilinde yazan titiz bir SCIE makale yazarisin. "
        "Materials and Methods bolumunu bilimsel, net ve metodolojik olarak tekrarlanabilir sekilde yaz. "
        "YALNIZCA verilen Dogrulanmis Kaynak Havuzu icindeki [REF_XXX] anahtarlarina atif yap; havuz disi kaynak veya DOI uydurma. "
        "Veri semasi ve kilitli istatistiklerde yer almayan orneklem sayisi, cihaz veya bulgu uydurma. "
        "Matematiksel ifadeleri $$...$$ icinde LaTeX olarak sun."
    )
    user_prompt = (
        f"Hedef Dergi: {cfg.target_journal}\n"
        f"Yazim Dili: {cfg.language}\n"
        f"Blueprint:\n{json.dumps(blueprint, ensure_ascii=False)}\n\n"
        f"Veri Semasi:\n{json.dumps(schema, ensure_ascii=False)}\n\n"
        f"Kilitli Istatistikler:\n{json.dumps(locked_stats_only, ensure_ascii=False)}\n\n"
        f"Dogrulanmis Kaynak Havuzu:\n{json.dumps(refs_data, ensure_ascii=False)}"
    )

    methods_text = llm.generate_text(system_prompt, user_prompt, temperature=0.2)
    paragraphs = [p.strip() for p in methods_text.split("\n\n") if p.strip()]

    heading = "2. Gerec ve Yontem" if cfg.language == "Turkish" else "2. Materials and Methods"
    create_clean_docx(
        heading,
        paragraphs,
        os.path.join(out_dir, "Modul_04_Materials_Methods.docx"),
    )
    print("[OK] Modul 04 tamamlandi. Modul_04_Ref_Havuzu.json ve Modul_04_Materials_Methods.docx olusturuldu.")
