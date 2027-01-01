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

> **Ön sonuç (1 Ocak 2027).** Sayılar 9 Ocak'taki son karşılaştırmadan sonra güncellenecek. Son slaytta yalnızca yeni kişileri değil, bütün kişilerin ortalamasını verin. Aşağıdaki sayılar 11 kişiyle (s02-s12) hesaplandı.

**Slayt önerisi** — Başlık: **"New users need a short calibration"**. Slaytta az yazı olsun, anlatım konuşmada kalsın.

- **Anahtar kelimeler:** unseen user · person-to-person differences · 15 s per gesture · 75 s in total · F1 0.49 → 0.74
- **Grafik:** aşağıdaki sütun grafiği. Her kişi için üç model yan yana, en sağda 11 kişinin ortalaması.
- **Görsel:** kolda elektrotlar olan bir fotoğraf ya da küçük akış: Put on → Calibrate (75 s) → Use.

![Kişi kişi üç modelin F1 puanı](kisi-bazinda-grafik.png)

| SVM, yalnızca EMG, makro F1 | s07 | s08 | s09 | s10 | s11 | s12 | Yeni 6 ort. | Eski 5 ort. (s02-s06) | 11 kişi ort. |
|---|---|---|---|---|---|---|---|---|---|
| Kalibrasyonsuz (kişi eğitimde yok) | 0,58 | 0,71 | 0,42 | 0,47 | 0,62 | 0,64 | 0,57 | 0,39 | **0,49** |
| Genel model + kişinin verisi | 0,89 | 0,93 | 0,55 | 0,75 | 0,85 | 0,77 | 0,79 | 0,60 | **0,70** |
| Sadece kişinin verisi | 0,96 | 0,96 | 0,61 | 0,77 | 0,91 | 0,78 | 0,83 | 0,63 | **0,74** |

**Konuşma notu**

> Modelimizi önce hiç görmediği kişilerde denedik. F1 puanı 11 kişide ortalama 0,49 çıktı. Rastgele tahminin iki katından fazla ama günlük kullanım için yeterli değil. Çünkü herkesin kas yapısı ve hareketi yapışı farklı. Sonra kişiden hareket başına 15 saniye, toplam 75 saniye örnek aldık. Puan 0,70'e, sadece kişinin kendi verisiyle eğitince 0,74'e çıktı. Yani protezi takan kişi 75 saniyelik bir kalibrasyon kaydı verirse sistem onu çok daha iyi tanıyor.

**Sorulabilecekler**

- **Aynı veriyle mi test ettiniz?** Hayır. Kişinin kayıtlarının yarısıyla eğittik, görmediği diğer yarısıyla test ettik.
- **Başka gün de çalışır mı?** Yukarıdaki sonuçlar aynı oturumdan. Tek kişilik ön denemede, güçlü hareketlerde puan başka günde az düştü ve genel modelin çok üstünde kaldı, aşağıdaki "Kalibrasyon başka gün de işe yarıyor mu?" bölümüne bakın.
- **2. sunumda "1-rep few-shot calibration" demiştiniz, şimdi neden 15 saniye?** (2. sunum, slayt 7) Planımız hareket başına tek tekrardı. Denemede her kol açısından (0°, 45°, 90°) birer tane olmak üzere hareket başına üç kayıt kullandık: 3 × 5 sn = 15 sn. Böylece kalibrasyon üç açıyı da görüyor.
- **Neden herkeste aynı değil?** Sadece kişinin verisiyle sonuç 0,42 ile 0,96 arasında değişiyor. Sinyal gürültüsü ve kasılma gücü etkili olabilir, bunu kesin ayıramadık. Kasılma gücü için bir ipucu var: kalibrasyonsuz modelde hareketlerin doğru tanınma oranı rahat turda s11'de %38, s12'de %33; güçlü turda %70 ve %79. s12'nin rahat hareketlerinin %53'ü dinlenme sanıldı. s10'da iki tur arasında fark yok (%41 ve %42).

**Kanıtın sınırı** — Az kişi, tek oturum. "15 saniyede öğreniyor" demeyin, süre hareket başınadır. Üç satır da aynı 11 kişiyle ve aynı test kayıtlarıyla hesaplandı. Hesap: `tinyml/compare_calibration.py`.

## Kişi ekledikçe başarı nasıl değişiyor?

> **Ön sonuç (1 Ocak 2027, s02-s12).** Yeni kişiler gelince grafik yeniden çizilecek.

**Slayt önerisi** — Başlık: **"More people help, but most of the gain comes early"**

![Eğitimdeki kişi sayısına göre genel modelin F1 puanı](kisi-sayisi-grafigi.png)

| Eğitimdeki kişi sayısı | 1 | 2 | 4 | 6 | 8 | 10 |
|---|---|---|---|---|---|---|
| Genel model, hiç görülmemiş kişide F1 (11 kişinin ortalaması) | 0,40 | 0,45 | 0,47 | 0,48 | 0,48 | 0,49 |

**Konuşma notu**

> Genel modele kişi ekledikçe hiç görmediği birini tanıma başarısı 0,40'tan 0,49'a çıkıyor. Artışın çoğu ilk dört kişide. Bu yüzden yeni kullanıcıdan kısa bir kalibrasyon kaydı da alıyoruz.

**Sorulabilecekler**

- **Nasıl hesapladınız?** Her seferinde bir kişiyi test için ayırdık, diğerlerini üç farklı rastgele sırayla ekleyip ortalama aldık. 10 kişide tek olası grup var.
- **Daha çok kişi hiç işe yaramaz mı?** Bunu söyleyemeyiz. Bu sonuç 10 kişiye kadar, bu model ve bu öznitelikler için geçerli.
- **Genel + kalibrasyon modeli kişi sayısıyla değişiyor mu?** Aynı oturumda ortalama 0,70'te kalıyor. Kişi kişi 6 kişide arttı, 5 kişide azaldı, en büyük değişim yaklaşık 0,06.

## Kalibrasyon başka gün de işe yarıyor mu?

> **Kenar notu: ön deneme, tek kişi.** Asıl karşılaştırma yeni kayıtlarla (Ziya ve Evrim, farklı gün) yapılacak. O zamana kadar slayta kesin sonuç olarak koymayın.

**Slayt önerisi** — Başlık: **"Does calibration still work on another day?"** Sütunlar: Same session / Another day.

Aynı kişinin 21 ve 31 Aralık kayıtları (s01 ve s07). 21 Aralık'ta katılımcının beyanına göre yalnızca güçlü hareketler kaydedildi, bu yüzden 31 Aralık'tan da **yalnızca güçlü kayıtlar** test edildi. Her sütundaki puanlar o günün aynı test kayıtlarında ölçüldü:

| SVM, yalnızca EMG, makro F1 | Test: 31 Aralık | Test: 21 Aralık |
|---|---|---|
| Genel model (kalibrasyonsuz) | 0,62 | 0,66 |
| Kişisel, kalibrasyon **aynı oturumdan** | 0,96 | 0,98 |
| Kişisel, kalibrasyon **diğer günden** | 0,93 | 0,94 |
| Genel + kalibrasyon, **aynı oturumdan** | 0,91 | 0,96 |
| Genel + kalibrasyon, **diğer günden** | 0,92 | 0,94 |

- Güçlü hareketlerde kalibrasyon başka günden gelince puan az düşüyor ve genel modelin çok üstünde kalıyor.
- 31 Aralık'ın hafif kayıtları da teste girince kişisel modelin diğer gün puanı 0,93'ten 0,81'e iniyor. Yalnızca güçlü hareketle kalibre edilen model hafif hareketleri daha zor tanıyor. Bu yüzden kalibrasyonda iki efor da olmalı.
- **Kanıtın sınırı:** tek kişi, s01 pilot kayıt. Arada iki sensör tamir edildi ve IMU yönü değişti (IMU burada kullanılmadı).

## Jüri sorusu — Overfitting'i nasıl test ediyorsunuz?

**Kısa cevap:** Modeli eğitimde hiç kullanmadığımız verilerle test ediyoruz ve eğitim puanıyla test puanını karşılaştırıyoruz. Büyük fark overfitting işaretidir.

| Makro F1, 11 kişinin ortalaması | Eğitim | Test | Fark |
|---|---|---|---|
| Genel model (test: hiç görülmemiş kişi) | 0,80 | 0,49 | 0,31 |
| Kişisel model (test: kişinin ayrılmış kayıtları) | 0,98 | 0,74 | 0,24 |

- Fark var, yani iki model de eğitim verisine belirgin biçimde daha iyi uyuyor. Farkın hepsi overfitting olmayabilir: genel modelde kişiler, kişisel modelde eğitim ve test kayıtlarının eforları farklı.
- Bu yüzden eğitim puanını başarı olarak sunmuyoruz, verdiğimiz bütün puanlar test puanı.

## References

[1] E. Scheme and K. Englehart, “Training Strategies for Mitigating the Effect of Proportional Control on Classification in Pattern Recognition Based Myoelectric Control,” *Journal of Prosthetics and Orthotics*, vol. 25, no. 2, pp. 76–83, 2013. [DOI](https://doi.org/10.1097/JPO.0b013e318289950b) · [PubMed](https://pubmed.ncbi.nlm.nih.gov/23894224/) · [Tam metin](https://pmc.ncbi.nlm.nih.gov/articles/PMC3719876/)
