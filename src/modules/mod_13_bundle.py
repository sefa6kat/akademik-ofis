import os
import shutil
import zipfile
from src.config import PipelineConfig


def run_module_13(cfg: PipelineConfig):
    out_dir = cfg.module_dir(13)
    os.makedirs(out_dir, exist_ok=True)
    zip_path = os.path.join(out_dir, "Modul_13_Yayin_Paketi.zip")
    tmp_zip_path = f"{zip_path}.tmp"

    targets = [
        (os.path.join(cfg.module_dir(11), "Modul_11_Final_Makale.docx"), "01_Makale/Modul_11_Final_Makale.docx"),
        (os.path.join(cfg.module_dir(11), "Modul_11_Kalite_Kontrol_Raporu.docx"), "01_Makale/Modul_11_Kalite_Kontrol_Raporu.docx"),
        (os.path.join(cfg.module_dir(1), "Modul_01_Temiz_Veri.xlsx"), "02_Veri_Setleri/Modul_01_Temiz_Veri.xlsx"),
        (os.path.join(cfg.module_dir(2), "Modul_02_Istatistik_Tablolari.xlsx"), "02_Veri_Setleri/Modul_02_Istatistik_Tablolari.xlsx"),
        (os.path.join(cfg.module_dir(9), "Modul_09_Atif_Dogrulama_Raporu.xlsx"), "04_Kaynakca_Dogrulama/Modul_09_Atif_Dogrulama_Raporu.xlsx"),
    ]

    added_files = 0
    try:
        with zipfile.ZipFile(tmp_zip_path, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
            for src_p, arc_p in targets:
                if os.path.isfile(src_p):
                    try:
                        zf.write(src_p, arcname=arc_p)
                        added_files += 1
                    except OSError as e:
                        print(f"[UYARI] Dosya pakete eklenemedi ({src_p}): {e}")

            fig_dir = os.path.join(cfg.module_dir(2), "Modul_02_Figurler")
            if os.path.isdir(fig_dir):
                for fname in sorted(os.listdir(fig_dir)):
                    if fname.endswith((".tmp", ".tar", ".tar.gz")):
                        continue
                    f_path = os.path.join(fig_dir, fname)
                    if os.path.isfile(f_path):
                        try:
                            zf.write(f_path, arcname=f"03_Figurler_600DPI/{fname}")
                            added_files += 1
                        except OSError as e:
                            print(f"[UYARI] Figur pakete eklenemedi ({f_path}): {e}")

        if os.path.exists(zip_path):
            os.remove(zip_path)
        os.replace(tmp_zip_path, zip_path)
    finally:
        if os.path.exists(tmp_zip_path):
            try:
                os.remove(tmp_zip_path)
            except OSError:
                pass

    bundle_dir = "output_bundle"
    os.makedirs(bundle_dir, exist_ok=True)
    bundle_zip_path = os.path.join(bundle_dir, "Modul_13_Yayin_Paketi.zip")
    try:
        shutil.copy2(zip_path, bundle_zip_path)
    except OSError as e:
        print(f"[UYARI] output_bundle kopyalama basarisiz: {e}")

    if added_files == 0:
        print(f"[UYARI] Modul 13 paketine eklenecek hedef dosya bulunamadi: {zip_path}")
    else:
        print(f"[OK] Modul 13 tamamlandi: {zip_path} ({added_files} dosya paketlendi)")
