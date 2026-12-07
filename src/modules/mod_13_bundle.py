import os
import zipfile
from src.config import PipelineConfig

def run_module_13(cfg: PipelineConfig):
    out_dir = cfg.module_dir(13)
    zip_path = os.path.join(out_dir, "Modul_13_Yayin_Paketi.zip")
    targets = [
        (os.path.join(cfg.module_dir(11), "Modul_11_Final_Makale.docx"), "01_Makale/Modul_11_Final_Makale.docx"),
        (os.path.join(cfg.module_dir(1), "Modul_01_Temiz_Veri.xlsx"), "02_Veri_Setleri/Modul_01_Temiz_Veri.xlsx"),
        (os.path.join(cfg.module_dir(2), "Modul_02_Istatistik_Tablolari.xlsx"), "02_Veri_Setleri/Modul_02_Istatistik_Tablolari.xlsx"),
    ]
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for src_p, arc_p in targets:
            if os.path.exists(src_p):
                zf.write(src_p, arcname=arc_p)
        fig_dir = os.path.join(cfg.module_dir(2), "Modul_02_Figurler")
        if os.path.exists(fig_dir):
            for fname in os.listdir(fig_dir):
                zf.write(os.path.join(fig_dir, fname), arcname=f"03_Figurler_600DPI/{fname}")
    print(f"[OK] Modul 13 tamamlandi: {zip_path}")
