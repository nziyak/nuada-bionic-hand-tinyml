# S07 — kayıt notu (31 Aralık 2026)

- 30 kayıt: 3 açı x 5 hareket x 2 tur (1. tur güçlü, 2. tur normal efor). 1000 Hz, kayıp paket ve doyma yok.
- **Kanal 2 ve kanal 3 tamirli sensör** (tamirli A ve B). Kanal 1 ve 4 hiç bozulmamış sensörler.
- **s07 ile s01 (pilot) aynı kişi.** İkisi bir analizde iki ayrı kişi gibi kullanılmamalı.
- Kayıtlar ham. 50 Hz filtresi (`remove_mains`) sonradan, bütün deneklere aynı şekilde uygulanır.
- Dinlenmede 50 Hz: kanal 2'de 11-14 mV, kanal 4'te 10-18 mV (RMS). Kanal 3'ün filtreli dinlenmesi 5-9 mV.
- `rest_deg0_trial1_20261231_203012.csv.rejected`: tekrar alınan ilk REST kaydı, kullanılmaz.

## session_02 (2 Ocak 2027, yeni pedlerle)

- 30 kayıt, session_01 ile aynı düzen (1. tur güçlü, 2. tur normal efor). 1000 Hz, kayıp paket ve doyma yok. Laptop şarjda değildi.
- Amaç: aynı kişide farklı gün karşılaştırması. Kişi sayısını artırmaz.
- 50 Hz en çok 12,1 mV (RMS). Filtreli dinlenme: kanal 3'te 7-11 mV, diğerlerinde en çok 6,2 mV.
- Kol açısı farkı (IMU): 0-45 arası 38°, 0-90 arası 76°.
- Beş `.rejected` REST kaydı var (1 tane 0°, 4 tane 90°), kullanılmaz. Yerlerine yenileri alındı.
