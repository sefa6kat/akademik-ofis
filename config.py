"""
Merkezi Yapilandirma Modulu - Otonom Akademik Is Istasyonu v2
Literatur Tabanli Excel Kalibrasyonu + 10x Izole Pencere Sert Hakem Dongusu + Tam ZIP Paketleyici
"""
import os
from dataclasses import dataclass, field
from typing import List


@dataclass
class WorkstationConfig:
    gemini_api_key: str = field(default_factory=lambda: os.getenv("GEMINI_API_KEY", ""))
    primary_model: str = field(default_factory=lambda: os.getenv("GEMINI_PRIMARY_MODEL", "gemini-2.5-pro"))
    reviewer_model: str = field(default_factory=lambda: os.getenv("GEMINI_REVIEWER_MODEL", "gemini-2.5-pro"))
    fast_model: str = field(default_factory=lambda: os.getenv("GEMINI_FAST_MODEL", "gemini-2.5-flash"))
    crossref_mailto: str = field(default_factory=lambda: os.getenv("CROSSREF_MAILTO", "academic.workstation@example.org"))

    gdrive_service_account_json: str = field(default_factory=lambda: os.getenv("GDRIVE_SERVICE_ACCOUNT_JSON", ""))
    gdrive_input_folder_id: str = field(default_factory=lambda: os.getenv("GDRIVE_INPUT_FOLDER_ID", ""))
    gdrive_output_folder_id: str = field(default_factory=lambda: os.getenv("GDRIVE_OUTPUT_FOLDER_ID", ""))

    run_mode: str = field(default_factory=lambda: os.getenv("WORKSTATION_MODE", "drive_or_local"))
    data_source: str = field(default_factory=lambda: os.getenv("WORKSTATION_DATA_SOURCE", ""))
    research_topic: str = field(default_factory=lambda: os.getenv("WORKSTATION_TOPIC", ""))
    target_language: str = field(default_factory=lambda: os.getenv("WORKSTATION_LANGUAGE", "English"))
    journal_filter: str = field(default_factory=lambda: os.getenv("WORKSTATION_JOURNAL_FILTER", "SCIE_Subscription_Q1_Q4"))
    custom_notes: str = field(default_factory=lambda: os.getenv("WORKSTATION_NOTES", ""))

    enable_literature_excel_calibration: bool = field(
        default_factory=lambda: os.getenv("ENABLE_LIT_CALIBRATION", "true").lower() == "true"
    )
    adversarial_review_rounds: int = field(
        default_factory=lambda: int(os.getenv("ADVERSARIAL_REVIEW_ROUNDS", "10"))
    )

    figure_dpi: int = 600
    min_verified_references: int = 32
    max_http_retries: int = 6
    base_backoff_seconds: float = 2.5

    banned_ai_phrases: List[str] = field(default_factory=lambda: [
        "delve into", "delves into", "delving into",
        "tapestry", "testament to", "underscores the", "underscoring the",
        "pivotal role", "crucial role", "it is worth noting that",
        "it is important to note that", "in conclusion,", "to summarize,",
        "shed light on", "sheds light on", "paradigm shift",
        "ever-evolving", "realm of", "treasure trove", "game-changer",
        "meticulously", "intricate interplay", "multifaceted"
    ])
