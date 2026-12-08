import json
import os
from src.config import PipelineConfig
from src.core.llm_client import UniversalLLMClient
from src.core.literature_api import VerifiedLiteraturePool
from src.core.docx_utils import create_clean_docx


def _load_json_safe(path: str, label: str, default):
    if not os.path.isfile(path):
        raise FileNotFoundError(f"{label} bulunamadi: {path}")
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    return data if data is not None else default


def _merge_prev_refs(pool: VerifiedLiteraturePool, prev_refs) -> None:
    if not hasattr(pool, "refs") or not isinstance(pool.refs, dict):
        return
    if isinstance(prev_refs, dict):
        pool.refs.update(prev_refs)
    elif isinstance(prev_refs, list):
        for idx, item in enumerate(prev_refs, start=1):
            if isinstance(item, dict):
                key = item.get("ref_id") or item.get("id") or f"REF_M04_{idx:03d}"
                pool.refs[str(key)] = item


def run_module_05(cfg: PipelineConfig, llm: UniversalLLMClient):
    out_dir = cfg.module_dir(5)
    blueprint = _load_json_safe(
        os.path.join(cfg.module_dir(3), "Modul_03_Blueprint.json"),
        "Modul 03 Blueprint",
        {},
    )
    prev_refs = _load_json_safe(
        os.path.join(cfg.module_dir(4), "Modul_04_Ref_Havuzu.json"),
        "Modul 04 Ref Havuzu",
        {},
    )

    pool = VerifiedLiteraturePool()
    _merge_prev_refs(pool, prev_refs)

    # En az 35 dogrulanmis literatur hedefi icin coklu sorgu
    raw_queries = []
    title_candidates = blueprint.get("title_candidates") or []
    if isinstance(title_candidates, list):
        raw_queries.extend([str(t).strip() for t in title_candidates if str(t).strip()])
    elif isinstance(title_candidates, str) and title_candidates.strip():
        raw_queries.append(title_candidates.strip())

    research_aim = str(blueprint.get("research_aim") or "").strip()
    if research_aim:
        raw_queries.append(research_aim)

    objectives = blueprint.get("specific_objectives") or []
    if isinstance(objectives, list) and objectives:
        raw_queries.append(" ".join(str(x) for x in objectives[:2]))

    for q in raw_queries[:3]:
        try:
            pool.search_openalex(q[:120], limit=25)
        except Exception as e:
            print(f"[UYARI] OpenAlex sorgusu basarisiz ({q[:60]}): {e}")

    refs_data = getattr(pool, "refs", {})
    with open(os.path.join(out_dir, "Modul_05_Ref_Havuzu.json"), "w", encoding="utf-8") as f:
        json.dump(refs_data, f, ensure_ascii=False, indent=2)

    pool_count = len(refs_data) if isinstance(refs_data, (dict, list)) else 0
    target_refs = min(cfg.min_intro_refs, pool_count) if pool_count > 0 else 0

    system_prompt = (
        f"Sen {cfg.language} dilinde yazan deneyimli bir SCIE makale yazarisin. "
        "Introduction bolumunu genelden ozele huni kurgusuyla, akici ve bilimsel bir dille yaz. "
        f"Havuzdaki dogrulanmis kaynaklardan en az {target_refs} farkli [REF_XXX] anahtarini dogal akademik akista kullan. "
        "Son paragrafta Modul 3'teki literatur boslugunu (gap), arastirma amacini ve hipotezleri tekrarsiz sekilde entegre et. "
        "Havuz disi kaynak, yazar veya DOI kesinlikle UYDURMA."
    )
    user_prompt = (
        f"Hedef Dergi: {cfg.target_journal}\n"
        f"Yazim Dili: {cfg.language}\n"
        f"Blueprint:\n{json.dumps(blueprint, ensure_ascii=False)}\n\n"
        f"Dogrulanmis Kaynak Havuzu ({pool_count} kaynak):\n{json.dumps(refs_data, ensure_ascii=False)}"
    )

    intro_text = llm.generate_text(system_prompt, user_prompt, temperature=0.25)
    paragraphs = [p.strip() for p in intro_text.split("\n\n") if p.strip()]

    heading = "1. Giris" if cfg.language == "Turkish" else "1. Introduction"
    create_clean_docx(
        heading,
        paragraphs,
        os.path.join(out_dir, "Modul_05_Introduction.docx"),
    )
    print(f"[OK] Modul 05 tamamlandi. Havuzdaki kaynak sayisi: {pool_count}")
