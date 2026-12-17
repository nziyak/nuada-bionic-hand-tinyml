# Nuada — Hızlı Veri Toplama Rehberi (Saha Kartı)

Bu sayfa, piller takıldığı andan itibaren **hiç beklemeden** sensör yerleştirme ve bilgisayara veri kaydetme adımlarını tek yerde özetler.

---

## 1. Tek Seferlik Hazırlık

1. **Laptop Güvenliği:** Elektrotlar vücuda bağlıyken bilgisayarı mutlaka **şarjdan çıkarın** (pilde çalışsın).
2. **ESP32 Firmware (daha önce atılmadıysa):**
   ```bash
   /home/zia/.platformio/penv/bin/pio run -d firmware/esp32s3_ad8232_test -t upload
   ```
   * ESP32 üzerindeki LED **Yeşil** yanıyorsa MPU-6050 bağlıdır. **Sarı** yanıyorsa `GPIO 8 (SDA)` / `GPIO 9 (SCL)` kablolarını kontrol edin.

---

## 2. Donanımı Çalıştırma Sırası (30 sn)

1. **Pilleri takın:** İki adet 9 V pili başlıklara takın (`K+ = +9 V`, `K0 = GND`, `K- = -9 V`).
2. **Bağlantıları gözle doğrulayın:**
   * **Hub → ESP32:** `E0 → GND`, `E1 → GPIO 1`, `E2 → GPIO 2`, `E3 → GPIO 3`, `E4 → GPIO 4`
   * **MPU-6050 → ESP32:** `VCC → 3V3`, `GND → GND`, `SDA → GPIO 8`, `SCL → GPIO 9`
   * *(Not: `±9 V` hatları ESP32'ye gitmez; ESP32 gücü bilgisayardan USB Type-C ile alır.)*
3. **USB Type-C:** ESP32'yi veri aktaran Type-C kablo ile bilgisayara bağlayın.

---

## 3. Elektrotları Hangi Kasa Takacağız? (Toplam 9 Ped)

* Önkolu alkollü mendille silip kurutun.
* Her pedin ortasına mercimek tanesi kadar iletken jel sürün.
* Her kanalın **2 aktif elektrodunu** kas lifine paralel, **2 cm** arayla yapıştırın:

| Kanal | ESP32 Pini | Hedef Kas | Koldaki Yeri (Elle Nasıl Bulunur?) | İlgili Hareket |
| :--- | :--- | :--- | :--- | :--- |
| **CH1** | `GPIO 1` | **FDS** (Flexor Digitorum Superficialis) | Önkol **iç-orta** (dirsekten ~5 cm aşağı, yumruk sıkınca kabaran kas) | `fist` (Yumruk) |
| **CH2** | `GPIO 2` | **FPL** (Flexor Pollicis Longus) | Önkol **iç-başparmak yanı** (başparmağı bükünce kasılan bölge) | `pinch` (Cımbız) |
| **CH3** | `GPIO 3` | **ED** (Extensor Digitorum) | Önkol **dış/arka orta** (parmakları gergin açınca kabaran kas) | `open_hand` (El Açma) |
| **CH4** | `GPIO 4` | **FCU / EI** (Ulnar / İşaret Ekseni) | Önkol **ulnar kenar / dış alt** (işaret parmağını uzatınca kasılan bölge) | `point` (İşaret) |
| **REF** | Ortak `GND` | **Dirsek Kemiği (Olecranon)** | Dirsek arkasındaki kassız kemik çıkıntısı (**1 ped**) | Ortak Referans |

* **Referans kuralı:** Kola sadece **1 adet** referans pedi yapıştırın ve buna **yalnızca CH1 sensörünün referans ucunu** (genelde siyah/yeşil) takın. Diğer 3 sensörün referans uçları boşta kalır (bantlayın).
* **MPU-6050:** Kol bandının üstüne, her denekte aynı yöne bakacak şekilde sabitleyin.

---

## 4. Canlı Sinyal Kontrolü (15 sn)

Proje ana dizininde çalıştırın:
```bash
python3 scripts/record_live_emg.py
```
* Denek yumruk sıkıp elini açtığında 4 EMG barının (`CH1` - `CH4`) ve kolu kaldırınca `IMU (ax, ay, az)` değerlerinin oynadığını görün.
* Test bitince **`Ctrl + C`** ile kapatın.

*(Linux port izni hatası alırsanız bir kez `sudo chmod 666 /dev/ttyACM0` çalıştırın.)*

---

## 5. Bilgisayara Veri Kaydetme (Denek Başına ~4-5 dk)

Her denek için sırayla `s01`, `s02`, `s03`... kodu vererek rehberli kaydı başlatın:
```bash
python3 scripts/record_live_emg.py --guided -s s01
```

Script adım adım yönlendirir:
1. **Kol açısı:** Sırasıyla **0°** (masada yatay), **45°** (yarı eğik) ve **90°** (dirsekten dik yukarı) ister → pozisyon alınınca **`[ENTER]`**.
2. **Hareket:** Ekranda yazan hareketi (`REST`, `FIST`, `OPEN_HAND`, `PINCH`, `POINT` — sırası otomatik karışır) deneğe yaptırın, kasılma sabitlenince **`[ENTER]`**.
3. **Kayıt:** Script **3 saniye** otomatik kaydeder ve bittiğinde haber verir.
4. **Dinlenme:** Denek elini gevşetip 2–3 saniye dinlenir, sonraki harekete geçilir.

### Veriler Nereye Kaydediliyor?
Otomatik olarak bilgisayarda şu dizine **30 adet ham CSV** (3 açı x 2 tekrar x 5 hareket) yazılır:
```text
data/s01/
  ├── rest/
  ├── fist/
  ├── open_hand/
  ├── pinch/
  └── point/
```

---

## 6. Oturum Bitince

1. Dosya sayısını doğrulayın (`30` çıkmalı):
   ```bash
   ls data/s01/*/*.csv | wc -l
   ```
2. **Pilleri başlıklardan çıkarın** *(takılı kalırsa 4 sensör pilleri 6 - 8 saatte bitirir)*.
3. Pedleri / jeli temizleyip sonraki deneğe geçin.
