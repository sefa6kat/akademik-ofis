"""
Izole Pencere (Stateless Session), Otomatik Aktif Model Kesfi ve Hizli HTTP 429 Gecisli Gemini API Ag Gecidi
- AQ. ve AIza formatindaki tum anahtarlarla (x-goog-api-key basligi uzerinden) dogrudan calisir.
- Kaldirilan/eski model adlarinda (HTTP 404) beklemeden sonraki aktif modele gecer.
- HTTP 429 kota/hiz sinirlarinda tek modelde uzun bekleme yapmadan hizla diger aktif modellere gecer.
"""
import json
import re
import time
import random
import logging
from typing import Any, List
import requests

logger = logging.getLogger("Workstation.GeminiGateway")


class StatelessGeminiGateway:
    BASE_URL = "https://generativelanguage.googleapis.com/v1beta"

    def __init__(
        self,
        api_key: str,
        max_retries: int = 4,
        base_backoff: float = 2.0,
        max_429_per_model: int = 2
    ):
        self.api_key = (api_key or "").strip().strip('"').strip("'")
        self.max_retries = max_retries
        self.base_backoff = base_backoff
        self.max_429_per_model = max_429_per_model
        self._active_models_cache: List[str] = []

    def _discover_active_text_models(self) -> List[str]:
        if self._active_models_cache:
            return self._active_models_cache
        try:
            resp = requests.get(
                f"{self.BASE_URL}/models",
                headers={"x-goog-api-key": self.api_key},
                params={"pageSize": 100},
                timeout=30,
            )
            resp.raise_for_status()
            models_data = resp.json().get("models", [])
            excluded_tags = (
                "tts", "audio", "image", "imagen", "veo", "embedding",
                "aqa", "robotics", "computer-use", "learnlm", "gemma"
            )
            valid = []
            for m in models_data:
                methods = m.get("supportedGenerationMethods", [])
                raw_name = m.get("name", "").replace("models/", "")
                low = raw_name.lower()
                if "generateContent" in methods and low.startswith("gemini-") and not any(t in low for t in excluded_tags):
                    valid.append(raw_name)

            valid.sort(reverse=True)
            self._active_models_cache = valid
            logger.info(f"Hesapta aktif {len(valid)} metin modeli kesfedildi: {valid[:8]}")
        except Exception as exc:
            logger.warning(f"Aktif model listesi alinamadi, varsayilan liste kullanilacak: {exc}")
        return self._active_models_cache

    @staticmethod
    def _is_unstable_or_rate_limited_model(model_name: str) -> bool:
        low = model_name.lower()
        return any(tag in low for tag in ("omni", "preview", "exp"))

    def _build_candidate_queue(self, requested_models: List[str]) -> List[str]:
        active = self._discover_active_text_models()
        wants_pro = any("pro" in m.lower() for m in requested_models)

        queue: List[str] = []

        # 1. Istenen kararli modeller aktif listede varsa once ekle
        for req in requested_models:
            clean_req = req.replace("models/", "").strip()
            if self._is_unstable_or_rate_limited_model(clean_req):
                continue
            if (not active or clean_req in active) and clean_req not in queue:
                queue.append(clean_req)

        # 2. Aktif listedeki kararli modelleri (flash-lite / flash / pro) sirala
        if active:
            stable_active = [m for m in active if not self._is_unstable_or_rate_limited_model(m)]
            unstable_active = [m for m in active if self._is_unstable_or_rate_limited_model(m)]

            lite_pool = [m for m in stable_active if "lite" in m.lower()]
            flash_pool = [m for m in stable_active if "flash" in m.lower() and "lite" not in m.lower()]
            pro_pool = [m for m in stable_active if "pro" in m.lower()]
            other_stable = [m for m in stable_active if m not in lite_pool + flash_pool + pro_pool]

            ordered_stable = (
                (pro_pool + flash_pool + lite_pool + other_stable)
                if wants_pro
                else (lite_pool + flash_pool + pro_pool + other_stable)
            )
            for m in ordered_stable + unstable_active:
                if m not in queue:
                    queue.append(m)
        else:
            for fallback in ("gemini-flash-lite-latest", "gemini-pro-latest"):
                if fallback not in queue:
                    queue.append(fallback)

        return queue

    @staticmethod
    def _parse_clean_json(raw_text: str) -> Any:
        cleaned = raw_text.strip()
        if cleaned.startswith("```"):
            cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
            cleaned = re.sub(r"\s*```$", "", cleaned)
        return json.loads(cleaned.strip())

    def generate_isolated_json(
        self,
        prompt: str,
        models_priority: List[str],
        temperature: float = 0.25,
        system_instruction: str = ""
    ) -> Any:
        """
        Gecmis sohbet bellegi OLMAYAN tamamen izole bir API cagrisi yapar.
        HTTP 404 ve arka arkaya HTTP 429 durumlarinda vakit kaybetmeden sonraki modele gecer.
        """
        if not self.api_key:
            raise RuntimeError("GEMINI_API_KEY tanimli degil!")

        candidate_models = self._build_candidate_queue(models_priority)
        headers = {
            "Content-Type": "application/json",
            "x-goog-api-key": self.api_key,
        }

        last_err = None
        for model_name in candidate_models:
            url = f"{self.BASE_URL}/models/{model_name}:generateContent"
            payload: dict = {
                "contents": [{"role": "user", "parts": [{"text": prompt}]}],
                "generationConfig": {
                    "temperature": temperature,
                    "responseMimeType": "application/json"
                }
            }
            if system_instruction:
                payload["systemInstruction"] = {"parts": [{"text": system_instruction}]}

            rate_limit_hits = 0
            move_to_next_model = False

            with requests.Session() as isolated_session:
                for attempt in range(1, self.max_retries + 1):
                    try:
                        resp = isolated_session.post(
                            url,
                            headers=headers,
                            json=payload,
                            timeout=180
                        )
                        if resp.status_code == 404:
                            logger.warning(f"Model bulunamadi/kullanim disi ({model_name} -> HTTP 404). Sonraki modele geciliyor...")
                            last_err = f"404 Not Found ({model_name})"
                            move_to_next_model = True
                            break

                        if resp.status_code == 429:
                            rate_limit_hits += 1
                            last_err = f"429 Rate Limit ({model_name})"
                            if rate_limit_hits >= self.max_429_per_model:
                                logger.warning(
                                    f"Model {model_name} ust uste {rate_limit_hits} kez HTTP 429 verdi; "
                                    f"uzun bekleme yapilmadan sonraki aktif modele geciliyor..."
                                )
                                move_to_next_model = True
                                break
                            wait_s = self.base_backoff * rate_limit_hits + random.uniform(0.4, 1.4)
                            logger.warning(
                                f"Gemini HTTP 429 ({model_name}, {rate_limit_hits}/{self.max_429_per_model}). "
                                f"{wait_s:.1f} sn sonra tekrar deneniyor..."
                            )
                            time.sleep(wait_s)
                            continue

                        if resp.status_code in (500, 502, 503, 504):
                            wait_s = self.base_backoff * attempt + random.uniform(0.5, 1.5)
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
                        return self._parse_clean_json(text_out)
                    except Exception as exc:
                        last_err = exc
                        wait_s = self.base_backoff * min(attempt, 2) + random.uniform(0.4, 1.2)
                        logger.warning(f"Gemini yanit/JSON uyarisi ({model_name}, deneme {attempt}): {exc}")
                        time.sleep(wait_s)

            if move_to_next_model:
                continue

        raise RuntimeError(f"Gemini API tum modellerde yanit veremedi. Son hata: {last_err}")
