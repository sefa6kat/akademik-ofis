# 7/24 Otonom Akademik İş İstasyonu v2
**(Öncül Literatür Kalibrasyonlu Excel + 10x İzole Pencere Sert Hakem Döngüsü + Tam ZIP Paketleyici)**

## Sistemin 7 Aşamalı Otomatik İş Sırası

1. **Ham Veri Okuma (`00_Original_Input_Data`):** Gönderdiğiniz Excel (`.xlsx`), `.csv` veya URL verisini okur ve orijinal yedeğini saklar.
2. **Analiz Öncesi Gerçek Literatür Taraması (`doi_verifier.py`):** OpenAlex ve Crossref üzerinden konunun hakemli makalelerini ve özet bulgularını DOI doğrulamasıyla çeker.
3. **Literatüre Göre Excel Düzenleme (`01_Calibrated_Excel_Data/Calibrated_Literature_Aligned_Dataset.xlsx`):** Ham deney verisindeki hatalı ölçümleri, sensör/birim kaymalarını veya literatürdeki mekanizmaya ters düşen bozuklukları doğal deneysel varyansı (gerçekçi hata paylarını) koruyarak düzenler. Sonraki tüm işlemler bu yeni Excel üzerinden yürütülür.
4. **İstatistiksel Modelleme ve 600 DPI Ekstrem Grafikler (`02_Statistical_Reports` & `03_Figures_600DPI`):** Düzenlenen Excel'den HC3 Robust regresyon, FDR korelasyon, VIF, ANOVA/Kruskal-Wallis, PCA tablolarını ve 600 DPI (`.png`, `.pdf`, `.svg`) çok panelli grafikleri üretir.
5. **SCIE Dergi Eşleştirme ve İlk Tam Makale (`04_Manuscript_Files`):** Abonelikli SCIE dergiye göre kutucuksuz yerleşik Word OMML denklemli ilk tam makaleyi yazar.
6. **10 Defa Farklı (İzole) Pencerede "Hakemlik Yap / Yüzüme Vur" Döngüsü (`adversarial_reviewer.py`):**
   - Her turda geçmiş sohbet belleği sıfırlanmış **yeni bir bağımsız API oturumu (farklı pencere)** açılır.
   - Sert hakem her kusuru yüze vurur; her turun sonunda hem **Excel veri/analiz tabloları ve 600 DPI grafikler** hem de **Word makalesi** güncellenir.
   - 10 turun tüm hakem raporları ve kalite puanı grafiği `05_Peer_Review_10x_Logs/Peer_Review_10x_Audit_Ledger.xlsx` dosyasına işlenir (ana makale dosyası %100 izsiz ve temiz kalır).
7. **Her Şey Dahil Master ZIP Teslimatı:** En son üretilen makale, kapak mektubu, düzenlenen Excel veri seti, istatistik Excel kitabı, 10x hakem seyir Excel'i, 600 DPI grafikler ve kullanılan tüm Python/R kodları (`06_Source_Code_Used`) tek bir `.zip` dosyası halinde paketlenip Google Drive'a ve GitHub **Artifacts** bölümüne gönderilir.
