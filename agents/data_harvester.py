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

        for idx in range(scan_limit):
            row_vals = df.iloc[idx]
            non_null = row_vals.dropna()
            if len(non_null) < 2:
                continue
            str_vals = [str(v).strip() for v in non_null if str(v).strip() and not str(v).lower().startswith("unnamed")]
            if len(str_vals) < 2:
                continue
            non_numeric_header_count = sum(
                1 for s in str_vals if pd.isna(pd.to_numeric(s.replace(",", "."), errors="coerce"))
            )
            unique_ratio = len(set(str_vals)) / max(1, len(str_vals))
            score = len(str_vals) * 2.0 + non_numeric_header_count * 1.5 + unique_ratio * 2.0
            if score > best_score:
                best_score = score
                best_header_idx = idx

        header_values = []
        seen_cols: Dict[str, int] = {}
        for col_i, val in enumerate(df.iloc[best_header_idx]):
            col_name = str(val).strip() if pd.notna(val) else ""
            if not col_name or col_name.lower().startswith("unnamed") or col_name.lower() == "nan":
                col_name = f"Col_{col_i + 1}"
            col_name = re.sub(r"\s+", " ", col_name)
            if col_name in seen_cols:
                seen_cols[col_name] += 1
                col_name = f"{col_name}_{seen_cols[col_name]}"
            else:
                seen_cols[col_name] = 1
            header_values.append(col_name)

        data_df = df.iloc[best_header_idx + 1:].copy()
        data_df.columns = header_values
        data_df.dropna(how="all", axis=0, inplace=True)
        data_df.dropna(how="all", axis=1, inplace=True)
        return data_df.reset_index(drop=True)

    def _read_multi_sheet_excel(self, path: Path, raw_dir: Path) -> Tuple[pd.DataFrame, Dict[str, Any]]:
        raw_sheets: Dict[str, pd.DataFrame] = pd.read_excel(path, sheet_name=None, header=None)
        parsed_sheets: Dict[str, pd.DataFrame] = {}
        sheet_digests: List[Dict[str, Any]] = []
        markdown_summaries: List[str] = []

        best_primary_name = None
        best_primary_score = -1.0

        for s_name, s_raw in raw_sheets.items():
            cleaned_df = self._extract_clean_excel_sheet(s_raw)
            if cleaned_df.empty or len(cleaned_df.columns) < 2:
                continue

            std_df, std_info = self._standardize_types(cleaned_df)
            if len(std_df) == 0:
                continue

            parsed_sheets[s_name] = std_df
            n_rows = len(std_df)
            n_num = len(std_info["numeric_columns"])
            is_dashboard = any(k in s_name.lower() for k in DASHBOARD_KEYWORDS)

            sheet_score = (n_rows * max(1, n_num)) * (0.05 if is_dashboard else 1.0)
            if any(k in s_name.lower() for k in ("ham", "raw", "panel", "yillik", "aylik", "annual", "monthly", "lswt", "veri", "data")):
                sheet_score *= 1.8

            if sheet_score > best_primary_score:
                best_primary_score = sheet_score
                best_primary_name = s_name

            sheet_digests.append({
                "sheet_name": s_name,
                "rows": int(n_rows),
                "cols": int(len(std_df.columns)),
                "columns": list(std_df.columns[:18]),
                "numeric_columns": std_info["numeric_columns"][:15]
            })

            if not is_dashboard:
                preview_rows = std_df.head(25)
                try:
                    table_txt = preview_rows.to_string(index=False)
                except Exception:
                    table_txt = str(preview_rows.to_dict(orient="records")[:10])
                markdown_summaries.append(
                    f"[SEKME: {s_name} | Satir: {n_rows}, Sutunlar: {', '.join(std_df.columns[:12])}]\n{table_txt[:1800]}"
                )

        if not parsed_sheets or best_primary_name is None:
            fallback_df = pd.read_excel(path)
            return fallback_df, {"excel_total_sheets": 1}

        all_clean_path = raw_dir / "All_Cleaned_Excel_Sheets.xlsx"
        with pd.ExcelWriter(all_clean_path, engine="openpyxl") as writer:
            for s_name, s_df in parsed_sheets.items():
                safe_title = re.sub(r"[\\/*?:\[\]]", "_", s_name)[:31]
                s_df.to_excel(writer, sheet_name=safe_title, index=False)

        primary_df = parsed_sheets[best_primary_name]
        logger.info(
            f"Cok sekmeli Excel okundu: {len(parsed_sheets)} veri sekmesi islendi. "
            f"Ana sekme: '{best_primary_name}' ({len(primary_df)} satir, {len(primary_df.columns)} sutun)."
        )

        return primary_df, {
            "excel_total_sheets": len(parsed_sheets),
            "primary_analysis_sheet": best_primary_name,
            "all_sheets_overview": sheet_digests,
            "multi_sheet_tables_digest": "\n\n".join(markdown_summaries)[:14000]
        }

    def _read_scientific_file_with_sheets(self, path: Path, raw_dir: Path) -> Tuple[pd.DataFrame, Dict[str, Any]]:
        ext = path.suffix.lower()
        if ext in (".xlsx", ".xls"):
            return self._read_multi_sheet_excel(path, raw_dir)
        return self._read_scientific_file(path), {}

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
            df_multi, _ = self._read_multi_sheet_excel(path, path.parent)
            return df_multi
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
                    cleaned = sample.str.replace(r"(?<=\d),(?=\d{3}\b)", "", regex=True).str.replace(",", ".", regex=False).str.strip()
                    numeric_ratio = pd.to_numeric(cleaned, errors="coerce").notna().mean()
                    if numeric_ratio >= 0.80:
                        col_str = df[col].astype(str).str.replace(r"(?<=\d),(?=\d{3}\b)", "", regex=True).str.replace(",", ".", regex=False).str.strip()
                        df[col] = pd.to_numeric(col_str, errors="coerce")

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
