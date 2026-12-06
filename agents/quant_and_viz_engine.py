"""
Istatistiksel Modelleme ve 600 DPI Ekstrem Yayin Grafik Motoru
- Literatur-uyumlu duzenlenmis Excel verisi uzerinden calisir
- Her hakem turunda Excel guncellenirse istatistikleri ve 600 DPI grafikleri yeniden uretir
"""
import subprocess
import shutil
import logging
from pathlib import Path
from typing import Dict, Any, List, Optional

import numpy as np
import pandas as pd
from scipy import stats
import statsmodels.api as sm
from statsmodels.stats.outliers_influence import variance_inflation_factor
from statsmodels.stats.multitest import multipletests
from sklearn.decomposition import PCA
from sklearn.preprocessing import StandardScaler

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.gridspec as gridspec
import seaborn as sns

import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter
from openpyxl.chart import BarChart, Reference

logger = logging.getLogger("Workstation.QuantViz")

plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "font.size": 9.5,
    "axes.titlesize": 10.5,
    "axes.titleweight": "bold",
    "axes.labelsize": 9.5,
    "xtick.labelsize": 8.5,
    "ytick.labelsize": 8.5,
    "legend.fontsize": 8.5,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.linewidth": 0.9,
    "savefig.bbox": "tight",
    "pdf.fonttype": 42,
    "ps.fonttype": 42
})

PALETTE_OKABE_ITO = ["#0072B2", "#D55E00", "#009E73", "#CC79A7", "#E69F00", "#56B4E9", "#000000"]


class QuantAndVizEngine:
    def __init__(self, dpi: int = 600):
        self.dpi = dpi

    def run_full_analysis_and_plots(self, df: pd.DataFrame, out_dir: Path) -> Dict[str, Any]:
        fig_dir = out_dir / "03_Figures_600DPI"
        fig_dir.mkdir(parents=True, exist_ok=True)
        stats_dir = out_dir / "02_Statistical_Reports"
        stats_dir.mkdir(parents=True, exist_ok=True)

        all_num = df.select_dtypes(include=[np.number]).columns.tolist()
        id_like = [c for c in all_num if c.lower() in ("id", "index", "row_id", "sira", "replicate", "tekerrur")]
        model_num = [c for c in all_num if c not in id_like and df[c].notna().sum() >= 8 and df[c].nunique() > 2]

        if len(model_num) < 2:
            raise ValueError("Istatistiksel modelleme icin en az 2 sayisal degisken gereklidir.")

        desc_df = self._compute_descriptive_table(df[model_num])
        corr_pearson, pval_fdr_df, corr_pairs_df = self._compute_fdr_correlations(df[model_num])

        non_time_cols = [c for c in model_num if c.lower() not in ("year", "yil", "month", "ay")]
        target_col = non_time_cols[0] if non_time_cols else model_num[0]
        predictors = [c for c in non_time_cols if c != target_col][:6]
        if not predictors:
            predictors = [c for c in model_num if c != target_col][:6]

        reg_df, reg_meta, vif_df = self._fit_robust_ols_and_vif(df, target_col, predictors)
        group_col = self._pick_grouping_column(df, target_col)
        group_stats = self._compute_group_comparisons(df, group_col, model_num[:5])
        pca_info, pca_loadings_df, pca_scores = self._compute_pca(df[non_time_cols if len(non_time_cols) >= 3 else model_num])

        excel_path = stats_dir / "Statistical_Analysis_Report.xlsx"
        self._export_styled_excel(
            excel_path, desc_df, corr_pearson, pval_fdr_df, reg_df, vif_df, pca_loadings_df, group_stats
        )

        generated_figures: List[Dict[str, str]] = []
        generated_figures.append(
            self._plot_fig1_raincloud_and_distributions(df, target_col, predictors, group_col, fig_dir)
        )
        generated_figures.append(
            self._plot_fig2_correlation_and_vif(corr_pearson, pval_fdr_df, vif_df, fig_dir)
        )
        generated_figures.append(
            self._plot_fig3_regression_response_diagnostics(df, target_col, predictors, reg_meta, fig_dir)
        )
        if pca_scores is not None:
            generated_figures.append(
                self._plot_fig4_pca_biplot_regime(df, pca_scores, pca_loadings_df, pca_info, group_col, fig_dir)
            )

        r_fig = self._try_run_r_ggplot_engine(df, target_col, predictors[0], fig_dir)
        if r_fig:
            generated_figures.append(r_fig)

        return {
            "target_variable": target_col,
            "predictors": predictors,
            "grouping_variable": group_col,
            "descriptive_table": desc_df.to_dict(orient="records"),
            "top_correlations": corr_pairs_df.head(12).to_dict(orient="records"),
            "regression_summary": reg_meta,
            "regression_coefficients": reg_df.to_dict(orient="records"),
            "vif_table": vif_df.to_dict(orient="records"),
            "group_comparison": group_stats,
            "pca_summary": pca_info,
            "excel_report_path": str(excel_path),
            "figures": generated_figures
        }

    def _compute_descriptive_table(self, num_df: pd.DataFrame) -> pd.DataFrame:
        rows = []
        for col in num_df.columns:
            s = num_df[col].dropna()
            n = len(s)
            mean_v = float(s.mean())
            sd_v = float(s.std(ddof=1)) if n > 1 else 0.0
            med_v = float(s.median())
            iqr_v = float(s.quantile(0.75) - s.quantile(0.25))
            skew_v = float(stats.skew(s, bias=False)) if n > 3 else 0.0
            kurt_v = float(stats.kurtosis(s, bias=False)) if n > 3 else 0.0
            if 3 <= n <= 5000:
                _, p_norm = stats.shapiro(s)
                norm_test = "Shapiro-Wilk"
            elif n > 5000:
                _, p_norm = stats.normaltest(s)
                norm_test = "D'Agostino K2"
            else:
                p_norm, norm_test = np.nan, "N/A"
            rows.append({
                "Variable": col,
                "N": n,
                "Mean": round(mean_v, 4),
                "SD": round(sd_v, 4),
                "Median": round(med_v, 4),
                "IQR": round(iqr_v, 4),
                "Min": round(float(s.min()), 4),
                "Max": round(float(s.max()), 4),
                "Skewness": round(skew_v, 3),
                "Kurtosis": round(kurt_v, 3),
                "Normality_Test": norm_test,
                "Normality_p": round(float(p_norm), 5) if not np.isnan(p_norm) else np.nan
            })
        return pd.DataFrame(rows)

    def _compute_fdr_correlations(self, num_df: pd.DataFrame):
        cols = num_df.columns.tolist()
        k = len(cols)
        r_mat = pd.DataFrame(np.eye(k), index=cols, columns=cols)
        raw_p = []
        pair_records = []

        for i in range(k):
            for j in range(i + 1, k):
                sub = num_df[[cols[i], cols[j]]].dropna()
                if len(sub) >= 6:
                    r_p, p_p = stats.pearsonr(sub[cols[i]], sub[cols[j]])
                    r_s, p_s = stats.spearmanr(sub[cols[i]], sub[cols[j]])
                else:
                    r_p, p_p, r_s, p_s = 0.0, 1.0, 0.0, 1.0
                r_mat.iloc[i, j] = r_mat.iloc[j, i] = r_p
                raw_p.append(p_p)
                pair_records.append({
                    "Var_A": cols[i],
                    "Var_B": cols[j],
                    "N_Pair": len(sub),
                    "Pearson_r": round(float(r_p), 4),
                    "Pearson_p_raw": float(p_p),
                    "Spearman_rho": round(float(r_s), 4),
                    "Spearman_p_raw": round(float(p_s), 5)
                })

        p_fdr_mat = pd.DataFrame(np.zeros((k, k)), index=cols, columns=cols)
        if raw_p:
            _, p_adj, _, _ = multipletests(raw_p, alpha=0.05, method="fdr_bh")
            idx = 0
            for i in range(k):
                for j in range(i + 1, k):
                    p_fdr_mat.iloc[i, j] = p_fdr_mat.iloc[j, i] = p_adj[idx]
                    pair_records[idx]["Pearson_p_FDR"] = round(float(p_adj[idx]), 5)
                    pair_records[idx]["Pearson_p_raw"] = round(pair_records[idx]["Pearson_p_raw"], 5)
                    idx += 1

        pairs_df = pd.DataFrame(pair_records)
        if not pairs_df.empty:
            pairs_df = pairs_df.reindex(pairs_df["Pearson_r"].abs().sort_values(ascending=False).index).reset_index(drop=True)
        return r_mat.round(4), p_fdr_mat.round(5), pairs_df

    def _fit_robust_ols_and_vif(self, df: pd.DataFrame, target: str, predictors: List[str]):
        sub = df[[target] + predictors].dropna()
        if len(sub) < len(predictors) + 5:
            predictors = predictors[:max(1, len(sub) - 6)]
            sub = df[[target] + predictors].dropna()

        y = sub[target]
        X = sm.add_constant(sub[predictors])
        model = sm.OLS(y, X).fit(cov_type="HC3")

        coef_rows = []
        conf = model.conf_int()
        for term in model.params.index:
            coef_rows.append({
                "Term": term,
                "Estimate_Beta": round(float(model.params[term]), 5),
                "Robust_SE_HC3": round(float(model.bse[term]), 5),
                "z_or_t_Stat": round(float(model.tvalues[term]), 4),
                "p_value": round(float(model.pvalues[term]), 5),
                "CI_95_Lower": round(float(conf.loc[term, 0]), 5),
                "CI_95_Upper": round(float(conf.loc[term, 1]), 5)
            })

        vif_rows = []
        if len(predictors) >= 2:
            X_vif = sm.add_constant(sub[predictors])
            for idx, col in enumerate(X_vif.columns):
                if col == "const":
                    continue
                val = variance_inflation_factor(X_vif.values, idx)
                vif_rows.append({"Predictor": col, "VIF": round(float(val), 3)})
        else:
            vif_rows.append({"Predictor": predictors[0], "VIF": 1.0})

        meta = {
            "dependent_variable": target,
            "n_observations": int(model.nobs),
            "r_squared": round(float(model.rsquared), 4),
            "adj_r_squared": round(float(model.rsquared_adj), 4),
            "f_statistic": round(float(model.fvalue), 4) if model.fvalue is not None else None,
            "f_pvalue": round(float(model.f_pvalue), 6) if model.f_pvalue is not None else None,
            "aic": round(float(model.aic), 2),
            "bic": round(float(model.bic), 2),
            "_fitted": model.fittedvalues.values,
            "_resid": model.resid.values,
            "_actual": y.values
        }
        return pd.DataFrame(coef_rows), meta, pd.DataFrame(vif_rows)

    def _pick_grouping_column(self, df: pd.DataFrame, target_col: str) -> Optional[str]:
        for col in df.columns:
            if col == target_col:
                continue
            nunique = df[col].nunique(dropna=True)
            if 2 <= nunique <= 8:
                counts = df[col].value_counts()
                if (counts >= 3).sum() >= 2:
                    return col
        return None

    def _compute_group_comparisons(self, df: pd.DataFrame, group_col: Optional[str], num_cols: List[str]) -> List[Dict[str, Any]]:
        if not group_col:
            return []
        results = []
        top_groups = df[group_col].value_counts().head(6).index.tolist()
        sub_df = df[df[group_col].isin(top_groups)]
        for col in num_cols:
            samples = [grp[col].dropna().values for _, grp in sub_df.groupby(group_col) if len(grp[col].dropna()) >= 3]
            if len(samples) >= 2:
                f_stat, p_anova = stats.f_oneway(*samples)
                kw_stat, p_kw = stats.kruskal(*samples)
                results.append({
                    "Variable": col,
                    "Grouping_Factor": group_col,
                    "K_Groups": len(samples),
                    "ANOVA_F": round(float(f_stat), 4),
                    "ANOVA_p": round(float(p_anova), 5),
                    "Kruskal_H": round(float(kw_stat), 4),
                    "Kruskal_p": round(float(p_kw), 5)
                })
        return results

    def _compute_pca(self, num_df: pd.DataFrame):
        clean = num_df.dropna()
        if clean.shape[1] < 3 or clean.shape[0] < 10:
            return {"enabled": False}, pd.DataFrame(), None

        n_comp = min(4, clean.shape[1])
        scaler = StandardScaler()
        scaled = scaler.fit_transform(clean.values)
        pca = PCA(n_components=n_comp, random_state=42)
        scores = pca.fit_transform(scaled)

        comp_names = [f"PC{i+1}" for i in range(n_comp)]
        loadings = pd.DataFrame(pca.components_.T, index=clean.columns, columns=comp_names).round(4).reset_index()
        loadings.rename(columns={"index": "Variable"}, inplace=True)

        info = {
            "enabled": True,
            "n_samples_complete": int(clean.shape[0]),
            "explained_variance_pct": [round(float(v * 100), 2) for v in pca.explained_variance_ratio_],
            "cumulative_variance_pct": [round(float(v * 100), 2) for v in np.cumsum(pca.explained_variance_ratio_)],
            "_index": clean.index
        }
        return info, loadings, scores

    def _save_multi_format(self, fig: plt.Figure, fig_dir: Path, stem: str) -> Dict[str, str]:
        png_path = fig_dir / f"{stem}.png"
        pdf_path = fig_dir / f"{stem}.pdf"
        svg_path = fig_dir / f"{stem}.svg"
        fig.savefig(png_path, dpi=self.dpi, facecolor="white")
        fig.savefig(pdf_path, facecolor="white")
        fig.savefig(svg_path, facecolor="white")
        plt.close(fig)
        return {"stem": stem, "png": str(png_path), "pdf": str(pdf_path), "svg": str(svg_path)}

    def _plot_fig1_raincloud_and_distributions(
        self, df: pd.DataFrame, target: str, predictors: List[str], group_col: Optional[str], fig_dir: Path
    ) -> Dict[str, str]:
        fig = plt.figure(figsize=(11.5, 5.2))
        gs = gridspec.GridSpec(1, 2, width_ratios=[1.25, 1.0], wspace=0.28)

        ax_a = fig.add_subplot(gs[0])
        if group_col:
            top_g = df[group_col].value_counts().head(5).index.tolist()
            sub = df[df[group_col].isin(top_g)][[group_col, target]].dropna()
            groups = [str(g) for g in top_g]
            data_arrays = [sub[sub[group_col] == g][target].values for g in top_g]
        else:
            cols_show = [target] + predictors[:3]
            groups = cols_show
            data_arrays = [
                ((df[c].dropna() - df[c].dropna().mean()) / (df[c].dropna().std() or 1.0)).values
                for c in cols_show
            ]

        positions = np.arange(len(data_arrays))
        parts = ax_a.violinplot(data_arrays, positions=positions, vert=False, widths=0.65, showmeans=False, showextrema=False)
        for idx, pc in enumerate(parts["bodies"]):
            m = np.mean(pc.get_paths()[0].vertices[:, 1])
            pc.get_paths()[0].vertices[:, 1] = np.clip(pc.get_paths()[0].vertices[:, 1], m, np.inf)
            pc.set_facecolor(PALETTE_OKABE_ITO[idx % len(PALETTE_OKABE_ITO)])
            pc.set_edgecolor("black")
            pc.set_alpha(0.65)

        ax_a.boxplot(
            data_arrays, positions=positions - 0.10, vert=False, widths=0.14,
            showfliers=False, patch_artist=True,
            boxprops=dict(facecolor="white", edgecolor="#222222", linewidth=1.0),
            medianprops=dict(color="#D55E00", linewidth=1.6)
        )
        rng = np.random.default_rng(42)
        for idx, arr in enumerate(data_arrays):
            sample_arr = arr if len(arr) <= 220 else rng.choice(arr, size=220, replace=False)
            jitter = rng.uniform(-0.26, -0.15, size=len(sample_arr))
            ax_a.scatter(
                sample_arr, np.full_like(sample_arr, positions[idx], dtype=float) + jitter,
                s=11, alpha=0.55, color=PALETTE_OKABE_ITO[idx % len(PALETTE_OKABE_ITO)], edgecolors="none"
            )

        ax_a.set_yticks(positions)
        ax_a.set_yticklabels([g[:22] for g in groups])
        ax_a.set_xlabel(target if group_col else "Standardized Z-Score Distribution")
        ax_a.set_title("(a) Empirical Half-Violin & Raincloud Regime Profile", loc="left")
        ax_a.grid(axis="x", linestyle="--", alpha=0.35)

        ax_b = fig.add_subplot(gs[1])
        s_targ = np.sort(df[target].dropna().values)
        ecdf_y = np.arange(1, len(s_targ) + 1) / len(s_targ)
        ax_b.step(s_targ, ecdf_y, where="post", color="#0072B2", linewidth=2.0, label="Empirical CDF")
        q25, q50, q75 = np.percentile(s_targ, [25, 50, 75])
        for qv, qlab, qcol in [(q25, "Q25", "#56B4E9"), (q50, "Median", "#D55E00"), (q75, "Q75", "#009E73")]:
            ax_b.axvline(qv, linestyle="--", linewidth=1.1, color=qcol, label=f"{qlab} = {qv:.2f}")
        ax_b.set_xlabel(target)
        ax_b.set_ylabel("Cumulative Probability F(x)")
        ax_b.set_title(f"(b) Quantile Structure of {target[:26]}", loc="left")
        ax_b.legend(frameon=True, facecolor="white", framealpha=0.9)
        ax_b.grid(linestyle="--", alpha=0.35)

        meta = self._save_multi_format(fig, fig_dir, "Fig1_Raincloud_and_Quantile_Regimes")
        meta["caption"] = (
            f"Figure 1. Multi-panel empirical distribution diagnostics: (a) half-violin kernel density, interquartile box, "
            f"and jittered observations; (b) empirical cumulative distribution function (ECDF) and quartile thresholds of {target}."
        )
        return meta

    def _plot_fig2_correlation_and_vif(
        self, corr_df: pd.DataFrame, p_fdr_df: pd.DataFrame, vif_df: pd.DataFrame, fig_dir: Path
    ) -> Dict[str, str]:
        fig = plt.figure(figsize=(11.8, 5.4))
        gs = gridspec.GridSpec(1, 2, width_ratios=[1.35, 0.9], wspace=0.32)

        ax_a = fig.add_subplot(gs[0])
        mask = np.triu(np.ones_like(corr_df, dtype=bool), k=1)
        annot_mat = np.empty(corr_df.shape, dtype=object)
        for i in range(corr_df.shape[0]):
            for j in range(corr_df.shape[1]):
                r_val = corr_df.iloc[i, j]
                p_val = p_fdr_df.iloc[i, j]
                stars = "***" if p_val < 0.001 else ("**" if p_val < 0.01 else ("*" if p_val < 0.05 else ""))
                annot_mat[i, j] = f"{r_val:.2f}{stars}" if i != j else "1.00"

        short_labels = [c[:18] for c in corr_df.columns]
        sns.heatmap(
            corr_df, mask=mask, cmap="RdBu_r", vmin=-1, vmax=1, center=0,
            annot=annot_mat, fmt="", annot_kws={"size": 7.5},
            xticklabels=short_labels, yticklabels=short_labels,
            cbar_kws={"shrink": 0.82, "label": "Pearson r (FDR-adjusted)"},
            linewidths=0.6, linecolor="white", ax=ax_a
        )
        ax_a.set_title("(a) FDR-Corrected Correlation Matrix (*p<0.05, **p<0.01, ***p<0.001)", loc="left")

        ax_b = fig.add_subplot(gs[1])
        vif_sorted = vif_df.sort_values("VIF", ascending=True)
        bars = ax_b.barh(
            [p[:20] for p in vif_sorted["Predictor"]],
            vif_sorted["VIF"],
            color=["#D55E00" if v > 5.0 else "#009E73" for v in vif_sorted["VIF"]],
            edgecolor="#222222", height=0.55
        )
        ax_b.axvline(5.0, color="#CC79A7", linestyle="--", linewidth=1.2, label="Moderate Collinearity (VIF = 5)")
        for bar in bars:
            w = bar.get_width()
            ax_b.text(w + 0.08, bar.get_y() + bar.get_height() / 2, f"{w:.2f}", va="center", fontsize=8)
        ax_b.set_xlabel("Variance Inflation Factor (VIF)")
        ax_b.set_title("(b) Multicollinearity Diagnostics", loc="left")
        ax_b.set_xlim(0, max(6.0, float(vif_sorted["VIF"].max()) * 1.22))
        ax_b.legend(loc="lower right", frameon=True)
        ax_b.grid(axis="x", linestyle="--", alpha=0.35)

        meta = self._save_multi_format(fig, fig_dir, "Fig2_FDR_Correlation_and_Collinearity")
        meta["caption"] = (
            "Figure 2. Multivariate association and collinearity structure: (a) lower-triangular Pearson correlation matrix "
            "with Benjamini-Hochberg false discovery rate (FDR) significance markers; (b) predictor Variance Inflation Factor (VIF) profile."
        )
        return meta

    def _plot_fig3_regression_response_diagnostics(
        self, df: pd.DataFrame, target: str, predictors: List[str], reg_meta: Dict[str, Any], fig_dir: Path
    ) -> Dict[str, str]:
        fig = plt.figure(figsize=(11.8, 8.6))
        gs = gridspec.GridSpec(2, 2, hspace=0.34, wspace=0.28)

        lead_x = predictors[0]
        sub_xy = df[[lead_x, target]].dropna()

        ax_a = fig.add_subplot(gs[0, 0])
        sns.regplot(
            data=sub_xy, x=lead_x, y=target, ax=ax_a,
            scatter_kws={"s": 22, "alpha": 0.55, "color": "#0072B2"},
            line_kws={"color": "#D55E00", "linewidth": 2.0, "label": "Linear Fit (95% CI)"}
        )
        sns.regplot(
            data=sub_xy, x=lead_x, y=target, ax=ax_a, lowess=True, scatter=False,
            line_kws={"color": "#009E73", "linestyle": "--", "linewidth": 1.8, "label": "LOWESS Smooth"}
        )
        ax_a.set_title(f"(a) Coupling of {target[:20]} vs. {lead_x[:20]}", loc="left")
        ax_a.legend(frameon=True)
        ax_a.grid(linestyle="--", alpha=0.35)

        ax_b = fig.add_subplot(gs[0, 1])
        actual = reg_meta["_actual"]
        fitted = reg_meta["_fitted"]
        ax_b.scatter(actual, fitted, s=24, alpha=0.6, color="#56B4E9", edgecolor="#0072B2", linewidth=0.5)
        lims = [min(actual.min(), fitted.min()), max(actual.max(), fitted.max())]
        ax_b.plot(lims, lims, "k--", linewidth=1.4, label="1:1 Exact Agreement")
        ax_b.set_xlabel(f"Observed {target[:24]}")
        ax_b.set_ylabel(f"Predicted {target[:24]}")
        ax_b.set_title(
            f"(b) Model Calibration (R² = {reg_meta['r_squared']:.3f}, Adj. R² = {reg_meta['adj_r_squared']:.3f})",
            loc="left"
        )
        ax_b.legend(frameon=True)
        ax_b.grid(linestyle="--", alpha=0.35)

        ax_c = fig.add_subplot(gs[1, 0])
        resid = reg_meta["_resid"]
        std_resid = (resid - np.mean(resid)) / (np.std(resid) or 1.0)
        ax_c.scatter(fitted, std_resid, s=22, alpha=0.6, color="#CC79A7", edgecolor="none")
        ax_c.axhline(0, color="black", linestyle="-", linewidth=1.1)
        ax_c.axhline(2.0, color="#D55E00", linestyle="--", linewidth=0.9)
        ax_c.axhline(-2.0, color="#D55E00", linestyle="--", linewidth=0.9)
        ax_c.set_xlabel("Fitted Values")
        ax_c.set_ylabel("Standardized Residuals")
        ax_c.set_title("(c) Residual Homoscedasticity Envelope (±2 SD)", loc="left")
        ax_c.grid(linestyle="--", alpha=0.35)

        ax_d = fig.add_subplot(gs[1, 1])
        (osm, osr), (slope, intercept, r_qq) = stats.probplot(std_resid, dist="norm")
        ax_d.scatter(osm, osr, s=20, alpha=0.65, color="#009E73")
        ax_d.plot(osm, slope * osm + intercept, color="#D55E00", linewidth=1.8, label=f"Normal Line (r = {r_qq:.3f})")
        ax_d.set_xlabel("Theoretical Normal Quantiles")
        ax_d.set_ylabel("Sample Residual Quantiles")
        ax_d.set_title("(d) Normal Q-Q Residual Verification", loc="left")
        ax_d.legend(frameon=True)
        ax_d.grid(linestyle="--", alpha=0.35)

        reg_meta.pop("_fitted", None)
        reg_meta.pop("_resid", None)
        reg_meta.pop("_actual", None)

        meta = self._save_multi_format(fig, fig_dir, "Fig3_Regression_Response_and_Diagnostics")
        meta["caption"] = (
            f"Figure 3. Robust HC3 regression response and diagnostic suite for {target}: (a) bivariate linear and non-parametric "
            f"LOWESS trajectory against {lead_x}; (b) observed versus model-predicted agreement; (c) standardized residuals versus "
            "fitted values; and (d) normal quantile-quantile (Q-Q) verification."
        )
        return meta

    def _plot_fig4_pca_biplot_regime(
        self, df: pd.DataFrame, scores: np.ndarray, loadings_df: pd.DataFrame,
        pca_info: Dict[str, Any], group_col: Optional[str], fig_dir: Path
    ) -> Dict[str, str]:
        fig = plt.figure(figsize=(11.6, 5.2))
        gs = gridspec.GridSpec(1, 2, width_ratios=[1.35, 0.85], wspace=0.28)

        ax_a = fig.add_subplot(gs[0])
        idx_clean = pca_info.pop("_index", None)
        ev = pca_info["explained_variance_pct"]

        if group_col and idx_clean is not None:
            grp_series = df.loc[idx_clean, group_col].astype(str)
            top_g = grp_series.value_counts().head(5).index.tolist()
            for gi, gname in enumerate(top_g):
                m = (grp_series == gname).values
                ax_a.scatter(
                    scores[m, 0], scores[m, 1], s=26, alpha=0.7,
                    color=PALETTE_OKABE_ITO[gi % len(PALETTE_OKABE_ITO)], label=gname[:18]
                )
            ax_a.legend(title=group_col[:18], frameon=True)
        else:
            ax_a.scatter(scores[:, 0], scores[:, 1], s=24, alpha=0.65, color="#0072B2")

        scale_x = np.percentile(np.abs(scores[:, 0]), 90) * 0.85
        scale_y = np.percentile(np.abs(scores[:, 1]), 90) * 0.85
        for _, row in loadings_df.head(7).iterrows():
            vx = row["PC1"] * scale_x
            vy = row["PC2"] * scale_y
            ax_a.arrow(0, 0, vx, vy, color="#D55E00", alpha=0.85, head_width=0.08, linewidth=1.2, length_includes_head=True)
            ax_a.text(vx * 1.09, vy * 1.09, str(row["Variable"])[:16], fontsize=8, fontweight="bold", color="#222222")

        ax_a.axhline(0, color="grey", linestyle=":", linewidth=0.9)
        ax_a.axvline(0, color="grey", linestyle=":", linewidth=0.9)
        ax_a.set_xlabel(f"PC1 ({ev[0]:.1f}% Explained Variance)")
        ax_a.set_ylabel(f"PC2 ({ev[1]:.1f}% Explained Variance)")
        ax_a.set_title("(a) Principal Component Ordination & Vector Biplot", loc="left")
        ax_a.grid(linestyle="--", alpha=0.3)

        ax_b = fig.add_subplot(gs[1])
        comps = [f"PC{i+1}" for i in range(len(ev))]
        cum_ev = pca_info["cumulative_variance_pct"]
        ax_b.bar(comps, ev, color="#0072B2", alpha=0.8, width=0.5, label="Individual Variance (%)")
        ax_b.plot(comps, cum_ev, color="#D55E00", marker="o", linewidth=2.0, label="Cumulative Variance (%)")
        ax_b.axhline(80.0, color="#009E73", linestyle="--", linewidth=1.0, label="80% Threshold")
        ax_b.set_ylabel("Variance Explained (%)")
        ax_b.set_ylim(0, 108)
        ax_b.set_title("(b) Eigenvalue Scree & Cumulative Trajectory", loc="left")
        ax_b.legend(frameon=True)
        ax_b.grid(axis="y", linestyle="--", alpha=0.35)

        meta = self._save_multi_format(fig, fig_dir, "Fig4_PCA_Ordination_Biplot")
        meta["caption"] = (
            f"Figure 4. Multivariate ordination in reduced dimensional space: (a) PC1-PC2 score and loading vector biplot "
            f"capturing {ev[0] + ev[1]:.1f}% of total variance; (b) individual and cumulative variance scree profile."
        )
        return meta

    def _try_run_r_ggplot_engine(self, df: pd.DataFrame, target: str, lead_x: str, fig_dir: Path) -> Optional[Dict[str, str]]:
        if not shutil.which("Rscript"):
            return None
        r_script = Path("r_scripts") / "extreme_joint_density.R"
        if not r_script.exists():
            return None
        tmp_csv = fig_dir / "_r_bridge.csv"
        sub = df[[lead_x, target]].dropna()
        sub.columns = ["X_Var", "Y_Var"]
        sub.to_csv(tmp_csv, index=False)
        out_png = fig_dir / "Fig5_R_Joint_Kernel_Contour.png"
        out_pdf = fig_dir / "Fig5_R_Joint_Kernel_Contour.pdf"
        try:
            subprocess.run(
                ["Rscript", str(r_script), str(tmp_csv), str(out_png), str(out_pdf), lead_x, target],
                check=True, capture_output=True, text=True, timeout=90
            )
            tmp_csv.unlink(missing_ok=True)
            if out_png.exists():
                return {
                    "stem": "Fig5_R_Joint_Kernel_Contour",
                    "png": str(out_png),
                    "pdf": str(out_pdf),
                    "svg": "",
                    "caption": (
                        f"Figure 5. Two-dimensional bivariate kernel density topology and marginal ridge profiles "
                        f"between {lead_x} and {target} rendered at 600 DPI."
                    )
                }
        except Exception as exc:
            logger.warning(f"Opsiyonel R grafik adimi atlandi: {exc}")
            tmp_csv.unlink(missing_ok=True)
        return None

    def _export_styled_excel(
        self, excel_path: Path, desc_df: pd.DataFrame, corr_df: pd.DataFrame,
        p_fdr_df: pd.DataFrame, reg_df: pd.DataFrame, vif_df: pd.DataFrame,
        pca_df: pd.DataFrame, group_stats: List[Dict[str, Any]]
    ):
        wb = openpyxl.Workbook()
        wb.remove(wb.active)

        sheets = [
            ("1_Descriptive_Stats", desc_df),
            ("2_Correlation_Pearson", corr_df.reset_index().rename(columns={"index": "Variable"})),
            ("3_Correlation_FDR_p", p_fdr_df.reset_index().rename(columns={"index": "Variable"})),
            ("4_Robust_OLS_Model", reg_df),
            ("5_Collinearity_VIF", vif_df),
        ]
        if not pca_df.empty:
            sheets.append(("6_PCA_Loadings", pca_df))
        if group_stats:
            sheets.append(("7_Group_ANOVA_Kruskal", pd.DataFrame(group_stats)))

        header_fill = PatternFill(start_color="1F3A52", end_color="1F3A52", fill_type="solid")
        zebra_fill = PatternFill(start_color="F4F7FA", end_color="F4F7FA", fill_type="solid")
        header_font = Font(name="Calibri", size=10.5, bold=True, color="FFFFFF")
        cell_font = Font(name="Calibri", size=10)
        thin_side = Side(border_style="thin", color="D9E1E8")
        border = Border(left=thin_side, right=thin_side, top=thin_side, bottom=thin_side)

        for title, frame in sheets:
            ws = wb.create_sheet(title=title)
            ws.views.sheetView[0].showGridLines = True
            cols = list(frame.columns)
            ws.append(cols)
            for col_idx in range(1, len(cols) + 1):
                c = ws.cell(row=1, column=col_idx)
                c.fill = header_fill
                c.font = header_font
                c.alignment = Alignment(horizontal="center", vertical="center")

            for r_idx, row in enumerate(frame.itertuples(index=False), start=2):
                ws.append(list(row))
                for c_idx in range(1, len(cols) + 1):
                    cell = ws.cell(row=r_idx, column=c_idx)
                    cell.font = cell_font
                    cell.border = border
                    if r_idx % 2 == 1:
                        cell.fill = zebra_fill
                    if isinstance(cell.value, float):
                        cell.number_format = "0.0000"

            ws.freeze_panes = "A2"
            ws.auto_filter.ref = ws.dimensions
            for col_idx, col_name in enumerate(cols, start=1):
                max_len = max([len(str(col_name))] + [len(str(v)) for v in frame.iloc[:, col_idx - 1].head(50)])
                ws.column_dimensions[get_column_letter(col_idx)].width = min(34, max(12, max_len + 4))

        # VIF sekmesine gomulu grafik ekle
        ws_vif = wb["5_Collinearity_VIF"]
        if len(vif_df) >= 1:
            v_chart = BarChart()
            v_chart.type = "bar"
            v_chart.title = "Predictor VIF Diagnostics"
            v_chart.y_axis.title = "VIF"
            d_ref = Reference(ws_vif, min_col=2, min_row=1, max_row=len(vif_df) + 1)
            c_ref = Reference(ws_vif, min_col=1, min_row=2, max_row=len(vif_df) + 1)
            v_chart.add_data(d_ref, titles_from_data=True)
            v_chart.set_categories(c_ref)
            v_chart.width = 14
            v_chart.height = 8
            ws_vif.add_chart(v_chart, "D2")

        wb.save(excel_path)
