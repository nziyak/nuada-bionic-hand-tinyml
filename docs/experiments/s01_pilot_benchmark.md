# Deney Raporu 01 — `s01` İlk Gerçek Ag/AgCl Donanım Doğrulaması

* **Tarih:** 21 Aralık 2026
* **Denek:** `s01` (1 kişi, 30 kayıt dosyası = 3 kol açısı × 2 tur × 5 hareket, hareket başı 5 saniye)
* **Donanım:** 4 × TL084 sEMG modülü (`±9.0 V` çift 9 V şarjlı pil), `10 kΩ / 4.7 kΩ` gerilim bölücü (maks `~2.48 V`), 9 adet tek kullanımlık jelli Ag/AgCl EKG pedi (`CH1: FDS`, `CH2: FPL`, `CH3: ED`, `CH4: FCU`, `REF: Dirsek/Olecranon`), `MPU-6050` (`I2C GPIO 8/9`), `ESP32-S3` (`1000 Hz EMG` + `100 Hz IMU`).

---

## 1. Veri Kalitesi Özeti

* **Toplam dosya:** `30 / 30` eksiksiz (`data/s01/`)
* **Ölçülen örnekleme hızı:** Tüm 30 dosyada `min = 1000 Hz`, `medyan = 1000 Hz`, `maks = 1000 Hz` (sıfır paket kaybı)
* **Toplam 200 ms pencere sayısı** (`200 örnek`, `50 ms` adım / `%75` overlap): **`2.995` pencere**

### Kanal Bazlı Ortalama / %95 / Tepe Voltaj (Bölücü Sonrası)

| Hareket | CH1 (FDS) | CH2 (FPL) | CH3 (ED) | CH4 (FCU) |
| :--- | :---: | :---: | :---: | :---: |
| **`rest`** | `0.004 / 0.01 / 0.05 V` | `0.007 / 0.02 / 0.04 V` | `0.015 / 0.03 / 0.10 V` | `0.009 / 0.03 / 0.08 V` |
| **`fist`** | **`0.080 / 0.29 / 1.30 V`** | `0.054 / 0.18 / 0.58 V` | `0.039 / 0.12 / 0.42 V` | **`0.066 / 0.23 / 0.95 V`** |
| **`open_hand`** | `0.026 / 0.10 / 0.52 V` | `0.031 / 0.11 / 0.53 V` | **`0.131 / 0.40 / 2.02 V`** | `0.029 / 0.11 / 0.50 V` |
| **`pinch`** | `0.013 / 0.05 / 0.23 V` | **`0.039 / 0.14 / 0.64 V`** | `0.049 / 0.15 / 0.47 V` | `0.013 / 0.05 / 0.19 V` |
| **`point`** | `0.033 / 0.12 / 0.54 V` | **`0.050 / 0.18 / 1.40 V`** | `0.053 / 0.16 / 0.53 V` | `0.025 / 0.09 / 0.43 V` |

### IMU (MPU-6050) Açı Kararlılığı

| Kol Açısı | `ax (g)` | `ay (g)` | `az (g)` |
| :---: | :---: | :---: | :---: |
| **`0°`** | `+0.06 ± 0.04` | `-0.60 ± 0.06` | `+0.78 ± 0.04` |
| **`45°`** | `-0.44 ± 0.04` | `-0.70 ± 0.03` | `+0.55 ± 0.04` |
| **`90°`** | `-0.89 ± 0.02` | `-0.45 ± 0.04` | `+0.15 ± 0.03` |

---

## 2. Sıfır Sızıntılı Model Doğrulaması (Trial-Split CV)

* **Bölme Stratejisi:** Pencere örtüşmesi (window overlap leakage) olmaması için rastgele `%80 / %20` yerine **dosya/tur bazlı** 2-katlı çapraz doğrulama uygulanmıştır:
  * Kat 1: `Trial 1` (15 dosya) eğitim → `Trial 2` (15 dosya) test
  * Kat 2: `Trial 2` (15 dosya) eğitim → `Trial 1` (15 dosya) test
  * Z-Score normalizasyonu her katta **yalnızca eğitim setine** fit edilmiştir.
* **Öznitelik Vektörü:** 19 elemanlı evrensel vektör (`MAV, RMS, VAR, MFD × 4 EMG + 3 IMU`) ve karşılaştırma için sadece EMG (`16` feature).

### Model Karşılaştırması (`2.995` Test Penceresi)

| Model | EMG + IMU (`19` feature) | Sadece EMG (`16` feature) |
| :--- | :---: | :---: |
| **MLP (64, 32)** | **`%97.73`** | **`%98.33`** |
| **SVM (RBF, C=10)** | **`%96.79`** | **`%97.66`** |
| **Random Forest (100 ağaç)** | **`%89.78`** | **`%89.78`** |

### Sınıf Bazlı Rapor (`SVM RBF`, EMG+IMU 19-feature)

| Sınıf | Precision | Recall | F1-Score | Support |
| :--- | :---: | :---: | :---: | :---: |
| **`rest`** | `0.98` | `1.00` | `0.99` | `600` |
| **`fist`** | `0.93` | `0.95` | `0.94` | `597` |
| **`open_hand`** | `0.99` | `1.00` | `1.00` | `598` |
| **`pinch`** | `0.98` | `0.99` | `0.99` | `600` |
| **`point`** | `0.95` | `0.90` | `0.92` | `600` |
| **Genel Doğruluk** | | | **`%96.79`** | **`2995`** |

### Confusion Matrix (`SVM RBF`, Satır = Gerçek, Sütun = Tahmin)

```text
           rest  fist  open  pinch point
rest      [ 600     0     0     0     0 ]
fist      [   2   566     0     0    29 ]
open_hand [   0     0   597     0     1 ]
pinch     [   2     0     0   597     1 ]
point     [   8    40     3    10   539 ]
```

---

## 3. Yorum ve Sonraki Adım
* Bu sonuç **kişi içi (within-subject)** doğrulamadır: Donanımın, Ag/AgCl ped temasının, `1000 Hz` örneklemenin ve `CH1-CH4` kas yerleşiminin 5 hareketi temiz biçimde ayırabildiğini doğrular.
* Yeni kişilere genelleme başarısı (cross-subject), `s02` – `s15` kayıtları toplandıktan sonra **LOSO (Leave-One-Subject-Out)** ile ölçülecektir.
