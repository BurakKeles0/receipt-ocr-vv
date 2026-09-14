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

```
POST http://<sunucu>:<port>/fis
Content-Type: application/json; charset=utf-8
```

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
| Biçim | JPEG, PNG, WEBP, BMP, GIF |
| **Desteklenmeyen** | **HEIC** (iPhone varsayılanı) — çağıran taraf JPEG'e çevirmeli |
| Boyut | Çözülmüş hâli en fazla **15 MB**; istek gövdesi en fazla **40 MB** |
| Çözünürlük | Alt sınır yok. **Küçültmeyin** — servis fotoğrafı tam çözünürlükte kullanıyor, EXIF dönüşünü düzeltip fişin dışını kendisi kırpıyor. Çağıran tarafta ön işleme gerekmiyor. |

> Base64, veriyi ~%33 büyütür: 4 MB'lık bir fotoğraf ~6 MB'lık gövde eder.

### Kimlik doğrulama

Sunucu `--parola` ile başlatıldıysa **HTTP Basic** gerekir (kullanıcı adı boş
bırakılabilir, yalnızca parola alanı doldurulur) ve `/saglik` dahil bütün uçlar
korunur. Parolasız başlatıldıysa başlık göndermeye gerek yoktur.

**Adresi ve parolayı koda gömmeyin, yapılandırmadan okuyun.**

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
| 415 | `IMAGE_TANINMADI` | görsel değil ya da HEIC | ❌ hayır — biçim çevirin |
| **502** | `MODEL_HATASI` | OpenAI erişilemedi / kota / görseli reddetti | ✅ **evet**, geri çekilerek |
| **503** | `MESGUL` | eşzamanlılık sınırı doldu | ✅ **evet**, `Retry-After` kadar bekleyip |
| **503** | `KATALOG_YOK` | `Masraf Listesi.xlsx` okunamadı | ⚠️ sunucu sorunu — bildirin |
| 500 | `BEKLENMEYEN_HATA` | beklenmedik | ⚠️ bir kez, sonra günlüğe |

**Kural:** 4xx = istek hatalı, düzeltmeden tekrar göndermeyin. 5xx = geçici,
tekrar denenebilir.

---

## 4. Çağıran tarafta uygulanacak kurallar

### 4.1 Zaman aşımı

| | |
|---|---|
| Tek fişli fotoğraf | **6 – 9 sn** |
| Çok fişli fotoğraf | **7 – 13 sn** |
| **Önerilen timeout** | **60 saniye** |

Süreyi fotoğraftaki fiş sayısı belirliyor: her fiş ayrı bir görsel olarak
gidiyor. 60 sn geniş bir pay; daha kısa ayarlamayın.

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

```
GET /saglik
```

```json
{"status":"ok","catalogRows":151,"catalogIssues":2,
 "model":"gpt-4o","concurrencyLimit":8}
```

Yük dengeleyici ve izleme için. Katalog okunamıyorsa `503` + `status: "error"`
döner. Bu uç **ücretsizdir**, OpenAI'a istek gitmez.

Sunucu `--parola` ile başlatıldıysa bu uç da Basic ister.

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
- [ ] HEIC görseller JPEG'e çevriliyor
- [ ] 15 MB üstü görseller küçültülüyor
- [ ] Servis adresi ve parolası yapılandırmadan okunuyor

---

## 8. Bilinmesi gereken sınırlar

Hepsi ölçülmüştür; ayrıntısı `KARARLAR.md`'de.

| sınır | çağıran sistemi nasıl etkiler |
|---|---|
| **Belgelerin bir kısmında kod atanamıyor** | Son ölçümde 15 belgenin 11'i kodlandı, 4'ü "Uyarı". **İnceleme kuyruğu tasarlanmalı**; bu akış yoksa fişler kaybolur |
| **`totalAmount` en güvenilir alan** | 14 fotoğraflık turda 36 belgenin **36'sının** toplamı doğru okundu, uydurma belge çıkmadı |
| **Karma KDV kırılımı en kırılgan yer** | Kod atanamayan kayıtların çoğu buradan geliyor. Aritmetik üç kapı yanlış kırılımı **koda dönüştürmeden** durduruyor: yanlış kod üretmek yerine "Uyarı" veriliyor |
| **Katalog eksikleri kodla çözülmez** | `%18` katalogda hiç yok; `%1` 22 kategoriden yalnızca 7'sinde var. "listede yok" / "katalogda yok" sebepleri muhasebeye gider |
| **`date` güvenilir değil** | Doğrulayacak aritmetik yok. Tarihe dayalı iş kuralı varsa insan kontrolü gerekir |
| **Aynı fotoğraf her zaman aynı sonucu vermiyor** | Model çıktısı koşudan koşuya değişebiliyor; 15 belgelik ölçümde iki koşu arasında ±2 belge fark görüldü |
| **Üst üste binen / birbirine değen fişler** | Aynı parçada kalır, düşük çözünürlükte okunur. En güvenilir yol fişleri **ayrı ayrı** ya da aralarında boşluk bırakarak çekmektir |
| **Yan yatık fişler** | Toplamları doğru okunuyor ama kırılımları belirgin şekilde bozuluyor. Fişleri yazı dik okunacak şekilde dizin |
| **Fiş modunda tek seferde bir fotoğraf** | İçinde birden çok fiş olabilir, ama bir istekte bir fotoğraf |
| **Denetim izi yok** | Servis hiçbir şey saklamıyor; kayıt gerekiyorsa çağıran sistem tutmalı |
| **Mükerrer koruması yok** | Aynı fiş iki kez gönderilirse iki kez işlenir |

---

## 9. Sunucu tarafı gereksinimler

Bu bölüm çağıran sistemi ilgilendirmez; servisi kuran içindir.

| | |
|---|---|
| Python | 3.13; **zorunlu bağımlılık yok** |
| İsteğe bağlı | `pillow` — EXIF düzeltme, kırpma ve fiş fiş bölme için. **Kurulması önerilir**; yoksa bu adımlar atlanır ve çok fişli fotoğraflarda doğruluk belirgin düşer |
| Gerekli dosyalar | `data/Masraf Listesi.xlsx` (masraf kataloğu), `.env` içinde `OPENAI_API_KEY` |
| Çalıştırma | `python arayuz.py --ag --parola <gizli>` — `--ag` olmadan yalnızca `127.0.0.1` dinler |
| Giden bağlantı | `api.openai.com:443` (HTTPS) |

> **TLS uyarısı:** servis düz **HTTP** konuşur. Fiş görselleri ve masraf verisi
> ağ üzerinde şifresiz taşınır. Parola da HTTP Basic olduğu için base64'tür,
> gizli değildir. Kurum içi ağ dışında kullanılacaksa önüne TLS sonlandıran bir
> ters vekil (nginx/IIS) konmalıdır.
