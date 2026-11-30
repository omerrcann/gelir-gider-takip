# Gelir Gider Takip

Harcamaları ve gelirleri kaydeden, kategorilere ayıran ve bütçe limitlerine göre uyarı veren bir Streamlit uygulaması. Basit bir harcama defterinden farkı **istatistiksel analiz katmanı**:

- bu ayın toplam giderini **tahmin aralığıyla** öngörür,
- kendi kategorisine göre **olağandışı harcamaları** yakalar,
- ay bitmeden **"bu hızla bütçeyi aşacaksın"** uyarısı verir.

![Ana sayfa](docs/ana-sayfa.jpg)

## Özellikler

| Sayfa | Ne yapar |
|---|---|
| **Ana Sayfa** | Aylık gelir, gider ve kalan tutar; geçen aya göre fark ve tasarruf oranı. Bütçe uyarıları, kategori dağılımı ve 12 aylık grafik |
| **İşlem Ekle** | Gelir ya da gider kaydı, yeni kategori ekleme |
| **İşlemler** | Tarih, tür, kategori ve metin filtresi. Satır seçip düzenleme ya da silme, CSV indirme |
| **Bütçe** | Kategori başına aylık limit. İlerleme çubukları ve ay sonu tahmini |
| **Raporlar** | Aylık özet, kategori analizi, gider tahmini, olağandışı harcamalar |
| **Ekstre İçe Aktar** | Banka CSV ekstresini yükleme, otomatik kategori tahmini, yüklemeden önce önizleme ve düzeltme |

İlk açılışta veritabanı boşsa **"Örnek veri yükle"** butonu çıkar. Bu buton 12 aylık gerçekçi bir veri seti üretir; uygulamayı kendi verini girmeden deneyebilirsin.

## İstatistiksel yöntemler

### 1. Gider tahmini: OLS ve tahmin aralığı
Son 12 tamamlanmış ayın toplam giderine doğrusal trend uydurulur ve devam eden ayın toplamı tahmin edilir. Aralık, ortalamanın güven aralığı değil, **tek bir yeni gözlem için tahmin aralığıdır**. Bu yüzden daha geniştir ve aylık dalgalanmayı da kapsar:

$$\hat{y}_0 \pm t_{n-2,\,0.975}\cdot s\cdot\sqrt{1 + \tfrac{1}{n} + \tfrac{(x_0-\bar{x})^2}{S_{xx}}}$$

Devam eden ay eksik olduğu için modele dahil edilmez. 4 aydan az veri varsa trend yerine ortalama kullanılır.

![Tahmin](docs/tahmin.jpg)

### 2. Olağandışı harcama tespiti: log ölçeğinde değiştirilmiş z-skoru
Her harcama **kendi kategorisiyle** kıyaslanır. ₺900'lük bir market alışverişi olağan olabilir, ₺900'lük bir kahve olağan değildir.
- Harcama tutarları sağa çarpık, yaklaşık log-normal dağılır. Skor bu yüzden `log(tutar)` üzerinden hesaplanır. Ham ölçekte normal ama yüksek alışverişler yanlışlıkla işaretleniyordu.
- Ortalama ve standart sapma yerine **medyan ve MAD** kullanılır (Iglewicz & Hoaglin): `0.6745 · (x − medyan) / MAD > 3.5`. Tek bir büyük harcama, ortalamayı ve standart sapmayı şişirerek kendini gizleyemez.

![Olağandışı harcamalar](docs/anomaliler.jpg)

### 3. Bütçe uyarısı ve ay sonu tahmini
`harcanan / geçen gün × ayın gün sayısı`. Bu tahmin yalnızca ay içinde **4 ya da daha fazla** işlemi olan kategorilere uygulanır. Aksi halde ayın 1'inde ödenen kira 30 katına çıkarılırdı. Durumlar:
- 🔴 limit aşıldı
- 🟠 limitin %80'i kullanıldı ya da tahmin limiti aşıyor
- 🟢 sorun yok

![Bütçe](docs/butce.jpg)

## Teknik kararlar

- **Para kuruş cinsinden INTEGER olarak saklanır.** Float ile `0.1 + 0.2 ≠ 0.3` olur ve binlerce işlemde hata birikir. Bunu doğrulayan bir test de var.
- **Veritabanı kısıtları:** `CHECK (amount_kurus > 0)`, tür kontrolü, yabancı anahtarlar. Gelir kategorisine gider girilemez.
- **Toplu ekleme atomiktir.** Ekstredeki tek bir satır geçersizse hiçbir satır eklenmez.
- **Türkçe metin işleme:**
  - `1.234,50` ve `1,234.50` sayı biçimleri ayrı ayrı tanınır.
  - Tarihler gün önce (`31.12.2026`) okunur.
  - Windows-1254 kodlu dosyalar açılabilir.
  - `"KİRA".lower()` Python'da `"kira"` vermez (İ harfi noktalı i'ye dönüşür). Bu yüzden anahtar kelimeler ASCII'ye katlanarak, tam kelime eşleşmesiyle aranır. `şok` kelimesi `sokak` içinde eşleşmez.
- **Katmanlar ayrıdır:** `db` SQL işlerini, `analytics` saf Pandas ve NumPy fonksiyonlarını, `views` arayüzü içerir. Analiz fonksiyonları veritabanına ve Streamlit'e bağımlı olmadığı için kolay test edilir.

## Kurulum

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate   |   macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

Veritabanı varsayılan olarak `data/finance.db` dosyasında tutulur. Farklı bir dosya için `FINANCE_DB` ortam değişkenini kullan. `data/` klasörü `.gitignore`'dadır; kişisel finans verin repoya girmez.

## Testler

```bash
pytest
```

Toplam 54 test var:
- CRUD işlemleri ve doğrulama kuralları
- Kuruş hassasiyeti
- Bütçe ve tahmin hesapları (bilinen doğrusal veride tam sonuç, gürültülü veride aralığın gerçek değeri kapsaması)
- Anomali tespiti
- Türkçe sayı, tarih ve kodlama çözümleme
- Her sayfanın boş ve dolu veritabanıyla hatasız açılması (Streamlit `AppTest`)

## Proje yapısı

```
app.py                 # giriş noktası ve sayfa gezintisi
finance/
├── db.py              # SQLite şeması ve CRUD
├── analytics.py       # özetler, bütçe durumu, tahmin, anomali
├── importer.py        # CSV ekstre okuma ve kategori tahmini
├── charts.py          # Matplotlib grafikleri
├── demo.py            # tekrarlanabilir örnek veri
└── ui.py              # Streamlit yardımcıları
views/                 # sayfalar
tests/                 # pytest
examples/ornek_ekstre.csv
```

## Teknolojiler

Python · Streamlit · SQLite · Pandas · NumPy · SciPy · Matplotlib · pytest
