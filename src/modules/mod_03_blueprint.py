import json
import os
from src.config import PipelineConfig
from src.core.llm_client import UniversalLLMClient
from src.core.docx_utils import create_clean_docx


def _load_json_file(path: str, label: str) -> dict:
    if not os.path.isfile(path):
        raise FileNotFoundError(f"{label} bulunamadi: {path}")
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def run_module_03(cfg: PipelineConfig, llm: UniversalLLMClient):
    out_dir = cfg.module_dir(3)
    schema = _load_json_file(
        os.path.join(cfg.module_dir(1), "Modul_01_Veri_Ozeti.json"),
        "Modul 01 Veri Ozeti",
    )
    analysis = _load_json_file(
        os.path.join(cfg.module_dir(2), "Modul_02_Analiz_Kilidi.json"),
        "Modul 02 Analiz Kilidi",
    )

    locked_summary = {
        "sheet": analysis.get("sheet"),
        "descriptive": analysis.get("descriptive", {}),
        "correlations": analysis.get("correlations", {}),
        "group_tests": analysis.get("group_tests", []),
        "figures": analysis.get("figures", []),
    }

    blueprint_system = (
        "Sen SCIE dergileri icin makale mimarisi kuran basarastirmacisin. "
        "Yalnizca verilen veri semasi ve kilitli istatistiklerin tasiyabilecegi gercekci bir makale omurgasi uret. "
        "Veri setinde olmayan degisken, orneklem sayisi veya bulgu uydurma. "
        "JSON anahtarlari tam olarak sunlar olsun: 'title_candidates', 'research_aim', "
        "'hypotheses', 'specific_objectives', 'gap_matrix', 'beneficiaries_and_impact'."
    )
    blueprint_user = (
        f"Hedef Dil: {cfg.language}\n"
        f"Hedef Dergi: {cfg.target_journal}\n"
        f"Bolum Modu: {cfg.section_mode}\n"
        f"Veri Semasi:\n{json.dumps(schema, ensure_ascii=False)}\n\n"
        f"Kilitli Istatistikler:\n{json.dumps(locked_summary, ensure_ascii=False)}"
    )

    blueprint = llm.generate_json(blueprint_system, blueprint_user)

    blueprint_path = os.path.join(out_dir, "Modul_03_Blueprint.json")
    with open(blueprint_path, "w", encoding="utf-8") as f:
        json.dump(blueprint, f, ensure_ascii=False, indent=2)

    narrative_system = (
        f"Sen {cfg.language} dilinde yazan deneyimli bir SCIE akademisyenisin. "
        "Verilen makale omurgasina (Blueprint) ve kilitli istatistiklere sadik kalarak; "
        "arastirma amaci, test edilebilir hipotezler, spesifik hedefler, kapatilan literatur boslugu "
        "ve bilimsel/uygulamali etki analizi iceren net, akici ve abartisiz bir akademik metin yaz. "
        "Kilitli sayilari degistirme ve uydurma istatistik ekleme."
    )
    narrative_user = (
        f"Hedef Dergi: {cfg.target_journal}\n"
        f"Blueprint:\n{json.dumps(blueprint, ensure_ascii=False)}\n\n"
        f"Kilitli Istatistik Ozeti:\n{json.dumps(locked_summary, ensure_ascii=False)}"
    )

    narrative = llm.generate_text(narrative_system, narrative_user, temperature=0.2)
    paragraphs = [p.strip() for p in narrative.split("\n\n") if p.strip()]

    create_clean_docx(
        "MODUL 03: MAKALE OMURGASI, HIPOTEZLER VE ETKI ANALIZI",
        paragraphs,
        os.path.join(out_dir, "Modul_03_Makale_Omurgasi.docx"),
    )
    print("[OK] Modul 03 tamamlandi. Modul_03_Blueprint.json olusturuldu.")
