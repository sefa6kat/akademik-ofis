import json
import os
import re
from src.config import PipelineConfig
from src.core.llm_client import UniversalLLMClient
from src.core.docx_utils import create_clean_docx

def run_module_06(cfg: PipelineConfig, llm: UniversalLLMClient):
    out_dir = cfg.module_dir(6)
    with open(os.path.join(cfg.module_dir(2), "Modul_02_Analiz_Kilidi.json"), "r", encoding="utf-8") as f:
        locked_stats = json.load(f)
    with open(os.path.join(cfg.module_dir(3), "Modul_03_Blueprint.json"), "r", encoding="utf-8") as f:
        blueprint = json.load(f)
    with open(os.path.join(cfg.module_dir(5), "Modul_05_Ref_Havuzu.json"), "r", encoding="utf-8") as f:
        ref_pool = json.load(f)

    mode_instruction = (
        "Results and Discussion bolumunu birlesik yaz; her alt baslikta once sayisal bulgulari sun, hemen ardindan ayni alt baslik icinde mekanistik tartisma ve literatur karsilastirmasi ([REF_XXX]) yap."
        if cfg.section_mode == "combined" else
        "Once '3. Results' bolumunu yalnizca bulgularla yaz, ardindan '4. Discussion' bolumunu ayri ana baslik olarak mekanistik yorum ve literatur karsilastirmasiyla ([REF_XXX]) yaz."
    )

    rd_text = llm.generate_text(
        f"Dil: {cfg.language}. {mode_instruction} "
        f"KRITIK KURAL: Yalnizca 'Kilitli Istatistikler' JSON dosyasindaki sayilari kullan; hicbir katsayi, ortalama veya p-degeri uydurma.",
        f"Kilitli Istatistikler: {json.dumps(locked_stats)}\nBlueprint: {json.dumps(blueprint)}\nKaynak Havuzu: {json.dumps(ref_pool)}"
    )

    with open(os.path.join(out_dir, "Modul_06_Ref_Havuzu.json"), "w", encoding="utf-8") as f:
        json.dump(ref_pool, f, ensure_ascii=False, indent=2)

    title = "3. Results and Discussion" if cfg.section_mode == "combined" else "3. Results and 4. Discussion"
    create_clean_docx(title, rd_text.split("\n\n"),
                      os.path.join(out_dir, "Modul_06_Results_Discussion.docx"))
    print("[OK] Modul 06 tamamlandi.")
