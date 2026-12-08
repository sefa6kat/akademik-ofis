import json
import os
from src.config import PipelineConfig
from src.core.llm_client import UniversalLLMClient
from src.core.docx_utils import create_clean_docx


def _load_json(path: str, label: str):
    if not os.path.isfile(path):
        raise FileNotFoundError(f"{label} bulunamadi: {path}")
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def _resolve_title(cfg: PipelineConfig) -> str:
    if cfg.language == "Turkish":
        return "3. Bulgular ve Tartisma" if cfg.section_mode == "combined" else "3. Bulgular ve 4. Tartisma"
    return "3. Results and Discussion" if cfg.section_mode == "combined" else "3. Results and 4. Discussion"


def run_module_06(cfg: PipelineConfig, llm: UniversalLLMClient):
    out_dir = cfg.module_dir(6)
    locked_stats = _load_json(
        os.path.join(cfg.module_dir(2), "Modul_02_Analiz_Kilidi.json"),
        "Modul 02 Analiz Kilidi",
    )
    blueprint = _load_json(
        os.path.join(cfg.module_dir(3), "Modul_03_Blueprint.json"),
        "Modul 03 Blueprint",
    )
    ref_pool = _load_json(
        os.path.join(cfg.module_dir(5), "Modul_05_Ref_Havuzu.json"),
        "Modul 05 Ref Havuzu",
    )

    numeric_evidence = {
        "sheet": locked_stats.get("sheet"),
        "descriptive": locked_stats.get("descriptive", {}),
        "correlations": locked_stats.get("correlations", {}),
        "group_tests": locked_stats.get("group_tests", []),
        "figures": locked_stats.get("figures", []),
        "tables": locked_stats.get("tables", []),
    }

    if cfg.section_mode == "combined":
        mode_instruction = (
            "Results and Discussion bolumunu birlesik yaz; her alt baslikta once sayisal bulgulari sun, "
            "hemen ardindan ayni alt baslik icinde mekanistik tartisma ve literatur karsilastirmasi ([REF_XXX]) yap."
        )
    else:
        mode_instruction = (
            "Once '3. Results' (veya Turkce ise '3. Bulgular') bolumunu yalnizca sayisal bulgular ve tablo/figur yorumlariyla yaz, "
            "ardindan '4. Discussion' (veya Turkce ise '4. Tartisma') bolumunu ayri ana baslik olarak "
            "mekanistik yorum ve literatur karsilastirmasiyla ([REF_XXX]) yaz."
        )

    system_prompt = (
        f"Sen {cfg.language} dilinde yazan titiz bir SCIE makale yazarisin. {mode_instruction} "
        "KRITIK KURAL: Yalnizca 'Kilitli Sayisal Bulgular' icindeki sayilari, p-degerlerini ve test istatistiklerini kullan; "
        "hicbir katsayi, ortalama, fark yuzdesi veya p-degeri uydurma. "
        "Atiflarda yalnizca verilen Kaynak Havuzu icindeki [REF_XXX] anahtarlarini kullan; havuz disi kaynak veya DOI uydurma."
    )
    user_prompt = (
        f"Hedef Dergi: {cfg.target_journal}\n"
        f"Yazim Dili: {cfg.language}\n"
        f"Bolum Modu: {cfg.section_mode}\n"
        f"Kilitli Sayisal Bulgular:\n{json.dumps(numeric_evidence, ensure_ascii=False)}\n\n"
        f"Blueprint:\n{json.dumps(blueprint, ensure_ascii=False)}\n\n"
        f"Kaynak Havuzu:\n{json.dumps(ref_pool, ensure_ascii=False)}"
    )

    rd_text = llm.generate_text(system_prompt, user_prompt, temperature=0.2)

    with open(os.path.join(out_dir, "Modul_06_Ref_Havuzu.json"), "w", encoding="utf-8") as f:
        json.dump(ref_pool, f, ensure_ascii=False, indent=2)

    paragraphs = [p.strip() for p in rd_text.split("\n\n") if p.strip()]
    title = _resolve_title(cfg)
    create_clean_docx(
        title,
        paragraphs,
        os.path.join(out_dir, "Modul_06_Results_Discussion.docx"),
    )
    print("[OK] Modul 06 tamamlandi. Modul_06_Results_Discussion.docx ve Modul_06_Ref_Havuzu.json olusturuldu.")
