"""
HTTP 429 ve Baglanti Hatalarina Dayanikli Veri Cekme Istemcisi
"""
import time
import random
import logging
from pathlib import Path
from typing import Any, Dict, Optional
import requests

logger = logging.getLogger("Workstation.HTTP")


class ResilientHTTPClient:
    def __init__(self, mailto: str = "academic.workstation@example.org", max_retries: int = 6, base_backoff: float = 2.5):
        self.max_retries = max_retries
        self.base_backoff = base_backoff
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": f"AutonomousAcademicWorkstation/2.0 (mailto:{mailto})",
            "Accept": "application/json, text/csv, */*"
        })

    def get_json(self, url: str, params: Optional[Dict[str, Any]] = None, timeout: int = 45) -> Dict[str, Any]:
        resp = self._request("GET", url, params=params, timeout=timeout)
        return resp.json()

    def download_file(self, url: str, dest_path: Path, params: Optional[Dict[str, Any]] = None, timeout: int = 120) -> Path:
        dest_path.parent.mkdir(parents=True, exist_ok=True)
        resp = self._request("GET", url, params=params, timeout=timeout, stream=True)
        with open(dest_path, "wb") as f:
            for chunk in resp.iter_content(chunk_size=1024 * 64):
                if chunk:
                    f.write(chunk)
        logger.info(f"Dosya indirildi: {dest_path} ({dest_path.stat().st_size / 1024:.1f} KB)")
        return dest_path

    def _request(self, method: str, url: str, **kwargs) -> requests.Response:
        last_err = None
        for attempt in range(1, self.max_retries + 1):
            try:
                response = self.session.request(method, url, **kwargs)
                if response.status_code == 429 or response.status_code in (500, 502, 503, 504):
                    retry_after = response.headers.get("Retry-After")
                    if retry_after and retry_after.isdigit():
                        wait_s = float(retry_after) + random.uniform(0.5, 2.0)
                    else:
                        wait_s = self.base_backoff * (2 ** (attempt - 1)) + random.uniform(0.5, 2.5)
                    logger.warning(
                        f"HTTP {response.status_code} alindi ({url}). Deneme {attempt}/{self.max_retries}, {wait_s:.1f} sn bekleniyor..."
                    )
                    time.sleep(wait_s)
                    continue
                response.raise_for_status()
                return response
            except requests.RequestException as exc:
                last_err = exc
                wait_s = self.base_backoff * (2 ** (attempt - 1)) + random.uniform(0.3, 1.5)
                logger.warning(f"Baglanti hatasi ({exc}). Deneme {attempt}/{self.max_retries}, {wait_s:.1f} sn bekleniyor...")
                time.sleep(wait_s)
        raise RuntimeError(f"URL erisimi {self.max_retries} deneme sonunda basarisiz oldu: {url} | Son hata: {last_err}")
