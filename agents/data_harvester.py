"""
Hibrit Veri Giris Modulu (Cok Sekmeli Akilli Excel & Baslik Tespiti Destekli)
- Tek veya cok sekmeli Excel (.xlsx/.xls), CSV, Parquet, NetCDF veya URL verisini okur.
- Ozet_Dashboard gibi gorsel kapak sekmelerini ayristirir; tum veri/analiz sekmelerini korur.
"""
import re
import shutil
import zipfile
import logging
from pathlib import Path
from typing import Dict, Any, Tuple, Optional, List
from urllib.parse import urlparse

import numpy as np
import pandas as pd

from agents.http_client import ResilientHTTPClient
from agents.drive_connector import GoogleDriveConnector

logger = logging.getLogger("Workstation.DataHarvester")

SUPPORTED_TABULAR = {".csv", ".tsv", ".txt", ".xlsx", ".xls", ".parquet", ".nc", ".nc4"}
DASHBOARD_KEYWORDS = ("dashboard", "ozet", "özet", "kapak", "cover", "readme", "info")


class HybridDataHarvester:
    def __init__(self, http_client: ResilientHTTPClient, drive_connector: Optional[GoogleDriveConnector] = None):
        self.http = http_client
        self.drive = drive_connector

    def acquire_dataset(
        self,
        mode: str,
        data_source: str,
        topic: str,
        work_dir: Path,
        gdrive_input_folder_id: str = ""
    ) -> Tuple[pd.DataFrame, Dict[str, Any]]:
        raw_dir = work_dir / "00_Original_Input_Data"
        raw_dir.mkdir(parents=True, exist_ok=True)

        mode_clean = (mode or "drive_or_local").strip().lower()
        provenance: Dict[str, Any] = {"mode": mode_clean, "original_source": data_source}

        if mode_clean in ("drive_or_local", "local", "drive"):
            file_path = self._resolve_local_or_drive_file(data_source, raw_dir, gdrive_input_folder_id)
            df, extra_meta = self._read_scientific_file_with_sheets(file_path, raw_dir)
            provenance["resolved_file"] = file_path.name
            provenance.update(extra_meta)

        elif mode_clean in ("url_fetch", "url"):
            file_path = self._fetch_from_url_or_repository(data_source, raw_dir)
            df, extra_meta = self._read_scientific_file_with_sheets(file_path, raw_dir)
            provenance["resolved_file"] = file_path.name
            provenance.update(extra_meta)

        elif mode_clean in ("autonomous", "otonom_kesif"):
            df, auto_meta = self._autonomous_open_data_harvest(topic or data_source, raw_dir)
            provenance.update(auto_meta)
        else:
            raise ValueError(f"Tanimlanmayan calisma modu: {mode}")

        df_parsed, audit_info = self._standardize_types(df)
        raw_backup_xlsx = raw_dir / "Raw_Input_Snapshot.xlsx"
        df_parsed.to_excel(raw_backup_xlsx, index=False)
        provenance.update(audit_info)
        return df_parsed, provenance

    def _resolve_local_or_drive_file(self, data_source: str, raw_dir: Path, folder_id: str) -> Path:
        local_candidate = Path(data_source)
        if local_candidate.exists() and local_candidate.is_file():
            dest = raw_dir / local_candidate.name
            if local_candidate.resolve() != dest.resolve():
                shutil.copy2(local_candidate, dest)
            return dest

        repo_candidate = Path("data_input") / data_source
        if repo_candidate.exists() and repo_candidate.is_file():
            dest = raw_dir / repo_candidate.name
            shutil.copy2(repo_candidate, dest)
            return dest

        data_input_dir = Path("data_input")
        if data_input_dir.exists():
            stem_target = data_source.replace(".xlsx.xlsx", "").replace(".xlsx", "").strip().lower()
            for cand in data_input_dir.glob("*"):
                if cand.is_file() and cand.suffix.lower() in SUPPORTED_TABULAR:
                    cand_clean = cand.name.replace(".xlsx.xlsx", "").replace(".xlsx", "").strip().lower()
                    if cand_clean == stem_target:
                        dest = raw_dir / cand.name
                        shutil.copy2(cand, dest)
                        return dest

        if self.drive and self.drive.enabled and folder_id:
            return self.drive.download_dataset_by_name(folder_id, data_source, raw_dir)

        raise FileNotFoundError(
            f"Veri dosyasi yerel dizinde ('data_input/{data_source}') bulunamadi ve Drive baglantisi aktif degil."
        )

    def _fetch_from_url_or_repository(self, url: str, raw_dir: Path) -> Path:
        url = url.strip()
        zenodo_match = re.search(r"zenodo\.org/(?:records|record)/(\d+)", url)
        if zenodo_match:
            record_id = zenodo_match.group(1)
            api_url = f"https://zenodo.org/api/records/{record_id}"
            record_json = self.http.get_json(api_url)
            for f in record_json.get("files", []):
                fname = f.get("key", "")
                ext = Path(fname).suffix.lower()
                if ext in SUPPORTED_TABULAR or ext == ".zip":
                    dl_url = f.get("links", {}).get("self")
                    if dl_url:
                        return self.http.download_file(dl_url, raw_dir / fname)
            raise RuntimeError(f"Zenodo kaydinda ({record_id}) okunabilir veri dosyasi bulunamadi.")

        parsed = urlparse(url)
        fname = Path(parsed.path).name or "downloaded_dataset.csv"
        if not Path(fname).suffix:
            fname += ".csv"
        return self.http.download_file(url, raw_dir / fname)

    def _extract_clean_excel_sheet(self, raw_sheet: pd.DataFrame) -> pd.DataFrame:
        df = raw_sheet.dropna(how="all", axis=0).dropna(how="all", axis=1).reset_index(drop=True)
        if df.empty:
            return df

        best_header_idx = 0
        best_score = -1.0
        scan_limit = min(12, len(df))
