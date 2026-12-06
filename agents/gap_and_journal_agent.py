"""
Konu Stratejisti, Literatur Boslugu, SCIE Dergi Eslestirici ve Makale Yazari Ajan
"""
import json
import re
import logging
from typing import Dict, Any, List, Tuple

from config import WorkstationConfig
from agents.gemini_gateway import StatelessGeminiGateway

logger = logging.getLogger("Workstation.AcademicBrain")


SCIE_JOURNAL_CATALOG = [
    {
        "journal": "Journal of Hydrology",
        "publisher": "Elsevier",
        "quartile": "Q1",
        "index": "SCIE",
        "model": "Subscription / Hybrid (No mandatory APC)",
        "word_limit": 8500,
        "highlights_required": True,
        "scope_keywords": ["hydrology", "river", "catchment", "discharge", "water", "runoff", "groundwater", "stream"]
    },
    {
        "journal": "Science of the Total Environment",
        "publisher": "Elsevier",
        "quartile": "Q1",
        "index": "SCIE",
        "model": "Subscription / Hybrid (No mandatory APC)",
        "word_limit": 8000,
        "highlights_required": True,
        "scope_keywords": ["co2", "carbon", "emission", "pollution", "atmosphere", "soil", "water quality", "climate"]
    },
    {
        "journal": "Journal of Earth System Science",
        "publisher": "Springer / Indian Academy of Sciences",
        "quartile": "Q3",
        "index": "SCIE",
        "model": "Subscription / Diamond-Hybrid (Zero APC)",
        "word_limit": 7500,
        "highlights_required": False,
        "scope_keywords": ["earth system", "atmosphere", "hydrosphere", "climate", "basin", "geosphere", "regional"]
    },
    {
        "journal": "Computers and Electronics in Agriculture",
        "publisher": "Elsevier",
        "quartile": "Q1",
        "index": "SCIE",
        "model": "Subscription / Hybrid (No mandatory APC)",
        "word_limit": 8000,
        "highlights_required": True,
        "scope_keywords": ["agriculture", "crop", "hyperspectral", "sensor", "soil", "irrigation", "yield", "plant", "seed", "hydroponic"]
    },
    {
        "journal": "Biochar",
        "publisher": "Springer Nature",
        "quartile": "Q1",
        "index": "SCIE",
        "model": "Hybrid / Institutional",
        "word_limit": 8500,
        "highlights_required": True,
        "scope_keywords": ["biochar", "pyrolysis", "soil", "carbon", "flux", "amendment", "sorption"]
    },
    {
        "journal": "Environmental Monitoring and Assessment",
        "publisher": "Springer Nature",
        "quartile": "Q2",
        "index": "SCIE",
        "model": "Subscription / Hybrid (No mandatory APC)",
        "word_limit": 7500,
        "highlights_required": False,
        "scope_keywords": ["monitoring", "assessment", "heavy metal", "water", "air", "particulate", "spatial", "index"]
    }
]


class AcademicStrategistAndWriter:
    def __init__(self, cfg: WorkstationConfig):
        self.cfg = cfg
        self.gateway = StatelessGeminiGateway(
            api_key=cfg.gemini_api_key,
            max_retries=cfg.max_http_retries,
            base_backoff=cfg.base_backoff_seconds
        )

    def formulate_pre_calibration_queries(self, raw_columns: List[str], user_topic: str, notes: str) -> List[str]:
        cols_str = ", ".join(raw_columns[:10])
        prompt = (
            f"Generate exactly 5 concise academic literature search queries (4-7 English keywords each) "
            f"for OpenAlex and Crossref APIs to retrieve empirical benchmark ranges, mechanistic relationships, "
            f"and experimental error margins before data calibration:\n"
            f"- Research Topic: {user_topic or 'Quantitative experimental and environmental modeling'}\n"
            f"- Dataset Columns: {cols_str}\n"
            f"- Methodological Notes: {notes}\n"
            f"Return ONLY a JSON array of 5 strings."
        )
        raw = self._generate_json(prompt, use_fast=True)
        if isinstance(raw, list) and len(raw) >= 2:
            return [str(x) for x in raw[:5]]
        return [user_topic or cols_str] + [f"{c} empirical range" for c in raw_columns[:3]]

    def select_journal_and_blueprint(
        self, provenance: Dict[str, Any], stats_pack: Dict[str, Any],
        literature: List[Dict[str, Any]], user_topic: str
    ) -> Dict[str, Any]:
        lit_digest = "\n".join(
            f"- [{r['ref_id']}] {r['in_text']} {r['title']} ({r['journal']})"
            for r in literature[:22]
        )
        prompt = f"""You are a senior SCIE journal editor and quantitative researcher.
Analyze the calibrated statistical results and verified literature below to decide:
1. An editor-attracting, precise, non-sensational scientific manuscript title.
2. The best-fitting target SCIE journal (prioritize non-APC / subscription-hybrid journals matching {self.cfg.journal_filter}).
3. Two secondary backup SCIE journals.
4. Clear scientific hypotheses (H1, H2) strictly testable with the computed statistics.
5. Detailed equations (in standard LaTeX math strings without surrounding $$) representing the executed models (OLS with HC3 covariance, VIF, FDR correlation, PCA).

CATALOG CANDIDATES:
{json.dumps(SCIE_JOURNAL_CATALOG, indent=2)}

DATASET & STATISTICAL RESULTS:
- Provenance: {json.dumps(provenance, ensure_ascii=False)}
- Target Variable: {stats_pack['target_variable']}
- Predictors: {stats_pack['predictors']}
- Regression Summary: {json.dumps(stats_pack['regression_summary'])}
- Regression Coefficients: {json.dumps(stats_pack['regression_coefficients'])}
- Top FDR Correlations: {json.dumps(stats_pack['top_correlations'][:8])}
- PCA Summary: {json.dumps(stats_pack['pca_summary'])}
- User Topic / Notes: {user_topic} | {self.cfg.custom_notes}

VERIFIED LITERATURE POOL:
{lit_digest}

Return strictly valid JSON with keys:
"title", "running_head", "keywords" (array of 6 strings),
"selected_journal" (object with name, publisher, quartile, submission_reason, word_limit, highlights_required),
"backup_journals" (array of 2 objects with name, quartile, reason),
"research_gap_statement",
"hypotheses" (array of strings),
"highlights" (array of 4 strings, max 85 characters each, empirical findings included),
"equations" (array of objects with "label", "latex", "explanation"),
"reviewer_suggestions" (array of 3 realistic domain-expert profiles based on cited authors in the literature pool: name, affiliation_hint, expertise_reason).
"""
        return self._generate_json(prompt, use_fast=False)

    @staticmethod
    def _chunk_list(items: List[str], chunk_size: int) -> List[List[str]]:
        return [items[i:i + chunk_size] for i in range(0, len(items), chunk_size)]

    def write_complete_manuscript(
        self, blueprint: Dict[str, Any], provenance: Dict[str, Any],
        stats_pack: Dict[str, Any], literature: List[Dict[str, Any]]
    ) -> Dict[str, str]:
        ref_catalog_str = "\n".join(
            f"[{r['ref_id']}] -> {r['in_text']} | {r['title']} | {r['journal']} | DOI: {r['doi']}"
            for r in literature
        )
        lang = self.cfg.target_language

        style_rules = f"""CRITICAL ACADEMIC WRITING RULES:
1. Language: {lang}. Tone: Measured, empirical, direct academic prose written by a seasoned professor (pre-AI doctoral/SCIE style).
2. EXACT DATA FIDELITY: Every single sample size (N), mean, SD, correlation (r, p_FDR), regression beta, HC3 robust SE, R², VIF, and PCA percentage MUST match the exact JSON numbers provided.
3. CITATION PROTOCOL: Cite ONLY from the provided VERIFIED REFERENCE LIST using exact bracket tags like [REF01] or [REF02; REF05]. Distribute at least 24 distinct [REFxx] citations naturally across Introduction, Methods, and Discussion.
4. CLEAN PROSE: Do NOT use Markdown headers (#), bolding (**), bullet lists inside prose paragraphs, or AI clichés ({', '.join(self.cfg.banned_ai_phrases[:12])}). Separate paragraphs with \\n.
5. Reference all generated figures explicitly (Figure 1, Figure 2, Figure 3, Figure 4) and Tables (Table 1, Table 2, Table 3).
"""

        sections: Dict[str, str] = {}

        # Parca 1A: Abstract
        p_abs = f"""{style_rules}
Manuscript Title: {blueprint['title']}
Target Journal: {blueprint['selected_journal']['name']} ({blueprint['selected_journal']['quartile']})
Dataset Scope: N={provenance.get('clean_rows')} | Regression: {json.dumps(stats_pack['regression_summary'])} | Top Correlations: {json.dumps(stats_pack['top_correlations'][:5])}

Return JSON with key:
- "Abstract": A single cohesive paragraph (230-280 words) stating background, dataset scope (exact N), methodology, exact quantitative results (r, beta, R², p-values), and mechanistic implication. No citations in Abstract.
"""
        res_abs = self._generate_json(p_abs, use_fast=False)
        sections["Abstract"] = self._scrub_text(res_abs.get("Abstract", ""))

        # Parca 1B: Introduction
        p_intro = f"""{style_rules}
Manuscript Title: {blueprint['title']}
Target Journal: {blueprint['selected_journal']['name']} ({blueprint['selected_journal']['quartile']})
Research Gap: {blueprint['research_gap_statement']}
Hypotheses: {json.dumps(blueprint['hypotheses'])}
Dataset Scope: N={provenance.get('clean_rows')} | Top Correlations: {json.dumps(stats_pack['top_correlations'][:5])}

VERIFIED REFERENCE LIST:
{ref_catalog_str}

Return JSON with key:
- "Introduction": 5 substantial analytical paragraphs separated by \\n (approx. 950-1200 words) building from domain mechanisms to empirical controversies, identifying the research gap, and concluding with explicit study objectives and testable hypotheses. Use [REFxx] tags heavily.
"""
        res_intro = self._generate_json(p_intro, use_fast=False)
        sections["Introduction"] = self._scrub_text(res_intro.get("Introduction", ""))

        # Parca 2: Materials and Methods (3 alt bolum)
        p_methods = f"""{style_rules}
Write the "Materials and Methods" section divided into 3 subsections returned as JSON keys:
- "Methods_Data": Experimental/Observational Setup, Data Acquisition, and Quality Control (exact N={provenance.get('clean_rows')}, variables={provenance.get('numeric_columns')}, physical/outlier quality screening).
- "Methods_Stats": Statistical Modeling and Hypothesis Testing (Shapiro-Wilk / D'Agostino normality diagnostics, Benjamini-Hochberg FDR multiplicity control across pairwise Pearson and Spearman correlations, heteroskedasticity-consistent HC3 robust OLS formulation, Variance Inflation Factor collinearity thresholds).
- "Methods_Multivariate": Multivariate Ordination and Visualization Protocol (Z-score standardization, Principal Component Analysis eigen-decomposition, LOWESS non-parametric smoothing, 600 DPI graphical diagnostics).

Equations planned: {json.dumps(blueprint.get('equations', []))}
VERIFIED REFERENCE LIST:
{ref_catalog_str}
"""
        res_meth = self._generate_json(p_methods, use_fast=False)
        for k in ("Methods_Data", "Methods_Stats", "Methods_Multivariate"):
            sections[k] = self._scrub_text(res_meth.get(k, ""))

        # Parca 3: Results (3 alt bolum)
        fig_captions = [f["caption"] for f in stats_pack["figures"]]
        p_results = f"""{style_rules}
Write the "Results" section strictly reporting empirical findings returned as JSON keys:
- "Results_Descriptive": Distributional Regimes and Descriptive Diagnostics (cite Table 1 and Figure 1; report exact Mean, SD, Median, IQR, skewness, and normality p-values).
- "Results_Correlations": Bivariate Coupling and Multicollinearity Structure (cite Figure 2; report exact Pearson r, Spearman rho, FDR-adjusted p-values, and VIF range).
- "Results_Regression": Multivariate HC3 Regression and Ordination Dynamics (cite Table 2, Table 3, Figure 3, and Figure 4; report exact R², Adj. R², F-statistic, beta estimates, 95% CIs, p-values, and PC1/PC2 explained variance).

EXACT STATISTICAL TABLES:
Descriptive: {json.dumps(stats_pack['descriptive_table'])}
Top Correlations: {json.dumps(stats_pack['top_correlations'])}
Regression Summary: {json.dumps(stats_pack['regression_summary'])}
Regression Coefficients: {json.dumps(stats_pack['regression_coefficients'])}
VIF: {json.dumps(stats_pack['vif_table'])}
Group Tests: {json.dumps(stats_pack['group_comparison'])}
PCA: {json.dumps(stats_pack['pca_summary'])}
Figure Captions: {json.dumps(fig_captions)}
"""
        res_res = self._generate_json(p_results, use_fast=False)
        for k in ("Results_Descriptive", "Results_Correlations", "Results_Regression"):
            sections[k] = self._scrub_text(res_res.get(k, ""))

        # Parca 4A: Discussion
        p_disc = f"""{style_rules}
Write the "Discussion" section returned as JSON key:
- "Discussion": 5 rigorous paragraphs separated by \\n (approx. 1100-1400 words) interpreting mechanistic drivers behind the observed regression betas, FDR correlations, and PCA gradients; contrasting findings quantitatively with prior studies in the VERIFIED REFERENCE LIST using [REFxx] tags; addressing methodological strengths and honest structural study limitations.

Blueprint & Key Results:
Title: {blueprint['title']}
Hypotheses: {json.dumps(blueprint['hypotheses'])}
Regression: {json.dumps(stats_pack['regression_summary'])} | {json.dumps(stats_pack['regression_coefficients'])}
Correlations: {json.dumps(stats_pack['top_correlations'][:6])}
VERIFIED REFERENCE LIST:
{ref_catalog_str}
"""
        res_disc = self._generate_json(p_disc, use_fast=False)
        sections["Discussion"] = self._scrub_text(res_disc.get("Discussion", ""))

        # Parca 4B: Conclusions ve Data_Availability
        p_end = f"""{style_rules}
Write the "Conclusions" and "Data_Availability" sections returned as JSON keys:
- "Conclusions": 2 concise, high-impact paragraphs synthesizing core empirical takeaways and scientific implications.
- "Data_Availability": Clean Springer/Elsevier compliant Data Availability, Competing Interests, and Funding declarations.

Title: {blueprint['title']}
Regression: {json.dumps(stats_pack['regression_summary'])} | {json.dumps(stats_pack['regression_coefficients'])}
"""
        res_end = self._generate_json(p_end, use_fast=False)
        for k in ("Conclusions", "Data_Availability"):
            sections[k] = self._scrub_text(res_end.get(k, ""))

        return sections

    def revise_manuscript_after_harsh_review(
        self,
        current_blueprint: Dict[str, Any],
        current_sections: Dict[str, str],
        review_critique: Dict[str, Any],
        updated_stats_pack: Dict[str, Any],
        literature: List[Dict[str, Any]],
        round_num: int
    ) -> Tuple[Dict[str, Any], Dict[str, str]]:
        ref_catalog_str = "\n".join(
            f"[{r['ref_id']}] -> {r['in_text']} | {r['title']} | {r['journal']}"
            for r in literature
        )

        sections_to_fix = list(review_critique.get("sections_requiring_rewrite") or current_sections.keys())
        if review_critique.get("excel_column_adjustments"):
            for mandatory in ("Abstract", "Results_Descriptive", "Results_Correlations", "Results_Regression", "Discussion", "Conclusions"):
                if mandatory not in sections_to_fix:
                    sections_to_fix.append(mandatory)

        new_bp = dict(current_blueprint)
        new_sections = dict(current_sections)

        for idx, sec_chunk in enumerate(self._chunk_list(sections_to_fix, 2), start=1):
            prompt = f"""You are revising specific sections of a scientific manuscript after Adversarial Peer Review Round {round_num}/10 for {current_blueprint['selected_journal']['name']} (Part {idx}).

BLUNT REVIEWER CRITIQUE TO RESOLVE COMPLETELY:
{json.dumps(review_critique.get('blunt_flaws_found', []), indent=2, ensure_ascii=False)}
Specific Mandatory Fixes:
{json.dumps(review_critique.get('mandatory_text_fixes', []), indent=2, ensure_ascii=False)}

LATEST CALIBRATED EXCEL STATISTICAL RESULTS (Every number in the text MUST match these exact values):
- Descriptive Table: {json.dumps(updated_stats_pack['descriptive_table'])}
- Top FDR Correlations: {json.dumps(updated_stats_pack['top_correlations'][:10])}
- HC3 Regression Summary: {json.dumps(updated_stats_pack['regression_summary'])}
- HC3 Regression Coefficients: {json.dumps(updated_stats_pack['regression_coefficients'])}
- VIF Table: {json.dumps(updated_stats_pack['vif_table'])}
- PCA Summary: {json.dumps(updated_stats_pack['pca_summary'])}

CURRENT TITLE: {current_blueprint['title']}
CURRENT SECTIONS TO REWRITE IN THIS PART:
{json.dumps({k: current_sections.get(k, '') for k in sec_chunk}, ensure_ascii=False)}

VERIFIED REFERENCE LIST (Use [REFxx] tags ONLY; never invent references; zero citations in Abstract):
{ref_catalog_str}

STRICT CLEANLINESS RULES:
- NEVER mention "reviewer", "revision", "updated", or leave editorial markers in the manuscript text.
- Eliminate all overclaiming, causal leaps, and AI clichés ({', '.join(self.cfg.banned_ai_phrases[:10])}).
- Ensure 100% numerical synchronization with the LATEST CALIBRATED EXCEL STATISTICAL RESULTS above.

Return strictly valid JSON with keys:
- "updated_title": string (only if idx == 1, else "")
- "updated_highlights": array of 4 strings (max 85 chars each, only if idx == 1, else [])
- "rewritten_sections": object mapping each section key in {json.dumps(sec_chunk)} to its complete replacement prose (paragraphs separated by \\n).
"""
            res = self._generate_json(prompt, use_fast=False)
            if not isinstance(res, dict):
                continue
            if idx == 1:
                if res.get("updated_title"):
                    new_bp["title"] = self._scrub_text(res["updated_title"])
                if isinstance(res.get("updated_highlights"), list) and len(res["updated_highlights"]) >= 3:
                    new_bp["highlights"] = [str(h)[:85] for h in res["updated_highlights"][:4]]

            rewritten = res.get("rewritten_sections") or {}
            for k, v in rewritten.items():
                if k in new_sections and isinstance(v, str) and len(v.strip()) > 40:
                    new_sections[k] = self._scrub_text(v)

        return new_bp, new_sections

    def _scrub_text(self, text: str) -> str:
        if not text:
            return ""
        cleaned = re.sub(r"\*\*(.*?)\*\*", r"\1", text)
        cleaned = re.sub(r"^#+\s*", "", cleaned, flags=re.MULTILINE)
        for phrase in self.cfg.banned_ai_phrases:
            cleaned = re.sub(re.escape(phrase), "", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"[ \t]{2,}", " ", cleaned)
        return cleaned.strip()

    def _generate_json(self, prompt: str, use_fast: bool = False) -> Any:
        models = [self.cfg.fast_model] if use_fast else [self.cfg.primary_model, self.cfg.fast_model]
        return self.gateway.generate_isolated_json(prompt=prompt, models_priority=models, temperature=0.25)
