"""
Sanal Arastirma Ofisi Yerel & Bulut Köprü Sunucusu (office_server.py)
Calistirmak icin:
    python office_server.py
Tarayicida otomatik olarak http://127.0.0.1:8080 adresinde Sanal Ofis ekranini acar!
"""
import os
import json
import threading
import webbrowser
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, UploadFile, File, Form
from fastapi.responses import HTMLResponse, FileResponse, JSONResponse
import uvicorn

from config import WorkstationConfig
from agents.gemini_gateway import StatelessGeminiGateway
from main_orchestrator import run_workstation

app = FastAPI(title="7/24 Otonom Akademik Sanal Ofis v3")
STATE_FILE = Path("virtual_office") / "live_office_state.json"
WORKER_LOCK = threading.Lock()


@app.get("/", response_class=HTMLResponse)
def serve_virtual_office():
    html_path = Path("virtual_office") / "index.html"
    return html_path.read_text(encoding="utf-8")


@app.get("/api/state")
def get_live_state():
    if STATE_FILE.exists():
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    return {"status": "idle", "stage_number": 0, "speech_text_tr": "Sanal Ofis hazır."}


@app.post("/api/upload_and_start")
async def upload_and_start(
    topic: str = Form("Riverine CO2 efflux dynamics and catchment controls"),
    mode: str = Form("drive_or_local"),
    data_url: str = Form(""),
    rounds: int = Form(10),
    calibrate_lit: str = Form("true"),
    language: str = Form("English"),
    notes: str = Form(""),
    excel_file: Optional[UploadFile] = File(None)
):
    if WORKER_LOCK.locked():
        return JSONResponse({"ok": False, "message": "Ekip şu anda aktif bir makale üzerinde çalışıyor!"}, status_code=409)

    data_source = data_url.strip()
    if excel_file and excel_file.filename:
        in_dir = Path("data_input")
        in_dir.mkdir(parents=True, exist_ok=True)
        saved_path = in_dir / excel_file.filename
        content = await excel_file.read()
        saved_path.write_bytes(content)
        data_source = excel_file.filename
        mode = "drive_or_local"

    os.environ["WORKSTATION_MODE"] = mode
    os.environ["WORKSTATION_DATA_SOURCE"] = data_source
    os.environ["WORKSTATION_TOPIC"] = topic
    os.environ["ADVERSARIAL_REVIEW_ROUNDS"] = str(rounds)
    os.environ["ENABLE_LIT_CALIBRATION"] = calibrate_lit
    os.environ["WORKSTATION_LANGUAGE"] = language
    os.environ["WORKSTATION_NOTES"] = notes

    def _bg_job():
        with WORKER_LOCK:
            run_workstation()

    threading.Thread(target=_bg_job, daemon=True).start()
    return {"ok": True, "message": "Görev Baş Koordinatöre iletildi, ekip çalışmaya başladı!"}


@app.post("/api/voice_chat")
async def voice_chat_with_office(question: str = Form(...)):
    """Kullanicinin mikrofonla sordugu soruyu o anki canli ofis durumuna bakarak yanitlar."""
    state = {}
    if STATE_FILE.exists():
        state = json.loads(STATE_FILE.read_text(encoding="utf-8"))

    cfg = WorkstationConfig()
    if not cfg.gemini_api_key:
        active = state.get("active_agent", "koordinator")
        return {
            "speaker": active,
            "reply_tr": (
                f"Hocam şu anda aşama {state.get('stage_number', 0)}'deyiz, hakem turu "
                f"{state.get('review_round', 0)}. Son durum: {state.get('speech_text_tr', 'Hazır beklemekteyiz.')}"
            )
        }

    gw = StatelessGeminiGateway(api_key=cfg.gemini_api_key)
    prompt = f"""Sen Prof. Dr. Sefa Altıkat'ın 7/24 Otonom Akademik Araştırma Ofisindeki Baş Koordinatör Doç. Dr. Selim'sin.
Hoca sana sesli olarak şunu sordu: "{question}"

Şu anki canlı ofis durumu (JSON):
{json.dumps(state, ensure_ascii=False)}

Kısa, net, saygılı, doğal Türkçe ile (2-3 cümlede, sesli okunmaya uygun, yıldız veya markdown işareti olmadan) yanıt ver.
JSON döndür: {{"speaker": "koordinator", "reply_tr": "..."}}"""
    try:
        res = gw.generate_isolated_json(prompt, [cfg.fast_model], temperature=0.3)
        return res
    except Exception:
        return {"speaker": "koordinator", "reply_tr": state.get("speech_text_tr", "Ekip görevinin başında hocam.")}


@app.get("/api/download_latest_zip")
def download_latest_zip():
    zips = sorted(Path("output_bundle").glob("*.zip"), key=lambda p: p.stat().st_mtime, reverse=True)
    if not zips:
        return JSONResponse({"error": "Henüz tamamlanmış bir ZIP paketi yok."}, status_code=404)
    return FileResponse(zips[0], filename=zips[0].name, media_type="application/zip")


if __name__ == "__main__":
    print("Sanal Arastirma Ofisi baslatiliyor: http://127.0.0.1:8080")
    threading.Timer(1.2, lambda: webbrowser.open("http://127.0.0.1:8080")).start()
    uvicorn.run(app, host="127.0.0.1", port=8080)
