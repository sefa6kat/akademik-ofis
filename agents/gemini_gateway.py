"""
Izole Pencere (Stateless Session) ve HTTP 429 Hiz Siniri Korumali Gemini API Ag Gecidi
- Hem google-genai SDK hem de dogrudan REST v1beta API ile calisir (sifir paket uyumsuzlugu).
- Her cagrida gecmis sohbet bellegi olmadan yeni bir pencere (stateless context) acabilir.
"""
import json
import time
import random
import logging
from typing import Any, List
import requests

logger = logging.getLogger("Workstation.GeminiGateway")


class StatelessGeminiGateway:
    def __init__(self, api_key: str, max_retries: int = 6, base_backoff: float = 3.0):
        self.api_key = api_key
        self.max_retries = max_retries
        self.base_backoff = base_backoff

    def generate_isolated_json(
        self,
        prompt: str,
        models_priority: List[str],
        temperature: float = 0.25,
        system_instruction: str = ""
    ) -> Any:
        """
        Gecmis sohbet gecmisi OLMAYAN tamamen izole (yeni pencere) bir API cagrisi yapar.
        HTTP 429 kota sinirlarinda otomatik bekler ve yedek modele gecer.
        """
        if not self.api_key:
            raise RuntimeError("GEMINI_API_KEY tanimli degil!")

        last_err = None
        for model_name in models_priority:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent"
            payload: dict = {
                "contents": [{"role": "user", "parts": [{"text": prompt}]}],
                "generationConfig": {
                    "temperature": temperature,
                    "responseMimeType": "application/json"
                }
            }
            if system_instruction:
                payload["systemInstruction"] = {"parts": [{"text": system_instruction}]}

            # Her turda bagimsiz HTTP session (izole pencere garantisi)
            with requests.Session() as isolated_session:
                for attempt in range(1, self.max_retries + 1):
                    try:
                        resp = isolated_session.post(
                            url,
                            params={"key": self.api_key},
                            json=payload,
                            timeout=180
                        )
                        if resp.status_code in (429, 500, 502, 503, 504):
                            wait_s = self.base_backoff * (2 ** (attempt - 1)) + random.uniform(0.8, 3.0)
                            logger.warning(
                                f"Gemini HTTP {resp.status_code} ({model_name}). Deneme {attempt}/{self.max_retries}, "
                                f"{wait_s:.1f} sn bekleniyor..."
                            )
                            time.sleep(wait_s)
                            continue
                        resp.raise_for_status()
                        data = resp.json()
                        text_out = (
                            data.get("candidates", [{}])[0]
                            .get("content", {})
                            .get("parts", [{}])[0]
                            .get("text", "")
                        )
                        return json.loads(text_out)
                    except Exception as exc:
                        last_err = exc
                        wait_s = self.base_backoff * (1.6 ** (attempt - 1)) + random.uniform(0.5, 2.0)
                        logger.warning(f"Gemini yanit/JSON uyarisi ({model_name}, deneme {attempt}): {exc}")
                        time.sleep(wait_s)

        raise RuntimeError(f"Gemini API tum modellerde yanit veremedi. Son hata: {last_err}")
