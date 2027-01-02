# Sensör arızası ve tamir süreci (25 Aralık 2026 - 2 Ocak 2027)

Final sunumu için kaynak notu. Görseller `gorseller/` klasöründe, sırayla numaralı.

## Kısa özet

Pil başlığının ters değmesi sonrası dört EMG sensöründen ikisi arızalandı. İkisinde de C1 kapasitörü yanmıştı. Kapasitörler değiştirildi, iki pili birlikte kesen bir anahtar eklendi, sensörler aşama aşama test edilip karta lehimlendi. 31 Aralık'taki son ölçümde tamirli sensörler sağlamlara yakın sonuç verdi. Aynı akşam dört kanal birlikte denendi ve kayda başlandı. 2 Ocak itibarıyla tamirli sensörlerle 9 kişiden 270 kayıt alındı (s07-s15). Aynı gün s07'den farklı gün karşılaştırması için 30 kayıt daha alındı (ikinci oturum).

## Zaman çizelgesi

| Tarih | Ne yapıldı | Sonuç |
|---|---|---|
| 25 Aralık (kayda geçtiği gün) | Arıza incelendi, hocayla konuşuldu | İki yeni sensör alınmasına karar verildi |
| 26 Aralık | Yanan parça belirlendi, anahtar tasarlandı ve sipariş edildi | İki sensörde de C1 |
| 28 Aralık | ESP32 ve MPU6050 kontrol edildi | Çalışıyorlar; EMG pinleri 30 Aralık'ta ayrıca doğrulandı |
| 29 Aralık | İki sensörün kapasitörü değiştirildi | 10 µF 50 V |
| 30 Aralık sabah | Tamirliler güç kaynağı ve osiloskopla, elektrotsuz denendi | Kısa devre ve ısınma yok |
| 30 Aralık öğleden sonra | Anahtar takıldı, karttaki iki sağlam sensör kasla ölçüldü | Anahtar açıkken ±9,15 V |
| 31 Aralık sabah | Tamirliler breadboard'da kasla ölçüldü | Yumruk sinyali sağlam gibi, 50 Hz yüksek |
| 31 Aralık öğle | Tamirliler kısa kablolarla karta bağlandı | 50 Hz düştü, dinlenme gürültüsü sınırın biraz üstünde |
| 31 Aralık 15:20 civarı | Tamirliler doğrudan karta lehimlendi | Dört kanal da sınırların içinde |
| 31 Aralık akşam | Dört kanal aynı anda denendi, s07 ve s08 kaydedildi | Her hareket beklenen kanalda görüldü; 30 + 30 kayıt |
| 1 Ocak | s09, s10, s11 ve s12 kaydedildi | Kişi başı 30 kayıt; s09'da kanal 3 gürültülü |
| 1 Ocak gece (2 Ocak 00:16'ya kadar) | s13, s14 ve s15 kaydedildi | Kişi başı 30 kayıt; s14'ün sinyali zayıf. s16'da pedler yapışmadı, kayıt alınmadı |

## 1. Arıza

![Yanan iki sensör](gorseller/01-yanan-iki-sensor.jpg)

- Üstteki sensörde C1 patlamış, alttakinde kararmış. Yanındaki C3 ikisinde de sağlam görünüyor.
- C1 kutuplu bir tantal kapasitör. C3'ün üstünde `C106` (10 µF) yazıyor, C1'in de aynı değerde olduğu bundan çıkarıldı.
- **En olası sebep:** 9 V pil başlığının ters değmesi. Kutuplu kapasitör ters gerilimde bozulabilir. O an ölçüm alınmadığı için bu kesin kanıtlanmış değil.
- Karttaki diğer iki sensör çalışmaya devam etti.

![Arızadan sonra kart](gorseller/02-ariza-sonrasi-kart.jpg)

## 2. Tamir

Yanan C1'lerin yerine 10 µF 50 V silindir (elektrolitik) kapasitör takıldı. Lehimi deneyimli biri yaptı.

![Tamirli sensör](gorseller/03-tamirli-sensor.jpg)
![Yeni kapasitör yakından](gorseller/13-yeni-kapasitor-10uF-50V.jpg)

## 3. Tekrarını önleme: iki kutuplu anahtar

Tek kol, +9 V ve −9 V hatlarını aynı anda kesiyor. Pil, anahtar kapalıyken takılıyor; başlık yanlışlıkla ters değse bile gerilim karta ulaşmıyor.

**Sınırı:** Anahtar ters bağlı pili düzeltmez. Pil ters bağlıyken anahtar açılırsa koruma yoktur; bunun için diyot gerekir, diyot eklenmedi.

![Anahtar şeması](gorseller/06-anahtar-semasi.png)
![Anahtar montajı](gorseller/07-anahtar-montaji.jpg)
![Bitmiş anahtar](gorseller/08-anahtar-bitmis.jpg)

## 4. Test aşamaları

Her aşama geçmeden bir sonrakine geçilmedi; amaç karttaki iki sağlam sensörü korumaktı.

### 4.1 Elektrotsuz test (30 Aralık)

Önce 5 V, sonra 9 V verildi, akım sınırı 50 mA. İki sensör de 9 V'ta hat başına yaklaşık 3 mA çekti. Elektrot uçları birleşince çizgi düzleşti, ayrılınca ortamdaki 50 Hz göründü.

![Güç kaynağı](gorseller/04-guc-kaynagi-9v-3ma.jpg)
![Osiloskop](gorseller/05-osiloskop-9v.jpg)

### 4.2 Kas testi

- Aynı kişi, aynı kas bölgesi. 3 tekrar × (5 sn dinlenme + 5 sn yumruk), 1000 Hz.
- **Güvenlik:** Elektrotlar koldayken yalnızca pil kullanıldı; güç kaynağı ve osiloskop bağlanmadı, laptop şarjdan çıkarıldı.
- **Önceden konan sınırlar:** dinlenmede 50 Hz en fazla 15 mV, filtreden sonra dinlenme gürültüsü en fazla 6,4 mV.

![Breadboard şeması](gorseller/09-breadboard-semasi.png)
![Breadboard kurulumu](gorseller/10-breadboard-kurulum.jpg)
![Kartta kısa kablolarla](gorseller/11-kartta-jumper-ile.jpg)

Bağlantı şekli değiştikçe (mV, RMS, üç tekrarın ortalaması):

| Bağlantı | Sensör | 50 Hz, dinlenme | Filtreli dinlenme | Filtreli yumruk |
|---|---|---|---|---|
| Karta lehimli (11:29) | Sağlam-1 | 1,7 | 4,4 | 84 |
| Breadboard | Tamirli | 16,7 | 4,9 | 87 |
| Kartta kısa kablo | Tamirli A | 5,1 | 7,9 | 83 |
| Kartta kısa kablo | Tamirli B | 1,4 | 7,7 | 83 |
| Doğrudan lehimli | Tamirli A | 10,8 | 5,8 | 84 |
| Doğrudan lehimli | Tamirli B | 6,4 | 6,3 | 86 |

![Kısa kablo aşamasındaki grafik](gorseller/12-grafik-jumper-asamasi.png)

### 4.3 Son durum: dört sensör de karta lehimli

![Lehim yakından](gorseller/14-lehim-yakin-cekim.jpg)
![Dört sensör üstten](gorseller/15-dort-sensor-ustten.jpg)
![Dört sensör arkadan](gorseller/16-dort-sensor-arkadan.jpg)

31 Aralık 15:33-15:38, aynı elektrotlarla sırayla:

| Kanal | Sensör | 50 Hz, dinlenme (mV) | Filtreli dinlenme (mV) | Filtreli yumruk (mV) | Yumruk / dinlenme |
|---|---|---|---|---|---|
| 1 | Sağlam-1 | 6,5 | 5,2 | 93 | 18× |
| 2 | Tamirli A | 10,8 | 5,8 | 84 | 15× |
| 3 | Tamirli B | 6,4 | 6,3 | 86 | 14× |
| 4 | Sağlam-2 | 12,6 | 6,0 | 89 | 15× |

![Son durum grafiği](gorseller/17-grafik-son-durum.png)

### 4.4 Gerçek kayıtlarda (31 Aralık - 2 Ocak)

Dokuz kişi (s07-s15), kişi başı 30 kayıt (3 açı × 5 hareket × 2 efor). Hepsi 1000 Hz, geçerli kayıtlarda kayıp paket ve doyma yok. Kanal 2 ve 3 tamirli sensörler.

- **s09:** Kanal 3'te 50 Hz 21-37 mV, sınırın (15 mV) üstünde. Filtreden sonra dinlenmede 6-10 mV kaldı, bu haliyle kaydedildi.
- **s10:** Aynı kanal yeni pedlerle çoğu kayıtta 15 mV'nin altında. Bu yüzden s09'daki gürültünün sensörden değil, ped veya bağlantıdan gelmiş olması daha olası; kesin gösterilmedi.
- **s11 ve s12:** Kanal 3'te 50 Hz en çok 11 ve 17 mV. s12'de sınırın biraz üstüne çıktı, filtreden sonra dinlenmede 4-5 mV kaldı.
- **s13 ve s15:** Kayıt boyunca 50 Hz bütün kanallarda 15 mV'nin altında. s15'in sinyali dokuz kişinin en güçlüsü.
- **s14:** İlk denemede kanal 3'te 50 Hz 13-18 mV ve hareketler zayıftı; ikinci denemede 50 Hz 9 mV'nin altına indi, asıl kayıtta 4-14 mV kaldı. Güçlü hareketlerdeki sinyal yine de dokuz kişinin en düşüğü (37 mV, diğerleri 44-189 mV). Dört kanal da çalışıyordu ve hemen sonraki kişide (s15) aynı sensörler çok güçlü sinyal verdi, bu yüzden sensör arızası olası değil. Kıl ve deri altı yağ tabakası olası açıklama, ölçülmedi.
- **s16:** Kollardaki kıllar yüzünden pedler yapışmadı. Kayıt alınmadan vazgeçildi, veri setinde yok.
- Kişi bazında ayrıntı: `data/s07`-`data/s15` içindeki `NOTLAR.md` dosyaları.

## 5. Filtre nasıl uygulanıyor?

Kayıtlar her zaman **ham** saklanıyor. 20 Hz altını ve 50 Hz ile katlarını temizleyen filtre sonradan bilgisayarda çalışıyor ve **bütün verilere aynı şekilde** uygulanıyor: eski kayıtlar, tamirli sensörler ve gelecek yeni sensörler. Tamirlilere özel bir filtre yok.

500 Hz'deki dar gürültü tepesi için ek bir filtre de denendi. 14 kişinin ortalama F1'i çok az değişti (kalibrasyonsuz SVM 0,509 → 0,519, yalnızca kişinin verisiyle 0,745 → 0,743). Filtre seçilirken verisi kullanılmamış beş kişide (s11-s15) sonuç karışık: kalibrasyonsuz SVM s14'te 0,36 → 0,40 yükseldi, s15'te 0,68 → 0,63 düştü. Belirgin fayda görülmediği için proje koduna eklenmedi (ön sonuç).

## 6. Tamirli sensörler modeli etkiler mi? (simülasyon)

Eski beş deneğin (s02-s06) kanal 2 ve 3 verisine, tamirlilerin **kısa kablo aşamasındaki** dinlenme gürültüsü eklendi. Bu, son lehimli halden daha gürültülü bir durum. Test edilen kişi eğitimin dışında tutuldu. Makro F1; beş harekette rastgele tahmin yaklaşık 0,20 verir.

| Eğitim | Orijinal veri | Gürültü eklenmiş |
|---|---|---|
| Kişiye özel veri yok | 0,361 | 0,389 |
| Kişiden 15 sn/hareket kalibrasyon | 0,586 | 0,581 |
| Yalnızca kişinin kendi verisi | 0,626 | 0,616 |

Belirgin bir düşüş görülmedi. İlk satırdaki artış iyileşme değil, rastgele dalgalanma sayılmalı. Bu yalnızca beş kişilik bir simülasyon.

**Yeni kayıtlarla (ön sonuç):** Tamirli sensörlerle kaydedilen s07-s15'te kalibrasyonsuz F1 0,37-0,72, yalnızca kişinin kendi verisiyle 0,61-0,96 çıktı. Kişiler farklı olduğu için bu, tamirli ile sağlam sensörün doğrudan kıyası değildir. Ayrıntı: [`../notlar.md`](../notlar.md).

## 7. Sınırlar ve açık noktalar

- Bölüm 4.2 ve 4.3'teki ölçümler kanal kanal, tek kişide ve tek hareketle yapıldı. Dört kanal birlikte sonradan denendi (bölüm 4.4).
- 50 Hz, lehimden sonra sağlam sensörde de öğlene göre yükseldi (sağlam-1: 1,7 → 6,5 mV). Sebebi bilinmiyor, 15 mV sınırının altında.
- Tamirlilerin breadboard'daki sırası (1/2) ile karttaki adları (A/B) kesin eşleştirilemedi.
- Tamirli sensörlerle alınan kayıtlar ayrı işaretlendi (`data/sXX/NOTLAR.md`). Hoca bu sensörlerle devam edilmesini uygun gördü.

## 8. Slayt önerisi

1. **Ne oldu?** Görsel 01. "Pil başlığı ters değdi, iki sensörde aynı kapasitör yandı."
2. **Ne yaptık?** Görsel 13 ve 06. Kapasitör değişimi ve iki hattı birlikte kesen anahtar.
3. **Çalıştığını nasıl gösterdik?** Görsel 17. "Aynı kasta tamirli sensörler sağlamlara yakın."

**Konuşma notu**

> Pil bağlantısındaki bir hata yüzünden iki sensörümüz arızalandı. Yanan kapasitörleri değiştirdik ve aynı hatanın karta ulaşmasını zorlaştıran bir anahtar ekledik. Sonra sensörleri önce elektrotsuz, sonra kas üzerinde, sağlam sensörlerle aynı koşullarda ölçtük. Tamirli sensörlerin dinlenme gürültüsü 5,8 ve 6,3 mV, sağlamlarınki 5,2 ve 6,0 mV çıktı.

## Kaynaklar

- Ölçüm kayıtları ve ayrıntılı notlar: `data/pilot_kapasitor_sonrasi_sensor_testi_20261230/` (`NOTLAR.md`; git'e dahil değil, yalnızca yerelde)
- Arıza fotoğrafı: `images/broken-sensor/` (osiloskop videosu git'e dahil değil, yalnızca yerelde)
