import json
import os
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
from scipy import stats
from src.config import PipelineConfig
from src.core.llm_client import UniversalLLMClient
from src.core.docx_utils import create_clean_docx

def run_module_02(cfg: PipelineConfig, llm: UniversalLLMClient):
    in_dir = cfg.module_dir(1)
    out_dir = cfg.module_dir(2)
    fig_dir = os.path.join(out_dir, "Modul_02_Figurler")
    os.makedirs(fig_dir, exist_ok=True)

    clean_xlsx = os.path.join(in_dir, "Modul_01_Temiz_Veri.xlsx")
    with open(os.path.join(in_dir, "Modul_01_Veri_Ozeti.json"), "r", encoding="utf-8") as f:
        schema = json.load(f)

    xl = pd.ExcelFile(clean_xlsx)
    first_sheet = xl.sheet_names[0]
    df = xl.parse(first_sheet)

    num_cols = df.select_dtypes(include=[np.number]).columns.tolist()
    cat_cols = df.select_dtypes(exclude=[np.number]).columns.tolist()

    locked_stats = {"sheet": first_sheet, "descriptive": {}, "correlations": {}, "group_tests": [], "figures": [], "tables": []}

    # 1. Tanimlayici istatistikler
    if num_cols:
        desc = df[num_cols].describe().T[["count", "mean", "std", "min", "50%", "max"]]
        locked_stats["descriptive"] = json.loads(desc.to_json(orient="index"))

    # 2. Korelasyon matrisi
    if len(num_cols) >= 2:
        corr = df[num_cols].corr(method="pearson")
        locked_stats["correlations"] = json.loads(corr.to_json())

        # 600 DPI Korelasyon Isi Haritasi (Beyaz arka plan, CAD/Akademik stil)
        fig, ax = plt.subplots(figsize=(8, 6), dpi=cfg.figure_dpi)
        cax = ax.imshow(corr.values, cmap="RdBu_r", vmin=-1, vmax=1)
        ax.set_xticks(range(len(num_cols)))
        ax.set_yticks(range(len(num_cols)))
        ax.set_xticklabels(num_cols, rotation=45, ha="right", fontsize=8)
        ax.set_yticklabels(num_cols, fontsize=8)
        fig.colorbar(cax, ax=ax, fraction=0.046, pad=0.04)
        plt.tight_layout()
        fig1_path = os.path.join(fig_dir, "Figure_01_Correlation_Matrix.png")
        plt.savefig(fig1_path, dpi=cfg.figure_dpi, facecolor="white")
        plt.close(fig)
        locked_stats["figures"].append({
            "figure_id": "Figure 1",
            "file": "Figure_01_Correlation_Matrix.png",
            "caption": "Pearson correlation matrix across quantitative study variables."
        })

    # 3. Kategorik grup karsilastirmalari (ANOVA / Kruskal)
    if cat_cols and num_cols:
        g_col = cat_cols[0]
        if 2 <= df[g_col].nunique() <= 15:
            for y_col in num_cols[:5]:
                groups = [grp[y_col].dropna().values for _, grp in df.groupby(g_col) if len(grp[y_col].dropna()) >= 2]
                if len(groups) >= 2:
                    f_stat, p_val = stats.f_oneway(*groups)
                    locked_stats["group_tests"].append({
                        "factor": g_col, "response": y_col, "test": "One-Way ANOVA",
                        "statistic": round(float(f_stat), 4), "p_value": round(float(p_val), 6)
                    })

    # Istatistik tablolarini Excel olarak kaydet
    stat_xlsx = os.path.join(out_dir, "Modul_02_Istatistik_Tablolari.xlsx")
    with pd.ExcelWriter(stat_xlsx, engine="openpyxl") as writer:
        if num_cols:
            df[num_cols].describe().T.to_excel(writer, sheet_name="Table_1_Descriptive")
        if len(num_cols) >= 2:
            df[num_cols].corr().to_excel(writer, sheet_name="Table_2_Correlations")
        if locked_stats["group_tests"]:
            pd.DataFrame(locked_stats["group_tests"]).to_excel(writer, sheet_name="Table_3_ANOVA", index=False)

    # Kapsam ve Gap belirleme (LLM)
    scope_plan = llm.generate_json(
        "Sen SCIE dergileri icin makale kurgulayan basarastirmacisin. Yalnizca mevcut istatistiklerin tasiyabilecegi gercekci makale kapsamini ve literatur boslugunu (gap) JSON olarak cikar.",
        f"Hedef Dergi: {cfg.target_journal}\nSema: {json.dumps(schema)}\nKilitli Istatistikler: {json.dumps(locked_stats)}"
    )
    locked_stats["scope_and_gap"] = scope_plan

    with open(os.path.join(out_dir, "Modul_02_Analiz_Kilidi.json"), "w", encoding="utf-8") as f:
        json.dump(locked_stats, f, ensure_ascii=False, indent=2)

    create_clean_docx("MODUL 02: KAPSAM, LITERATUR BOSLUGU VE ISTATISTIKSEL ANALIZ RAPORU",
                      [json.dumps(scope_plan, ensure_ascii=False, indent=2)],
                      os.path.join(out_dir, "Modul_02_Kapsam_ve_Analiz.docx"))
    print("[OK] Modul 02 tamamlandi. Modul_02_Analiz_Kilidi.json olusturuldu.")
