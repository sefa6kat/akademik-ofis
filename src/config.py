import os
import shutil
from dataclasses import dataclass, field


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
    gemini_api_key: str = field(default_factory=lambda: os.getenv("GEMINI_API_KEY", ""))

    def __post_init__(self) -> None:
        os.makedirs(self.project_root, exist_ok=True)
        resolved_excel = self._resolve_input_excel(self.input_excel)
        if resolved_excel:
            self.input_excel = resolved_excel
            target_input_copy = os.path.join(self.module_dir(0), os.path.basename(resolved_excel))
            if os.path.abspath(resolved_excel) != os.path.abspath(target_input_copy):
                try:
                    shutil.copy2(resolved_excel, target_input_copy)
                except OSError:
                    pass

        if self.language == "Turkish" and self.citation_style == "elsevier_numbered":
            self.citation_style = "apa"

    def _resolve_input_excel(self, raw_path: str) -> str:
        candidates = []
        if raw_path:
            candidates.extend([
                raw_path,
                os.path.join(self.project_root, raw_path),
                os.path.join("00_Girdi", os.path.basename(raw_path)),
                os.path.join("data_input", os.path.basename(raw_path)),
                os.path.join(self.project_root, "00_Girdi", os.path.basename(raw_path)),
            ])
        candidates.extend([
            "00_Girdi/veri.xlsx",
            "data_input/veri.xlsx",
        ])
        for path in candidates:
            if path and os.path.isfile(path):
                return path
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
        path = os.path.join(self.project_root, names[mod_num])
        os.makedirs(path, exist_ok=True)
        return path
