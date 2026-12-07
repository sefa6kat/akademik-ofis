import os
import zipfile
from src.config import PipelineConfig

def run_module_12(cfg: PipelineConfig):
    out_dir = cfg.module_dir(12)
    zip_path = os.path.join(out_dir, "Modul_12_Tam_Islem_Arsivi.zip")
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for mod_num in range(1, 12):
            m_dir = cfg.module_dir(mod_num)
            for root, _, files in os.walk(m_dir):
                for file in files:
                    full_p = os.path.join(root, file)
                    rel_p = os.path.relpath(full_p, cfg.project_root)
                    zf.write(full_p, arcname=rel_p)
    print(f"[OK] Modul 12 tamamlandi: {zip_path}")
