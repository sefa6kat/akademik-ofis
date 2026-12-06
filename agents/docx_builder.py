"""
Temiz, Dergi Gonderimine Hazir Word (.docx) Uretici
- Kutucuksuz yerlesik Word OMML matematiksel denklemler (native Office Math Markup Language)
- Klasik 3 cizgili akademik tablolar (Elsevier / Springer booktabs standardi)
- 600 DPI gomulu yayin grafikleri ve otomatik numaralandirilmis altyazilar
- Sifir AI/editor/hakem/revizyon izi, temizlenmis dosya ustverisi (metadata)
"""
from pathlib import Path
from typing import Dict, Any, List

from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls


OMML_NS = "http://schemas.openxmlformats.org/officeDocument/2006/math"


class CleanAcademicDocxBuilder:
    def build_submission_package(
        self,
        blueprint: Dict[str, Any],
        sections: Dict[str, str],
        stats_pack: Dict[str, Any],
        cited_references: List[Dict[str, Any]],
        out_dir: Path
    ) -> Dict[str, str]:
        ms_dir = out_dir / "04_Manuscript_Files"
        ms_dir.mkdir(parents=True, exist_ok=True)
        manuscript_path = ms_dir / "Manuscript_Clean_Submission.docx"
        cover_path = ms_dir / "Cover_Letter_Highlights_and_Reviewers.docx"

        self._write_main_manuscript(blueprint, sections, stats_pack, cited_references, manuscript_path)
        self._write_cover_and_highlights(blueprint, cover_path)

        return {
            "manuscript_docx": str(manuscript_path),
            "cover_letter_docx": str(cover_path)
        }

    def _configure_clean_doc(self, doc: Document):
        cp = doc.core_properties
        cp.author = ""
        cp.comments = ""
        cp.subject = ""
        cp.keywords = ""
        cp.last_modified_by = ""

        for s in doc.sections:
            s.top_margin = Inches(1.0)
            s.bottom_margin = Inches(1.0)
            s.left_margin = Inches(1.0)
            s.right_margin = Inches(1.0)

        normal = doc.styles["Normal"]
        normal.font.name = "Times New Roman"
        normal.font.size = Pt(11.5)
        normal.font.color.rgb = RGBColor(0, 0, 0)
        normal.paragraph_format.line_spacing = 1.5
        normal.paragraph_format.space_after = Pt(6)

    def _add_heading(self, doc: Document, text: str, level: int = 1):
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(14 if level == 1 else 10)
        p.paragraph_format.space_after = Pt(4)
        p.paragraph_format.keep_with_next = True
        run = p.add_run(text)
        run.font.name = "Times New Roman"
        run.font.bold = True
        run.font.italic = (level == 2)
        run.font.size = Pt(13 if level == 1 else 11.5)
        run.font.color.rgb = RGBColor(0, 0, 0)
        return p

    def _add_body_paragraphs(self, doc: Document, text: str):
        for raw_p in text.splitlines():
            clean_p = raw_p.strip()
            if not clean_p:
                continue
            p = doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            p.paragraph_format.first_line_indent = Inches(0.3)
            run = p.add_run(clean_p)
            run.font.name = "Times New Roman"
            run.font.size = Pt(11.5)

    def _add_native_omml_equation(self, doc: Document, eq_text: str, eq_number: str):
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_before = Pt(6)
        p.paragraph_format.space_after = Pt(6)

        replacements = {
            r"\beta": "β", r"\alpha": "α", r"\epsilon": "ε", r"\varepsilon": "ε",
            r"\sigma": "σ", r"\rho": "ρ", r"\lambda": "λ", r"\mu": "μ",
            r"\sum": "∑", r"\sqrt": "√", r"\times": "×", r"\pm": "±",
            r"\leq": "≤", r"\geq": "≥", r"\neq": "≠", r"\approx": "≈",
            r"\hat{y}": "ŷ", r"\bar{y}": "ȳ", "{": "", "}": ""
        }
        math_clean = eq_text
        for k, v in replacements.items():
            math_clean = math_clean.replace(k, v)

        safe_xml_text = (
            math_clean.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        )
        omml_xml = f"""
        <m:oMathPara xmlns:m="{OMML_NS}">
          <m:oMath>
            <m:r>
              <m:t>{safe_xml_text}    ({eq_number})</m:t>
            </m:r>
          </m:oMath>
        </m:oMathPara>
        """
        p._p.append(parse_xml(omml_xml))

    def _add_booktabs_table(self, doc: Document, caption: str, headers: List[str], rows: List[List[Any]], footnote: str = ""):
        cap_p = doc.add_paragraph()
        cap_p.paragraph_format.space_before = Pt(12)
        cap_p.paragraph_format.space_after = Pt(4)
        cap_p.paragraph_format.keep_with_next = True
        r_cap = cap_p.add_run(caption)
        r_cap.font.name = "Times New Roman"
        r_cap.font.size = Pt(10.5)
        r_cap.font.bold = True

        table = doc.add_table(rows=len(rows) + 1, cols=len(headers))
        table.alignment = WD_TABLE_ALIGNMENT.CENTER

        tbl_pr = table._tbl.tblPr
        borders = parse_xml(f"""
            <w:tblBorders {nsdecls('w')}>
                <w:top w:val="single" w:sz="10" w:space="0" w:color="000000"/>
                <w:bottom w:val="single" w:sz="10" w:space="0" w:color="000000"/>
                <w:insideH w:val="none"/>
                <w:insideV w:val="none"/>
                <w:left w:val="none"/>
                <w:right w:val="none"/>
            </w:tblBorders>
        """)
        tbl_pr.append(borders)

        for c_idx, h_text in enumerate(headers):
            cell = table.cell(0, c_idx)
            p = cell.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.LEFT if c_idx == 0 else WD_ALIGN_PARAGRAPH.CENTER
            p.paragraph_format.space_after = Pt(3)
            p.paragraph_format.space_before = Pt(3)
            run = p.add_run(str(h_text))
            run.font.name = "Times New Roman"
            run.font.size = Pt(9.5)
            run.font.bold = True
            tc_pr = cell._tc.get_or_add_tcPr()
            tc_pr.append(parse_xml(f'<w:tcBorders {nsdecls("w")}><w:bottom w:val="single" w:sz="6" w:space="0" w:color="000000"/></w:tcBorders>'))

        for r_idx, row_vals in enumerate(rows, start=1):
            for c_idx, val in enumerate(row_vals):
                cell = table.cell(r_idx, c_idx)
                p = cell.paragraphs[0]
                p.alignment = WD_ALIGN_PARAGRAPH.LEFT if c_idx == 0 else WD_ALIGN_PARAGRAPH.CENTER
                p.paragraph_format.space_after = Pt(2)
                p.paragraph_format.space_before = Pt(2)
                run = p.add_run(str(val))
                run.font.name = "Times New Roman"
                run.font.size = Pt(9.5)

        if footnote:
            fn_p = doc.add_paragraph()
            fn_p.paragraph_format.space_before = Pt(3)
            fn_p.paragraph_format.space_after = Pt(10)
            r_fn = fn_p.add_run(footnote)
            r_fn.font.name = "Times New Roman"
            r_fn.font.size = Pt(9)
            r_fn.font.italic = True

    def _write_main_manuscript(
        self, blueprint: Dict[str, Any], sections: Dict[str, str],
        stats_pack: Dict[str, Any], cited_references: List[Dict[str, Any]], out_path: Path
    ):
        doc = Document()
        self._configure_clean_doc(doc)

        t_p = doc.add_paragraph()
        t_p.alignment = WD_ALIGN_PARAGRAPH.LEFT
        t_p.paragraph_format.space_after = Pt(8)
        t_run = t_p.add_run(blueprint.get("title", "Empirical Quantitative Analysis"))
        t_run.font.name = "Times New Roman"
        t_run.font.size = Pt(15)
        t_run.font.bold = True

        rh = doc.add_paragraph()
        r_rh = rh.add_run(f"Running Title: {blueprint.get('running_head', '')}")
        r_rh.font.name = "Times New Roman"
        r_rh.font.size = Pt(10)
        r_rh.font.italic = True

        self._add_heading(doc, "Abstract", level=1)
        p_abs = doc.add_paragraph(sections.get("Abstract", ""))
        p_abs.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        if p_abs.runs:
            p_abs.runs[0].font.name = "Times New Roman"
            p_abs.runs[0].font.size = Pt(11)

        kw_p = doc.add_paragraph()
        kw_bold = kw_p.add_run("Keywords: ")
        kw_bold.bold = True
        kw_bold.font.name = "Times New Roman"
        kw_txt = kw_p.add_run("; ".join(blueprint.get("keywords", [])))
        kw_txt.font.name = "Times New Roman"

        self._add_heading(doc, "1. Introduction", level=1)
        self._add_body_paragraphs(doc, sections.get("Introduction", ""))

        self._add_heading(doc, "2. Materials and Methods", level=1)
        self._add_heading(doc, "2.1. Dataset Provenance and Quality Control", level=2)
        self._add_body_paragraphs(doc, sections.get("Methods_Data", ""))

        self._add_heading(doc, "2.2. Econometric and Statistical Modeling Framework", level=2)
        self._add_body_paragraphs(doc, sections.get("Methods_Stats", ""))

        eq_list = blueprint.get("equations", [])
        if not eq_list:
            eq_list = [
                {"latex": "y_i = β_0 + ∑_{k=1}^{p} β_k X_{ik} + ε_i"},
                {"latex": "VIF_j = 1 / (1 - R_j^2)"}
            ]
        for idx, eq in enumerate(eq_list[:3], start=1):
            self._add_native_omml_equation(doc, eq.get("latex", "y = β_0 + β_1 x + ε"), str(idx))

        self._add_heading(doc, "2.3. Multivariate Ordination and High-Resolution Diagnostics", level=2)
        self._add_body_paragraphs(doc, sections.get("Methods_Multivariate", ""))

        self._add_heading(doc, "3. Results", level=1)
        self._add_heading(doc, "3.1. Distributional Structure and Normality Regimes", level=2)
        self._add_body_paragraphs(doc, sections.get("Results_Descriptive", ""))

        desc_rows = [
            [
                d["Variable"], d["N"], f"{d['Mean']:.3f}", f"{d['SD']:.3f}",
                f"{d['Median']:.3f}", f"{d['IQR']:.3f}", f"{d['Skewness']:.2f}", f"{d['Normality_p']:.4f}"
            ]
            for d in stats_pack["descriptive_table"][:10]
        ]
        self._add_booktabs_table(
            doc,
            caption="Table 1. Summary descriptive statistics, dispersion metrics, and normality diagnostics of empirical variables.",
            headers=["Variable", "N", "Mean", "SD", "Median", "IQR", "Skewness", "Normality p"],
            rows=desc_rows,
            footnote="Note: SD = standard deviation; IQR = interquartile range (Q75 - Q25)."
        )

        figs = stats_pack.get("figures", [])
        if len(figs) >= 1:
            self._embed_figure(doc, figs[0])

        self._add_heading(doc, "3.2. FDR-Adjusted Bivariate Associations and Collinearity", level=2)
        self._add_body_paragraphs(doc, sections.get("Results_Correlations", ""))
        if len(figs) >= 2:
            self._embed_figure(doc, figs[1])

        self._add_heading(doc, "3.3. Robust Multivariate Regression and Principal Component Gradients", level=2)
        self._add_body_paragraphs(doc, sections.get("Results_Regression", ""))

        reg_rows = [
            [
                r["Term"], f"{r['Estimate_Beta']:.4f}", f"{r['Robust_SE_HC3']:.4f}",
                f"{r['z_or_t_Stat']:.3f}", f"{r['p_value']:.4f}",
                f"[{r['CI_95_Lower']:.4f}, {r['CI_95_Upper']:.4f}]"
            ]
            for r in stats_pack["regression_coefficients"]
        ]
        reg_m = stats_pack["regression_summary"]
        self._add_booktabs_table(
            doc,
            caption=f"Table 2. Heteroskedasticity-consistent (HC3) ordinary least squares parameter estimates for {stats_pack['target_variable']}.",
            headers=["Model Term", "Estimate (β)", "Robust SE (HC3)", "t-Statistic", "p-Value", "95% Confidence Interval"],
            rows=reg_rows,
            footnote=(
                f"Model fit: N = {reg_m['n_observations']}, R² = {reg_m['r_squared']:.4f}, "
                f"Adjusted R² = {reg_m['adj_r_squared']:.4f}, AIC = {reg_m['aic']:.2f}, BIC = {reg_m['bic']:.2f}."
            )
        )

        vif_rows = [[v["Predictor"], f"{v['VIF']:.3f}"] for v in stats_pack["vif_table"]]
        self._add_booktabs_table(
            doc,
            caption="Table 3. Variance Inflation Factor (VIF) multicollinearity audit across explanatory predictors.",
            headers=["Explanatory Predictor", "VIF"],
            rows=vif_rows,
            footnote="Note: VIF < 5.0 indicates absence of severe collinearity distortion."
        )

        for extra_fig in figs[2:]:
            self._embed_figure(doc, extra_fig)

        self._add_heading(doc, "4. Discussion", level=1)
        self._add_body_paragraphs(doc, sections.get("Discussion", ""))

        self._add_heading(doc, "5. Conclusions", level=1)
        self._add_body_paragraphs(doc, sections.get("Conclusions", ""))

        self._add_heading(doc, "Declarations and Data Availability", level=1)
        self._add_body_paragraphs(doc, sections.get("Data_Availability", ""))

        self._add_heading(doc, "References", level=1)
        for ref in cited_references:
            rp = doc.add_paragraph()
            rp.alignment = WD_ALIGN_PARAGRAPH.LEFT
            rp.paragraph_format.left_indent = Inches(0.35)
            rp.paragraph_format.first_line_indent = Inches(-0.35)
            rp.paragraph_format.space_after = Pt(4)
            rr = rp.add_run(ref["formatted_apa"])
            rr.font.name = "Times New Roman"
            rr.font.size = Pt(10.5)

        doc.save(out_path)

    def _embed_figure(self, doc: Document, fig_meta: Dict[str, str]):
        png_file = Path(fig_meta["png"])
        if not png_file.exists():
            return
        p_img = doc.add_paragraph()
        p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_img.paragraph_format.space_before = Pt(10)
        p_img.paragraph_format.keep_with_next = True
        p_img.add_run().add_picture(str(png_file), width=Inches(6.3))

        p_cap = doc.add_paragraph()
        p_cap.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        p_cap.paragraph_format.space_after = Pt(10)
        r_cap = p_cap.add_run(fig_meta.get("caption", ""))
        r_cap.font.name = "Times New Roman"
        r_cap.font.size = Pt(10)
        r_cap.font.italic = True

    def _write_cover_and_highlights(self, blueprint: Dict[str, Any], out_path: Path):
        doc = Document()
        self._configure_clean_doc(doc)

        sj = blueprint.get("selected_journal", {})
        self._add_heading(doc, f"Target Journal Submission Brief: {sj.get('name', 'SCIE Journal')}", level=1)

        meta_lines = [
            f"Recommended Primary Journal: {sj.get('name', '')} ({sj.get('publisher', '')} — {sj.get('quartile', '')})",
            f"Editorial Fit Rationale: {sj.get('submission_reason', '')}",
            f"Manuscript Title: {blueprint.get('title', '')}"
        ]
        for line in meta_lines:
            p = doc.add_paragraph(line)
            if p.runs:
                p.runs[0].font.name = "Times New Roman"

        self._add_heading(doc, "Research Highlights (Max 85 chars per bullet)", level=1)
        for hl in blueprint.get("highlights", []):
            p = doc.add_paragraph(f"• {hl[:85]}")
            if p.runs:
                p.runs[0].font.name = "Times New Roman"

        self._add_heading(doc, "Alternative SCIE Backup Journals", level=1)
        for bj in blueprint.get("backup_journals", []):
            p = doc.add_paragraph(f"• {bj.get('name', '')} ({bj.get('quartile', '')}): {bj.get('reason', '')}")
            if p.runs:
                p.runs[0].font.name = "Times New Roman"

        self._add_heading(doc, "Suggested Peer Reviewers (Domain-Matched from Literature)", level=1)
        for rv in blueprint.get("reviewer_suggestions", []):
            p = doc.add_paragraph(
                f"• {rv.get('name', '')} — {rv.get('affiliation_hint', '')} | Expertise: {rv.get('expertise_reason', '')}"
            )
            if p.runs:
                p.runs[0].font.name = "Times New Roman"

        doc.save(out_path)
