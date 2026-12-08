import glob
import json
import os
import shutil
import subprocess

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats

from src.config import PipelineConfig
from src.core.docx_utils import create_clean_docx
from src.core.llm_client import UniversalLLMClient

NON_OUTCOME_KEYWORDS = ("id", "year", "yıl", "yil", "no", "code", "kod", "replicate", "tekerrur", "tekerrür")


def _is_analysis_numeric(series: pd.Series, col_name: str) -> bool:
    if not pd.api.types.is_numeric_dtype(series):
        return False
    lowered = str(col_name).strip().lower()
    if any(lowered == kw or lowered.startswith(kw + "_") or lowered.endswith("_" + kw) for kw in NON_OUTCOME_KEYWORDS):
        return False
    return series.dropna().nunique() > 1


def _find_r_script() -> str:
    preferred = os.path.join("r_scripts", "bivariate_kde.R")
    if os.path.isfile(preferred):
        return preferred
    candidates = sorted(glob.glob(os.path.join("r_scripts", "*.R"))) + sorted(glob.glob(os.path.join("r_scripts", "*.r")))
    return candidates[0] if candidates else ""


def _select_best_pair(df: pd.DataFrame, num_cols: list[str]) -> tuple[str, str]:
    if len(num_cols) < 2:
        return ("", "")
    corr = df[num_cols].corr(method="pearson").abs()
    best_pair = (num_cols[0], num_cols[1])
    best_r = -1.0
    for i in range(len(num_cols)):
        for j in range(i + 1, len(num_cols)):
            val = corr.iloc[i, j]
            if np.isfinite(val) and val > best_r:
                best_r = float(val)
                best_pair = (num_cols[i], num_cols[j])
    return best_pair


def _pick_best_sheet(xl: pd.ExcelFile) -> tuple[str, pd.DataFrame, list[str]]:
    fallback_sheet = xl.sheet_names[0]
    fallback_df = xl.parse(fallback_sheet)
    best_sheet = fallback_sheet
    best_df = fallback_df
    best_num_cols: list[str] = []

    for sname in xl.sheet_names:
        cand_df = xl.parse(sname)
        cand_num = [c for c in cand_df.columns if _is_analysis_numeric(cand_df[c], c)]
        if len(cand_num) > len(best_num_cols):
            best_sheet = sname
            best_df = cand_df
            best_num_cols = cand_num

    return best_sheet, best_df, best_num_cols


def run_module_02(cfg: PipelineConfig, llm: UniversalLLMClient):
    in_dir = cfg.module_dir(1)
    out_dir = cfg.module_dir(2)
    fig_dir = os.path.join(out_dir, "Modul_02_Figurler")
    os.makedirs(fig_dir, exist_ok=True)

    clean_xlsx = os.path.join(in_dir, "Modul_01_Temiz_Veri.xlsx")
    with open(os.path.join(in_dir, "Modul_01_Veri_Ozeti.json"), "r", encoding="utf-8") as f:
        schema = json.load(f)

    xl = pd.ExcelFile(clean_xlsx)
    first_sheet, df, num_cols = _pick_best_sheet(xl)
    cat_cols = [c for c in df.select_dtypes(exclude=[np.number]).columns if 2 <= df[c].nunique(dropna=True) <= 15]

    locked_stats = {
        "sheet": first_sheet,
        "descriptive": {},
        "correlations": {},
        "group_tests": [],
        "figures": [],
        "tables": [],
    }

    # 1. Tanimlayici istatistikler
    if num_cols:
        desc = df[num_cols].describe().T[["count", "mean", "std", "min", "50%", "max"]]
        locked_stats["descriptive"] = json.loads(desc.to_json(orient="index"))

    # 2. Korelasyon matrisi
    if len(num_cols) >= 2:
        corr = df[num_cols].corr(method="pearson").fillna(0.0)
        locked_stats["correlations"] = json.loads(corr.to_json())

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
            "caption": "Pearson correlation matrix across quantitative study variables.",
        })

    # 3. Kategorik grup karsilastirmalari (ANOVA + Kruskal-Wallis)
    if cat_cols and num_cols:
        g_col = cat_cols[0]
        for y_col in num_cols[:6]:
            groups = [grp[y_col].dropna().values for _, grp in df.groupby(g_col) if len(grp[y_col].dropna()) >= 2]
            if len(groups) >= 2 and any(np.std(g) > 0 for g in groups):
                f_stat, p_val = stats.f_oneway(*groups)
                kw_stat, kw_pval = stats.kruskal(*groups)
                if np.isfinite(f_stat) and np.isfinite(p_val):
                    locked_stats["group_tests"].append({
                        "factor": str(g_col),
                        "response": str(y_col),
                        "test": "One-Way ANOVA / Kruskal-Wallis",
                        "statistic": round(float(f_stat), 4),
                        "p_value": round(float(p_val), 6),
                        "kruskal_statistic": round(float(kw_stat), 4) if np.isfinite(kw_stat) else None,
                        "kruskal_p_value": round(float(kw_pval), 6) if np.isfinite(kw_pval) else None,
                    })

        # En belirgin fark gosteren degisken icin 600 DPI kutu grafigi
        if locked_stats["group_tests"]:
            best_test = min(locked_stats["group_tests"], key=lambda x: x["p_value"])
            best_y = best_test["response"]
            grouped_data = [grp[best_y].dropna().values for _, grp in df.groupby(g_col) if len(grp[best_y].dropna()) >= 1]
            labels = [str(k) for k, grp in df.groupby(g_col) if len(grp[best_y].dropna()) >= 1]
            if len(grouped_data) >= 2:
                fig, ax = plt.subplots(figsize=(7.5, 5), dpi=cfg.figure_dpi)
                ax.boxplot(grouped_data, tick_labels=labels, patch_artist=True)
                ax.set_xlabel(str(g_col), fontsize=9)
                ax.set_ylabel(str(best_y), fontsize=9)
                ax.grid(True, linestyle="--", alpha=0.35)
                plt.tight_layout()
                fig2_path = os.path.join(fig_dir, "Figure_02_Group_Comparison.png")
                plt.savefig(fig2_path, dpi=cfg.figure_dpi, facecolor="white")
                plt.close(fig)
                locked_stats["figures"].append({
                    "figure_id": "Figure 2",
                    "file": "Figure_02_Group_Comparison.png",
                    "caption": f"Distribution of {best_y} across {g_col} groups (p = {best_test['p_value']}).",
                })

    # 4. R (ggplot2) 600 DPI Bivariate Kernel Density Grafigi
    r_script_path = _find_r_script()
    if r_script_path and shutil.which("Rscript") and len(num_cols) >= 2:
        x_col, y_col = _select_best_pair(df, num_cols)
        pair_df = df[[x_col, y_col]].dropna().rename(columns={x_col: "X_Var", y_col: "Y_Var"})
        if len(pair_df) >= 5:
            r_csv_path = os.path.join(fig_dir, "bivariate_kde_input.csv")
            r_png_path = os.path.join(fig_dir, "Figure_03_Bivariate_KDE.png")
            r_pdf_path = os.path.join(fig_dir, "Figure_03_Bivariate_KDE.pdf")
            pair_df.to_csv(r_csv_path, index=False)

            cmd = [
                "Rscript",
                r_script_path,
                r_csv_path,
                r_png_path,
                r_pdf_path,
                str(x_col),
                str(y_col),
            ]
            res = subprocess.run(cmd, capture_output=True, text=True, check=False)
            if res.returncode == 0 and os.path.isfile(r_png_path):
                fig_num = len(locked_stats["figures"]) + 1
                locked_stats["figures"].append({
                    "figure_id": f"Figure {fig_num}",
                    "file": "Figure_03_Bivariate_KDE.png",
                    "pdf_file": "Figure_03_Bivariate_KDE.pdf",
                    "caption": f"Bivariate kernel density topology and non-parametric LOESS trajectory between {x_col} and {y_col}.",
                })
            else:
                print(f"[UYARI] Rscript grafik uretimi basarisiz ({r_script_path}): {res.stderr.strip()}")

    # Istatistik tablolarini Excel olarak kaydet (en az bir gorunur sayfa garantili)
    stat_xlsx = os.path.join(out_dir, "Modul_02_Istatistik_Tablolari.xlsx")
    with pd.ExcelWriter(stat_xlsx, engine="openpyxl") as writer:
        wrote_sheet = False
        if num_cols:
            df[num_cols].describe().T.to_excel(writer, sheet_name="Table_1_Descriptive")
            wrote_sheet = True
        if len(num_cols) >= 2:
            df[num_cols].corr().to_excel(writer, sheet_name="Table_2_Correlations")
            wrote_sheet = True
        if locked_stats["group_tests"]:
            pd.DataFrame(locked_stats["group_tests"]).to_excel(writer, sheet_name="Table_3_ANOVA", index=False)
            wrote_sheet = True
        if not wrote_sheet:
            pd.DataFrame({
                "Sheet": [first_sheet],
                "Rows": [len(df)],
                "Columns": [len(df.columns)],
                "Note": ["Sayisal analiz sutunu tespit edilemedi; ham sutun ozeti kaydedildi."],
            }).to_excel(writer, sheet_name="Summary_Info", index=False)

    # Kapsam ve Gap belirleme (LLM)
    scope_plan = llm.generate_json(
        "Sen SCIE dergileri icin makale kurgulayan basarastirmacisin. Yalnizca mevcut istatistiklerin tasiyabilecegi gercekci makale kapsamini ve literatur boslugunu (gap) JSON olarak cikar.",
        f"Hedef Dergi: {cfg.target_journal}\nSema: {json.dumps(schema, ensure_ascii=False)}\nKilitli Istatistikler: {json.dumps(locked_stats, ensure_ascii=False)}",
    )
    locked_stats["scope_and_gap"] = scope_plan

    with open(os.path.join(out_dir, "Modul_02_Analiz_Kilidi.json"), "w", encoding="utf-8") as f:
        json.dump(locked_stats, f, ensure_ascii=False, indent=2)

    formatted_paragraphs = [
        f"{k.replace('_', ' ').title()}: {json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else v}"
        for k, v in scope_plan.items()
    ]
    create_clean_docx(
        "MODUL 02: KAPSAM, LITERATUR BOSLUGU VE ISTATISTIKSEL ANALIZ RAPORU",
        formatted_paragraphs,
        os.path.join(out_dir, "Modul_02_Kapsam_ve_Analiz.docx"),
    )
    print("[OK] Modul 02 tamamlandi. Modul_02_Analiz_Kilidi.json olusturuldu.")
