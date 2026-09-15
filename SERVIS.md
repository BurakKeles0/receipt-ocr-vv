# Fiş Okuma Servisi — Entegrasyon Şartnamesi

Çağıran sistem için hazırlanmıştır. Servise **base64 fiş görseli** ve
**`expenseType`** gönderilir; masraf kodlarına bağlanmış kayıtlar JSON olarak
döner.

> **OCR servisinden gelenler için en önemli fark:** bu servis bir fotoğraftaki
> **bütün** fişleri okur ve karma KDV'li bir fişi oranlarına böler. Bu yüzden
> yanıt tek bir kayıt değil, **kayıt listesidir**. Ayrıntı: [§3](#3-yanıt).

---

## 1. Ne yapıyor

```
fotoğraf → EXIF düzeltme → arka planı kırpma → fotoğrafı fiş fiş bölme
        → uzun parçayı ikiye bölme → model (parçalar tek istekte)
        → KDV aritmetiği (üç kapı) → Excel'den masraf kodu → kayıtlar
```

Üç şeyi bilmek yeter:

1. **Masraf kodunu model üretmiyor.** Model yalnızca kategoriyi sabit bir
   listeden seçiyor; kodun kendisi şirketin `Masraf Listesi.xlsx` dosyasından
   aranıyor. Var olmayan bir kod dönmez.
2. **Bir fotoğrafta birden fazla fiş olabilir.** Servis fotoğrafı fiş fiş
   kesip her parçayı modele kendi kadrajıyla gösteriyor.
3. **Karma KDV'li bir fiş oranlarına bölünüyor.** Market fişinde gıda %1,
   temizlik %20'dir; bunlar ayrı masraf kodları alır, yani ayrı kayıt olur.

---

## 2. Uç nokta

```http
POST http://YRGCWEBSRV1:8001/fis
Content-Type: application/json; charset=utf-8
```

> ℹ️ Yukarıdaki blok **HTTP gösterimidir, komut satırı değildir.** Olduğu gibi
> PowerShell'e yapıştırırsanız `'POST' is not recognized` hatası alırsınız.
> Çalıştırılabilir karşılıkları [§5 Kod örnekleri](#5-kod-örnekleri)'nde;
> Postman kullanıyorsanız method `POST`, Body → **raw** → **JSON**.

| | |
|---|---|
| Sunucu | `YRGCWEBSRV1` |
| IP | `172.16.1.50` |
| **Port** | **8001** |
| Protokol | HTTP (TLS yok) |
| Durum | Çalışıyor — Windows servisi `FisOkumaV2`, otomatik başlangıç |

### 🔴 Aynı sunucuda 8000'de BAŞKA bir fiş servisi var

Entegrasyonda yapılabilecek en pahalı hata bu. İki servis **aynı makinede** ve
ucun adı ikisinde de aynı: `POST /fis`. Ayıran tek şey **port numarası**.

| | `:8000` — eski OCR servisi | `:8001` — **bu servis** |
|---|---|---|
| Yanıt | **tek kayıt** | **kayıt listesi** (`receipts`) |
| Fotoğraftaki fiş sayısı | yalnızca biri okunur | **hepsi** okunur |
| Karma KDV'li fiş | tek `"Uyarı"` | oranlarına **bölünür** |
| Üst alanlar | yok | `receiptCount`, `recordCount`, `codedCount`, `warnings` |

Yanlış porta bağlanırsanız **hata almazsınız**: 8000 de geçerli JSON döner.
Ayrıştırıcınız `receipts` alanını bulamaz ve fiş sessizce kayıtsız kalır; ya da
`receipts` bekleyen kod boş liste görüp "fiş okunamadı" sanır. İkisi de sessiz
veri kaybıdır — bu belgedeki tek en önemli uyarı budur.

**Doğru serviste olduğunuzu ücretsiz doğrulama:**

```powershell
Invoke-RestMethod http://YRGCWEBSRV1:8001/saglik
```

`model` alanına bakın — tek satırda ayrılırlar:

| dönen `model` | hangi servis |
|---|---|
| `gpt-4o` | ✅ **bu servis** (8001) |
| `openai_uyumlu:gpt-4o` | ❌ eski OCR servisi (8000) |

Yapısal bir fark daha var: 8000 bir FastAPI uygulaması, `GET /docs` sayfası
açılır. Bu servis **yalnızca** `POST /fis` ve `GET /saglik` tanır; başka her yol
`404 YOL_YOK` döner. `GET /docs` 404 veriyorsa doğru yerdesiniz.

### İstek gövdesi

```json
{
  "image": "/9j/4AAQSkZJRgABAQ...",
  "expenseType": "p"
}
```

| alan | tip | zorunlu | açıklama |
|---|---|---|---|
| `image` | string | ✅ | Fiş görselinin base64 kodu. `data:image/jpeg;base64,` öneki varsa temizlenir; olsa da olmasa da olur. |
| `expenseType` | string | ✅ | `"p"` = personel, `"y"` = yönetici. Büyük/küçük harf fark etmez; `"personel"`, `"yonetici"`, `"Yönetici"` de kabul edilir. |

Başka alan **göndermeyin**. Gönderilirse yok sayılır.

### Görsel kısıtları

| | |
|---|---|
| Biçim | **JPEG, PNG, WEBP, GIF** — dosyanın kendisi bu biçimlerden biri olmalı; base64 yalnızca o baytları JSON'a sığacak metne çevirir, biçimi değiştirmez. Servis base64'ü çözüp **baytların imzasına** bakar, dosya adına ya da uzantıya değil. Hareketli GIF'te yalnızca ilk kare okunur. |
| **Desteklenmeyen** | **HEIC** (iPhone varsayılanı) ve **BMP** — çağıran taraf JPEG'e çevirmeli. İkisi de tanınır ve `415 IMAGE_TANINMADI` ile geri çevrilir; hata mesajı biçimin adını söyler. |
| Boyut | Çözülmüş hâli en fazla **15 MB**; istek gövdesi en fazla **40 MB** |
| Çözünürlük | Alt sınır yok. **Küçültmeyin** — servis fotoğrafı tam çözünürlükte kullanıyor, EXIF dönüşünü düzeltip fişin dışını kendisi kırpıyor. Çağıran tarafta ön işleme gerekmiyor. |

> Base64, veriyi ~%33 büyütür: 4 MB'lık bir fotoğraf ~6 MB'lık gövde eder.

**Servis adresini koda gömmeyin, yapılandırmadan okuyun.**

---

## 3. Yanıt

### Yapı

```json
{
  "receiptCount": 1,
  "recordCount": 2,
  "codedCount": 2,
  "warnings": [],
  "receipts": [ ... ]
}
```

| alan | anlamı |
|---|---|
| `receiptCount` | Fotoğrafta bulunan **BELGE** sayısı |
| `recordCount` | Üretilen **KAYIT** sayısı — karma KDV'li bir belge birden fazla kayıt üretir |
| `codedCount` | Kaç kayda masraf kodu atanabildi |
| `warnings` | Belge düzeyini aşan uyarılar (aşağıda) |
| `receipts` | Kayıt listesi |

> **`receiptCount` ile `recordCount` farklı olabilir ve bu normaldir.**
> 1 belge → 2 kayıt (karma KDV), 3 belge → 3 kayıt, 2 belge → 5 kayıt hepsi
> olağan sonuçlardır.

### Kaydın birincil anahtarı: `index` + `part`

`index` **tek başına benzersiz değildir.** Aynı belgeden gelen kayıtlar aynı
`index`'i, farklı `part`'ı taşır. Kayıtları tekilleştiren anahtar ikisinin
birleşimidir.

```
index=1, part=1   ┐ aynı fişin %1'lik kısmı
index=1, part=2   ┘ aynı fişin %20'lik kısmı
index=2, part=1     ikinci fiş
```

### Durum A — Kod atandı (HTTP 200)

Gerçek bir yanıt (tek market fişi, karma KDV):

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
      "date": "2026-08-26",
      "totalAmount": 856.16,
      "vatRate": 1,
      "hasWarning": false
    },
    {
      "index": 1,
      "part": 2,
      "expenseCode": "P.005.0001.20",
      "expenseDescription": "Temizlik Gideri / Temizlik mlz./Taşıt yıkama %20",
      "receiptDescription": "Fiş no 0013 · market alışverişi, gıda ve temizlik",
      "date": "2026-08-26",
      "totalAmount": 481.90,
      "vatRate": 20,
      "hasWarning": false
    }
  ]
}
```

| alan | tip | açıklama |
|---|---|---|
| `index` | number | Belge numarası (1'den başlar) |
| `part` | number | Belgenin kaçıncı KDV parçası (1'den başlar) |
| `expenseCode` | string | Katalogdaki kod — **asla `null` gelmez**, bkz. Durum B |
| `expenseDescription` | string | **Masraf KODUNUN** açıklaması, ya da kod atanamadıysa sebebi |
| `receiptDescription` | string \| null | **FİŞİN KENDİSİNİ** anlatır: numarası (okunabildiyse) ve ne gideri olduğu. Okunamazsa `null`; kaydın geri kalanı bundan etkilenmez |
| `date` | string \| null | `YYYY-AA-GG`. Okunamazsa `null` |
| `totalAmount` | number | O parçanın KDV **dahil** tutarı. Bir belgenin parçaları toplanınca belgenin genel toplamını verir |
| `vatRate` | number \| null | KDV yüzdesi — katalogdaki oranlar: 0, 1, 8, 10, 20. **Kod atanamadığında daima `null`** |
| `hasWarning` | boolean | Uyarı bayrağı; sebep `expenseDescription`'da |

> `expenseDescription` ile `receiptDescription`'ı karıştırmayın: ilki masraf
> **kodunu**, ikincisi **belgeyi** anlatır.

### Durum B — Kod atanamadı (yine HTTP 200) 🔴

```json
{
  "index": 2,
  "part": 1,
  "expenseCode": "Uyarı",
  "expenseDescription": "Belge KDV oranlarına bölünemedi: parçaların toplamı 6609.66 TL olmalıyken 5873.56 TL çıktı. Bir kalem atlanmış veya iki kez sayılmış olabilir",
  "receiptDescription": "Fiş no 0002 · eczane, ilaç",
  "date": "2026-08-06",
  "totalAmount": 6609.66,
  "vatRate": null,
  "hasWarning": true
}
```

> ### BU EN KRİTİK MADDE
>
> `expenseCode` **hiçbir zaman `null` gelmez.** Kod atanamadığında `"Uyarı"`
> sabit metni döner ve sebep `expenseDescription`'a yazılır.
>
> ```
> if (expenseCode == "Uyarı") {
>     // kod atanamadı — muhasebeye YAZMA, insan incelemesine gönder
>     // sebep: expenseDescription
> }
> ```
>
> Bu kontrol yapılmazsa `"Uyarı"` metni gerçek bir masraf kodu sanılıp
> muhasebeye kaydedilir.
>
> **Sıklık: ölçülen 15 belgenin 4'ü.** Yani istisna değil, olağan bir sonuç.
> **Tutar ve tarih bu durumda da doğru gelir**, yalnızca kod yoktur.

Olası sebep metinleri:

| sebep | ne demek | ne yapılmalı |
|---|---|---|
| Belge KDV oranlarına bölünemedi: parçaların toplamı… | Kalem toplamı belgenin toplamını tutturmuyor; bir satır atlanmış olabilir | Fişe bakılmalı, elle kodlanmalı |
| Belge KDV oranlarına bölünemedi: %N parçasının KDV'si oranına uymuyor… | Model okuyamadığı dilimi geriye hesaplamış olabilir; kırılıma güvenilmiyor | Fişe bakılmalı |
| Fişte birden fazla KDV oranı var, tek masraf koduna bağlanamadı | Karma KDV ama kırılım üretilemedi | Elle bölünmeli |
| Fişteki %N KDV oranı masraf listesinde yok | Genellikle %18 (2023 öncesi fiş) | **Muhasebe kataloğu eksik** — koda bakmakla çözülmez |
| Bu kategori ve %N KDV oranı için masraf listesinde kod yok | Katalogda o kombinasyon yok | **Muhasebe kataloğu eksik** |
| KDV oranı okunamadı | POS slipi/adisyon, KDV yazmıyor | Elle oran girilmeli |
| KDV tutarı orana uymuyor… | Aritmetik tutmuyor, orana güvenilmiyor | Fişe bakılmalı |

Son iki katalog satırı önemli: bunlar **modelin hatası değil**, şirket
kataloğunda o satırın bulunmamasıdır. Muhasebeye yönlendirilmeli.

### Üst düzey `warnings`

Belge bazında değil **fotoğraf bazında** uyarılar. Üç durumda dolar:

- model kendi saydığı belge sayısıyla döndürdüğü listeyi tutturamazsa
- bir belge hiç işlenemezse (yerine `"Uyarı"` yer tutucusu konur, **kayıt
  sayısı korunur**)
- fotoğraf parçalara bölünmüşken model beklenenden fazla belge döndürürse
  (bir fişin iki yarısı iki kayıt olmuş olabilir)

Boş olsa bile alan her zaman vardır. **Doluysa insan incelemesine gitmeli.**

### Durum C — Hata (4xx / 5xx)

```json
{"error": {"code": "IMAGE_TANINMADI", "message": "HEIC desteklenmiyor, JPEG'e çevirin."}}
```

| HTTP | `code` | sebep | **tekrar denenmeli mi?** |
|---|---|---|---|
| 400 | `IMAGE_YOK` | `image` alanı boş/eksik | ❌ hayır |
| 400 | `IMAGE_BOZUK` | base64 çözülemedi | ❌ hayır |
| 400 | `IMAGE_BOS` | base64 çözüldü ama içerik boş | ❌ hayır |
| 400 | `EXPENSETYPE_GECERSIZ` | `p`/`y` değil | ❌ hayır |
| 400 | `GOVDE_BOZUK` | gövde geçerli JSON değil | ❌ hayır |
| 413 | `IMAGE_BUYUK` | 15 MB üstü görsel / 40 MB üstü gövde | ❌ hayır — küçültüp gönderin |
| 415 | `IMAGE_TANINMADI` | görsel değil, ya da HEIC/BMP | ❌ hayır — biçim çevirin |
| **502** | `MODEL_HATASI` | OpenAI erişilemedi / kota / görseli reddetti | ✅ **evet**, geri çekilerek |
| **503** | `MESGUL` | eşzamanlılık sınırı doldu | ✅ **evet**, `Retry-After` kadar bekleyip |
| **503** | `KATALOG_YOK` | `Masraf Listesi.xlsx` okunamadı | ⚠️ sunucu sorunu — bildirin |
| 500 | `BEKLENMEYEN_HATA` | beklenmedik | ⚠️ bir kez, sonra günlüğe |

**Kural:** 4xx = istek hatalı, düzeltmeden tekrar göndermeyin. 5xx = geçici,
tekrar denenebilir.

---

## 4. Çağıran tarafta uygulanacak kurallar

### 4.1 Zaman aşımı

**Canlı sunucuda** (`YRGCWEBSRV1:8001`), çağıran başka bir makineden,
gerçek fiş fotoğraflarıyla ölçüldü:

| fotoğraf | gönderilen görsel | ölçülen | ortalama |
|---|---|---|---|
| 2 fişli, 4,0 MB | 3 | 12,3 · 13,8 · 15,7 sn | **13,9 sn** |
| 3 fişli, 4,1 MB | 7 | 21,0 sn | **21,0 sn** |
| | | **Önerilen timeout** | **60 saniye** |

#### Süreyi ne belirliyor

**MB değil, fotoğraftaki fiş sayısı.** Yukarıdaki iki fotoğraf neredeyse aynı
boyutta (4,0 ve 4,1 MB) ama süreleri 1,5 kat farklı. Sebebi şu: servis
fotoğrafı fiş fiş kesip **her parçayı ayrı görsel olarak** tek bir istekte
gönderiyor. İkincisi 7 görsele bölündü, birincisi 3'e.

Sürenin neredeyse tamamı OpenAI çağrısıdır. Ölçüldü: görselleri hazırlayıp
kesme işi sunucuda **~1,3 saniye**, yani toplamın onda birinden azı. Sunucunun
işlemcisi kalan sürede boşta bekler — daha güçlü donanım bu süreyi kısaltmaz.

#### ⚠️ Aynı istek her seferinde aynı sürmez

Yukarıdaki `12,3 · 13,8 · 15,7` üç ölçüm **aynı fotoğrafın** arka arkaya
gönderilmiş hâli. Aradaki **3,4 saniyelik** fark OpenAI'ın kendi
değişkenliğidir; bizim tarafımızda değişen bir şey yok.

Bunun çağıran taraf için iki sonucu var:

1. **Tek ölçüme bakıp timeout ayarlamayın.** "Bende 12 saniye sürüyordu"
   diyip 15 sn'ye çekerseniz, aynı fiş bir sonraki sefer zaman aşımına düşer.
2. **60 sn'den kısa ayarlamayın.** En yavaş ölçüm 21 sn ve bunlar 2–3 fişli
   fotoğraflar; daha kalabalık bir fotoğraf daha uzun sürer.

> Zaman aşımı **sizin tarafınızda** kopsa bile istek sunucuda işlenmeye devam
> eder ve ücreti tahakkuk eder. Kopan bir isteği yeniden göndermek aynı fişi
> iki kez işletir — bkz. §4.3.

### 4.2 Eşzamanlılık

Servis aynı anda **8 fotoğraf** işler. Aşılırsa istek kuyrukta bekletilmez,
hemen `503` + `Retry-After: 5` alır.

- Aynı anda **en fazla 8** açık istek tutun
- `503` gelirse `Retry-After` kadar bekleyip tekrar deneyin
- 100 fişi birden göndermeyin; sıraya alın

### 4.3 Yeniden deneme ve mükerrer işlem ⚠️

**Servis tarafında mükerrer koruması yok.** Aynı fişi iki kez gönderirseniz iki
kez işlenir: iki kez ücret ödenir ve muhasebede çift kayıt riski doğar.

1. Yalnızca **502 / 503 / zaman aşımı** durumunda tekrar deneyin
2. Üstel geri çekilme: 2 sn → 5 sn → 15 sn, en fazla 3 deneme
3. **Zaman aşımında dikkat:** istek sunucuya ulaşmış ve işlenmiş olabilir.
   Mükerrer kontrolü çağıran sistemde yapılmalı

### 4.4 Karakter kodlaması

Yanıt **UTF-8**'dir ve Türkçe karakter içerir (`Uyarı`, `Sağlık`, `Diğer
Giderler`). `\u` kaçışı yapılmaz.

.NET / Java tarafında okuma kodlamasını **açıkça UTF-8** verin; Windows
varsayılanı cp1254 olabilir ve metni bozar.

### 4.5 Tutar ve oran tipi

- `totalAmount` bir JSON sayısıdır (`856.16`). Muhasebede **`decimal`** tipine
  alın; `double` üzerinde toplama kuruş kaymasına yol açar.
- `vatRate` tam sayıdır (0, 1, 8, 10, 20) ve **`null` gelebilir** — zorunlu alan
  sayan bir ayrıştırıcı, kod atanamayan her kayıtta hata verir.
- `date` ve `receiptDescription` de **`null` gelebilir**.

### 4.6 Kayıtları yazarken

```
for (kayit in yanit.receipts) {
    if (kayit.expenseCode == "Uyarı") { incelemeyeGonder(kayit); continue; }
    muhasebeyeYaz(anahtar: (kayit.index, kayit.part), ...);
}
if (yanit.warnings.length > 0) incelemeyeGonder(yanit.warnings);
```

Bir belgenin parçalarını **toplamayın**; her biri kendi masraf koduyla ayrı
satırdır. Belgenin genel toplamı gerekiyorsa aynı `index`'li kayıtların
`totalAmount` alanlarını toplayın.

---

## 5. Kod örnekleri

### C# / .NET

```csharp
var b64 = Convert.ToBase64String(File.ReadAllBytes(gorselYolu));
var govde = JsonSerializer.Serialize(new { image = b64, expenseType = "p" });

using var http = new HttpClient { Timeout = TimeSpan.FromSeconds(60) };

var yanit = await http.PostAsync(
    $"{servisAdresi}/fis",
    new StringContent(govde, Encoding.UTF8, "application/json"));

var json = await yanit.Content.ReadAsStringAsync();

if (yanit.IsSuccessStatusCode)
{
    var sonuc = JsonSerializer.Deserialize<FisYaniti>(json);
    foreach (var k in sonuc.receipts)
    {
        if (k.expenseCode == "Uyarı") IncelemeyeGonder(k);
        else MuhasebeyeKaydet(k);          // anahtar: (k.index, k.part)
    }
    if (sonuc.warnings.Length > 0) IncelemeyeGonder(sonuc.warnings);
}
else if ((int)yanit.StatusCode >= 500) TekrarDene();   // 502/503 geçici
else HataKaydet(json);                                  // 4xx — düzeltmeden gönderme
```

### Python

```python
import base64, json, urllib.request

with open("fis.jpg", "rb") as f:
    b64 = base64.b64encode(f.read()).decode()

istek = urllib.request.Request(
    f"{servis_adresi}/fis",
    data=json.dumps({"image": b64, "expenseType": "p"}).encode(),
    headers={"Content-Type": "application/json"})

with urllib.request.urlopen(istek, timeout=60) as y:
    sonuc = json.loads(y.read())

for k in sonuc["receipts"]:
    if k["expenseCode"] == "Uyarı":
        incelemeye_gonder(k)
    else:
        muhasebeye_yaz(k)          # anahtar: (k["index"], k["part"])
for u in sonuc["warnings"]:
    incelemeye_gonder(u)
```

### PowerShell (elle test için)

```powershell
$b = [Convert]::ToBase64String([IO.File]::ReadAllBytes("C:\tam\yol\fis.jpg"))
Invoke-RestMethod -Uri "$servis/fis" -Method Post -TimeoutSec 60 `
    -ContentType "application/json" `
    -Body (@{image=$b; expenseType="p"} | ConvertTo-Json)
```

> `[IO.File]::ReadAllBytes` bir .NET çağrısıdır, `cd`'yi takmaz — **tam yol**
> verin.

### curl

Base64 gövde komut satırına sığmaz; dosyadan gönderin:

```bash
curl -s -X POST "$servis/fis" \
     -H "Content-Type: application/json" \
     --data-binary "@istek.json"
```

---

## 6. Sağlık kontrolü

```http
GET http://YRGCWEBSRV1:8001/saglik
```

Bu da HTTP gösterimi. Çalıştırılabilir hâlleri:

| nerede | ne yapılır |
|---|---|
| **Tarayıcı** | `http://YRGCWEBSRV1:8001/saglik` adresini adres çubuğuna yapıştırın — GET isteği olduğu için başka bir şey gerekmez |
| **PowerShell** | `Invoke-RestMethod http://YRGCWEBSRV1:8001/saglik` |
| **curl** | `curl http://YRGCWEBSRV1:8001/saglik` |
| **Postman** | Method `GET`, adresi URL kutusuna yapıştırın, Send. Gövde ve başlık gerekmez |

```json
{"status":"ok","catalogRows":151,"catalogIssues":2,
 "model":"gpt-4o","concurrencyLimit":8}
```

Yük dengeleyici ve izleme için. Katalog okunamıyorsa `503` + `status: "error"`
döner. Bu uç **ücretsizdir**, OpenAI'a istek gitmez.

---

## 7. Kabul kontrol listesi

Canlıya almadan önce çağıran sistemde doğrulanmalı:

- [ ] `receipts` bir **liste** olarak işleniyor; tek kayıt varsayılmıyor
- [ ] Kayıt anahtarı `index` + `part`; `index` tek başına benzersiz sayılmıyor
- [ ] `expenseCode == "Uyarı"` ayrı ele alınıyor, muhasebeye yazılmıyor
- [ ] `expenseDescription` içindeki sebep incelemeye taşınıyor
- [ ] Üst düzey `warnings` boş değilse incelemeye gidiyor
- [ ] `recordCount` ile `receiptCount`'un farklı olabileceği ele alınmış
- [ ] Timeout 60 saniye
- [ ] 4xx'te tekrar denenmiyor; 502/503'te geri çekilerek deneniyor
- [ ] `503` yanıtındaki `Retry-After` başlığına uyuluyor
- [ ] Aynı anda en fazla 8 açık istek
- [ ] Mükerrer gönderim çağıran tarafta engelleniyor
- [ ] Yanıt UTF-8 okunuyor, Türkçe karakterler bozulmuyor
- [ ] `totalAmount` decimal tipine alınıyor
- [ ] `vatRate`, `date`, `receiptDescription` null gelebiliyor
- [ ] HEIC ve BMP görseller JPEG'e çevriliyor
- [ ] 15 MB üstü görseller küçültülüyor
- [ ] Servis adresi yapılandırmadan okunuyor
- [ ] **Adres 8001'e bakıyor, 8000'e değil** — `/saglik` `model` alanı
      `gpt-4o` dönüyor (`openai_uyumlu:gpt-4o` dönüyorsa yanlış servis)
