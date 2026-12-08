import glob
import os
import shutil
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class PipelineConfig:
    project_name: str = "varsayilan_proje"
    base_dir: str = "projeler"
    input_excel: str = "00_Girdi/veri.xlsx"
    target_journal: str = "Computers and Electronics in Agriculture"
    language: str = "English"  # "English" or "Turkish"
    section_mode: str = "combined"  # "combined" (Results & Discussion) or "separate"
    citation_style: str = "elsevier_numbered"  # "elsevier_numbered" or "apa"
    min_intro_refs: int = 35
    figure_dpi: int = 600
    gemini_model: str = "gemini-2.5-pro"
    gemini_api_key: str = field(default_factory=lambda: os.getenv("GEMINI_API_KEY", "").strip())

    def __post_init__(self) -> None:
        self.project_name = (self.project_name or "varsayilan_proje").strip()
        self.base_dir = (self.base_dir or "projeler").strip()
        self.gemini_api_key = (self.gemini_api_key or os.getenv("GEMINI_API_KEY", "")).strip()

        os.makedirs(self.project_root, exist_ok=True)
        resolved_excel = self._resolve_input_excel(self.input_excel)
        if resolved_excel:
            self.input_excel = resolved_excel
            if os.path.isfile(resolved_excel):
                target_input_copy = os.path.join(self.module_dir(0), os.path.basename(resolved_excel))
                if os.path.abspath(resolved_excel) != os.path.abspath(target_input_copy):
                    try:
                        shutil.copy2(resolved_excel, target_input_copy)
                    except OSError:
                        pass

        if self.language == "Turkish" and self.citation_style == "elsevier_numbered":
            self.citation_style = "apa"

    @property
    def repo_root(self) -> str:
        return str(Path(__file__).resolve().parents[2])

    def _resolve_input_excel(self, raw_path: str) -> str:
        candidates = []
        bases = [".", self.repo_root, self.project_root]

        if raw_path:
            raw_clean = raw_path.strip()
            base_name = os.path.basename(raw_clean)
            stem, ext = os.path.splitext(base_name)
            alt_exts = [".xlsx", ".xls"] if ext.lower() not in (".xlsx", ".xls") else (
                [".xls"] if ext.lower() == ".xlsx" else [".xlsx"]
            )
            names_to_try = [base_name] + [f"{stem}{ae}" for ae in alt_exts if stem]

            candidates.append(raw_clean)
            for b in bases:
                candidates.append(os.path.join(b, raw_clean))
                for fname in names_to_try:
                    candidates.append(os.path.join(b, fname))
                    candidates.append(os.path.join(b, "00_Girdi", fname))
                    candidates.append(os.path.join(b, "data_input", fname))

        for b in bases:
            candidates.append(os.path.join(b, "00_Girdi", "veri.xlsx"))
            candidates.append(os.path.join(b, "00_Girdi", "veri.xls"))
            candidates.append(os.path.join(b, "data_input", "veri.xlsx"))
            candidates.append(os.path.join(b, "data_input", "veri.xls"))

        for path in candidates:
            if path and os.path.isfile(path):
                return os.path.abspath(path)

        for b in bases:
            for folder in ("00_Girdi", "data_input"):
                pattern = os.path.join(b, folder, "*.xls*")
                matches = sorted(glob.glob(pattern))
                if matches:
                    return os.path.abspath(matches[0])

        return raw_path

    @property
    def project_root(self) -> str:
        return os.path.join(self.base_dir, self.project_name)

    def module_dir(self, mod_num: int) -> str:
        names = {
            0: "00_Girdi",
            1: "01_Modul_01_Denetim",
            2: "02_Modul_02_Analiz_Grafik",
            3: "03_Modul_03_Omurga",
            4: "04_Modul_04_Yontem",
            5: "05_Modul_05_Giris",
            6: "06_Modul_06_Bulgu_Tartisma",
            7: "07_Modul_07_Sonuc",
            8: "08_Modul_08_Kisit_Gelecek",
            9: "09_Modul_09_Kaynaklar",
            10: "10_Modul_10_Birlesik",
            11: "11_Modul_11_Final",
            12: "12_Modul_12_Tam_Arsiv",
            13: "13_Modul_13_Yayin_Paketi",
        }
        if mod_num not in names:
            raise ValueError(f"Gecersiz modul numarasi: {mod_num}. Gecerli aralik: 0-13")
        path = os.path.join(self.project_root, names[mod_num])
        os.makedirs(path, exist_ok=True)
        return path
