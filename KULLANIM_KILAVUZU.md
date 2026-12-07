# Mevcut Akademik Ofis İçi Çift Akışlı Yapı (13 Modüllü Evrensel Sistem + v3.1 Hakemli Sistem)

Bu paket, mevcut **Akademik Ofis** yapınız (`sefa6kat/akademik-ofis` ve yerel çalışma klasörünüz) içinde **iki farklı iş akışının tek noktadan seçilerek çalıştırılması** için hazırlanmıştır:

1. **Akış 1 — Yeni 13 Modüllü Evrensel Sistem (`main_orchestrator.py`)**
   * Modül 1: Ham Excel'i bozmadan denetim, temiz veri, değişiklik günlüğü ve veri özeti JSON *(Yazar onay kapısı)*
   * Modül 2: Kapsam ve gap belirleme, istatistiksel analiz, 600 DPI beyaz arka planlı grafikler ve `Modul_02_Analiz_Kilidi.json`
   * Modül 3–8: Omurga/Hipotez, Materials & Methods, en az 35 doğrulanmış kaynak hedefli Introduction, kilitli istatistiklere dayalı Results & Discussion (`combined` / `separate`), Conclusion ve Limitations & Future Research
   * Modül 9–11: DOI doğrulamalı References, birleştirme, OMML denklem/simge standardı ve editöryal/AI kalıntı temizliği
   * Modül 12–13: `Modul_12_Tam_Islem_Arsivi.zip` ve `Modul_13_Yayin_Paketi.zip`

2. **Akış 2 — Mevcut Çok Turlu Hakemli Sistem (`v3.1`)**
   * Mevcut `data_input`, `r_scripts`, `virtual_office` ve `agents` bileşenlerinizle uyumlu çalışır. Mevcut v3.1 orkestrator dosyanızı kök dizine `main_orchestrator_v3_1.py` adıyla koyduğunuzda menüden veya GitHub Actions'tan doğrudan tetiklenir.

## Kullanım

* **Yerel PC (`baslat.bat` veya `python main.py`):** Açılışta hangi akışı çalıştırmak istediğinizi sorar (`1` veya `2`).
* **GitHub Actions (`.github/workflows/academic_workstation_router.yml`):** `workflow_mode` açılır menüsünden **13 Modüllü Evrensel Sistem** veya **Eski Çok Turlu Hakemli Sistem (v3.1)** seçilerek çalıştırılır.
