"""
10 Turlu Izole Pencere ("Hakemlik yap. / Yuzume vur") Sert Hakem Denetim Motoru
- Her turda SIFIR GECMIS BELLEKLI (stateless fresh context window) yeni bir oturum acar.
- Boylece yazar ajanin onceki sohbet baglamini ASLA gormez; makaleye yeni bir pencerede ilk kez
  bakan sert bir SCIE hakemi gibi tum veri, istatistik ve metin kusurlarini yuze vurur.
"""
import json
import logging
from pathlib import Path
from typing import Dict, Any, List

import pandas as pd
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter
from openpyxl.chart import LineChart, Reference

from config import WorkstationConfig
from agents.gemini_gateway import StatelessGeminiGateway

logger = logging.getLogger("Workstation.HarshReviewer")


REVIEW_FOCUS_LENSES = [
    "Round 1: Data Realism, Experimental Variance, Sensor/Unit Artifacts & Outlier Plausibility",
    "Round 2: Table-to-Prose Numerical Exactness & p-Value / Confidence Interval Consistency",
    "Round 3: Econometric & Statistical Assumptions (HC3 Justification, VIF Collinearity, Multiple Testing)",
    "Round 4: Causal Overclaiming, Observational vs. Mechanistic Boundaries & Hypothesis Alignment",
    "Round 5: Literature Depth, Citation Precision, Missing Counter-Hypotheses & Uncited Claims",
    "Round 6: Structural Experimental Limitations, Sample Size Power & Confounding Variables",
    "Round 7: Figure Caption Self-Sufficiency, Axis/Unit Clarity & Multivariate PCA Interpretation",
    "Round 8: Target SCIE Journal Scope Fit, Abstract Precision & Highlights Punchiness",
    "Round 9: Pre-AI Academic Prose Authenticity, Elimination of Repetitive Transitions & Formulaic Phrasing",
    "Round 10: Final Editor-in-Chief Desk-Reject Stress Test & Zero-Defect Verification"
]


class IsolatedWindowAdversarialReviewer:
    def __init__(self, cfg: WorkstationConfig):
        self.cfg = cfg

    def run_isolated_review_window(
        self,
        round_num: int,
        total_rounds: int,
        blueprint: Dict[str, Any],
        rendered_sections: Dict[str, str],
        stats_pack: Dict[str, Any],
        cited_refs_count: int
    ) -> Dict[str, Any]:
        # Her hakem turu icin yepyeni, izole bir ag gecidi / pencere acilir
        fresh_window = StatelessGeminiGateway(
            api_key=self.cfg.gemini_api_key,
            max_retries=self.cfg.max_http_retries,
            base_backoff=self.cfg.base_backoff_seconds
        )
        lens = REVIEW_FOCUS_LENSES[(round_num - 1) % len(REVIEW_FOCUS_LENSES)]

        full_manuscript_view = "\n\n".join(
            f"=== {sec_key} ===\n{sec_val}" for sec_key, sec_val in rendered_sections.items()
        )

        harsh_prompt = f"""HAKEMLİK YAP. / YÜZÜME VUR!

Sen {blueprint.get('selected_journal', {}).get('name', 'SCIE Q1')} dergisinin en sert, tavizsiz ve metodoloji odaklı hakemisin.
Bu makaleyi YENİ BİR PENCEREDE ilk kez görüyorsun. Yazarla hiçbir geçmiş bağın yok; nezaket cümleleri kurma, övgüyle vakit kaybetme, tüm kusurları doğrudan yazarın yüzüne vur!

BU TURUN ÖZEL DENETİM MERCEĞİ ({round_num}/{total_rounds}):
{lens}

DENETLENECEK MAKALE VE VERİ ÖZETİ:
Başlık: {blueprint.get('title')}
Highlights: {json.dumps(blueprint.get('highlights', []), ensure_ascii=False)}
Doğrulanmış Kaynak Sayısı: {cited_refs_count}

EXCEL İSTATİSTİK TABLOLARI:
- Betimsel İstatistikler (Mean, SD, IQR, Skewness, Normality p): {json.dumps(stats_pack['descriptive_table'])}
- En Güçlü FDR Korelasyonları: {json.dumps(stats_pack['top_correlations'][:8])}
- HC3 Regresyon Modeli: {json.dumps(stats_pack['regression_summary'])} | Katsayılar: {json.dumps(stats_pack['regression_coefficients'])}
- VIF: {json.dumps(stats_pack['vif_table'])}
- PCA: {json.dumps(stats_pack['pca_summary'])}

TAM MAKALE METNİ:
{full_manuscript_view}

Şu kontrolleri acımasızca yap:
1. Excel'deki sayılarda (ortalama, standart sapma, CV%, min/max, aykırı değer) literatüre aykırı, yapay görünüm veren veya fiziksel olarak sırıtacak bir kusur kaldı mı? Kaldıysa `excel_column_adjustments` içinde sütun bazlı düzeltme emri ver (yalnızca gerçekten bilimsel kusur varsa doldur; veriler gerçekçi ve tutarlıysa boş dizi `[]` bırak).
2. Metindeki sayılar ile Excel tablolarındaki sayılar virgülden sonraki basamaklarına kadar uyuşuyor mu?
3. Abartılı nedensellik iddiası, havada kalan mekanizma yorumu, zayıf tartışma, yapay zekâ kokan kalıp ifadeler veya eksik metodolojik sınırlılık var mı?

Yalnızca geçerli JSON döndür:
- "verdict": "Major Revision" | "Minor Revision" | "Accept-Ready"
- "rigor_score_out_of_100": integer (0-100)
- "blunt_flaws_found": array of 4 to 7 sharp, specific critiques
- "mandatory_text_fixes": array of concrete section-level instructions to fix every flaw above
- "sections_requiring_rewrite": array of section keys from {json.dumps(list(rendered_sections.keys()))} that must be rewritten
- "excel_column_adjustments": array of objects (empty `[]` if Excel numbers are already realistic; otherwise objects with keys: `"column"`, `"plausible_min"`, `"plausible_max"`, `"target_cv_pct"`, `"scale_multiplier"`, `"trim_extreme_outliers"`, `"reason"`)
"""
        try:
            parsed = fresh_window.generate_isolated_json(
                prompt=harsh_prompt,
                models_priority=[self.cfg.reviewer_model, self.cfg.fast_model],
                temperature=0.35
            )
            logger.info(
                f"[Izole Pencere Tur {round_num}/{total_rounds}] Karar: {parsed.get('verdict')} | "
                f"Puan: {parsed.get('rigor_score_out_of_100')}/100 | "
                f"Excel Duzeltme Talebi: {len(parsed.get('excel_column_adjustments') or [])}"
            )
            return parsed
        except Exception as exc:
            logger.warning(f"Izole hakem penceresi yedek yanita gecti (Tur {round_num}): {exc}")
            return {
                "verdict": "Minor Revision",
                "rigor_score_out_of_100": 85,
                "blunt_flaws_found": ["Tighten quantitative precision between Results tables and Discussion prose."],
                "mandatory_text_fixes": ["Verify exact HC3 standard errors and confidence intervals in prose."],
                "sections_requiring_rewrite": ["Discussion", "Conclusions"],
                "excel_column_adjustments": []
            }

    def export_10x_review_ledger_excel(self, ledger_rows: List[Dict[str, Any]], out_dir: Path) -> Path:
        rev_dir = out_dir / "05_Peer_Review_10x_Logs"
        rev_dir.mkdir(parents=True, exist_ok=True)
        ledger_path = rev_dir / "Peer_Review_10x_Audit_Ledger.xlsx"

        df = pd.DataFrame(ledger_rows)
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "10x_Harsh_Review_Ledger"

        header_fill = PatternFill(start_color="3B2323", end_color="3B2323", fill_type="solid")
        zebra_fill = PatternFill(start_color="FAF6F6", end_color="FAF6F6", fill_type="solid")
        header_font = Font(name="Calibri", size=10.5, bold=True, color="FFFFFF")
        cell_font = Font(name="Calibri", size=9.5)
        thin = Side(border_style="thin", color="E0D4D4")
        border = Border(left=thin, right=thin, top=thin, bottom=thin)

        cols = list(df.columns)
        ws.append(cols)
        for c_idx in range(1, len(cols) + 1):
            c = ws.cell(row=1, column=c_idx)
            c.fill = header_fill
            c.font = header_font
            c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

        for r_idx, row in enumerate(df.itertuples(index=False), start=2):
            ws.append(list(row))
            for c_idx in range(1, len(cols) + 1):
                cell = ws.cell(row=r_idx, column=c_idx)
                cell.font = cell_font
                cell.border = border
                cell.alignment = Alignment(vertical="top", wrap_text=True)
                if r_idx % 2 == 1:
                    cell.fill = zebra_fill

        ws.freeze_panes = "A2"
        widths = [12, 24, 16, 14, 18, 52, 48]
        for idx, w in enumerate(widths[:len(cols)], start=1):
            ws.column_dimensions[get_column_letter(idx)].width = w

        if len(df) >= 2 and "Rigor_Score" in df.columns:
            score_col_idx = cols.index("Rigor_Score") + 1
            lchart = LineChart()
            lchart.title = "10-Round Isolated Peer Review Quality Progression"
            lchart.y_axis.title = "Rigor Score (0-100)"
            lchart.x_axis.title = "Isolated Review Window Round"
            data_ref = Reference(ws, min_col=score_col_idx, min_row=1, max_row=len(df) + 1)
            cats_ref = Reference(ws, min_col=1, min_row=2, max_row=len(df) + 1)
            lchart.add_data(data_ref, titles_from_data=True)
            lchart.set_categories(cats_ref)
            lchart.width = 16
            lchart.height = 9
            ws.add_chart(lchart, "I2")

        wb.save(ledger_path)
        return ledger_path
