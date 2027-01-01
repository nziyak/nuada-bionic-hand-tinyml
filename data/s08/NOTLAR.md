# S08 — kayıt notu (31 Aralık 2026)

- Geçerli oturum **session_02**. İlk oturumda MPU koldan ayrıydı, `data/pilot_s08_mpu_ayrik/` klasörüne taşındı.
- 3 açı x 5 hareket x 2 tur (1. tur güçlü, 2. tur normal efor). 1000 Hz, kayıp paket ve doyma yok.
- Kol açısı farkları IMU'ya göre: 0°-45° 37°, 0°-90° 77°.
- **Kanal 2 ve kanal 3 tamirli sensör** (tamirli A ve B). Kanal 1 ve 4 hiç bozulmamış sensörler.
- İki oturum art arda alındığı için session_02'de yorgunluk olabilir. Güçlü yumruk 0°'de ilk oturumdan belirgin düşük.
- `rest_deg90_trial1_20261231_211634.csv.rejected`: 3,75. saniyede kısa hareket var, kullanılmaz.
- `compare_calibration.py` Deney A session_01 arar; s08 için session_02 kullanılmalı.
