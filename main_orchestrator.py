import argparse
from src.config import PipelineConfig
from src.core.llm_client import UniversalLLMClient
from src.modules.mod_01_audit import run_module_01
from src.modules.mod_02_analysis import run_module_02
from src.modules.mod_03_blueprint import run_module_03
from src.modules.mod_04_methods import run_module_04
from src.modules.mod_05_intro import run_module_05
from src.modules.mod_06_results_discussion import run_module_06
from src.modules.mod_07_conclusion import run_module_07
from src.modules.mod_08_limitations import run_module_08
from src.modules.mod_09_references import run_module_09
from src.modules.mod_10_assembler import run_module_10
from src.modules.mod_11_polisher import run_module_11
from src.modules.mod_12_archive import run_module_12
from src.modules.mod_13_bundle import run_module_13

def main():
    parser = argparse.ArgumentParser(description="Evrensel 13 Modullu Akademik Makale Otomasyon Orkestratoru")
    parser.add_argument("--project", required=True, help="Proje klasor adi")
    parser.add_argument("--excel", default="00_Girdi/veri.xlsx", help="Proje koku icindeki Excel yolu")
    parser.add_argument("--journal", default="Computers and Electronics in Agriculture", help="Hedef SCIE dergi")
    parser.add_argument("--language", default="English", choices=["English", "Turkish"])
    parser.add_argument("--section_mode", default="combined", choices=["combined", "separate"])
    parser.add_argument("--start_module", type=int, default=1, help="Baslangic modulu (1-13)")
    parser.add_argument("--end_module", type=int, default=13, help="Bitis modulu (1-13)")
    args = parser.parse_args()

    cfg = PipelineConfig(
        project_name=args.project,
        input_excel=args.excel,
        target_journal=args.journal,
        language=args.language,
        section_mode=args.section_mode,
    )

    llm_needed = any(m in range(args.start_module, args.end_module + 1) for m in [1, 2, 3, 4, 5, 6, 7, 8, 11])
    llm = UniversalLLMClient(cfg.gemini_api_key, cfg.gemini_model) if llm_needed else None

    runners = {
        1: lambda: run_module_01(cfg, llm),
        2: lambda: run_module_02(cfg, llm),
        3: lambda: run_module_03(cfg, llm),
        4: lambda: run_module_04(cfg, llm),
        5: lambda: run_module_05(cfg, llm),
        6: lambda: run_module_06(cfg, llm),
        7: lambda: run_module_07(cfg, llm),
        8: lambda: run_module_08(cfg, llm),
        9: lambda: run_module_09(cfg),
        10: lambda: run_module_10(cfg),
        11: lambda: run_module_11(cfg, llm),
        12: lambda: run_module_12(cfg),
        13: lambda: run_module_13(cfg),
    }

    for m in range(args.start_module, args.end_module + 1):
        print(f"=== Calistiriliyor: Modul {m:02d} ===")
        runners[m]()

if __name__ == "__main__":
    main()
