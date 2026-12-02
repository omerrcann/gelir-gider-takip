# Gelir Gider Takip

[![Open in Streamlit](https://static.streamlit.io/badges/streamlit_badge_black_white.svg)](https://gelir-gider-takip-nvkyxpubalcxjirszymqh4.streamlit.app/)

Uygulamayı kurmadan denemek istersen **[canlı demoya buradan](https://gelir-gider-takip-nvkyxpubalcxjirszymqh4.streamlit.app/)** ulaşabilirsin. Demoda örnek veriler var; ekleyip silebilirsin, değişiklikler sadece sana görünür. Uzun süre kimse girmediyse uygulama uyku modunda olabilir, açılması yarım dakika kadar sürebilir.

Kendi harcamalarımı takip etmek ve öğrendiğim istatistik yöntemlerini gerçek bir problem üzerinde denemek için yaptığım bir Streamlit uygulaması. Uygulamada gelir ve giderleri kaydedip kategorilere ayırabiliyor, bütçe limiti koyabiliyorsun. Ayrıca paranın nereye gittiğini grafiklerle görebiliyorsun.

Basit bir harcama defterinin ötesine geçmek için üç küçük analiz ekledim:

- Bu ayın toplam giderini geçmiş aylara bakarak tahmin etmek.
- Kategorisine göre alışılmadık derecede yüksek harcamaları işaretlemek.
- Ay bitmeden, harcama hızı bütçeyi aşacak gibi görünüyorsa uyarı vermek.

![Ana sayfa](docs/ana-sayfa.jpg)

## Sayfalar

- **Ana Sayfa:** Seçilen ayın geliri, gideri ve kalan tutarı. Bütçe uyarıları ve grafikler.
- **İşlem Ekle:** Gelir ya da gider kaydı. İstersen yeni kategori de eklenebiliyor.
- **İşlemler:** Bütün kayıtlar. Filtrelenebiliyor, düzenlenebiliyor, silinebiliyor ve CSV olarak indirilebiliyor.
- **Bütçe:** Kategorilere aylık limit koyma ve bu ayın durumunu görme.
- **Raporlar:** Aylık özet, kategori dağılımı, gider tahmini ve olağandışı harcamalar.
- **Ekstre İçe Aktar:** Bankadan indirilen CSV ekstresini yükleme. Kategoriler açıklamaya bakılarak tahmin ediliyor, yüklemeden önce düzeltilebiliyor.

Uygulamayı kendi verini girmeden denemek istersen, veritabanı boşken ana sayfada çıkan **"Örnek veri yükle"** butonu 12 aylık uydurma bir veri seti oluşturuyor.

## Analizler nasıl çalışıyor?

### Gider tahmini
Son 12 tamamlanmış ayın toplam giderine doğrusal bir trend uydurdum (en küçük kareler yöntemi, OLS). Bu trendle içinde bulunduğumuz ayın toplamını tahmin ediyorum.

Tahminin yanında bir de aralık gösteriyorum. Burada ortalamanın güven aralığını değil, tek bir yeni ay için **tahmin aralığını** kullandım. Tahmin aralığı daha geniş çıkıyor ama aylar arasındaki doğal dalgalanmayı da hesaba kattığı için daha dürüst bir aralık veriyor:

$$\hat{y}_0 \pm t_{n-2,\,0.975}\cdot s\cdot\sqrt{1 + \tfrac{1}{n} + \tfrac{(x_0-\bar{x})^2}{S_{xx}}}$$

Devam eden ay henüz bitmediği için modele katılmıyor. 4 aydan az veri varsa trend yerine basit ortalama kullanılıyor.

![Tahmin](docs/tahmin.jpg)

### Olağandışı harcamalar
Her harcamayı kendi kategorisindeki diğer harcamalarla kıyaslıyorum. Çünkü ₺900'lük bir market alışverişi normal olabilirken ₺900'lük bir kahve pek normal değil.

İlk denemede klasik z-skoru kullandım, ama çok sayıda sıradan harcama da işaretlendi. Bunun iki sebebi vardı:
- Harcama tutarları sağa çarpık dağılıyor. Bunu düzeltmek için hesabı `log(tutar)` üzerinden yaptım.
- Ortalama ve standart sapma, aykırı değerin kendisinden etkileniyor. Bunun yerine medyan ve MAD kullanan **değiştirilmiş z-skoruna** geçtim (Iglewicz & Hoaglin): `0.6745 · (x − medyan) / MAD > 3.5`.

Bu iki değişiklikten sonra sonuçlar çok daha mantıklı hale geldi.

![Olağandışı harcamalar](docs/anomaliler.jpg)

### Bütçe uyarısı
Ay sonu tahmini için şu hesabı yapıyorum: şu ana kadar harcanan tutar, geçen gün sayısına bölünüp ayın gün sayısıyla çarpılıyor.

Bu hesabı sadece ay içinde sık harcama yapılan kategorilere (4 ve üzeri işlem) uyguluyorum. Yoksa ayın 1'inde ödenen kira, ay boyunca her gün ödeniyormuş gibi hesaplanıyordu.

Renklerin anlamı:
- 🔴 Limit aşıldı.
- 🟠 Limitin %80'i kullanıldı ya da bu hızla aşılacak gibi görünüyor.
- 🟢 Sorun yok.

![Bütçe](docs/butce.jpg)

## Yol boyunca karşılaştığım bazı detaylar

- **Kuruş hataları:** Tutarları ondalıklı sayı (float) olarak saklayınca kuruş hataları birikebiliyor (`0.1 + 0.2 ≠ 0.3`). Bu yüzden tutarları kuruş cinsinden tam sayı olarak saklıyorum.
- **Türkçe büyük harfler:** Python'da `"KİRA".lower()` ifadesi `"kira"` sonucunu vermiyor. Banka ekstrelerindeki açıklamaları eşleştirirken bu yüzden Türkçe harfleri sadeleştirip öyle karşılaştırdım. Ayrıca kelimeleri tam kelime olarak arıyorum, böylece `şok` kelimesi `sokak` içinde yanlışlıkla eşleşmiyor.
- **Sayı biçimleri:** Ekstrelerde `1.234,50` ve `1,234.50` gibi farklı sayı biçimleri, `;` ya da `,` ile ayrılmış sütunlar ve Windows-1254 kodlaması çıkabiliyor. İçe aktarma bunların hepsini tanımaya çalışıyor.
- **Hatalı satırlar:** Ekstredeki bir satır hatalıysa hiçbir satır eklenmiyor. Böylece yarım kalmış bir içe aktarma olmuyor.

## Çalıştırmak istersen

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate   |   macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

Veriler `data/finance.db` dosyasında tutuluyor. Bu klasör `.gitignore`'da olduğu için kişisel veriler repoya girmiyor.

Canlı demo `streamlit_app.py` dosyasıyla çalışıyor. Bu dosya aynı uygulamayı **demo modunda** açıyor: her ziyaretçiye örnek verilerle dolu, sadece ona ait geçici bir veritabanı veriliyor. Sekme kapanınca her şey siliniyor. Böylece ziyaretçiler birbirinin girdiği verileri görmüyor. Kendi bilgisayarında `app.py` ile çalıştırınca da veriler kalıcı olarak saklanıyor.

Testleri çalıştırmak için `pytest` yeterli. Veritabanı işlemleri, hesaplamalar, CSV okuma ve sayfaların açılıp açılmadığı test ediliyor.

## Proje yapısı

```
app.py                 # giriş noktası
streamlit_app.py       # canlı demo için giriş noktası (demo modu)
finance/
├── db.py              # SQLite işlemleri
├── analytics.py       # özetler, bütçe, tahmin, olağandışı harcamalar
├── importer.py        # banka ekstresi okuma
├── charts.py          # grafikler
├── demo.py            # örnek veri
└── ui.py              # ortak arayüz parçaları
views/                 # sayfalar
tests/                 # testler
```

## Bu projeden öğrendiklerim

- SQL ile CRUD işlemleri ve veritabanı kısıtları.
- İstatistik derslerinde gördüğüm yöntemleri (regresyon, tahmin aralığı, robust istatistikler) gerçek bir uygulamada kullanmak.
- Bir yöntemin her veride işe yaramadığını görmek. Anomali tespitinde ilk denemem iyi sonuç vermedi.
- Streamlit ile çok sayfalı bir arayüz kurmak.

## İleride eklemek istediklerim

- Tekrarlayan ödemeleri (abonelikler, faturalar) otomatik tanımak.
- Mevsimselliği de hesaba katan bir tahmin modeli.
- Verilerin kalıcı olarak saklanabildiği, kullanıcı girişli bir sürüm.

**Kullandıklarım:** Python, Streamlit, SQLite, Pandas, NumPy, SciPy, Matplotlib, pytest
