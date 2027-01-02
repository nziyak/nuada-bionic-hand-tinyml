# NUADA final sunumu için konuşma ve kaynak notları

> Slayt içeriği **İngilizce** olacak. Slayta girecek metinler ve grafikler aşağıda İngilizce verildi, açıklamalar ve konuşma notları Türkçe.

## Hareket tanıma ve oransal kontrol

**Slayt önerisi** — Aynı yumruk hareketini iki farklı kapanma oranında gösterin. Hareket etiketi sabit kalırken parmak hedeflerinin değiştiğini anlatın. EMG genliği kas aktivasyonunun göstergesidir. Gerçek temas kuvvetini ölçmek için ayrıca kuvvet ölçümü gerekir.

**Konuşma notu**

> Kullanıcı yumruğunu daha hafif sıktığında da sistemin aynı hareketi tanımasını istiyoruz. Scheme ve Englehart, eğitim sırasında kasılma şiddetini kademeli olarak değiştirmenin ve kontrol kazancını uygun seçmenin oransal kontrol performansını iyileştirdiğini gösterdi [1]. Bizim önerimiz, beş hareket sınıfını koruyup rahat ve güçlü efor örneklerini aynı hareket etiketiyle toplamak. Bu yaklaşımın yeni kullanıcılara ne kadar iyi genellendiğini ayrıca ölçeceğiz.

**Kanıtın sınırı** — Çalışma dinamik olarak değişen kasılmaları inceliyor. İki sabit efor denemesinin yeterli olduğunu veya yeni kullanıcıda kalibrasyon gerektiğini göstermiyor. NUADA'da her eforu ayrı kaydedin ve sırayı katılımcılar arasında dengeleyin. Her efor için tek tekrar varsa efor etkisiyle tekrar farkını ayırmak zorlaşır.

## Jüri sorusu — Kişisel kalibrasyon varsa neden çok katılımcı gerekiyor?

- [S01 pilotunda](../../experiments/s01_pilot_benchmark.md) yalnızca EMG kullanan MLP aynı kişinin iki turu arasında %98,33 pencere doğruluğu elde etti. Yeni kullanıcı performansı henüz bu sonuçtan çıkarılamaz.
- **Hareket tanıma** için S01 ile eğitilen modeli ve çok kişili modeli aynı görülmemiş kişilerde karşılaştırın. Her test kişisini eğitimden tamamen çıkarın (LOSO). Her iki modelde de standartlaştırma parametrelerini yalnızca eğitim verisinden hesaplayın. Kişi başına makro F1 ve rahat yumrukların ne sıklıkla dinlenme olarak sınıflandığını raporlayın.
- **Oransal kontrol** için sabit modelle, ortak ölçek ve ilk kullanımda ayrı kayıttan belirlenen kişisel ölçeği karşılaştırın. Kullanıcının hedef kapanma oranını takip ederken yaptığı ortalama mutlak hatayı ölçün. Test kayıtlarını kalibrasyonda kullanmayın.

## Yeni kullanıcıda kalibrasyon

> **Ön sonuç (2 Ocak 2027).** Sayılar 9 Ocak'taki son karşılaştırmadan sonra güncellenecek. Son slaytta yalnızca yeni kişileri değil, bütün kişilerin ortalamasını verin. Aşağıdaki sayılar 14 kişiyle (s02-s15) hesaplandı.

**Slayt önerisi** — Başlık: **"New users need a short calibration"**. Slaytta az yazı olsun, anlatım konuşmada kalsın.

- **Anahtar kelimeler:** unseen user · person-to-person differences · 15 s per gesture · 75 s in total · F1 0.51 → 0.75
- **Grafik:** aşağıdaki sütun grafiği. Her kişi için üç model yan yana, en sağda 14 kişinin ortalaması.
- **Görsel:** kolda elektrotlar olan bir fotoğraf ya da küçük akış: Put on → Calibrate (75 s) → Use.

![Kişi kişi üç modelin F1 puanı](kisi-bazinda-grafik.png)

| SVM, yalnızca EMG, makro F1 | s07 | s08 | s09 | s10 | s11 | s12 | s13 | s14 | s15 | Yeni 9 ort. | Eski 5 ort. (s02-s06) | 14 kişi ort. |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Kalibrasyonsuz (kişi eğitimde yok) | 0,62 | 0,72 | 0,47 | 0,42 | 0,59 | 0,61 | 0,56 | 0,37 | 0,67 | 0,56 | 0,42 | **0,51** |
| Genel model + kişinin verisi | 0,91 | 0,93 | 0,58 | 0,73 | 0,85 | 0,76 | 0,78 | 0,78 | 0,76 | 0,79 | 0,60 | **0,72** |
| Sadece kişinin verisi | 0,96 | 0,96 | 0,61 | 0,77 | 0,91 | 0,78 | 0,77 | 0,80 | 0,74 | 0,81 | 0,63 | **0,75** |

Kalibrasyon 14 kişinin hepsinde puanı artırdı. En büyük kazanç s14'te (0,37 → 0,78), en küçüğü s05'te (0,40 → 0,45). Sadece kişinin verisi 11 kişide, genel model + kişinin verisi 3 kişide (s02, s13, s15) daha iyi; aradaki farklar çoğunlukla küçük.

**Konuşma notu**

> Modelimizi önce hiç görmediği kişilerde denedik. F1 puanı 14 kişide ortalama 0,51 çıktı. Rastgele tahminin iki katından fazla ama günlük kullanım için yeterli değil. Çünkü herkesin kas yapısı ve hareketi yapışı farklı. Sonra kişiden hareket başına 15 saniye, toplam 75 saniye örnek aldık. Puan 0,72'ye, sadece kişinin kendi verisiyle eğitince 0,75'e çıktı. Yani protezi takan kişi 75 saniyelik bir kalibrasyon kaydı verirse sistem onu çok daha iyi tanıyor.

**Sorulabilecekler**

- **Aynı veriyle mi test ettiniz?** Hayır. Kişinin kayıtlarının yarısıyla eğittik, görmediği diğer yarısıyla test ettik.
- **Başka gün de çalışır mı?** Yukarıdaki sonuçlar aynı oturumdan. Bir kişide iki farklı günle denedik: puan yaklaşık 0,04 düştü ve genel modelin çok üstünde kaldı, aşağıdaki "Kalibrasyon başka gün de işe yarıyor mu?" bölümüne bakın.
- **2. sunumda "1-rep few-shot calibration" demiştiniz, şimdi neden 15 saniye?** (2. sunum, slayt 7) Planımız hareket başına tek tekrardı. Denemede her kol açısından (0°, 45°, 90°) birer tane olmak üzere hareket başına üç kayıt kullandık: 3 × 5 sn = 15 sn. Böylece kalibrasyon üç açıyı da görüyor.
- **Neden herkeste aynı değil?** Sadece kişinin verisiyle sonuç 0,42 ile 0,96 arasında değişiyor. Sinyal gürültüsü ve kasılma gücü etkili olabilir, bunu kesin ayıramadık. Kasılma gücü için bir ipucu var: kalibrasyonsuz modelde hareketlerin doğru tanınma oranı rahat turda s11'de %33, s12'de %26, s15'te %54; güçlü turda %68, %81 ve %68. s12'nin rahat hareketlerinin %55'i dinlenme sanıldı. Herkeste böyle değil: s13 (%51 ve %52) ile s14'te (%36 ve %34) iki tur arasında fark yok.
- **Sonucu en çok ne etkiliyor?** Güçlü hareketteki sinyal dinlenmedekinden ne kadar yüksekse sonuç genelde o kadar iyi: bu oran ile F1 arasındaki sıra korelasyonu (Spearman) genel modelde 0,83, kişisel modelde 0,59 (14 kişi). Oran kişiden kişiye 3 kat ile 24 kat arasında değişiyor. Bu bir ilişki, sebep olduğunu kanıtlamıyor.
- **Sinyali zayıf kişide ne oluyor?** s14'ün güçlü hareketlerdeki sinyali 14 kişinin en düşüğü (37 mV; en yüksek s15, 189 mV). Genel model bu kişide 0,37'de kaldı, 75 saniyelik kalibrasyonla 0,78'e çıktı. Kaydı alan kişi, güçlü biri olmasına rağmen ön koldaki kılların ve deri altı yağ tabakasının sinyali zayıflatmış olabileceğini düşünüyor; bunu ölçmedik, olası açıklama olarak söyleyin. Başka bir katılımcıda (s16) pedler kıllı ciltte yapışmadığı için kayıt alınamadı. Bu, yapışkan yüzey elektrotlarının gerçek kullanımda bir sınırı.

**Kanıtın sınırı** — Az kişi, tek oturum. "15 saniyede öğreniyor" demeyin, süre hareket başınadır. Üç satır da aynı 14 kişiyle ve aynı test kayıtlarıyla hesaplandı. Hesap: `tinyml/compare_calibration.py`.

## Kişi ekledikçe başarı nasıl değişiyor?

> **Ön sonuç (2 Ocak 2027, s02-s15).** Yeni kişiler gelince grafik yeniden çizilecek.

**Slayt önerisi** — Başlık: **"More people help, but most of the gain comes early"**

![Eğitimdeki kişi sayısına göre genel modelin F1 puanı](kisi-sayisi-grafigi.png)

| Eğitimdeki kişi sayısı | 1 | 2 | 4 | 6 | 8 | 10 | 13 |
|---|---|---|---|---|---|---|---|
| Genel model, hiç görülmemiş kişide F1 (14 kişinin ortalaması) | 0,37 | 0,44 | 0,47 | 0,49 | 0,50 | 0,50 | 0,51 |

**Konuşma notu**

> Genel modele kişi ekledikçe hiç görmediği birini tanıma başarısı 0,37'den 0,51'e çıkıyor. Artışın çoğu ilk dört kişide. Bu yüzden yeni kullanıcıdan kısa bir kalibrasyon kaydı da alıyoruz.

**Sorulabilecekler**

- **Nasıl hesapladınız?** Her seferinde bir kişiyi test için ayırdık, diğerlerini üç farklı rastgele sırayla ekleyip ortalama aldık. 13 kişide tek olası grup var.
- **Daha çok kişi hiç işe yaramaz mı?** Bunu söyleyemeyiz. Bu sonuç 13 kişiye kadar, bu model ve bu öznitelikler için geçerli.
- **Genel + kalibrasyon modeli kişi sayısıyla değişiyor mu?** Çok az. Aynı oturumda ortalama 0,71'den 0,72'ye çıkıyor. Kişi kişi 10 kişide arttı, 4 kişide azaldı, en büyük değişim yaklaşık 0,05.

## Kalibrasyon başka gün de işe yarıyor mu?

**Slayt önerisi** — Başlık: **"Does calibration still work on another day?"** Sütunlar: Same day / Another day.

Aynı kişi (s07) 31 Aralık ve 2 Ocak'ta ikişer eforla 30'ar kayıt verdi. İkinci gün pedler yeniden takıldı. Kalibrasyon bir günden alındı, test iki durumda da aynı kayıtlarla yapıldı:

| SVM, yalnızca EMG, makro F1 | Test: 2 Ocak | Test: 31 Aralık | Ortalama |
|---|---|---|---|
| Genel model (kalibrasyonsuz) | 0,69 | 0,62 | **0,65** |
| Genel + kalibrasyon, **aynı günden** | 0,95 | 0,91 | **0,93** |
| Genel + kalibrasyon, **diğer günden** | 0,91 | 0,87 | **0,89** |
| Kişisel, kalibrasyon **aynı günden** | 0,97 | 0,96 | **0,96** |
| Kişisel, kalibrasyon **diğer günden** | 0,94 | 0,92 | **0,93** |

- Kalibrasyon başka günden gelince puan yaklaşık 0,04 düşüyor ve genel modelin çok üstünde kalıyor.
- **Kanıtın sınırı:** tek kişi, iki gün. Bu kişi 14 kişi içinde en yüksek puanlılardan, başkalarında düşüş daha büyük olabilir. Evrim'in kaydı da alınırsa tabloya eklenecek.

**Konuşma notu**

> Kalibrasyonu her gün yenilemek gerekir mi diye baktık. Aynı kişiden iki farklı günde, pedleri yeniden takarak kayıt aldık. Bir günün 75 saniyelik kaydıyla eğitip diğer gün test edince F1 0,96'dan 0,93'e indi. Yani bu kişide eski kalibrasyon iki gün sonra da işe yaradı. Tek kişilik bir sonuç, genellemek için daha çok kişi gerekir.

**Ek bilgi: efor.** 21 Aralık pilotunda (s01, aynı kişi) yalnızca güçlü hareketler vardı. O kayıtlarla eğitilen kişisel model 31 Aralık'ın güçlü kayıtlarında 0,93 aldı, hafif kayıtlar da teste girince 0,81'e indi. Bu yüzden kalibrasyonda iki efor da olmalı.

## Jüri sorusu — Overfitting'i nasıl test ediyorsunuz?

**Kısa cevap:** Modeli eğitimde hiç kullanmadığımız verilerle test ediyoruz ve eğitim puanıyla test puanını karşılaştırıyoruz. Büyük fark overfitting işaretidir.

| Makro F1, 14 kişinin ortalaması | Eğitim | Test | Fark |
|---|---|---|---|
| Genel model (test: hiç görülmemiş kişi) | 0,79 | 0,51 | 0,28 |
| Kişisel model (test: kişinin ayrılmış kayıtları) | 0,98 | 0,75 | 0,23 |

- Fark var, yani iki model de eğitim verisine belirgin biçimde daha iyi uyuyor. Farkın hepsi overfitting olmayabilir: genel modelde kişiler, kişisel modelde eğitim ve test kayıtlarının eforları farklı.
- Bu yüzden eğitim puanını başarı olarak sunmuyoruz, verdiğimiz bütün puanlar test puanı.

## Model ESP32 için küçültülünce ne oluyor? (INT8)

> **Ön sonuç (2 Ocak 2027, s02-s15).** Düşüşü azaltma denemesi ayrıca yapılacak.

**Veri:** Eğitimde 14 kişiden 460 kayıt kullanıldı. Etiketsiz 13 sinyal kontrol kaydı otomatik atlandı (bunlar repoda yok). s01 pilot olduğu için dahil değil.

| SVM, hiç görülmemiş kişide makro F1 (14 kişinin ortalaması) | Normal (FP32) | Küçültülmüş (INT8) | Kayıp |
|---|---|---|---|
| Standart öznitelikler (MAV, RMS, VAR, MFD + IMU) | 0,48 | 0,38 | 0,11 |
| Log öznitelikler (log RMS, log MFD, ZC, SSC + IMU) | 0,49 | 0,46 | 0,04 |

- **Neden düşüyor?** Sayılar 8 bite yuvarlanınca hareketleri ayıran küçük farklar kayboluyor. Yalnızca yuvarlama F1'i 0,37'ye indiriyor; yalnızca uç değerleri kırpmak (0,49) veya yalnızca katsayıları INT16 yapmak (0,48) düşürmüyor.
- **Log özniteliklerin avantajı:** Normal modelde iki set neredeyse aynı. Fark INT8'de çıkıyor: log setinde kayıp yaklaşık üçte bire iniyor.
- **Sunarken:** ESP32'de çalışacak model için INT8 puanını verin, FP32 puanını onun yerine kullanmayın.
- **Yukarıdaki 0,51 ile neden aynı değil?** O hesap IMU kullanmıyor, SVM ayarı farklı (C=1, burada C=10) ve yalnızca birer oturum alıyor. İki tabloyu doğrudan kıyaslamayın.

Hesap: `tinyml/train_classical.py --dataset_dir ../data --split_strategy loso_all --notch --models svm`, log satırı için ek olarak `--feature_set log`. Kayıplar yuvarlanmamış sayılardan hesaplandı.

## References

[1] E. Scheme and K. Englehart, “Training Strategies for Mitigating the Effect of Proportional Control on Classification in Pattern Recognition Based Myoelectric Control,” *Journal of Prosthetics and Orthotics*, vol. 25, no. 2, pp. 76–83, 2013. [DOI](https://doi.org/10.1097/JPO.0b013e318289950b) · [PubMed](https://pubmed.ncbi.nlm.nih.gov/23894224/) · [Tam metin](https://pmc.ncbi.nlm.nih.gov/articles/PMC3719876/)
