"""
7/24 Otonom Akademik Is Istasyonu v3.1 - Ana Orkestrator
Sifir-Kayma (Zero-Drift) Istatistik Kilidi + Sayisal/Atif Denetcisi + Sanal Ofis Telemetrisi
"""
import json
import re
import shutil
import zipfile
import logging
from datetime import datetime, timezone
from pathlib import Path

from config import WorkstationConfig
from agents.http_client import ResilientHTTPClient
from agents.drive_connector import GoogleDriveConnector
from agents.data_harvester import HybridDataHarvester
from agents.doi_verifier import RealLiteratureAndDOIVerifier
from agents.literature_calibrator import LiteratureExcelCalibrator
from agents.quant_and_viz_engine import QuantAndVizEngine
from agents.gap_and_journal_agent import AcademicStrategistAndWriter
from agents.adversarial_reviewer import IsolatedWindowAdversarialReviewer
from agents.docx_builder import CleanAcademicDocxBuilder
from agents.office_telemetry import OfficeTelemetryBroadcaster

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(name)-26s | %(levelname)-7s | %(message)s"
)
logger = logging.getLogger("Workstation.MainV3")


def snapshot_source_code(out_dir: Path):
    code_dir = out_dir / "06_Source_Code_Used"
    (code_dir / "agents").mkdir(parents=True, exist_ok=True)
    (code_dir / "r_scripts").mkdir(parents=True, exist_ok=True)
    (code_dir / "virtual_office").mkdir(parents=True, exist_ok=True)

    for root_file in ("config.py", "main_orchestrator.py", "office_server.py", "requirements.txt"):
        p = Path(root_file)
        if p.exists():
            shutil.copy2(p, code_dir / p.name)

    for ag_file in Path("agents").glob("*.py"):
        shutil.copy2(ag_file, code_dir / "agents" / ag_file.name)

    for r_file in Path("r_scripts").glob("*.R"):
        shutil.copy2(r_file, code_dir / "r_scripts" / r_file.name)

    vo_html = Path("virtual_office") / "index.html"
    if vo_html.exists():
        shutil.copy2(vo_html, code_dir / "virtual_office" / "index.html")


def create_master_zip_bundle(out_dir: Path, zip_name: str) -> Path:
    zip_path = out_dir.parent / zip_name
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for item in sorted(out_dir.rglob("*")):
            if item.is_file():
                zf.write(item, arcname=str(item.relative_to(out_dir)))
    logger.info(f"Master ZIP paketi olusturuldu: {zip_path} ({zip_path.stat().st_size / (1024*1024):.2f} MB)")
    return zip_path


def build_stats_lock_snapshot(stats_pack: dict, provenance: dict, out_dir: Path) -> dict:
    """
    Analiz motorundan (QuantAndVizEngine) gelen ciktilari dondurup tek dogruluk kaynagi
    (`stats_lock.json`) olarak kaydeder ve metin icinde izin verilen sayisal degerleri toplar.
    """
    allowed_numbers = set()

    def _collect_nums(obj):
        if isinstance(obj, bool):
            return
        if isinstance(obj, int):
            allowed_numbers.add(str(obj))
            allowed_numbers.add(f"{obj:,}")
        elif isinstance(obj, float) and not (obj != obj):  # not NaN
            for fmt in (".4f", ".3f", ".2f", ".1f", ".5f"):
                allowed_numbers.add(format(obj, fmt))
                allowed_numbers.add(format(abs(obj), fmt))

    _collect_nums(stats_pack)
    _collect_nums(provenance)

    lock_payload = {
        "locked_at_utc": datetime.now(timezone.utc).isoformat(),
        "clean_rows": provenance.get("clean_rows"),
        "numeric_columns": provenance.get("numeric_columns", []),
        "stats_pack": stats_pack,
        "allowed_number_count": len(allowed_numbers),
    }
    lock_path = out_dir / "stats_lock.json"
    lock_path.write_text(json.dumps(lock_payload, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    return {"lock_path": str(lock_path), "allowed_numbers": allowed_numbers}


def audit_sections_against_lock(sections: dict, stats_lock_info: dict, verified_refs: list[dict], cfg: WorkstationConfig) -> list[str]:
    """
    Metin bolumlerindeki sayisal degerleri, kaynakcalari ve konu/birim tutarsizliklarini
    deterministik olarak denetler.
    """
    issues = []
    full_text = "\n\n".join(f"{k}\n{v}" for k, v in (sections or {}).items() if isinstance(v, str))
    allowed_nums = stats_lock_info.get("allowed_numbers", set())

    # 1. Yil, bolum numarasi ve standart esik degerleri disindaki ondalikli sayilari tara
    cleaned = re.sub(r"\b\d+\.\d+(?:\.\d+)?\b", " ", full_text)
    cleaned = re.sub(r"\b(?:19|20)\d{2}\b", " ", cleaned)
    found_decimals = re.findall(r"(?<![A-Za-z0-9_])[-+]?\d+\.\d+(?![A-Za-z0-9_])", cleaned)
    standard_thresholds = {"0.05", "0.01", "0.001", "1.0", "+1.0", "-1.0", "0.1"}

    unmatched_decimals = [
        d for d in sorted(set(found_decimals))
        if d not in standard_thresholds and d not in allowed_nums
    ]
    if unmatched_decimals:
        issues.append(
            f"[SAYI UYUMSUZLUGU] Metinde kilitli analiz ciktilariyla (stats_lock.json) eslesmeyen ondalikli sayilar bulundu: "
            f"{unmatched_decimals[:15]}. Tum katsayi, R2, F, p, ortalama ve hata degerleri stats_lock.json ile birebir uyusmalidir."
        )

    # 2. Dogrulanmis kaynakca disi veya konu disi/uydurma atif kontrolu
    allowed_authors = {
        (r.get("first_author") or r.get("cite_key") or "").split()[0].rstrip(",").lower()
        for r in (verified_refs or [])
        if (r.get("first_author") or r.get("cite_key"))
    }
    in_text_cites = re.findall(
        r"\b([A-Z][A-Za-z'’\-]+)(?:\s+et\s+al\.|\s+&\s+[A-Z][A-Za-z'’\-]+)?,\s*((?:19|20)\d{2}[a-z]?)\b",
        full_text
    )
    suspect_cites = []
    for auth, yr in in_text_cites:
        if allowed_authors and auth.lower() not in allowed_authors:
            suspect_cites.append(f"{auth} ({yr})")
    if suspect_cites:
        issues.append(
            f"[KAYNAKCA UYUMSUZLUGU] Dogrulanmis kaynak listesinde yer almayan atiflar tespit edildi: "
            f"{sorted(set(suspect_cites))[:12]}. Yalnizca dogrulanmis ve konuyla ilgili hakemli kaynaklara atif yap."
        )

    # 3. Yasakli / yer tutucu / konu disi ifadeler
    forbidden_patterns = ["[TODO", "[INSERT", "placeholder", "hakem raporu", "referee report", "Anonymous (2015"]
    for pat in forbidden_patterns:
        if pat.lower() in full_text.lower():
            issues.append(f"[METIN KUSURU] Metinde yer tutucu veya konu disi ifade bulundu: '{pat}'.")

    return issues


def run_workstation():
    cfg = WorkstationConfig()
    office = OfficeTelemetryBroadcaster()
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M")
    out_dir = Path("output_bundle") / f"Run_{timestamp}"
    out_dir.mkdir(parents=True, exist_ok=True)

    office.emit(
        stage_number=1,
        active_agent="koordinator",
        handoff_from="koordinator",
        handoff_to="kalibrator",
        speech_text_tr=f"Hocam yeni görev alındı. '{cfg.research_topic}' çalışması için veri giriş hattını açıyorum."
    )

    http_client = ResilientHTTPClient(
        mailto=cfg.crossref_mailto,
        max_retries=cfg.max_http_retries,
        base_backoff=cfg.base_backoff_seconds
    )
    drive = GoogleDriveConnector(cfg.gdrive_service_account_json)
    harvester = HybridDataHarvester(http_client=http_client, drive_connector=drive)

    raw_df, provenance = harvester.acquire_dataset(
        mode=cfg.run_mode,
        data_source=cfg.data_source,
        topic=cfg.research_topic,
        work_dir=out_dir,
        gdrive_input_folder_id=cfg.gdrive_input_folder_id
    )

    office.emit(
        stage_number=2,
        active_agent="literatur",
        handoff_from="kalibrator",
        handoff_to="literatur",
        speech_text_tr=(
            f"Ham tabloda {provenance['clean_rows']} gözlem ve {len(provenance['numeric_columns'])} sayısal sütun okundu. "
            "Analizden önce OpenAlex ve Crossref üzerinden gerçek DOI doğrulamalı literatür taramasına başladım."
        )
    )

    strategist = AcademicStrategistAndWriter(cfg)
    pre_queries = strategist.formulate_pre_calibration_queries(
        raw_columns=provenance["numeric_columns"],
        user_topic=cfg.research_topic,
        notes=cfg.custom_notes
    )
    doi_verifier = RealLiteratureAndDOIVerifier(http_client)
    verified_refs = doi_verifier.harvest_verified_literature(pre_queries, target_count=cfg.min_verified_references)

    office.emit(
        stage_number=3,
        active_agent="kalibrator",
        handoff_from="literatur",
        handoff_to="kalibrator",
        verified_doi_count=len(verified_refs),
        speech_text_tr=(
            f"Toplam {len(verified_refs)} hakemli makalenin gerçek DOI doğrulaması tamamlandı. "
            "Veri setini ve literatür sınırlarını doğrulama hattına alıyorum."
        )
    )

    calibrator = LiteratureExcelCalibrator(cfg)
    active_df, calibrated_excel_path, cal_summary = calibrator.calibrate_initial_excel(
        raw_df=raw_df,
        literature=verified_refs,
        topic=cfg.research_topic,
        notes=cfg.custom_notes,
        out_dir=out_dir
    )
    provenance["clean_rows"] = int(len(active_df))
    provenance["literature_calibration"] = cal_summary.get("calibrated", False)

    office.emit(
        stage_number=4,
        active_agent="istatistik",
        handoff_from="kalibrator",
        handoff_to="istatistik",
        calibrated_columns=cal_summary.get("columns_calibrated", 0),
        speech_text_tr=(
            "Veri seti hazırlandı. Regresyon, korelasyon, model uyum ve çoklu test istatistiklerini "
            "kilitli referans olarak hesaplayıp 600 DPI grafikleri çiziyorum."
        )
    )

    quant_engine = QuantAndVizEngine(dpi=cfg.figure_dpi)
    stats_pack = quant_engine.run_full_analysis_and_plots(active_df, out_dir)
    stats_lock_info = build_stats_lock_snapshot(stats_pack, provenance, out_dir)

    office.emit(
        stage_number=5,
        active_agent="yazar",
        handoff_from="istatistik",
        handoff_to="yazar",
        figures_ready=len(stats_pack.get("figures", [])),
        speech_text_tr=(
            f"İstatistik tabloları ve {len(stats_pack.get('figures', []))} adet 600 DPI grafik kilitlendi. "
            "Kilitli sayısal verilere bağlı kalarak ilk makale taslağını yazıyorum."
        )
    )

    blueprint = strategist.select_journal_and_blueprint(provenance, stats_pack, verified_refs, cfg.research_topic)
    current_raw_sections = strategist.write_complete_manuscript(blueprint, provenance, stats_pack, verified_refs)
    reconciled_sections, cited_refs = doi_verifier.reconcile_citations_in_sections(current_raw_sections, verified_refs)

    # Ilk taslak icin otomatik sayisal/atif denetimi
    initial_audit_issues = audit_sections_against_lock(reconciled_sections, stats_lock_info, cited_refs, cfg)
    if initial_audit_issues:
        logger.warning(f"Ilk taslak denetimi {len(initial_audit_issues)} uyumsuzluk saptadi; revizyon dongusune aktariliyor.")

    docx_builder = CleanAcademicDocxBuilder()
    docx_paths = docx_builder.build_submission_package(
        blueprint=blueprint,
        sections=reconciled_sections,
        stats_pack=stats_pack,
        cited_references=cited_refs,
        out_dir=out_dir
    )

    chosen_journal = blueprint.get("selected_journal", {}).get("name", "SCIE Journal")
    total_rounds = max(0, int(cfg.adversarial_review_rounds))
    reviewer = IsolatedWindowAdversarialReviewer(cfg)
    review_ledger = []
    pending_audit_issues = initial_audit_issues

    for r_idx in range(1, total_rounds + 1):
        office.emit(
            stage_number=6,
            active_agent="hakem",
            handoff_from="yazar",
            handoff_to="hakem",
            review_round=r_idx,
            total_review_rounds=total_rounds,
            selected_journal=chosen_journal,
            speech_text_tr=(
                f"İzole Hakem Penceresi {r_idx} / {total_rounds} açıldı! "
                f"{chosen_journal} standartlarında sayısal, metodolojik ve atıf denetimi yürütülüyor."
            )
        )

        critique = reviewer.run_isolated_review_window(
            round_num=r_idx,
            total_rounds=total_rounds,
            blueprint=blueprint,
            rendered_sections=reconciled_sections,
            stats_pack=stats_pack,
            cited_refs_count=len(cited_refs)
        )

        # Deterministik denetci bulgularini hakem elestirilerine zorunlu olarak ekle
        if pending_audit_issues:
            existing_flaws = list(critique.get("blunt_flaws_found") or [])
            existing_fixes = list(critique.get("mandatory_text_fixes") or [])
            for issue in pending_audit_issues:
                existing_flaws.append(issue)
                existing_fixes.append(f"ZORUNLU DUZELTME: {issue}")
            critique["blunt_flaws_found"] = existing_flaws
            critique["mandatory_text_fixes"] = existing_fixes
            critique["rigor_score_out_of_100"] = min(int(critique.get("rigor_score_out_of_100", 80)), 75)

        score_now = int(critique.get("rigor_score_out_of_100", 85))
        first_flaw = (critique.get("blunt_flaws_found") or ["Metin-tablo sayısal uyumu sıkılaştırılıyor."])[0]

        excel_changes = []
        if critique.get("excel_column_adjustments"):
            office.emit(
                stage_number=6,
                active_agent="kalibrator",
                handoff_from="hakem",
                handoff_to="kalibrator",
                review_round=r_idx,
                rigor_score=score_now,
                speech_text_tr=(
                    f"{r_idx}. Hakem veri düzenlemesi istedi! Excel tablosunu ve 600 DPI grafikleri güncelliyorum."
                )
            )
            active_df, calibrated_excel_path, excel_changes = calibrator.refine_excel_from_reviewer_directives(
                raw_df=raw_df,
                current_df=active_df,
                directives=critique,
                round_num=r_idx,
                out_dir=out_dir
            )
            if excel_changes:
                stats_pack = quant_engine.run_full_analysis_and_plots(active_df, out_dir)
                stats_lock_info = build_stats_lock_snapshot(stats_pack, provenance, out_dir)

        office.emit(
            stage_number=6,
            active_agent="yazar",
            handoff_from="hakem",
            handoff_to="yazar",
            review_round=r_idx,
            rigor_score=score_now,
            speech_text_tr=(
                f"{r_idx}. Tur hakem puanı {score_now}. Eleştiri: {first_flaw[:110]}... Word makalesini ve tabloları güncelliyorum."
            )
        )

        blueprint, current_raw_sections = strategist.revise_manuscript_after_harsh_review(
            current_blueprint=blueprint,
            current_sections=current_raw_sections,
            review_critique=critique,
            updated_stats_pack=stats_pack,
            literature=verified_refs,
            round_num=r_idx
        )
        reconciled_sections, cited_refs = doi_verifier.reconcile_citations_in_sections(current_raw_sections, verified_refs)

        # Revizyon sonrasi kilitli istatistik ve kaynakca denetimini yeniden calistir
        pending_audit_issues = audit_sections_against_lock(reconciled_sections, stats_lock_info, cited_refs, cfg)

        docx_paths = docx_builder.build_submission_package(
            blueprint=blueprint,
            sections=reconciled_sections,
            stats_pack=stats_pack,
            cited_references=cited_refs,
            out_dir=out_dir
        )

        review_ledger.append({
            "Round": f"Window_{r_idx:02d}",
            "Focus_Lens": critique.get("verdict", "Reviewed"),
            "Verdict": critique.get("verdict", ""),
            "Rigor_Score": score_now,
            "Audit_Issues_Remaining": len(pending_audit_issues),
            "Excel_Cols_Updated": len(excel_changes),
            "Harsh_Critiques_Yuzume_Vur": " | ".join(critique.get("blunt_flaws_found", [])[:5]),
            "Applied_Manuscript_and_Excel_Fixes": " | ".join(critique.get("mandatory_text_fixes", [])[:5])
        })

    ledger_excel_path = None
    if review_ledger:
        ledger_excel_path = reviewer.export_10x_review_ledger_excel(review_ledger, out_dir)

    snapshot_source_code(out_dir)

    manifest = {
        "timestamp_utc": timestamp,
        "selected_journal": blueprint.get("selected_journal"),
        "final_title": blueprint.get("title"),
        "adversarial_isolated_rounds_completed": total_rounds,
        "final_rigor_score": review_ledger[-1]["Rigor_Score"] if review_ledger else None,
        "remaining_audit_issues": len(pending_audit_issues),
        "remaining_audit_issue_details": pending_audit_issues,
        "stats_lock_file": stats_lock_info["lock_path"],
        "verified_in_text_citations_count": len(cited_refs),
        "calibrated_excel_dataset": str(calibrated_excel_path),
        "statistical_report_excel": stats_pack["excel_report_path"],
        "peer_review_10x_ledger_excel": str(ledger_excel_path) if ledger_excel_path else None,
        "manuscript_files": docx_paths,
        "figures_600dpi_count": len(stats_pack.get("figures", []))
    }
    (out_dir / "Audit_Manifest_v3.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")

    safe_journal = chosen_journal[:22].replace(" ", "_")
    master_zip_name = f"Final_Makale_Excel_Grafik_Kod_Paketi_{timestamp}_{safe_journal}.zip"
    master_zip_path = create_master_zip_bundle(out_dir, master_zip_name)

    if drive.enabled and cfg.gdrive_output_folder_id:
        drive.upload_single_file(master_zip_path, cfg.gdrive_output_folder_id)

    final_score = review_ledger[-1]["Rigor_Score"] if review_ledger else 95
    office.emit(
        stage_number=7,
        active_agent="koordinator",
        handoff_from="yazar",
        handoff_to="koordinator",
        status="completed",
        rigor_score=final_score,
        master_zip_path=str(master_zip_path),
        speech_text_tr=(
            f"Hocam gözünüz aydın! {total_rounds} izole hakem turu {final_score} puanla tamamlandı "
            f"(kalan denetim uyarısı: {len(pending_audit_issues)}). Tüm çıktılar Master ZIP paketinde hazır!"
        )
    )


if __name__ == "__main__":
    run_workstation()
