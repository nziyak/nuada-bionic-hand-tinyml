# Nuada - Çoklu Denek ve Çoklu Açı (0°, 45°, 90°) Canlı Veri Toplama Kılavuzu

Bu belge; birden fazla denekten **4 kanal analog sEMG** ve **MPU-6050 (6 eksen IMU)** verilerini; biyomekanik kol açısı değişimlerini (**0°, 45° ve 90°**) kapsayacak, etiketleme gürültüsünü sıfırlayacak ve makine öğrenimi modellerinde aşırı öğrenmeyi (overfitting) önleyecek şekilde toplamak için hazırlanmış operasyonel rehberdir.

---

## 1. Donanım ve Devre Bağlantı Tablosu

> **Hızlı Saha Özeti:** Adım adım tek sayfalık kontrol listesi için [hizli_veri_toplama_rehberi.md](hizli_veri_toplama_rehberi.md) dosyasına bakın.

Sistem, pertinaks üzerindeki **4 Kanal sEMG & Güç Dağıtım Hub'ı** (2 x 9 V şarjlı pil ile simetrik ±9.0 V besleme ve 10 kΩ / 4.7 kΩ gerilim bölücüler) ile **ESP32-S3** (USB Type-C besleme) üzerinden çalışır.

### A. Besleme Dağıtımı (2 x 9 V Pil → Pertinaks Hub)
1. İki adet 9 V pil başlığı seri bağlanır:
   * **Pil 1 Kırmızı (+)** → Hub **`K+` (+9.0 V)**
   * **Pil 1 Siyah (-) + Pil 2 Kırmızı (+)** (birleşik) → Hub **`K0` (GND / 0 V)**
   * **Pil 2 Siyah (-)** → Hub **`K-` (-9.0 V)**
2. Her kanalın `SIG` çıkışı pertinaks üzerindeki **10 kΩ / 4.7 kΩ** gerilim bölücüden geçerek maksimum **~2.48 V** seviyesinde ESP32 soketine (`E1` - `E4`) ulaşır.
3. **KRİTİK KURAL:** `±9.0 V` hatları ESP32'ye kesinlikle bağlanmaz. ESP32 gücü bilgisayardan **USB Type-C** ile alır ve hub ile yalnızca **`E0 ↔ GND`** üzerinden ortak toprağı paylaşır.

### B. Pin Bağlantı Şeması

| Modül / Sensör | Hub / Modül Pini | Bağlanacağı Yer | Fonksiyon / Protokol |
| :--- | :--- | :--- | :--- |
| **Hub Ortak Toprak** | `E0` (`GND`) | **ESP32 GND** | Ortak Referans (0 V) |
| **EMG CH1** (FDS - Parmak Bükücü) | `E1` (bölücü çıkışı) | **ESP32 GPIO 1** | ADC1_CH0 (0.0 - 2.48 V Analog) |
| **EMG CH2** (FPL - Başparmak Bükücü) | `E2` (bölücü çıkışı) | **ESP32 GPIO 2** | ADC1_CH1 (0.0 - 2.48 V Analog) |
| **EMG CH3** (ED - Parmak Açıcı) | `E3` (bölücü çıkışı) | **ESP32 GPIO 3** | ADC1_CH2 (0.0 - 2.48 V Analog) |
| **EMG CH4** (FCU / EI - Bilek/İşaret) | `E4` (bölücü çıkışı) | **ESP32 GPIO 4** | ADC1_CH3 (0.0 - 2.48 V Analog) |
| **MPU-6050** | `VCC` | **ESP32 3V3** | 3.3 V Regüle Güç |
| **MPU-6050** | `GND` | **ESP32 GND** | Ortak Toprak |
| **MPU-6050** | `SDA` | **ESP32 GPIO 8** | I2C Data (400 kHz Fast-Mode) |
| **MPU-6050** | `SCL` | **ESP32 GPIO 9** | I2C Clock (400 kHz Fast-Mode) |

### C. Referans Elektrot Ortaklama Kuralı
* Sensör kartlarının 3.5 mm jakındaki referans hattı (Sleeve), kartın GND pinine doğrudan bağlıdır.
* 4 kartın GND pinleri breadboard üzerinde birleştiği için referanslar elektriksel olarak zaten ortaktır.
* **Uygulama:** Kola yalnızca **1 adet referans elektrodu** (Ulna kemiği üzerine) yapıştırılır ve buna **sadece 1. sensörün yeşil/siyah kablosu** takılır. Kalan 3 sensörün referans kabloları boşta bırakılır (bantlanır).
* Böylece toplam elektrot sayısı 12 yerine **9 adettir** (8 aktif sinyal + 1 ortak referans).

---

## 2. Firmware ve ESP32-S3 Ham (Raw) Veri Akışı

Yazılım [main.cpp](file:///home/zia/Documents/school/graduation-project/nuada/nuada-bionic-hand-tinyml/firmware/esp32s3_ad8232_test/main.cpp) dosyasındadır.

### A. ESP32 Ham (Raw) Veri Prensibi
* ESP32 kesinlikle dijital filtreleme, yumuşatma, DC offset çıkarma veya normalizasyon **yapmaz**.
* 100 Hz frekansta (her 10 ms'de bir) saf ham veriyi basar:
  `DATA,time_ms,emg1_raw,emg2_raw,emg3_raw,emg4_raw,ax,ay,az,gx,gy,gz`
  * `emg1-4`: 0 ile 4095 arası saf 12-bit ADC tamsayısı.
  * `ax-gz`: -32768 ile +32767 arası saf 16-bit IMU tamsayısı.

### B. Tek Satırlık Flash Komutu
ESP32'yi Type-C ile bilgisayara bağlayıp terminalde çalıştırın:
```bash
/home/zia/.platformio/penv/bin/pio run -d /home/zia/Documents/school/graduation-project/nuada/nuada-bionic-hand-tinyml/firmware/esp32s3_ad8232_test -t upload
```
* **Doğrulama:** Yükleme bittiğinde terminalde `[SUCCESS]` yazar; ESP32 RGB LED'i MPU6050 başarıyla algılandığında **Yeşil**, algılanmazsa **Sarı** yanar.

---

## 3. Kol Açıları (0°, 45°, 90°) ve Biyomekanik Gereklilik

Biyonik el kontrolünde en büyük zorluk **"Limb Position Effect" (Uzuv Pozisyonu Etkisi)** problemidir:
1. Kol açısı değiştikçe deri altındaki kas göbekleri elektrotların altına göre hafifçe kayar.
2. Kolun yerçekimine karşı duruşu, kasların bazal tonusunu ve kasılma şiddetini değiştirir.
3. MPU-6050 yerçekimi vektörünü (1.0 g) farklı eksenlerde okur.

Bu nedenle **her hareket istisnasız 3 farklı kol açısında** kaydedilmelidir:

```
               [ 90° Dikey Pozisyon ]
               (Dirsekten dik yukarı)
                         ▲
                        /
                       /  [ 45° Yarı Eğik Pozisyon ]
                      /  (Öne/yukarı 45 derece eğimli)
                     /
  ═══════════════════►  [ 0° Yatay Pozisyon ]
  (Ön kol masada yatay / yere paralel)
```

* **0° (Yatay Pozisyon):** Ön kol masada yatay, yere paralel uzatılmış. Yerçekimi vektörü çoğunlukla `az` eksenine biner.
* **45° (Yarı Eğik Pozisyon):** Ön kol dirsekten 45 derece yukarı eğimli tutulur. Yerçekimi `ay` ve `az` arasında paylaşılır (~0.7 g, ~0.7 g).
* **90° (Dikey Pozisyon):** Ön kol dirsekten 90 derece bükülü, el tavana doğru dik tutulur. Yerçekimi vektörü `ay` veya `ax` eksenine dik biner.

---

## 4. Hareket Sınıfları, Süreler ve Overfitting Önleme

### A. 5 Temel Hareket
1. **`rest` (Dinlenme):** El ve parmaklar tamamen gevşek, sıfır gerilim.
2. **`fist` (Yumruk):** Tüm parmaklar kuvvetlice sıkılı (FDS kası).
3. **`open_hand` (El Açma):** Tüm parmaklar sonuna kadar gergin açık (ED kası).
4. **`pinch` (Kıstırma):** Başparmak ve işaret parmağı uçları birbirine bastırılır (FPL + FDS).
5. **`point` (İşaret Etme):** İşaret parmağı ileri uzatılmış, diğerleri bükülü (EI kası).

### B. Süreler ve Dinlenme Aralığı
* **3 Saniye Kasılma / Sabit Tutuş:** Hareket yapılıp 3 saniye boyunca sabit gerilimde tutulur.
* **3 Saniye Dinlenme (Rest):** İki hareket arasında denek elini tamamen serbest bırakır. Kas yorgunluğunu (fatigue) önler.

### C. Sıralama Neden Rastgele (Shuffled) Olmalıdır?
* Her denek hareketleri aynı sırayla (örneğin hep Rest -> Fist -> Pinch -> Point) yaparsa:
  * Kas yorgunluğu hep son hareketlerde birikir (genlik düşer). Model parmak hareketini değil, yorgunluk profilini öğrenir.
  * Model önceki hareketin kas gevşeme kalıntısını sonraki hareketin karakteristiği sanabilir.
* **Çözüm:** Rest hareketi temel referans olarak başta alınır; diğer aktif hareketlerin sırası her açıda ve her turda **bilgisayar tarafından rastgele karıştırılır**.

### D. Neden Tek Parça Kayıt Değil, Ayrı CSV Dosyaları?
* Uzun tek kayıt alıp sonradan elle parçalamak hem çok zaman alır hem de geçiş anlarında saniyenin onda biri kadar bile olsa etiket kaymasına (label noise) neden olur.
* Otomasyon scriptimiz her hareketi **3 saniyelik temiz, etiketli CSV'ler** halinde doğrudan ilgili klasöre kaydeder:
  ```
  data/
    ├── s01/
    │    ├── rest/
    │    │    ├── rest_deg0_trial1_20261113.csv
    │    │    ├── rest_deg45_trial1_20261113.csv
    │    │    └── rest_deg90_trial1_20261113.csv
    │    ├── fist/
    │    │    ├── fist_deg0_trial1_20261113.csv
    │    │    ├── fist_deg45_trial1_20261113.csv
    │    │    └── fist_deg90_trial1_20261113.csv
    │    ├── open_hand/
    │    ├── pinch/
    │    └── point/
    └── s02/
  ```

---

## 5. Çoklu Denek Veri Toplama Hızlı Checklist

- [ ] **1. Cilt Temizliği:** Deneğin ön kolunu alkollü mendille silip kurutun.
- [ ] **2. Ped & Jel (Anatomik Kas Yerleşimi):** 9 elektrot pedinin ortasına birer mercimek tanesi jel sürün:
  - **CH1 (İç Orta):** [Flexor Digitorum Superficialis (FDS)](https://www.kenhub.com/en/library/anatomy/flexor-digitorum-superficialis-muscle) - Parmak bükücü / Yumruk
  - **CH2 (İç Başparmak Yanı):** [Flexor Pollicis Longus (FPL)](https://www.kenhub.com/en/library/anatomy/flexor-pollicis-longus-muscle) - Başparmak bükücü / Pinch
  - **CH3 (Dış Orta):** [Extensor Digitorum (ED)](https://www.kenhub.com/en/library/anatomy/extensor-digitorum-muscle) - Parmak açıcı / Open Hand
  - **CH4 (İç Ulnar Kenar):** [Flexor Carpi Ulnaris (FCU)](https://www.kenhub.com/en/library/anatomy/flexor-carpi-ulnaris-muscle) - Bilek bükücü / Ulnar stabilizasyon
  - **Ortak Referans:** Dirsek arkasındaki Olecranon veya bilek kenarındaki Ulna kemiği üzerine 1 ped yapıştırın. Sadece 1. kablonun referans ucunu takın.
- [ ] **3. Canlı Sinyal Testi (15 sn):**
  ```bash
  python3 nuada-bionic-hand-tinyml/scripts/record_live_emg.py
  ```
  Deneğe yumruk sıktırıp barların oynadığını teyit edin (`Ctrl + C` ile kapatın).
- [ ] **4. Operatör Kontrollü Rehberli Oturumu Başlatın:**
  ```bash
  python3 scripts/record_live_emg.py --guided --subject s01
  ```
  * Script sırasıyla **0°, 45° ve 90°** açı bloklarını açar.
  * Ekrana sıradaki hareketin ismi ve talimatı gelir.
  * Siz hareketi deneğe tarif edersiniz; denek hareketi yapıp pozisyonu koruduğunda **`[ENTER]`** tuşuna basarsınız.
  * 3 saniye boyunca temiz, kararlı kasılma kaydedilir.
  * Kayıt bitince denek elini serbest bırakıp dinlenir. Bir sonraki harekete hazır olduğunda tekrar `[ENTER]` ile devam edilir.
  * Sıralamalar overfit'e karşı her turda otomatik karıştırılır.
  * Tüm veriler doğrudan `data/s01/<hareket>/` klasörlerine ham (raw) CSV olarak kaydedilir.
- [ ] **5. Tamamlama:** Pedleri sökün, deneğin kolunu temizleyin. Klasördeki 30 dosyayı doğrulayın (3 açı x 2 tekrar x 5 hareket).

---

## 6. Manuel / Tekli Kayıt Komutları (İhtiyaç Halinde)

```bash
# Örnek: s01 deneği, fist hareketi, 0 derece açı, 3 saniye süre, trial 1
python3 nuada-bionic-hand-tinyml/scripts/record_live_emg.py -s s01 -g fist -a 0 -t 1 -d 3.0

# Örnek: s01 deneği, fist hareketi, 45 derece açı, 3 saniye süre, trial 1
python3 nuada-bionic-hand-tinyml/scripts/record_live_emg.py -s s01 -g fist -a 45 -t 1 -d 3.0

# Örnek: s01 deneği, fist hareketi, 90 derece açı, 3 saniye süre, trial 1
python3 nuada-bionic-hand-tinyml/scripts/record_live_emg.py -s s01 -g fist -a 90 -t 1 -d 3.0
```

---

## 7. CSV Dosya Formatı (100% Ham Veri)

Oluşturulan CSV dosyalarının her satırı mikrodenetleyiciden gelen saf veridir:

```csv
timestamp_iso,elapsed_sec,esp_time_ms,emg1_raw,emg2_raw,emg3_raw,emg4_raw,emg1_v,emg2_v,emg3_v,emg4_v,ax_raw,ay_raw,az_raw,gx_raw,gy_raw,gz_raw,ax_g,ay_g,az_g,gx_dps,gy_dps,gz_dps,gesture_label,angle_deg,posture,subject,trial
```

* `emg1_raw - emg4_raw`: 12-bit ADC ham değerleri (0 - 4095).
* `ax_raw - gz_raw`: 16-bit IMU ham değerleri (-32768 - +32767).
* `angle_deg`: Kol açısı (0, 45 veya 90).
* `emg_v` ve `g/dps`: Kontrol ve görselleştirme için çevrilmiş referans sütunlarıdır; model eğitiminde ham (`_raw`) sütunlar doğrudan kullanılır.

---

## 8. Olası Problemler ve Hızlı Çözüm Tablosu (Troubleshooting)

| Belirti / Hata | Olası Neden | Çözüm |
| :--- | :--- | :--- |
| **`[HATA] ESP32 seri portu bulunamadı`** | 1. Kablo sadece şarj kablosudur (data hattı yoktur).<br>2. ESP32 diğer Type-C portuna takılıdır. | 1. Veri aktaran bir Type-C kablosu kullanın.<br>2. Kart üzerindeki diğer Type-C portunu deneyin.<br>3. `ls /dev/ttyACM* /dev/ttyUSB*` ile portu kontrol edin.<br>4. Donanım bağlı değilken test için `--mock` parametresi kullanın. |
| **`Permission denied: '/dev/ttyACM0'`** | Linux kullanıcı izinleri eksiktir. | Terminalde `sudo chmod 666 /dev/ttyACM0` çalıştırın veya `sudo usermod -a -G dialout $USER` yapıp oturumu yenileyin. |
| **ADC değeri sürekli 4095 veya 0** | 1. Ortak referans elektrodu iyi temas etmiyordur.<br>2. Sinyal pini yanlış ADC pinine takılmıştır. | 1. Ortak referans elektrodunun dirsek/ulna kemiğine jel ile iyi yapıştığından emin olun.<br>2. Sensör sinyal pinlerinin ESP32 üzerinde sırasıyla GPIO 1, 2, 3, 4'e takıldığını teyit edin. |
| **Sinyal kasılınca hiç oynamıyor** | Elektrotlar kas göbeğine denk gelmemiştir. | Deneğe ilgili hareketi yaptırıp kolda kabaran kas göbeğini elle bulun ve elektrotları tam o hatta taşıyın. |
| **Upload sırasında `Failed to connect`** | ESP32 otomatik boot moduna geçememiştir. | Yükleme komutunu çalıştırırken kart üzerindeki **BOOT** butonuna basılı tutun, yükleme yüzdesi başlayınca bırakın. |
