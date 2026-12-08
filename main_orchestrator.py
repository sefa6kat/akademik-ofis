import argparse
import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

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

LLM_REQUIRED_MODULES = {1, 2, 3, 4, 5, 6, 7, 8, 11}
_MEMORY_ENV_READY: dict[str, bool] = {}


def _requirements_fingerprint(repo_root: str) -> str:
    req_path = Path(repo_root) / "requirements.txt"
    if not req_path.is_file():
        return "no-requirements"
    return hashlib.sha256(req_path.read_bytes()).hexdigest()[:16]


def _cleanup_stale_tar_files(cfg: PipelineConfig, selected_modules: list[int]) -> None:
    if not any(m in (12, 13) for m in selected_modules):
        return
    search_roots = {Path(cfg.repo_root)}
    for attr in ("project_dir", "output_dir", "archive_dir", "bundle_dir"):
        val = getattr(cfg, attr, None)
        if val:
            search_roots.add(Path(val))

    removed = 0
    for root in search_roots:
        if not root.exists():
            continue
        for pat in ("*.tar", "*.tar.gz", "*.tgz", "*.tmp"):
            for p in root.rglob(pat):
                if p.is_file():
                    try:
                        p.unlink()
                        removed += 1
                    except OSError:
                        pass
    if removed:
        print(f"[CLEANUP] {removed} adet eski .tar/.tmp dosya temizlendi.")


def ensure_runtime_once(
    repo_root: str,
    required_python_modules: tuple[str, ...] = ("docx", "openpyxl", "pandas"),
    check_r_ggplot: bool = True,
    force_recheck: bool = False,
) -> dict:
    fp = _requirements_fingerprint(repo_root)
    cache_key = f"{os.path.abspath(repo_root)}::{fp}::{int(check_r_ggplot)}"

    if not force_recheck and _MEMORY_ENV_READY.get(cache_key) is True:
        return {"cached": True, "memory_hit": True, "fingerprint": fp}

    state_file = Path(repo_root) / ".runtime_env_ready.json"
    if not force_recheck and state_file.is_file():
        try:
            saved = json.loads(state_file.read_text(encoding="utf-8"))
            if saved.get("fingerprint") == fp and saved.get("ready") is True:
                _MEMORY_ENV_READY[cache_key] = True
                return {"cached": True, "memory_hit": False, "fingerprint": fp}
        except Exception:
            pass

    missing_py = [m for m in required_python_modules if importlib.util.find_spec(m) is None]

    r_available = shutil.which("Rscript") is not None
    r_ggplot_ok = False
    if check_r_ggplot and r_available:
        try:
            res = subprocess.run(
                ["Rscript", "-e", "quit(status=ifelse(requireNamespace('ggplot2', quietly=TRUE), 0, 1))"],
                capture_output=True,
                text=True,
                timeout=15,
            )
            r_ggplot_ok = res.returncode == 0
        except Exception:
            r_ggplot_ok = False

    summary = {
        "ready": len(missing_py) == 0,
        "fingerprint": fp,
        "missing_python": missing_py,
        "r_available": r_available,
        "r_ggplot_ok": r_ggplot_ok,
    }

    try:
        state_file.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    except OSError:
        pass

    _MEMORY_ENV_READY[cache_key] = summary["ready"]
    return {"cached": False, "memory_hit": False, **summary}


def _validate_module_range(start_mod: int, end_mod: int) -> None:
    if not (1 <= start_mod <= 13) or not (1 <= end_mod <= 13):
        raise ValueError(f"Modul numaralari 1 ile 13 arasinda olmalidir. Alinan: start={start_mod}, end={end_mod}")
    if start_mod > end_mod:
        raise ValueError(f"Baslangic modulu ({start_mod}), bitis modulunden ({end_mod}) buyuk olamaz.")


def _build_llm_client(cfg: PipelineConfig, selected_modules: list[int]) -> UniversalLLMClient | None:
    if not any(m in LLM_REQUIRED_MODULES for m in selected_modules):
        return None
    if not cfg.gemini_api_key:
        print("[UYARI] GEMINI_API_KEY ortam degiskeni bos gorunuyor; LLM cagrilari basarisiz olabilir.", file=sys.stderr)
    return UniversalLLMClient(api_key=cfg.gemini_api_key, model=cfg.gemini_model)


def main():
    parser = argparse.ArgumentParser(description="Evrensel 13 Modullu Akademik Makale Otomasyon Orkestratoru")
    parser.add_argument("--project", required=True, help="Proje klasor adi")
    parser.add_argument("--excel", default="00_Girdi/veri.xlsx", help="Proje koku icindeki Excel yolu")
    parser.add_argument("--journal", default="Computers and Electronics in Agriculture", help="Hedef SCIE dergi")
    parser.add_argument("--language", default="English", choices=["English", "Turkish"])
    parser.add_argument("--section_mode", default="combined", choices=["combined", "separate"])
    parser.add_argument("--start_module", type=int, default=1, help="Baslangic modulu (1-13)")
    parser.add_argument("--end_module", type=int, default=13, help="Bitis modulu (1-13)")
    parser.add_argument("--recheck_env", action="store_true", help="Onbellek yerine ortami yeniden dogrula")
    args = parser.parse_args()

    _validate_module_range(args.start_module, args.end_module)
    selected_modules = list(range(args.start_module, args.end_module + 1))

    cfg = PipelineConfig(
        project_name=args.project,
        input_excel=args.excel,
        target_journal=args.journal,
        language=args.language,
        section_mode=args.section_mode,
    )

    _cleanup_stale_tar_files(cfg, selected_modules)

    env_info = ensure_runtime_once(
        repo_root=cfg.repo_root,
        check_r_ggplot=(2 in selected_modules),
        force_recheck=args.recheck_env,
    )
    if env_info.get("cached"):
        print("[ENV] Ortam ve R/Python hazirligi onbellekten alindi (tekrar sorulmayacak).")
    elif env_info.get("missing_python"):
        print(f"[UYARI] Eksik Python paketleri: {', '.join(env_info['missing_python'])}", file=sys.stderr)

    llm = _build_llm_client(cfg, selected_modules)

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

    for m in selected_modules:
        print(f"=== Calistiriliyor: Modul {m:02d} ===")
        try:
            runners[m]()
        except Exception as exc:
            print(f"[HATA] Modul {m:02d} calistirilirken hata olustu: {exc}", file=sys.stderr)
            raise

    print(f"=== Tum secili moduller ({args.start_module:02d}-{args.end_module:02d}) basariyla tamamlandi ===")


if __name__ == "__main__":
    main()
