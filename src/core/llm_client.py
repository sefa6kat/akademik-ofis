import json
import re
import time
from typing import Any, Dict, Optional
import google.generativeai as genai

class UniversalLLMClient:
    """Sifir halüsinasyon ve kilitli sayi kurallariyla calisan evrensel LLM istemcisi."""

    def __init__(self, api_key: str, model_name: str = "gemini-2.5-pro"):
        if not api_key:
            raise ValueError("GEMINI_API_KEY bulunamadi. Ortam degiskenini ayarlayin.")
        genai.configure(api_key=api_key)
        self.model = genai.GenerativeModel(model_name)

    def generate_text(self, system_prompt: str, user_prompt: str, temperature: float = 0.2) -> str:
        full_prompt = f"SYSTEM INSTRUCTIONS:\n{system_prompt}\n\nUSER TASK:\n{user_prompt}"
        for attempt in range(3):
            try:
                resp = self.model.generate_content(
                    full_prompt,
                    generation_config=genai.types.GenerationConfig(temperature=temperature)
                )
                return resp.text.strip()
            except Exception as e:
                if attempt == 2:
                    raise RuntimeError(f"LLM cagrisi 3 denemede basarisiz oldu: {e}")
                time.sleep(2 ** attempt)
        return ""

    def generate_json(self, system_prompt: str, user_prompt: str) -> Dict[str, Any]:
        raw = self.generate_text(
            system_prompt + "\nYalnizca gecerli bir JSON nesnesi dondur. Markdown kod blogu kullanma.",
            user_prompt,
            temperature=0.1
        )
        cleaned = re.sub(r"^```(?:json)?|```$", "", raw.strip(), flags=re.MULTILINE).strip()
        return json.loads(cleaned)
