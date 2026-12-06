"""
Sanal Arastirma Ofisi Bulut + Yerel Canli Telemetri Yayincisi (v4 Cloud Edition)
- Hem yerel sunucu ('docs/live_office_state.json') hem de GitHub Bulut uzerinden anlik durum yayinlar.
- GitHub Actions icinde calisirken her asama gecisinde durum dosyasini 'live-telemetry' dalina (branch)
  sessizce yazar; boylece telefon SIM, ev Wi-Fi veya universite agindan acilan tek web linkinde
  karakterler gercek zamanli hareket eder ve Turkce sesli rapor verir.
"""
import os
import json
import subprocess
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Any, List, Optional

logger = logging.getLogger("Workstation.OfficeTelemetry")


OFFICE_AGENTS_META = {
    "koordinator": {
        "id": "koordinator",
        "name": "Doç. Dr. Selim (Baş Koordinatör)",
        "role": "İş İstasyonu Yöneticisi & Paket Teslimatı",
        "desk_x": 155,
        "desk_y": 125,
        "voice_pitch": 0.95,
        "voice_rate": 1.02
    },
    "kalibrator": {
        "id": "kalibrator",
        "name": "Dr. Elif (Veri & Kalibrasyon Uzmanı)",
        "role": "Excel Denetimi & Literatür Kalibrasyonu",
        "desk_x": 455,
        "desk_y": 125,
        "voice_pitch": 1.15,
        "voice_rate": 1.04
    },
    "literatur": {
        "id": "literatur",
        "name": "Arş. Gör. Mert (Literatür & DOI Avcısı)",
        "role": "OpenAlex / Crossref & Gerçek DOI Doğrulama",
        "desk_x": 755,
        "desk_y": 125,
        "voice_pitch": 1.00,
        "voice_rate": 1.06
    },
    "istatistik": {
        "id": "istatistik",
        "name": "Dr. Kaan (İstatistik & 600 DPI Grafik)",
        "role": "HC3 Regresyon, FDR, PCA & Ekstrem Görseller",
        "desk_x": 155,
        "desk_y": 365,
        "voice_pitch": 0.90,
        "voice_rate": 1.00
    },
    "yazar": {
        "id": "yazar",
        "name": "Prof. Dr. Zeynep (SCIE Makale Yazarı)",
        "role": "Dergi Eşleştirme & OMML Word Makale Yazımı",
        "desk_x": 455,
        "desk_y": 365,
        "voice_pitch": 1.10,
        "voice_rate": 1.00
    },
    "hakem": {
        "id": "hakem",
        "name": "Sert Hakem Heyeti (Camlı Sorgu Odası)",
        "role": "10x İzole Pencere 'Hakemlik Yap / Yüzüme Vur'",
        "desk_x": 755,
        "desk_y": 365,
        "voice_pitch": 0.82,
        "voice_rate": 0.98
    }
}


class OfficeTelemetryBroadcaster:
    def __init__(self, state_file: Optional[Path] = None):
        self.state_file = state_file or (Path("docs") / "live_office_state.json")
        self.state_file.parent.mkdir(parents=True, exist_ok=True)
        # Geriye donuk uyumluluk icin virtual_office altina da kopya tut
        self.legacy_file = Path("virtual_office") / "live_office_state.json"
        self.legacy_file.parent.mkdir(parents=True, exist_ok=True)

        self.in_github_actions = os.getenv("GITHUB_ACTIONS", "").lower() == "true"
        self.run_id = os.getenv("GITHUB_RUN_ID", "")
        self.repo_slug = os.getenv("GITHUB_REPOSITORY", "")

        self.event_log: List[Dict[str, Any]] = []
        self.state: Dict[str, Any] = {
            "status": "idle",
            "stage_number": 0,
            "total_stages": 7,
            "review_round": 0,
            "total_review_rounds": 10,
            "rigor_score": 0,
            "active_agent": "koordinator",
            "handoff_from": None,
            "handoff_to": None,
            "speech_text_tr": "Sanal Araştırma Ofisi hazır. Üniversite, ev veya mobil internetten görev başlatabilirsiniz.",
            "selected_journal": "-",
            "verified_doi_count": 0,
            "calibrated_columns": 0,
            "figures_ready": 0,
            "master_zip_path": "",
            "github_run_url": f"https://github.com/{self.repo_slug}/actions/runs/{self.run_id}" if (self.repo_slug and self.run_id) else "",
            "updated_at_utc": datetime.now(timezone.utc).isoformat(),
            "agents": OFFICE_AGENTS_META,
            "recent_events": []
        }
        self._flush(push_cloud=False)

    def emit(
        self,
        stage_number: int,
        active_agent: str,
        speech_text_tr: str,
        status: str = "running",
        handoff_from: Optional[str] = None,
        handoff_to: Optional[str] = None,
        **extra_metrics
    ):
        now_str = datetime.now(timezone.utc).strftime("%H:%M:%S")
        agent_title = OFFICE_AGENTS_META.get(active_agent, {}).get("name", active_agent)
        entry = {
            "time": now_str,
            "stage": stage_number,
            "agent_id": active_agent,
            "agent_name": agent_title,
            "message": speech_text_tr
        }
        self.event_log.append(entry)
        self.state.update({
            "status": status,
            "stage_number": stage_number,
            "active_agent": active_agent,
            "handoff_from": handoff_from,
            "handoff_to": handoff_to,
            "speech_text_tr": speech_text_tr,
            "updated_at_utc": datetime.now(timezone.utc).isoformat(),
            "recent_events": self.event_log[-30:]
        })
        for k, v in extra_metrics.items():
            self.state[k] = v
        self._flush(push_cloud=True)
        logger.info(f"[SANAL OFIS - {agent_title}] {speech_text_tr}")

    def _flush(self, push_cloud: bool = False):
        payload = json.dumps(self.state, indent=2, ensure_ascii=False)
        tmp_path = self.state_file.with_suffix(".tmp")
        tmp_path.write_text(payload, encoding="utf-8")
        tmp_path.replace(self.state_file)
        self.legacy_file.write_text(payload, encoding="utf-8")

        if push_cloud and self.in_github_actions:
            self._push_telemetry_to_github()

    def _push_telemetry_to_github(self):
        """Bulut calismasi sirasinda canli durum JSON dosyasini depoya gonderir ki web arayuzu anlik gorsun."""
        try:
            subprocess.run(["git", "config", "user.name", "AcademicWorkstationBot"], check=False, capture_output=True)
            subprocess.run(["git", "config", "user.email", "workstation@users.noreply.github.com"], check=False, capture_output=True)
            subprocess.run(["git", "add", str(self.state_file)], check=False, capture_output=True)
            subprocess.run(
                ["git", "commit", "-m", f"telemetry: stage {self.state.get('stage_number')} round {self.state.get('review_round')} [skip ci]"],
                check=False, capture_output=True
            )
            subprocess.run(["git", "pull", "--rebase", "-X", "theirs", "origin", "main"], check=False, capture_output=True, timeout=25)
            subprocess.run(["git", "push", "origin", "HEAD:main"], check=False, capture_output=True, timeout=25)
        except Exception as exc:
            logger.debug(f"Bulut telemetri push atlandi: {exc}")
