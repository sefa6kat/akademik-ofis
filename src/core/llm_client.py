import json
import re
import time
from typing import Any, Dict, List, Optional

from google import genai
from google.genai import types


class UniversalLLMClient:
    """Sifir halusinasyon ve kilitli sayi kurallariyla calisan evrensel LLM istemcisi."""

    def __init__(
        self,
        api_key: str,
        model_name: Optional[str] = None,
        model: Optional[str] = None,
        fallback_models: Optional[List[str]] = None,
    ):
        if not api_key:
            raise ValueError("GEMINI_API_KEY bulunamadi. Ortam degiskenini ayarlayin.")
        resolved_model = model_name or model or "gemini-3.5-flash-lite"
        if "2.5-flash" in resolved_model:
            resolved_model = "gemini-3.5-flash-lite"
        self.client = genai.Client(api_key=api_key)
        self.primary_model = resolved_model
        self.models: List[str] = [resolved_model]
        for fb in (fallback_models or ["gemini-3.5-flash-lite", "gemini-2.5-pro"]):
            clean_fb = "gemini-3.5-flash-lite" if (fb and "2.5-flash" in fb) else fb
            if clean_fb and clean_fb not in self.models:
                self.models.append(clean_fb)

    def generate_text(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.2,
    ) -> str:
        last_error: Optional[Exception] = None
        for model_id in self.models:
            for attempt in range(3):
                try:
                    resp = self.client.models.generate_content(
                        model=model_id,
                        contents=user_prompt,
                        config=types.GenerateContentConfig(
                            system_instruction=system_prompt,
                            temperature=temperature,
                        ),
                    )
                    text = (resp.text or "").strip()
                    if text:
                        return text
                    raise ValueError(f"Bos yanit dondu (model={model_id})")
                except Exception as e:
                    last_error = e
                    if attempt < 2:
                        time.sleep(2 ** attempt)
        raise RuntimeError(f"LLM cagrisi tum modellerde basarisiz oldu: {last_error}")

    def _extract_json_block(self, raw: str) -> str:
        cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw.strip(), flags=re.MULTILINE).strip()
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start != -1 and end != -1 and end > start:
            return cleaned[start : end + 1]
        return cleaned

    def generate_json(self, system_prompt: str, user_prompt: str) -> Dict[str, Any]:
        raw = self.generate_text(
            system_prompt
            + "\nYalnizca gecerli bir JSON nesnesi dondur. Markdown kod blogu veya ek aciklama kullanma.",
            user_prompt,
            temperature=0.1,
        )
        candidate = self._extract_json_block(raw)
        try:
            return json.loads(candidate)
        except json.JSONDecodeError:
            repaired = re.sub(r",\s*([}\]])", r"\1", candidate)
            return json.loads(repaired)
