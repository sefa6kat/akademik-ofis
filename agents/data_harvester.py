"""
Hibrit Veri Giris Modulu
- Kullanicinin gonderdigi Excel (.xlsx/.xls), CSV, Parquet, NetCDF veya URL verisini okur
- Orijinal yedegi '00_Original_Input_Data' altina saklar
"""
import re
import shutil
import zipfile
import logging
from pathlib import Path
from typing import Dict, Any, Tuple, Optional
from urllib.parse import urlparse

import numpy as np
import pandas as pd

from agents.http_client import ResilientHTTPClient
from agents.drive_connector import GoogleDriveConnector

logger = logging.getLogger("Workstation.DataHarvester")

SUPPORTED_TABULAR = {".csv", ".tsv", ".txt", ".xlsx", ".xls", ".parquet", ".nc", ".nc4"}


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
            df = self._read_scientific_file(file_path)
            provenance["resolved_file"] = file_path.name

        elif mode_clean in ("url_fetch", "url"):
            file_path = self._fetch_from_url_or_repository(data_source, raw_dir)
            df = self._read_scientific_file(file_path)
            provenance["resolved_file"] = file_path.name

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

    def _autonomous_open_data_harvest(self, topic: str, raw_dir: Path) -> Tuple[pd.DataFrame, Dict[str, Any]]:
        logger.info(f"Acik bilimsel veritabanlarinda konu taraniyor: {topic}")
        try:
            z_params = {"q": topic, "type": "dataset", "size": 8, "sort": "bestmatch"}
            z_res = self.http.get_json("https://zenodo.org/api/records", params=z_params)
            for hit in z_res.get("hits", {}).get("hits", []):
                for f in hit.get("files", []):
                    fname = f.get("key", "")
                    size_mb = f.get("size", 0) / (1024 * 1024)
                    ext = Path(fname).suffix.lower()
                    if ext in {".csv", ".xlsx", ".tsv"} and 0.005 <= size_mb <= 65.0:
                        dl_url = f.get("links", {}).get("self")
                        local_f = self.http.download_file(dl_url, raw_dir / fname)
                        df = self._read_scientific_file(local_f)
                        if len(df) >= 20 and df.select_dtypes(include=[np.number]).shape[1] >= 2:
                            return df, {
                                "autonomous_repository": "Zenodo Open Science Repository",
                                "dataset_title": hit.get("metadata", {}).get("title", ""),
                                "dataset_doi": hit.get("doi", ""),
                                "resolved_file": fname
                            }
        except Exception as exc:
            logger.warning(f"Zenodo aramasi yedek kaynaga geciyor: {exc}")

        indicators = {
            "EN.GHG.CO2.MT.CE.AR5": "CO2_Emissions_MtCO2e",
            "ER.H2O.FWTL.K3": "Annual_Freshwater_Withdrawals_Billion_m3",
            "ER.H2O.INTR.PC": "Renewable_Internal_Freshwater_m3_per_capita",
            "AG.LND.FRST.ZS": "Forest_Area_Pct_Land",
            "AG.LND.AGRI.ZS": "Agricultural_Land_Pct",
            "EN.ATM.PM25.MC.M3": "PM25_Mean_Exposure_ug_m3",
            "NY.GDP.PCAP.KD": "GDP_per_Capita_Constant_USD"
        }
        frames = []
        for code, col_name in indicators.items():
            wb_url = f"https://api.worldbank.org/v2/country/all/indicator/{code}"
            js = self.http.get_json(wb_url, params={"format": "json", "per_page": 6000, "date": "2000:2023"})
            if isinstance(js, list) and len(js) > 1 and js[1]:
                rows = []
                for entry in js[1]:
                    val = entry.get("value")
                    iso3 = entry.get("countryiso3code")
                    if val is not None and iso3:
                        rows.append({
                            "Country_ISO3": iso3,
                            "Country_Name": entry.get("country", {}).get("value", ""),
                            "Year": int(entry.get("date", 0)),
                            col_name: float(val)
                        })
                if rows:
                    frames.append(pd.DataFrame(rows))

        if not frames:
            raise RuntimeError("Otonom acik veri kaynagi uygun sayisal veri donduremedi.")

        merged = frames[0]
        for nxt in frames[1:]:
            merged = pd.merge(merged, nxt, on=["Country_ISO3", "Country_Name", "Year"], how="outer")

        merged = merged.dropna(thresh=5).sort_values(["Country_ISO3", "Year"]).reset_index(drop=True)
        saved_csv = raw_dir / "WorldBank_Environmental_Hydro_Carbon_Panel.csv"
        merged.to_csv(saved_csv, index=False)
        return merged, {
            "autonomous_repository": "World Bank Open Data API v2",
            "dataset_title": "Global Multi-Decadal Environmental, Freshwater, and Carbon Dynamics Panel (2000-2023)",
            "dataset_doi": "https://data.worldbank.org/",
            "resolved_file": saved_csv.name
        }

    def _read_scientific_file(self, path: Path) -> pd.DataFrame:
        ext = path.suffix.lower()
        if ext == ".zip":
            extract_dir = path.parent / f"extracted_{path.stem}"
            with zipfile.ZipFile(path, "r") as zf:
                zf.extractall(extract_dir)
            for sub in sorted(extract_dir.rglob("*")):
                if sub.is_file() and sub.suffix.lower() in SUPPORTED_TABULAR:
                    return self._read_scientific_file(sub)
            raise ValueError(f"ZIP arsivi icinde desteklenen veri tablosu bulunamadi: {path.name}")

        if ext in (".xlsx", ".xls"):
            return pd.read_excel(path)
        if ext == ".parquet":
            return pd.read_parquet(path)
        if ext in (".nc", ".nc4"):
            import xarray as xr
            ds = xr.open_dataset(path)
            return ds.to_dataframe().reset_index()
        if ext == ".tsv":
            return pd.read_csv(path, sep="\t")

        for enc in ("utf-8-sig", "utf-8", "latin-1", "cp1254"):
            try:
                return pd.read_csv(path, sep=None, engine="python", encoding=enc)
            except Exception:
                continue
        return pd.read_csv(path)

    def _standardize_types(self, df: pd.DataFrame) -> Tuple[pd.DataFrame, Dict[str, Any]]:
        df = df.copy()
        initial_shape = df.shape
        df.dropna(how="all", axis=0, inplace=True)
        df.dropna(how="all", axis=1, inplace=True)
        df.columns = [str(c).strip() for c in df.columns]

        for col in df.columns:
            if df[col].dtype == object:
                sample = df[col].dropna().astype(str).head(50)
                if len(sample) > 0:
                    cleaned = sample.str.replace(",", ".", regex=False).str.strip()
                    numeric_ratio = pd.to_numeric(cleaned, errors="coerce").notna().mean()
                    if numeric_ratio >= 0.85:
                        df[col] = pd.to_numeric(
                            df[col].astype(str).str.replace(",", ".", regex=False).str.strip(),
                            errors="coerce"
                        )

        num_cols = df.select_dtypes(include=[np.number]).columns.tolist()
        cat_cols = [c for c in df.columns if c not in num_cols]
        return df.reset_index(drop=True), {
            "initial_rows": int(initial_shape[0]),
            "initial_cols": int(initial_shape[1]),
            "clean_rows": int(df.shape[0]),
            "clean_cols": int(df.shape[1]),
            "numeric_columns": num_cols,
            "categorical_columns": cat_cols
        }
