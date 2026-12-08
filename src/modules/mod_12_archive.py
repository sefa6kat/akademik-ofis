import os
import zipfile

from src.config import PipelineConfig

EXCLUDED_SUFFIXES = (".tmp", ".tar", ".tar.gz", ".tgz", ".bak")


def run_module_12(cfg: PipelineConfig):
    out_dir = cfg.module_dir(12)
    os.makedirs(out_dir, exist_ok=True)
    zip_path = os.path.join(out_dir, "Modul_12_Tam_Islem_Arsivi.zip")
    tmp_zip_path = f"{zip_path}.tmp"

    abs_zip = os.path.abspath(zip_path)
    abs_tmp = os.path.abspath(tmp_zip_path)
    abs_project_root = os.path.abspath(cfg.project_root)

    added_files = 0
    try:
        with zipfile.ZipFile(tmp_zip_path, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
            for mod_num in range(0, 12):
                m_dir = cfg.module_dir(mod_num)
                if not os.path.isdir(m_dir):
                    continue
                for root, _, files in os.walk(m_dir):
                    for file in sorted(files):
                        if file.lower().endswith(EXCLUDED_SUFFIXES):
                            continue
                        full_p = os.path.join(root, file)
                        abs_full = os.path.abspath(full_p)
                        if abs_full in (abs_zip, abs_tmp):
                            continue
                        if not os.path.isfile(full_p):
                            continue
                        rel_p = os.path.relpath(abs_full, abs_project_root)
                        try:
                            zf.write(full_p, arcname=rel_p)
                            added_files += 1
                        except OSError as e:
                            print(f"[UYARI] Arsivlenemedi ({rel_p}): {e}")

        if added_files > 0:
            if os.path.exists(zip_path):
                os.remove(zip_path)
            os.replace(tmp_zip_path, zip_path)
    finally:
        if os.path.exists(tmp_zip_path):
            try:
                os.remove(tmp_zip_path)
            except OSError:
                pass

    if added_files == 0:
        print(f"[UYARI] Modul 12 arsivine eklenecek dosya bulunamadi: {zip_path}")
    else:
        print(f"[OK] Modul 12 tamamlandi: {zip_path} ({added_files} dosya arsivlendi)")
