import json
import os
import shutil
import pandas as pd
import numpy as np
from src.config import PipelineConfig
from src.core.llm_client import UniversalLLMClient
from src.core.docx_utils import create_clean_docx


def _locate_input_excel(cfg: PipelineConfig) -> str:
    candidates = [
        cfg.input_excel,
        os.path.join(cfg.project_root, cfg.input_excel),
        os.path.join(cfg.module_dir(0), os.path.basename(cfg.input_excel)),
        os.path.join("00_Girdi", os.path.basename(cfg.input_excel)),
        os.path.join("data_input", os.path.basename(cfg.input_excel)),
    ]
    for path in candidates:
        if path and os.path.isfile(path):
            return path
    raise FileNotFoundError(
        f"Girdi Excel bulunamadi. Kontrol edilen yollar: {candidates}"
    )


def run_module_01(cfg: PipelineConfig, llm: UniversalLLMClient):
    out_dir = cfg.module_dir(1)
    raw_input = _locate_input_excel(cfg)

    # Ham veriyi salt okunur arsivle
    readonly_copy = os.path.join(out_dir, "Modul_01_Ham_Veri_SaltOkunur.xlsx")
    shutil.copy2(raw_input, readonly_copy)

    engine = "xlrd" if raw_input.lower().endswith(".xls") else "openpyxl"
    xl = pd.ExcelFile(raw_input, engine=engine)
    changelog = []
    schema_summary = {"sheets": {}}
    cleaned_sheets = {}

    for sheet in xl.sheet_names:
        df = xl.parse(sheet)
        orig_rows = len(df)
        df = df.dropna(how="all")
        if len(df) != orig_rows:
            changelog.append({
                "Sayfa": sheet,
                "Satir": "ALL",
                "Sutun": "ALL",
                "Eski_Deger": f"{orig_rows} satir",
                "Yeni_Deger": f"{len(df)} satir",
                "Gerekce": "Tamamen bos satirlar temizlendi",
            })

        # Tekrarli satirlari tespit et
        dup_count = int(df.duplicated().sum())
        if dup_count > 0:
            df = df.drop_duplicates()
            changelog.append({
                "Sayfa": sheet,
                "Satir": "DUPLICATES",
                "Sutun": "ALL",
                "Eski_Deger": f"{dup_count} tekrar",
                "Yeni_Deger": "0 tekrar",
                "Gerekce": "Birebir tekrarlayan kayitlar cikarildi",
            })

        sheet_info = {"n_rows": len(df), "n_cols": len(df.columns), "columns": {}}
        for col in df.columns:
            s = df[col]
            missing = int(s.isna().sum())
            dtype = str(s.dtype)
            col_meta = {
                "dtype": dtype,
                "missing_count": missing,
                "missing_pct": round(missing / max(len(df), 1) * 100, 2),
            }
            if pd.api.types.is_numeric_dtype(s):
                q1, q3 = s.quantile(0.25), s.quantile(0.75)
                iqr = q3 - q1
                outliers = int(((s < (q1 - 3 * iqr)) | (s > (q3 + 3 * iqr))).sum())
                col_meta.update({
                    "mean": round(float(s.mean()), 4) if not s.isna().all() else None,
                    "std": round(float(s.std()), 4) if not s.isna().all() else None,
                    "min": round(float(s.min()), 4) if not s.isna().all() else None,
                    "max": round(float(s.max()), 4) if not s.isna().all() else None,
                    "extreme_outliers_3iqr": outliers,
                })
            else:
                col_meta["unique_categories"] = int(s.nunique(dropna=True))
                col_meta["sample_values"] = [str(v) for v in s.dropna().unique()[:10]]
            sheet_info["columns"][str(col)] = col_meta

        schema_summary["sheets"][sheet] = sheet_info
        cleaned_sheets[sheet] = df

    # Temiz veri ve degisiklik gunlugu kaydet
    clean_xlsx = os.path.join(out_dir, "Modul_01_Temiz_Veri.xlsx")
    with pd.ExcelWriter(clean_xlsx, engine="openpyxl") as writer:
        for sheet, cdf in cleaned_sheets.items():
            cdf.to_excel(writer, sheet_name=sheet[:31], index=False)

    log_xlsx = os.path.join(out_dir, "Modul_01_Degisiklik_Gunlugu.xlsx")
    pd.DataFrame(changelog or [{"Bilgi": "Otomatik degisiklik yapilmadi"}]).to_excel(log_xlsx, index=False)

    summary_json = os.path.join(out_dir, "Modul_01_Veri_Ozeti.json")
    with open(summary_json, "w", encoding="utf-8") as f:
        json.dump(schema_summary, f, ensure_ascii=False, indent=2)

    # Literatur normlarina gore kritik denetim raporu uret
    sys_p = "Sen sert bir SCIE alan editoru ve veri bilimcisin. Verilen veri semasini guncel literatur normlarina gore denetle."
    usr_p = (
        f"Hedef Dergi: {cfg.target_journal}\n"
        f"Veri Semasi Ozeti:\n{json.dumps(schema_summary, ensure_ascii=False)}\n\n"
        "Eksik verileri, orneklem yeterliligini, birim/olcek risklerini ve istatistiksel kisitlari madde madde raporla."
    )
    audit_text = llm.generate_text(sys_p, usr_p)

    create_clean_docx(
        "MODUL 01: VERI VE LITERATUR DENETIM RAPORU",
        audit_text.split("\n\n"),
        os.path.join(out_dir, "Modul_01_Denetim_Raporu.docx"),
    )
    print("[OK] Modul 01 tamamlandi. YAZAR ONAY KAPISI: Lutfen Modul_01_Temiz_Veri.xlsx ve Denetim Raporunu inceleyin.")
