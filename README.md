# fis_okuma

Bir fotoğraftaki **bütün fişleri** okuyup şirketin masraf koduna bağlayan araç.
OpenAI API üzerinden çalışır; yanında genel amaçlı bir "görsel + prompt gönder"
istemcisi de var.

Zincir:

```
fotoğraf → EXIF düzeltme → model → JSON → KDV tutarlılık kontrolü
        → Excel'den masraf kodu → kayıtlar
```

**Masraf kodunu model üretmiyor.** Model yalnızca kategoriyi sabit bir listeden
seçiyor; kodun kendisi `data/Masraf Listesi.xlsx` içinden aranıyor. Modelin var
olmayan bir masraf kodu uydurması, vergiye giden bir alanda kabul edilemezdi.

---

## Kurulum

Python 3.13 yeterli. **Zorunlu bağımlılık yok** — kod yalnızca standart
kütüphaneyi kullanır (xlsx okuma dahil, `zipfile` + `ElementTree` ile).

Tek isteğe bağlı paket EXIF dönüşü düzeltmesi için:

```bash
pip install pillow
```

Kurulu değilse araç yine çalışır, bir kez uyarı verir (bkz. *EXIF* bölümü —
kurmanız önerilir).

API anahtarı, bu klasördeki `.env` dosyasında:

```
OPENAI_API_KEY=sk-...
# İsteğe bağlı:
# OPENAI_MODEL=gpt-4o
# MASRAF_KATALOGU=C:\başka\yol\Masraf Listesi.xlsx
```

`.env` `.gitignore`'da — anahtar depoya girmez.

---

## Kullanım

### Arayüz (tarayıcı)

```bash
python arayuz.py
```

`http://127.0.0.1:8765` açılır (port doluysa sonraki boş porta geçer). Kapatmak
için terminalde Ctrl+C.

- Fotoğrafı **sürükle-bırak**, tıklayarak seç ya da **Ctrl+V** ile yapıştır,
  **Gönder**'e bas (Ctrl+Enter de olur)
- Başka bir şey sorulmaz: istemler `fis_sistem_istemi.txt` ve
  `fis_kullanici_istemi.txt` dosyalarından okunur, cevap her zaman JSON'dur
- Sonuç **Liste** (kartlar) ya da **JSON** olarak görüntülenir; JSON indirilebilir
  ve kopyalanabilir
- Gelişmiş ayarlarda model, masraf tipi ve **sistem istemi** var
  Sistem istemi kutusu `fis_sistem_istemi.txt` içeriğiyle dolu gelir; üstünde
  oynarsan yalnızca o istek için geçerli olur (kalıcı değişikliği dosyada yap).
  "Dosyadaki hâline döndür" düğmesi kutuyu geri alır. Tarayıcıda saklanmıyor:
  dosya tek kaynak kalsın, eski bir kopya sessizce üstüne binmesin diye.

Sunucu varsayılan olarak yalnızca `127.0.0.1`'e bağlanır. API anahtarı
tarayıcıya hiç gitmez; isteği Python tarafı atar. Sunucu diskten dosya okumaz,
sadece tarayıcının gönderdiği veriyi kabul eder.

#### Aynı ağdaki diğer cihazlardan erişim

```bash
python arayuz.py --ag --parola gizli-bir-sey
```

Açılışta hem yerel hem ağ adresi yazdırılır (`http://172.21.0.205:8765/` gibi);
telefon ya da başka bilgisayardan o adrese girilir.

**Parolayı atlamayın.** Sunucu sizin API anahtarınızla istek atıyor: parolasız
açarsanız ağdaki herkes sayfayı açıp sizin kontörünüzü harcayabilir ve okunan
fişleri görebilir. `--parola` verilmediğinde araç açılışta bunu uyarır ama
çalışmayı sürdürür. Parola `FIS_OKUMA_PAROLA` ortam değişkeniyle de verilebilir.

Koruma HTTP Basic ile: tarayıcı kullanıcı adı da sorarsa boş bırakılabilir,
yalnızca parola alanı doldurulur. Sayfa dışındaki uçlar (`/api/fis`,
`/api/istem`) da korunur. Bunun **şifreleme olmadığını** bilin: düz HTTP
üzerinde parola base64'tür, aynı ağı dinleyen biri okuyabilir. Amaç kazara
erişimi kesmek, düşman bir ağda güvenlik sağlamak değil.

Windows Güvenlik Duvarı bağlantıyı engellerse portu açmak gerekir (yönetici
olarak PowerShell):

```powershell
New-NetFirewallRule -DisplayName "Fis Okuyucu" -Direction Inbound -Protocol TCP -LocalPort 8765 -Action Allow -Profile Private
```

`-Profile Private` bilerek: kuralı yalnızca özel ağlarda geçerli kılar, kafe
gibi genel ağlarda açmaz. İşiniz bitince kaldırmak için:

```powershell
Remove-NetFirewallRule -DisplayName "Fis Okuyucu"
```

### Komut satırı — fiş okuma

```bash
python fis_oku.py masa.jpg
python fis_oku.py masa.jpg --tip Y -o sonuc.json
python fis_oku.py masa.jpg --ham
```

| Seçenek | Ne yapar |
|---|---|
| `-m, --model` | Model adı (varsayılan `gpt-4o`) |
| `--tip {P,Y}` | Masraf tipi: P personel, Y yönetici (varsayılan `P`) |
| `-o, --cikti` | Sonucu JSON olarak dosyaya yaz |
| `--ham` | Özet yerine ham JSON bas |

### Komut satırı — genel amaçlı istemci

```bash
python gpt_gorsel.py fis.jpg "Toplam tutar nedir?"
python gpt_gorsel.py --modelleri-listele
python gpt_gorsel.py masa.jpg -S fis_sistem_istemi.txt -P fis_kullanici_istemi.txt --json
```

`-i` ek görsel, `-s`/`-S` sistem mesajı (metin/dosya), `-P` prompt dosyası,
`-j/--json` JSON zorla, `-t` temperature, `--max-token`, `-o` çıktı dosyası,
`--ham` ham API cevabı.

Görsel detayı (`detail`) ayarlanamıyor, `gpt_gorsel.GORSEL_DETAYI` ile sabit
`auto`: ölçüldüğünde `high` auto'ya göre kazanç sağlamıyor, `low` ise fişteki
tutar/KDV satırlarını okunamaz hale getiriyordu.

---

## Çıktı biçimi

```json
{
  "receiptCount": 3,
  "codedCount": 2,
  "warnings": [],
  "receipts": [
    {
      "expenseCode": "P.001.0011.10",
      "expenseDescription": "Yemek/İçme suyu/içeçek kdv %10",
      "date": "2026-02-19",
      "totalAmount": 291.5,
      "vatRate": 10,
      "hasWarning": false
    },
    {
      "expenseCode": "Uyarı",
      "expenseDescription": "KDV tutarı orana uymuyor (%1 için 4.23 TL beklenirken fişte 46.6 TL yazıyor); fişte birden fazla KDV oranı olabilir",
      "date": "2026-02-21",
      "totalAmount": 427.42,
      "vatRate": null,
      "hasWarning": true
    }
  ]
}
```

- `warnings` (üst düzey) **tek bir durumda** dolar: model kendi saydığı fiş
  sayısıyla döndürdüğü liste uyuşmazsa. Listeye güveniriz ama sessiz geçmeyiz.
- `hasWarning` sadece bayrak; **sebep her zaman `expenseDescription`'da** yazar.
- Kod atanamayınca `expenseCode` null değil `"Uyarı"` döner — karşı taraf boş
  alana bakıp "veri gelmemiş" sanmasın diye.
- Kod atanamayan bir kayıtta `vatRate` **daima null**'dır. Bu kasıtlı:
  güvenmediğimiz bir oranı çıktıya koymak, muhasebenin ona güvenmesine yol açardı.

### Biçimi değiştirmek

`ayarlar.py` içinde iki liste her şeyi belirler.

Üst düzey anahtarlar:

```python
UST_DUZEY_ADLARI = {
    "fis_sayisi": "receiptCount",
    "kod_atanan": "codedCount",
    "uyarilar":   "warnings",
    "fisler":     "receipts",
}
```

Kayıt içi alanlar — soldaki JSON anahtarı, sağdaki değerin iç adı:

```python
MASRAF_CIKTI_ALANLARI = [
    ("expenseCode",        "kod"),
    ("expenseDescription", "aciklama"),
    ("date",               "tarih"),
    ...
]
```

Alan **eklemek** için satır ekleyin, **çıkarmak** için başına `#` koyun,
**sıralamak** için satırı taşıyın, **adlandırmak** için soldakini değiştirin.

Kullanılabilir iç adlar: `sira`, `konum`, `saglayici`, `kod`, `aciklama`,
`tarih`, `toplam`, `kdv`, `oran`, `beklenen_kdv`, `kategori`, `tip`, `guven`,
`uyari_var`, `uyarilar`.

Tanınmayan bir iç ad yazarsanız program açık hata verir — ve test paketi bunu
API parası harcamadan yakalar.

Arayüzdeki kartlar bu yapılandırmadan **etkilenmez**: sunucu, ekran için ayrıca
sabit adlı bir `gorunum` paketi gönderir.

---

## Dosyalar

| Dosya | Görevi |
|---|---|
| `arayuz.py` / `arayuz.html` | Yerel web arayüzü (sunucu + sayfa) |
| `fis_oku.py` | Fiş okuma orkestratörü ve komut satırı |
| `gpt_gorsel.py` | OpenAI taşıma katmanı: istek kurma, EXIF, JSON modu, uyarlama |
| `masraf.py` | KDV tutarlılık kontrolü + kategori → masraf kodu |
| `katalog.py` | Excel (xlsx) okuma ve arama — bağımlılıksız |
| `metin.py` | Türkçe metin/sayı/tarih ayrıştırma |
| `ayarlar.py` | Bütün eşikler, eşlemeler ve çıktı biçimi |
| `fis_sistem_istemi.txt` | Sistem istemi (çok fişli okuma kuralları) |
| `fis_kullanici_istemi.txt` | Kullanıcı istemi + 22 kategori listesi |
| `fis_sema.json` | Yapılandırılmış çıktı şeması (ileride kullanmak için) |
| `test_fis.py` | Test paketi |
| `data/Masraf Listesi.xlsx` | Masraf kodu kataloğu (151 satır) |

`katalog.py` ve `metin.py`, OCR projesinden (`PycharmProjects/OCR`) neredeyse
birebir taşındı; orada test edilmiş kodlar.

---

## Neden böyle — ölçülmüş kararlar

Aşağıdakilerin hepsinin arkasında bir ölçüm var. Değiştirmeden önce okuyun.

### KDV aritmetik tutarlılık kontrolü

```
beklenen KDV = toplam × oran / (100 + oran)
tolerans     = max(0,50 TL, beklenen × %5)
```

Tutmuyorsa **orana güvenilmez**, kod atanmaz. OCR projesinde ölçülen vaka: ŞOK
fişinde model karma KDV'yi fark etmedi, "%1" deyip kendinden emin oldu ve sistem
sessizce yanlış kod üretti — TOPLAM 427,42 / TOPKDV 46,60 iken %1 olsaydı KDV
4,23 çıkardı (10 kat sapma).

Bu, modelin `guven: "yuksek"` demesine rağmen yanlış olduğu durumları yakalayan
tek mekanizma ve ek API çağrısı gerektirmiyor. Tolerans bilerek gevşek: fişlerde
satır bazında yuvarlama ve KDV sonrası indirim olabiliyor, amaç kuruş avcılığı
değil "oran tamamen yanlış"ı yakalamak.

### temperature = 0

Sohbet uçları varsayılan olarak `temperature=1` (rastgele) çalışıyor. OCR
projesinde ölçüldü: aynı otopark fişi arka arkaya iki kez okutulduğunda bir
seferinde %20, bir seferinde "karma KDV" çıktı. Fiş okuma yaratıcılık işi değil.

Bazı modeller yalnızca 1 kabul ediyor; uyarlama döngüsü bunu 400 hatasından
anlayıp parametreyi düşürüyor.

### EXIF dönüşü düzeltmesi

Telefon fotoğrafı dosyada yan yatar ve `orientation=6` etiketiyle "bunu çevir"
der. **API bu etiketi uygulamıyor** — ölçüldü: aynı fotoğrafın etiketli ve
etiketsiz hâli gönderildiğinde aynı fişler farklı okundu, biri düzelirken diğeri
bozuldu. Yani sonuç, fotoğrafın nasıl çekildiğine bağlı hale geliyordu.

Düzeltme `gpt_gorsel.exif_duzelt_bayt` içinde, hem komut satırı hem arayüz
yolunu kapsıyor. Pillow yoksa uygulanamaz (bu yüzden kurulması önerilir).

### Modelin masraf kodu üretmemesi

Model kategoriyi 22'lik sabit listeden seçer; kod, kategori + masraf tipi + KDV
oranı ile Excel'den aranır. Excel'deki bozuk kodlar (`Y.022.00020`,
`689.01.001.0002`) katalog katmanında tolere edilir.

### Çok fişli fotoğraf kuralları

Sistem isteminde:

- Belgeler yan yana, üst üste, ters ya da eğik olabilir; her biri ayrı kayıttır
- **Fiş + POS slibi tek kayıttır** — slip ödeme belgesidir, ayrı masraf değil
- Kesik/bulanık belge de listeye girer ama `guven="dusuk"`
- Her kayıtta `konum` alanı ("sol üst"), hangi kaydın hangi fiş olduğunu
  eşleştirmek için

---

## Model seçimi — ölçüm

3 fiş + 1 POS slibi içeren, biri eğik biri **ters duran** bir test fotoğrafıyla:

| Model | Fiş sayısı | POS slibi | Ters duran fiş |
|---|---|---|---|
| gpt-4o | 3 ✓ | doğru ✓ | toplam 15,00 / KDV 2,70 / %18 ✗ |
| gpt-4.1 | 3 ✓ | doğru ✓ | toplam 90,00 ✓, KDV 15,25 ✗ |
| gpt-5.4 | 3 ✓ | doğru ✓ | hepsi doğru ✓ (iki denemede de) |

gpt-4o ters duran fişte KDV tutarını toplam sanıp KDV'yi hesaplayarak uydurdu —
üstelik `guven: "yuksek"` diyerek. Bu bir prompt sorunu değil, model yeteneği
sınırı; prompt'a döndürülmüş belge ve tutarlılık kuralları eklendi ama düzelmedi.

**Varsayılan `gpt-4o`.** Ters/eğik fişlerin sık olduğu bir akışta `.env` içine
`OPENAI_MODEL=gpt-5.4` yazmak sonucu belirgin şekilde düzeltir; maliyet farkı
sizin kararınız.

Not: görsel token maliyeti modele göre çok değişiyor. Aynı görselde ölçüldü —
gpt-4o-mini `auto`: 8522 token, `low`: 2848; gpt-4o `auto`: **270**. Yani görsel
işlerinde mini ucuz değil.

---

## Test

```bash
python test_fis.py
```

Ücretsiz: sahte bir sağlayıcıyla bütün akışı denetler, OpenAI'a hiç istek
gitmez. Şu an **74 kontrol**. Kapsadıkları: Türkçe tarih/sayı ayrıştırma, Excel
katalog, KDV tutarlılık kontrolü, yapılandırılabilir çıktı biçimi, JSON modu ve
uyarlama döngüsü, EXIF düzeltmesi, arayüz uçları, istem dosyaları.

Gerçek fişlerle (**ücretli** — her görsel bir API çağrısı):

```bash
python test_fis.py --gorsel C:\yol\masa.jpg
```

Sık kullanacağınız fotoğrafları `test_fis.py` içindeki `GORSELLER` listesine
ekleyebilirsiniz.

---

## Bilinen sınırlar / yapılmayanlar

- **Görsel hiç küçültülmüyor**, ne komut satırında ne arayüzde. Fotoğraf tam
  çözünürlükte gider, yalnızca EXIF dönüşü uygulanır. Ölçüldü: **token açısından
  fark yok** — 4032×3024 ve 2048×1536 aynı görsel için ikisi de 784 token,
  çünkü OpenAI görseli zaten kendi tarafında 2048'e indirip öyle işliyor.
  Küçültmenin tek kazancı yükleme boyutuydu (gerçek telefon fotoğrafı 3-6 MB
  olabiliyor); buna karşılık OCR projesinde ölçülmüş bir risk var: küçültmek
  metni bozabiliyor (1400px'te "TOPLAM" → "OPLA"). Token kazandırmadığı için
  risk almaya değmedi.
- **Fişin etrafını kırpma yapılmıyor.** OCR projesinde boş masayı kırpmak
  çözünürlüğü koruyarak piksel sayısını düşürüyordu; OpenCV gerektirdiği için
  eklenmedi (aracın bağımlılıksız olma özelliği giderdi).
- **Fiş modunda tek seferde bir fotoğraf** işlenir. Birden fazlasını tek isteğe
  koymak "hangi fiş hangi fotoğraftaydı" bilgisini kaybettirirdi.
- **%18 KDV kod alamaz.** Türkiye %18'den %20'ye geçti, Excel'de %18 satırı yok;
  böyle bir fiş "listede yok" uyarısı alır.
- **Masraf tipi (P/Y) fişten okunmaz**, dışarıdan verilir (`--tip`, arayüzde
  açılır liste, varsayılan `P`).
- **Git deposu değil.** Sürüm takibi istenirse `git init` yeterli; `.gitignore`
  hazır.
- Gerçek fiş fotoğraflarıyla geniş bir doğruluk ölçümü yapılmadı; yukarıdaki
  ölçümler sentetik test görselleri ve OCR projesinden devralınan bulgulardır.
