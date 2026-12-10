# fis_okuma

Bir fotoğraftaki **bütün fişleri** okuyup şirketin masraf koduna bağlayan araç.
OpenAI API üzerinden çalışır; yanında genel amaçlı bir "görsel + prompt gönder"
istemcisi de var.

Zincir:

```
fotoğraf → EXIF düzeltme → arka planı kırpma → belge belge bölme
        → model (parçalar tek istekte) → JSON → KDV kontrolü
        → Excel'den masraf kodu → kayıtlar
```

**Masraf kodunu model üretmiyor.** Model yalnızca kategoriyi sabit bir listeden
seçiyor; kodun kendisi `data/Masraf Listesi.xlsx` içinden aranıyor. Modelin var
olmayan bir masraf kodu uydurması, vergiye giden bir alanda kabul edilemezdi.

---

> Kararların **gerekçeleri**, ölçüm sonuçları, reddedilen fikirler ve sıradaki
> iş için: **[KARARLAR.md](KARARLAR.md)**
>
> Servisi **başka bir sistemden çağıracaklar** için sözleşme:
> **[SERVIS.md](SERVIS.md)** — `POST /fis`, base64 görsel + `expenseType`.
>
> Sunucuya **servis olarak kurmak** için: **[KURULUM.md](KURULUM.md)**

## Kurulum

Python 3.13 yeterli. **Zorunlu bağımlılık yok** — kod yalnızca standart
kütüphaneyi kullanır (xlsx okuma dahil, `zipfile` + `ElementTree` ile).

Tek isteğe bağlı paket Pillow; EXIF dönüşü düzeltmesi, arka plan kırpma ve
çok fişli fotoğrafı bölme için:

```bash
pip install pillow
```

Kurulu değilse araç yine çalışır; EXIF düzeltmesi, kırpma ve bölme atlanır
(EXIF için bir kez uyarı verir — kurmanız önerilir).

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
- Fotoğraf fiş fiş bölündüyse sonucun üstünde **parçaların küçük resimleri**
  görünür: her parçada tek bir fiş olmalı (bkz. *Çok fişli fotoğrafı belge
  belge bölme*)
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
python arayuz.py --ag
```

Açılışta hem yerel hem ağ adresi yazdırılır (`http://172.21.0.205:8765/` gibi);
telefon ya da başka bilgisayardan o adrese girilir.

### ⚠️ Kimlik doğrulama yok

**Kullanıcı kararı.** Sunucuda kimlik doğrulaması bulunmuyor: porta erişebilen
herkes sayfayı açabilir, fiş okutabilir, **sizin OpenAI anahtarınızla istek
atabilir** ve okunan fişleri görebilir.

**Tek koruma güvenlik duvarı kuralıdır ve KAYNAK IP ile kısıtlanmalıdır.**
Windows Güvenlik Duvarı bağlantıyı engellerse portu açmak gerekir (yönetici
olarak PowerShell):

```powershell
New-NetFirewallRule -DisplayName "Fis Okuyucu" -Direction Inbound -Protocol TCP -LocalPort 8765 -RemoteAddress 172.21.0.50 -Action Allow -Profile Private
```

`-RemoteAddress` **atlanmamalı**: `Any` yazmak ağdaki herkese OpenAI
kontörünüzü açar. Her çağıran makine için ayrı adlandırılmış kural açın,
kaldırması kolay olur. `-Profile Private` de bilerek: kuralı yalnızca özel
ağlarda geçerli kılar, kafe gibi genel ağlarda açmaz.

Trafiğin **şifresiz** olduğunu da bilin: fiş görselleri ve masraf verisi düz
HTTP üzerinde taşınır. Kurum içi ağ dışında kullanılacaksa önüne TLS sonlandıran
bir ters vekil konmalıdır.

İşiniz bitince kuralı kaldırmak için:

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

Çıkış tokenlarının bir tavanı var: `gpt_gorsel.VARSAYILAN_MAX_TOKEN = 4000`
(`--max-token` ile değiştirilir, `0` sınırı kaldırır). Ölçüldü: tavansız bırakınca
model bir fotoğrafta tekrara girip `"338.06": 1` satırını **16.384 token** boyunca
üretti — tek çağrı $0,17 tuttu, yani o turdaki 8 fotoğrafın toplamından pahalı, ve
cevap JSON olmadığı için fotoğrafın tamamı kayboldu. Fiş modunda cevap tavanda
kesilirse artık açık bir hata veriliyor, ayrıştırma hatası değil.

Görsel detayı (`detail`) ayarlanamıyor, `gpt_gorsel.GORSEL_DETAYI` ile sabit
`high`: ölçüldüğünde `auto` zaten `high` seçiyor (aynı token), ama `auto`
küçük bir görselde `low`'a düşebilir ve `low` fişteki tutar/KDV satırlarını
okunamaz hale getiriyor.

---

## Çıktı biçimi

```json
{
  "receiptCount": 1,
  "recordCount": 2,
  "codedCount": 2,
  "warnings": [],
  "receipts": [
    {
      "index": 1,
      "part": 1,
      "expenseCode": "P.001.0011.01",
      "expenseDescription": "Yemek/İçme suyu/içeçek kdv %1",
      "receiptDescription": "Fiş no 0013 · market alışverişi, gıda ve temizlik",
      "date": "2024-02-01",
      "totalAmount": 157.17,
      "vatRate": 1,
      "hasWarning": false
    },
    {
      "index": 1,
      "part": 2,
      "expenseCode": "P.005.0001.20",
      "expenseDescription": "Temizlik Gideri / Temizlik mlz./Taşıt yıkama %20",
      "receiptDescription": "Fiş no 0013 · market alışverişi, gıda ve temizlik",
      "date": "2024-02-01",
      "totalAmount": 270.25,
      "vatRate": 20,
      "hasWarning": false
    }
  ]
}
```

Bu tek bir market fişi: karma KDV'li olduğu için oranlarına bölünmüş.
**Kaydın birincil anahtarı artık `index` + `part`** — `index` tek başına
benzersiz değil, aynı belgeden gelen kayıtlar aynı numarayı taşır.

- `receiptCount` fotoğraftaki **belge** sayısı, `recordCount` üretilen **kayıt**
  sayısıdır. Karma KDV'li bir belge birden fazla kayıt üretir, bu yüzden ikisi
  farklı olabilir. `codedCount` kayıtları sayar.
- `warnings` (üst düzey) üç durumda dolar: model kendi saydığı belge sayısıyla
  döndürdüğü liste uyuşmazsa, belge numaralarını tutarsız verirse, ya da bir
  belge hiç işlenemezse. Listeye güveniriz ama sessiz geçmeyiz.
- **Bir belge işlenemezse yalnızca o belge kaybolur.** Model bir tutarı sayı
  yerine metin döndürdüğünde ya da listeye `null` koyduğunda eskiden istisna
  dışarı çıkıyor ve fotoğrafın TAMAMI gidiyordu — doğru okunmuş fişler dahil.
  Artık her belge kendi başına işleniyor; bozuk olanın yerine `expenseCode`'u
  `"Uyarı"` olan bir yer tutucu kayıt konuyor, sebebi `expenseDescription`'da
  ve üst düzey `warnings`'te yazıyor. Kayıt sayısı belge sayısını tutmaya
  devam eder.
- **`receiptDescription` fişin kendisini anlatır**, `expenseDescription` ise
  masraf KODUNU (ya da kod atanamama sebebini). İçinde belgenin numarası
  (okunabildiyse) ve ne gideri olduğu yazar: *"Fiş no 0013 · market alışverişi,
  gıda ve temizlik"*. İkisi de modelden gelir; **okunamazsa alan `null` olur ve
  kaydın geri kalanı etkilenmez** — kod, tutar ve oran kendi yollarından gelir.
  Belge geneline aittir, bölünmüş belgenin her parçasında tekrar eder.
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
    "fis_sayisi":   "receiptCount",   # BELGE sayısı
    "kayit_sayisi": "recordCount",    # KAYIT sayısı (karma KDV'li belge >1 üretir)
    "kod_atanan":   "codedCount",
    "uyarilar":     "warnings",
    "fisler":       "receipts",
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

Kullanılabilir iç adlar: `sira`, `parca`, `parca_sayisi`, `saglayici`, `kod`,
`aciklama`, `fis_no`, `fis_aciklamasi`, `tarih`, `toplam`, `kdv`, `oran`,
`beklenen_kdv`, `kategori`, `tip`, `guven`, `kdv_turetildi`, `uyari_var`,
`uyarilar`, `belge_toplam`, `belge_kdv`.

`fis_no` belgenin numarasını tek başına verir (`fis_aciklamasi` onu zaten metnin
içinde taşır); ayrı bir sütun isteniyorsa satırı eklemek yeterli.

> **`belge_toplam` ve `belge_kdv`'ye dikkat:** bunlar belge geneline aittir ve
> bölünmüş bir belgenin HER parçasında tekrar eder. Çıktıya koyup toplarsanız
> aynı belgeyi birden çok kez saymış olursunuz.

Tanınmayan bir iç ad yazarsanız program açık hata verir — ve test paketi bunu
API parası harcamadan yakalar.

Arayüzdeki kartlar bu yapılandırmadan **etkilenmez**: sunucu, ekran için ayrıca
sabit adlı bir `gorunum` paketi gönderir. Bölünen fotoğrafın parça
önizlemeleri de ayrı gelir (`parcalar`), indirilen JSON'a karışmaz.

---

## Dosyalar

| Dosya | Görevi |
|---|---|
| `servis.py` | **Sunucuya kurulan servis**: arayüzsüz, `POST /fis` + `GET /saglik` |
| `arayuz.py` / `arayuz.html` | Yerel web arayüzü — elle deneme aracı, üretime kurulmaz |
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
| `test_bolme_profilleri.json` | Bölme kuralının gerileme fikstürü: 23 gerçek fotoğrafın metin profilleri |
| `SERVIS.md` | Çağıran sistemler için entegrasyon şartnamesi (`POST /fis`) |
| `KURULUM.md` | Windows Server kurulum kılavuzu (servis, güvenlik duvarı) |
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

### Karma KDV'li belgeyi oranlara bölme

Market fişinde gıda %1, temizlik %20'dir. Eskiden böyle bir belge tek bir koda
sığmadığı için tamamen `"Uyarı"` dönüyordu — ölçüldü: **15 gerçek fişin 10-11'i**
böyle bitiyordu, yani üçte ikisi insan incelemesine gidiyordu.

Artık belge oranlarına bölünüp her parçaya kendi kodu atanıyor. Katalog buna
zaten uygundu: kodun son bileşeni KDV oranı (`P.001.0011.01` = Yemek %1).

**Mimari:** belge N adet *sentetik tek-oranlı fişe* çevrilip mevcut `fis_havuzu`
N kez çağrılıyor. Böylece oran kontrolü, KDV aritmetiği ve katalog araması
parçalara bedavaya uygulanıyor — ve tek oranlı fiş sadece `N==1` durumu oluyor,
ayrı bir "eski davranış" dalı yok.

**Kaynak önceliği:** belgede oran bazlı döküm tablosu varsa o kullanılır (en
güvenilir kaynak); yoksa kalem satırlarındaki oranlara göre Python toplar.
İndirim satırları eksi tutarla geldiği için doğal olarak düşülür — ŞOK fişinde
ölçüldü: indirimler sayılmazsa toplam 427,42 yerine 779,92 çıkıyor.

**Kalem listesi yalnızca gerçekten gerektiğinde isteniyor.** Çıkış tokenları
tek tek, sırayla üretiliyor; süreyi belirleyen onlar. İki kural bunu kısıyor:

- **Belgede tek KDV oranı varsa `kalemler` boş bırakılır.** Tek oranlı belgede
  kırılım zaten atılıyor ve belge alanları kullanılıyor — kalem listesi
  üretilse de sonuç *birebir aynı* çıkıyordu (testle kilitli).
- **Kalemde ürün adı istenmiyor**, sadece oran ve tutar. Kod adı hiç okumuyordu
  ama bir market fişinin çıktısının ~%37'siydi.

Ölçüldü (4 fişli fotoğraf: KOTON + MACROCENTER + ERGÜNEY + GÜRMEN):
çıkış 921 → **687 token**, üretim ~13 sn → **~10 sn**. Karma KDV öncesi aynı
fotoğraf 352 token'dı; aradaki fark özelliğin kendi bedeli — gerçekten karma bir
fişi bölmek için kalemleri Python'ın toplaması, o da modelin onları yazması
gerekiyor.

**Üç doğrulama kapısı:**

| Kapı | Kontrol | Çökerse |
|---|---|---|
| 1 — Para bütünlüğü | Σ parça tutarı == belge toplamı | Bölme iptal, tek "Uyarı" |
| 2 — KDV bütünlüğü | Σ parça KDV'si == belge TOPKDV'si | Bölme iptal (istisna aşağıda) |
| 3 — Parça bazlı | parça KDV'si oranına uyuyor mu | Bütün bölme iptal (aşağıda) |

Kapı 2 asıl korumadır: model tutarları toplama uyacak şekilde uydursa bile aynı
anda TOPKDV denklemini de tutturmak zorunda kalır. İki bağımsız denklem.

**Kapı 2'nin istisnası.** Kırılımın her satırı kendi oranıyla tutarlıysa (KDV'si
belgeden okunmuş, türetilmemiş) ve Σ tutar belgenin toplamını tutturuyorsa,
kırılım kendi içinde çapraz doğrulanmış demektir. Böyle bir durumda TOPKDV ile
uyuşmazlık, kırılımın değil TOPKDV'nin yanlış okunduğuna işaret eder; bölme
korunur ve uyarı yazılır. Ölçüldü: KOTON fişinde kırılım (%10 → 749,99/68,18 ve
%20 → 8,00/1,33) kusursuzken model belge TOPKDV'sini 68,18 okuyordu ve Kapı 2
mükemmel bir bölmeyi iptal ediyordu.

**Kapı 3 bütün bölmeyi iptal eder.** Bir parçanın okunan KDV'si oranına
uymuyorsa yalnızca o parça değil, bütün bölme düşer ve belge tek "Uyarı"
kaydına döner. Model okuyamadığı dilimi toplam tutsun diye geriye hesaplıyor;
bu, kardeş parçanın tutarını da güvenilmez yapıyor. Ölçüldü: gözlenen beş kısmi
bölmenin beşinde kodlu kardeş yanlıştı — örneğin ÇAĞRI fişinde dört sütunlu
tablodan KDV hariç sütun alınıp %1 kaydı 549,32 (doğrusu 554,81) ile uyarısız
kodlanıyordu. KDV'si türetilmiş parçalar ve %18 gibi katalogda karşılığı
olmayan oranlar bölmeyi iptal etmez.

**Kapı 2'nin toleransı dar: 0,10 TL.** Bir ara türetilmiş KDV için 0,50'ye
gevşetilmişti — gerekçe, fişin TOPKDV'sinin satır satır yuvarlanarak
toplanmasıydı. **Gerçek veriyle geri alındı:** 9 fotoğrafla yapılan turda
MACROCENTER fişinde model olmayan bir `%8` dilimi uydurdu (285,00 %1 + 965,00 %8
+ 88,06 %20). Toplam 1.338,06'yı tutturduğu için Kapı 1 geçti, türetilen KDV
88,98 iken TOPKDV 88,80'di — 0,18 TL sapma. Gevşek tolerans bunu kabul edip
**üç yanlış masraf kodu** üretti; 0,10 ile reddedilip tek `"Uyarı"` dönüyor.
Yani 0,10–0,50 bandına gerçek hatalar düşüyor.

**0,00 TL'lik kırılım satırı kayıt üretmez.** E-arşivlerde sık görülen
`%0 → 0,00` satırı ayrı bir kayda dönüşüp gerçek bir masraf kodu alıyor,
`recordCount`/`codedCount`'u şişiriyor ve muhasebeye 0 TL'lik kodlu bir satır
gönderiyordu. Satır kapılardan geçerken sayılır (toplama 0 katkı verir), sadece
yazılmaz.

**Döküm tablosunun sütun sırası sabit değil.** İki yaygın düzen var:
`KDV | KDV TUTARI | KDV'Lİ TOPLAM` ve `KDV Oranı | KDV Dahil Tutar | KDV`.
İstem sütunları başlığa göre okumayı söylüyor ve `tutar`ın her zaman KDV DAHİL
(büyük) sayı olduğunu vurguluyor. Kod tarafında da bir emniyet var: bir satırda
KDV tutardan büyük çıkarsa ikisi yer değiştiriliyor. Bu emniyet aynı oranın
**ikinci** satırında da çalışır — yalnızca ilk satıra uygulandığında, ters
okunmuş bir ikinci satır olduğu gibi toplanıp sağlam bir bölmeyi Kapı 1'de
düşürüyordu.

**Gerçek fişlerle ölçüm** (gpt-4o):

| Fiş | Önce | Sonra |
|---|---|---|
| ŞOK (tablo yok, kalem yolu) | 1 kayıt, 0 kodlu | **2 kayıt, 2 kodlu** — 157,17 (%1 gıda) + 270,25 (%20 temizlik) = 427,42 ✓ |
| Migros (tablo var) | 1 kayıt, 0 kodlu | 2 kayıt, 1 kodlu — %18 dilimi katalogda olmadığı için kodsuz |

**Bölünmüş parçalarda fallback denenmez.** Normal bir belgede kategori+oran
katalogda yoksa `diger_giderler` denenir; bölünmüş bir parçada denenmez, doğrudan
`"Uyarı"` alır. Bilinçli asimetri: bir parçanın yanlış kategoriye yazılması belge
geneline göre daha kolay gözden kaçar.

Kapatmak için `ayarlar.KARMA_KDV_BOLME = False` — sistem birebir eski davranışa
döner.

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

### Arka planı kırpma

Fotoğrafın boş masa kısmı atılıp fiş kadraja doldurulur. **Çözünürlüğe
dokunulmaz** — sadece metin bulunmayan kenarlar kesilir.

Neden bu kadar işe yarıyor: OpenAI görseli 2048'e sığdırıp **kısa kenarı 768
piksele** indiriyor. 3024×4032'lik bir fotoğrafta fiş karenin dörtte biri
kadarsa, o 768 pikselin ancak ~200'ü fişe düşüyor. Kırpınca aynı bütçenin
tamamı fişe ayrılıyor.

**Ölçüm** (GÜRMEN fişi, 3'er deneme, gpt-4o):

| | Sonuç |
|---|---|
| Kırpma kapalı | **0/3 doğru** — TOPKDV 11.347,82 okunuyordu (gerçeği 1.347,82) |
| Kırpma açık | **3/3 doğru** — `P.001.0013.10`, 14.826,00, %10 |

Token maliyeti **değişmiyor** (ikisi de 4175). Zaten sıkı çekilmiş fotoğraflarda
sonuç aynı kalıyor (KOTON: 3/3 → 3/3).

Parlaklıkla ayırmak işe yaramıyor — fiş beyaz, masa da beyaz. Onun yerine
**metin dokusu** aranıyor: morfolojik gradyan (Pillow `MaxFilter - MinFilter`)
ile kenar yoğunluğu çıkarılıp Otsu eşiğiyle ikiliye çevriliyor, sonra
satır/sütun profillerinden metin bölgesinin sınırları bulunuyor. Tespit
küçültülmüş bir kopyada yapılıyor (~0,3 sn), kırpma tam çözünürlüklüden.

Güvenlik sınırları: tespit edilen alan %5'ten küçükse (fişi kesme riski) ya da
%92'den büyükse (kırpacak boş alan yok) dokunulmuyor. Çok fişli bir fotoğrafta
fişler kareyi zaten doldurduğu için kırpma bütün karede devreye girmiyor;
fotoğraf fiş fiş bölündükten sonra her parça ayrıca kırpılıyor (aşağıda).

Kapatmak için `gpt_gorsel.ARKA_PLAN_KIRP = False`.

### Çok fişli fotoğrafı belge belge bölme

Dört fiş tek karede olunca OpenAI'nin 768 piksellik bütçesini paylaşıyor; fiş
başına ~200 piksel düşüyor ve model işletme adı uydurmaya, tutarları 10 kat
şaşırmaya başlıyor. Aynı fişler tek tek çekildiğinde 4/4 doğru okunuyordu.

Artık fotoğraf **fiş fiş kesiliyor** ve parçalar **tek istekte ayrı görseller**
olarak gidiyor. OpenAI her görseli ayrı karolara böldüğü için her fiş kendi
bütçesini alıyor (fiş başına 353-571 px).

**Ölçüm** (gpt-4o, aynı 4 fişin 3 fotoğrafı):

| | Doğru okunan belge | Fotoğraf başına |
|---|---|---|
| Bütün kare | 4/12 | $0,016 |
| **Parçalar, tek istek** | **11/12** | **$0,023** |
| Parçalar, ayrı istekler | 11/12 | $0,035 |

Fişler **metin dokusunun** sütun/satır profilinden ayrılıyor (kırpmayla aynı
maske). Kural bilerek temkinli: yan yana dizilmiş, arası boş fişleri böler;
tek bir fişi bantlarına ya da sütunlarına ayırmaz; belirsizse (ızgara, 6'dan
fazla parça, fiş olamayacak kadar ince parça, hiçbir parçaya girmeyecek fiş
kalınlığında metin) **hiç bölmez** — o zaman boru
hattı birebir eskisi gibi. 9 gerçek fotoğrafın 8'inde doğru bölüyor, tek fişli
hiçbir fotoğrafı bölmüyor; ikinci turda 14 yeni fotoğrafın 11'inde doğru.
Kesim çizgisi bloğun kenarında değil gerçek masada: fişin seyrek kenarı (sağa
yaslı tutarlar, soldaki adet satırları) parçanın içinde kalıyor. Bölünen her
parça ayrıca kırpılıyor.

Kesilen parça hâlâ küçültülerek gidiyorsa (uzun kenarı 2048'i aşıyorsa) **boş
bir banttan ikiye bölünüp iki görsel olarak** gönderilir: uzun bir market fişi
3.000-4.000 piksel olduğu için OpenAI'nin 2048 tavanı detayın yarısına kadarını
alıyordu. Ölçüldü (6 fotoğraf, A/B): kırılımı kodlanan belge **4/15 → 11/15**,
uydurma ya da çift belge 0, yanlış kodlanan kayıt 0; maliyet fotoğraf başına
$0,022 → $0,031. Arka planı daha çok kırpmak bunu çözmüyor (ölçüldü: ×1,017) —
kayıp arka plandan değil fişin kendi uzunluğundan geliyor. Kapatmak için
`gpt_gorsel.UZUN_PARCA_BOL = False`.

**Tek fişli fotoğrafta hiçbir şey değişmez:** istek bölmeden öncekiyle birebir
aynı, uzun parça bölmesi o yola hiç girmez (testle kilitli). Çok fişli fotoğraf
birkaç saniye daha yavaş.

Bölmenin doğruluğunu sınayan aritmetik bir kapı yok, o yüzden **arayüzde
görünür:** sonucun üstünde parçaların küçük resimleri çıkıyor. İstemde de bir
savunma var: bölünmüş görünen belge ve ayrı parçaya düşen POS slibi tek kayıt.

Kapatmak için `gpt_gorsel.BELGE_BOLME = False`. Gerekçeler ve ölçümlerin
tamamı: KARARLAR.md §5d.

### Modelin masraf kodu üretmemesi

Model kategoriyi 22'lik sabit listeden seçer; kod, kategori + masraf tipi + KDV
oranı ile Excel'den aranır. Excel'deki bozuk kodlar (`Y.022.00020`,
`689.01.001.0002`) katalog katmanında tolere edilir.

### Çok fişli fotoğraf kuralları

Sistem isteminde:

- Belgeler yan yana, üst üste, ters ya da eğik olabilir; her biri ayrı kayıttır
- **Fiş + POS slibi tek kayıttır** — slip ödeme belgesidir, ayrı masraf değil
- Birden fazla görsel gelirse bunlar tek fotoğraftan kesilmiş parçalardır;
  bölünmüş görünen belge ve ayrı parçaya düşen slip tek kayıttır
- Kesik/bulanık belge de listeye girer; okunamayan alanlar `null` kalır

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
gitmez. Şu an **345 kontrol**. Kapsadıkları: Türkçe tarih/sayı ayrıştırma, Excel
katalog, KDV tutarlılık kontrolü, karma KDV bölme, yapılandırılabilir çıktı
biçimi, JSON modu ve uyarlama döngüsü, EXIF düzeltmesi, arka plan kırpma,
**çok fişli fotoğrafı bölme** (23 gerçek fotoğrafın profilleriyle — fotoğrafsız
ve API'siz), kusurlu model çıktısına dayanıklılık, arayüz uçları, istem
dosyaları.

Gerçek fişlerle (**ücretli** — her görsel bir API çağrısı):

```bash
python test_fis.py --gorsel C:\yol\masa.jpg
```

Sık kullanacağınız fotoğrafları `test_fis.py` içindeki `GORSELLER` listesine
ekleyebilirsiniz.

---

## V&V çalışması (SEN4013)

Kurulum (Python 3.11+, proje klasöründe):

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
```

| Komut | Ne yapar | Ücret |
|---|---|---|
| `.venv\Scripts\python test_fis.py` | Projenin regresyon paketi (345 kontrol) | yok |
| `.venv\Scripts\python -m pytest -v` | `test_vv.py`: ID'li test case'ler (EP, BVA, karar tablosu). 6 `xfail` bilerek düşer: bulgular F-01, F-02, F-04, gerekçeleri testte yazılı | yok |
| `.venv\Scripts\python -m coverage run --branch --source=. --omit=".venv/*,test_*.py,validate_scu.py" test_fis.py` ardından `... coverage run --append ... -m pytest` ve `... coverage report` | Branch coverage (doğrulama betiği hariç) | yok |
| `.venv\Scripts\python validate_scu.py` | 25 gerçek fişi modelle okuyup etiketlerle karşılaştırır (`--model`, `--ids` seçilebilir) | var |
| `.venv\Scripts\python validate_multi.py` | 2-4 fişi tek fotoğrafta birleştirip (`data/scu_multi/`) okutur; fiş sayısını ve her fişin tek başına okunduğundaki sonuçla aynı çıkıp çıkmadığını ölçer | var |

Sonuç dosyaları her çağrıda hizmet veren sağlayıcıyı da kaydeder. Model adının
sonuna `:nitro` eklenirse OpenRouter en hızlı sağlayıcıyı seçer
(`--model qwen/qwen3-vl-235b-a22b-instruct:nitro`).

`validate_scu.py` varsayılan olarak OpenRouter'a gider; `.env` içine yalnızca
`OPENAI_API_KEY=sk-or-...` yazmak yeterli. Başka bir adres için
`OPENAI_BASE_URL`'i `.env`'e değil kabuğa yazın (`$env:OPENAI_BASE_URL = "..."`):
`.env`'deki adres yok sayılıyor (bulgu F-04).

- Doğrulama verisi: `data/scu_receipts/` — SCU-CENG Turkish Receipt Dataset'ten
  25 fiş (MIT); seçim kuralları klasörün README'sinde.
- Sonuçlar: `results/validation_<model>/` — fiş başına ham çıktı + `summary.json`.

---

## Bilinen sınırlar / yapılmayanlar

- **Görsel küçültülmüyor.** Fotoğraf tam çözünürlükte gider; yalnızca EXIF
  dönüşü, arka plan kırpma ve (çok fişliyse) bölme uygulanır. Ölçüldü: token
  açısından fark yok — 4032×3024 ve 2048×1536 aynı görsel için ikisi de 784
  token, çünkü OpenAI görseli zaten kendi tarafında 2048'e indiriyor. Küçültmek
  ise metni bozabiliyor (OCR projesinde 1400px'te "TOPLAM" → "OPLA").
- **Çok fişli fotoğrafta yalnızca yan yana, arası boş dizilmiş fişler
  bölünür.** Birbirine değen ya da üst üste binen fişler aynı parçada kalır ve
  eskisi gibi düşük çözünürlükte okunur; ızgara düzeni hiç bölünmez. Bölme
  eşikleri ilk 9 fotoğrafa göre seçildi, 14 yeni fotoğrafla sınandı (11'i
  doğru). En güvenilir yol hâlâ fişleri tek tek çekmek.
- **Yan yatık dizilmiş fişler** modele yan yatık gider, parça dikleştirilmez.
  Kırılım okuması belirgin şekilde bozuluyor (ölçüm: KARARLAR §5e); fişleri
  yazı dik okunacak şekilde dizmek şimdilik en iyi yol.
- **Fiş modunda tek seferde bir fotoğraf** işlenir (içinde birden çok fiş
  olabilir). Birden fazla fotoğrafı tek isteğe koymak "hangi fiş hangi
  fotoğraftaydı" bilgisini kaybettirirdi.
- **%18 KDV kod alamaz.** Türkiye %18'den %20'ye geçti, Excel'de %18 satırı yok;
  böyle bir fiş "listede yok" uyarısı alır.
- **Masraf tipi (P/Y) fişten okunmaz**, dışarıdan verilir (`--tip`, arayüzde
  açılır liste, varsayılan `P`).
- Gerçek fotoğraflarla ölçüm küçük örneklemde: iki turda 23 fotoğraf, 7 farklı
  fiş (KARARLAR.md §5c, §5d, §5e). Farklı işletmeler, ışık ve dizilimlerle geniş
  bir doğruluk ölçümü yapılmadı.
