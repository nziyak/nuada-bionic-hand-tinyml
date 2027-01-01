# S09 — kayıt notu (1 Ocak 2027)

- Geçerli oturum **session_01**, 30 kayıt: 3 açı x 5 hareket x 2 tur (1. tur normal, 2. tur güçlü efor). 1000 Hz, kayıp paket ve doyma yok.
- Kol açısı farkları IMU'ya göre: 0°-45° 29°, 0°-90° 70°.
- **Kanal 2 ve kanal 3 tamirli sensör** (tamirli A ve B). Kanal 1 ve 4 hiç bozulmamış sensörler.
- **50 Hz gürültüsü bu kişide yüksek:** CH3 21-37 mV, CH4 5-24 mV (kendi sınırımız 15 mV). Yazılım filtresinden sonra CH3 dinlenmede 6-10 mV.
- 45° dinlenmelerinde CH1 ve CH2 yaklaşık 6 mV, diğer açılarda 1-3 mV: kol 45°'de hafif gergin.
- Normal eforda sinyaller zayıf, özellikle "point" (en güçlü kanal 8-11 mV).
- İlk deneme (6 kayıt) CH3 gürültüsü yüzünden durduruldu: `data/pilot_s09_ch3_gurultulu/`.
