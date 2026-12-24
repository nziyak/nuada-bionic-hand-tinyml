# S02 – Oturum 01 (24 Aralık 2026)

Katılımcı elinin terlediğini bildirdi. Terlemenin başlangıç zamanı ve elektrot altındaki nem bilinmiyor. Elektrot arızası doğrulanmadı. 30 tam CSV korundu. Disk kesintisi sonrası 90° ikinci tur yeniden başlatıldı.

45° ikinci turda 200 ms örtüşmesiz pencerelerin medyan RMS değerleri (mV):

| Hareket | CH1 | CH2 | CH3 | CH4 |
|---|---:|---:|---:|---:|
| Dinlenme | 13,7 | 52,7 | 30,0 | 26,7 |
| Rahat yumruk | 14,0 | 53,9 | 29,5 | 26,8 |

Bu benzerlik tek başına dışlama gerekçesi değildir. Tekrar alınırsa oturum kimliği 02, katılımcı kimliği s02 olmalı. LOSO'da iki oturum aynı grupta tutulmalı.

## Oturum 02 ve karşılaştırma

30 benzersiz kayıt, 155.024 örnek. Her kayıtta bir adet 2 ms zaman aralığı var. Sabit EMG kanalı veya ADC üst sınırına ulaşan örnek yok.

Her kanal için örtüşmesiz 200 ms pencerelerde RMS hesaplandı ve tam pencerelerin medyanı alındı. Dört kanal medyanının toplamı aynı açı ve turdaki dinlenme toplamına bölündü. Her efor için 12 hareket/açı oranının medyanı aşağıda.

| Efor | Oturum 01 | Oturum 02 |
|---|---:|---:|
| Rahat | 1,03 | 1,44 |
| Güçlü | 1,52 | 2,70 |

45° rahat yumruk oranı 1,01'den 1,06'ya yükseldi. İkinci oturumda CH1 medyanı dinlenmede 8,0 mV, yumrukta 11,6 mV. 0° kayıtlarında dosya başına ortalama X ivmesi ilk oturumda 0,02–0,14 g, ikincide 0,54–0,58 g. Sonraki kayıtlarda IMU yönü ve kol duruşu kontrol edilmeli. Farkın nedeni bu verilerden belirlenemez. Oranlar sınıflandırma başarısı ölçmez.
