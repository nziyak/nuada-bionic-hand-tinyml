# NUADA final sunumu için konuşma ve kaynak notları

## Hareket tanıma ve oransal kontrol

**Slayt önerisi** — Aynı yumruk hareketini iki farklı kapanma oranında gösterin. Hareket etiketi sabit kalırken parmak hedeflerinin değiştiğini anlatın. EMG genliği kas aktivasyonunun göstergesidir. Gerçek temas kuvvetini ölçmek için ayrıca kuvvet ölçümü gerekir.

**Konuşma notu**

> Kullanıcı yumruğunu daha hafif sıktığında da sistemin aynı hareketi tanımasını istiyoruz. Scheme ve Englehart, eğitim sırasında kasılma şiddetini kademeli olarak değiştirmenin ve kontrol kazancını uygun seçmenin oransal kontrol performansını iyileştirdiğini gösterdi [1]. Bizim önerimiz, beş hareket sınıfını koruyup rahat ve güçlü efor örneklerini aynı hareket etiketiyle toplamak. Bu yaklaşımın yeni kullanıcılara ne kadar iyi genellendiğini ayrıca ölçeceğiz.

**Kanıtın sınırı** — Çalışma dinamik olarak değişen kasılmaları inceliyor. İki sabit efor denemesinin yeterli olduğunu veya yeni kullanıcıda kalibrasyon gerektiğini göstermiyor. NUADA'da her eforu ayrı kaydedin ve sırayı katılımcılar arasında dengeleyin. Her efor için tek tekrar varsa efor etkisiyle tekrar farkını ayırmak zorlaşır.

## Jüri sorusu — Kişisel kalibrasyon varsa neden çok katılımcı gerekiyor?

- [S01 pilotunda](../../experiments/s01_pilot_benchmark.md) yalnızca EMG kullanan MLP aynı kişinin iki turu arasında %98,33 pencere doğruluğu elde etti. Yeni kullanıcı performansı henüz bu sonuçtan çıkarılamaz.
- **Hareket tanıma** için S01 ile eğitilen modeli ve çok kişili modeli aynı görülmemiş kişilerde karşılaştırın. Her test kişisini eğitimden tamamen çıkarın (LOSO). Her iki modelde de standartlaştırma parametrelerini yalnızca eğitim verisinden hesaplayın. Kişi başına makro F1 ve rahat yumrukların ne sıklıkla dinlenme olarak sınıflandığını raporlayın.
- **Oransal kontrol** için sabit modelle, ortak ölçek ve ilk kullanımda ayrı kayıttan belirlenen kişisel ölçeği karşılaştırın. Kullanıcının hedef kapanma oranını takip ederken yaptığı ortalama mutlak hatayı ölçün. Test kayıtlarını kalibrasyonda kullanmayın.

## References

[1] E. Scheme and K. Englehart, “Training Strategies for Mitigating the Effect of Proportional Control on Classification in Pattern Recognition Based Myoelectric Control,” *Journal of Prosthetics and Orthotics*, vol. 25, no. 2, pp. 76–83, 2013. [DOI](https://doi.org/10.1097/JPO.0b013e318289950b) · [PubMed](https://pubmed.ncbi.nlm.nih.gov/23894224/) · [Tam metin](https://pmc.ncbi.nlm.nih.gov/articles/PMC3719876/)
