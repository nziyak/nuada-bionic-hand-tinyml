# S10 — kayıt notu (1 Ocak 2027)

- Geçerli oturum **session_01**: 3 açı x 5 hareket x 2 tur (1. tur normal, 2. tur güçlü efor). 1000 Hz, doyma yok.
- Kol açısı farkları IMU'ya göre: 0°-45° 31°, 0°-90° 73°.
- **Kanal 2 ve kanal 3 tamirli sensör** (tamirli A ve B). Kanal 1 ve 4 hiç bozulmamış sensörler.
- 50 Hz gürültüsü: CH3 1-19 mV (birkaç kayıtta 15 mV sınırının biraz üstünde), diğerleri 12 mV altında.
- Normal eforda sinyaller zayıf (en güçlü kanal çoğu kayıtta 7-17 mV).
- `.rejected` iki kayıt (pinch 0° tur 1, fist 0° tur 2): ilk 0,5-0,8 saniyede ESP zaman damgaları düzensizdi, 11:08'de yeniden çekildi, yenileri temiz.
- El açmada diğer 8 kişide en güçlü kanal CH3 iken s10'da kas payı dağınık: CH1 %30, CH2 %27, CH3 %31. CH2/CH3 karışmasından şüphelenildi; kayıttan hemen sonra kolda kontrol edildi, CH3 ED üzerindeydi. Kanal sırası doğru kabul edildi, veride değişiklik yapılmadı.
