"""
Google Drive cift yonlu senkronizasyon modulu:
- 01_Gelen_Veri klasorunden Excel/CSV veri seti indirme
- 02_Biten_Makaleler klasorune nihai Master ZIP paketini yukleme
"""
import io
import json
import logging
import mimetypes
from pathlib import Path
from typing import Optional

logger = logging.getLogger("Workstation.Drive")

SCOPES = ["https://www.googleapis.com/auth/drive"]


class GoogleDriveConnector:
    def __init__(self, service_account_json_str: str):
        self.enabled = bool(service_account_json_str and service_account_json_str.strip())
        self.service = None
        if self.enabled:
            from google.oauth2 import service_account
            from googleapiclient.discovery import build
            info = json.loads(service_account_json_str)
            creds = service_account.Credentials.from_service_account_info(info, scopes=SCOPES)
            self.service = build("drive", "v3", credentials=creds, cache_discovery=False)

    def download_dataset_by_name(self, folder_id: str, filename: str, local_dir: Path) -> Path:
        if not self.enabled:
            raise RuntimeError("Google Drive yetki anahtari (GDRIVE_SERVICE_ACCOUNT_JSON) tanimli degil.")
        from googleapiclient.http import MediaIoBaseDownload

        local_dir.mkdir(parents=True, exist_ok=True)
        safe_name = filename.replace("'", "\\'")
        query = f"'{folder_id}' in parents and name = '{safe_name}' and trashed = false"
        res = self.service.files().list(q=query, fields="files(id, name, mimeType)", pageSize=5).execute()
        files = res.get("files", [])
        if not files:
            query_fallback = f"'{folder_id}' in parents and name contains '{safe_name}' and trashed = false"
            res = self.service.files().list(q=query_fallback, fields="files(id, name, mimeType)", pageSize=5).execute()
            files = res.get("files", [])
        if not files:
            raise FileNotFoundError(f"Google Drive klasorunde '{filename}' adli veri dosyasi bulunamadi.")

        target = files[0]
        file_id = target["id"]
        mime_type = target.get("mimeType", "")
        dest_path = local_dir / target["name"]

        if mime_type == "application/vnd.google-apps.spreadsheet":
            dest_path = dest_path.with_suffix(".xlsx")
            request = self.service.files().export_media(
                fileId=file_id,
                mimeType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            )
        else:
            request = self.service.files().get_media(fileId=file_id)

        with io.FileIO(dest_path, "wb") as fh:
            downloader = MediaIoBaseDownload(fh, request)
            done = False
            while not done:
                _, done = downloader.next_chunk()

        logger.info(f"Drive'dan veri indirildi: {dest_path}")
        return dest_path

    def upload_single_file(self, file_path: Path, parent_folder_id: str) -> Optional[str]:
        if not self.enabled or not parent_folder_id or not file_path.exists():
            return None
        from googleapiclient.http import MediaFileUpload

        mime_type, _ = mimetypes.guess_type(str(file_path))
        media = MediaFileUpload(str(file_path), mimetype=mime_type or "application/zip", resumable=True)
        body = {"name": file_path.name, "parents": [parent_folder_id]}
        created = self.service.files().create(body=body, media_body=media, fields="id").execute()
        logger.info(f"Drive'a Master ZIP paketi yuklendi: {file_path.name}")
        return created.get("id")
