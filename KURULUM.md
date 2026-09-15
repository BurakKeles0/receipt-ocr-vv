# Windows Server Kurulum Kılavuzu

Fiş okuma servisini bir sunucuya kurmak için. Kurulan şey **`servis.py`**:
arayüzsüz, JSON giren JSON çıkan bir HTTP servisi. HTML, tarayıcı ve web
arayüzü **sunucuya hiç gitmez**.

Servis katmanı **arayüzlerden** kurulur; PowerShell yalnızca dosya kopyalama ve
paket kurma için kullanılır ve **hiçbir mevcut servise dokunmaz**.

> Çağıran sisteme verilecek sözleşme ayrı bir belgede: **[SERVIS.md](SERVIS.md)**

---

## ⚠️ Önce bilinmesi gereken

Serviste **kimlik doğrulama yok** (kullanıcı kararı). Porta erişebilen herkes
fiş okutabilir, sunucunun OpenAI anahtarıyla istek atabilir ve okunan fişleri
görebilir.

**Tek koruma güvenlik duvarı kuralıdır ve kaynak IP ile kısıtlanmalıdır.**
Bölüm 6 bunu anlatıyor; atlanırsa kurulum eksiktir.

Trafik ayrıca **şifresiz**tir (düz HTTP). Kurum içi ağ dışına açılacaksa önüne
TLS sonlandıran bir ters vekil konmalıdır.

---

## 0. BT'den önceden istenecekler

Kurulum gününde beklemeye düşmemek için önden açılmalı:

| # | istek | neden |
|---|---|---|
| 1 | Sunucudan **`api.openai.com:443`** çıkış izni | Servis her fiş için OpenAI'a bağlanıyor. Çıkış filtresi varsa servis hiç çalışmaz. |
| 2 | Çağıran sistemden sunucuya **gelen** izni, **kaynak IP kısıtlı** | Kimlik doğrulama yok; tek koruma bu. Çağıran makinelerin IP'lerini önden isteyin. |
| 3 | DNS adı (ör. `fis-servisi.sirket.local`) | IP değişirse çağıran sistem kırılmasın. |
| 4 | Servis hesabı (ör. `SVC_FisServisi`) | Servisi LocalSystem yerine kısıtlı bir hesapla çalıştırmak için. İsteğe bağlı. |

Ayrıca elinizde olmalı: **OpenAI API anahtarı** ve **`Masraf Listesi.xlsx`**.

### ⚠️ Eski OCR servisiyle çakışma

Şirkette **zaten çalışan bir fiş servisi var**: OCR projesi, `YRGCWEBSRV1`
(172.16.1.50) üzerinde **port 8000**, Windows servisi `FisServisi`, güvenlik
duvarı kuralı `Fis Servisi 8000 - kurumsal ag`, ucu da `POST /fis`.

Çakışma yalnızca portta değil — **ikisinin de ucu `POST /fis`** ve ikisi de
"fiş servisi" diye anılıyor. Ayırt edilmezse çağıran sistem yanlışlıkla eskisine
bağlanır ve **farklı biçimde cevap alır**: OCR tek kayıt döndürüyor, bu servis
kayıt LİSTESİ döndürüyor (bkz. SERVIS.md §3). Hata vermez, sessizce yanlış
ayrıştırılır.

Aynı sunucuya kuracaksanız üçünü de farklılaştırın:

| | eski (OCR) | yeni |
|---|---|---|
| Port | 8000 | **8001** (varsayılan; doluysa 5.1'de bulduğunuz boş port) |
| Windows servisi | `FisServisi` | `FisOkumaV2` |
| Güvenlik duvarı kuralı | `Fis Servisi 8000 - kurumsal ag` | `Fis Okuma V2 8001 - <cagiran>` |

Ayrı sunucuya kuracaksanız port çakışmaz, ama **ad ve uç benzerliği durur**:
çağıran sisteme verilen adresin hangisi olduğu net olmalı.

> İki servisi birlikte mi çalıştıracaksınız, yoksa yenisi eskisinin yerini mi
> alacak? Bu bir kurulum kararı değil; önce netleştirin. İkisi birden açık
> kalırsa aynı fiş iki farklı sistemde iki farklı masraf kaydı üretebilir.

---

## 1. Python kurulumu

[python.org](https://www.python.org/downloads/windows/) → **Python 3.13**,
"Windows installer (64-bit)". Kurulum sihirbazında:

- ☑ **Add python.exe to PATH**
- "Install Now" yeterli

Doğrulama (normal, yönetici olmayan PowerShell):

```powershell
python --version
```

---

## 2. Klasör ve kod

Önerilen konum: **`C:\Services\fis-okuma`**

Kodu bu klasöre kopyalayın (git clone ya da zip açma — ikisi de olur). Klasörde
şunlar bulunmalı:

```
C:\Services\fis-okuma\
├── servis.py          ← servis bunu çalıştırıyor
├── fis_oku.py
├── gpt_gorsel.py
├── masraf.py  ayarlar.py  katalog.py  metin.py
├── fis_sistem_istemi.txt
├── fis_kullanici_istemi.txt
└── data\
    └── Masraf Listesi.xlsx     ← masraf kataloğu
```

`arayuz.py` ve `arayuz.html` **sunucuya kopyalanmaz**: onlar tarayıcıda elle
deneme aracıdır, üretimde işleri yoktur. Kopyalanırlarsa da çalışmazlar —
servis onları hiç açmıyor.

---

## 3. Bağımlılıklar

**Zorunlu bağımlılık yok.** Araç yalnızca standart kütüphaneyi kullanıyor
(xlsx okuma dahil). Tek isteğe bağlı paket **Pillow**'dur ve EXIF düzeltme,
arka plan kırpma ve fotoğrafı fiş fiş bölme için kullanılır.

> **Pillow'u kurun.** Kurulmazsa araç çalışır ama çok fişli fotoğraflarda
> doğruluk belirgin şekilde düşer: bölme, kırpma ve EXIF düzeltmesi atlanır.

```powershell
cd C:\Services\fis-okuma
python -m pip install pillow
```

Doğrulama:

```powershell
python -c "import PIL; print(PIL.__version__)"
```

---

## 4. API anahtarı — `.env` dosyası

Servis anahtarı, kodun yanındaki **`.env`** dosyasından okuyor. Dosya
`servis.py` ile **aynı klasörde** olmalı:
`C:\Services\fis-okuma\.env`

İçeriği tek satır:

```
OPENAI_API_KEY=sk-...
```

> ### ⚠️ Windows tuzağı: `.env.txt`
>
> Not Defteri varsayılan olarak `.txt` ekler ve dosya `.env.txt` olur. Servis
> `.env` arar, bulamaz ve anahtarsız başlar. Aşağıdaki adımlarda bunu önleyen
> kısım **kalın** yazıldı.

### Yöntem 1 — Not Defteri (önerilen)

1. Başlat → **Not Defteri**
2. Tek satır yazın: `OPENAI_API_KEY=sk-...`
3. **Dosya → Farklı Kaydet**
4. Konum: `C:\Services\fis-okuma`
5. **Kayıt türü: `Tüm Dosyalar (*.*)`** ← bu seçilmezse `.env.txt` olur
6. Dosya adı: `.env`
7. Kodlama: `UTF-8`
8. **Kaydet**

### Yöntem 2 — Dosya Gezgini'nde yeniden adlandırma

Not Defteri'nde "Tüm Dosyalar" seçeneği bulunamazsa:

1. `C:\Services\fis-okuma` klasöründe boş bir yere sağ tık → **Yeni** →
   **Metin Belgesi**
2. Adını **`.env.`** yapın — **sondaki noktayla birlikte**. Windows sondaki
   noktayı atar ve dosya `.env` olur. (Nokta konmazsa Windows "dosya adı
   yazmalısınız" der.)
3. Dosyayı Not Defteri ile açıp anahtar satırını yazın ve kaydedin

### Dosyanın gerçekten `.env` olduğunu doğrulayın

Dosya Gezgini → **Görünüm** → **Göster** → ☑ **Dosya adı uzantıları**.
Dosya `.env` görünmeli, `.env.txt` değil.

Komutla bakmak isterseniz (anahtarı ekrana basmaz):

```powershell
Get-ChildItem C:\Services\fis-okuma -Force -Filter ".env*" | Select-Object Name, Length
```

Yalnızca `.env` listelenmeli. `.env.txt` görünüyorsa uzantıyı silin.

### Biçim konusunda esnek

Ölçüldü — şunların hepsi çalışıyor, endişelenmeyin:

| | |
|---|---|
| Not Defteri'nin eklediği **BOM** | sorun değil |
| **CRLF** satır sonu | sorun değil |
| `OPENAI_API_KEY="sk-..."` (tırnaklı) | tırnaklar atılıyor |
| `OPENAI_API_KEY = sk-...` (boşluklu) | boşluklar atılıyor |
| `#` ile başlayan yorum satırları, boş satırlar | atlanıyor |

İsterseniz katalog yolunu da buradan verebilirsiniz:

```
MASRAF_KATALOGU=C:\Services\fis-okuma\data\Masraf Listesi.xlsx
```

`.env` `.gitignore`'dadır, depoya girmez.

> ### Ortam değişkeni `.env`'i EZER
>
> `OPENAI_API_KEY` işletim sisteminde ya da NSSM'in **Environment** sekmesinde
> tanımlıysa, `.env` içindeki değer **kullanılmaz**. İki yerde birden
> tanımlamayın; birini seçin. Anahtarı değiştirdiğinizde eskisi hâlâ
> kullanılıyorsa ilk bakılacak yer burasıdır.

Doğrulama 5. adımda: servis anahtarsız başlarsa açık bir hata veriyor
(`HATA: API anahtarı bulunamadı`).

---

## 5. Servis sarmalayıcısından ÖNCE elle çalıştırın

**Bu adımı atlamayın.** Servis katmanına geçmeden önce her şeyin çalıştığını
görmek, sorun çıktığında hangi katmanda olduğunu belli eder. (OCR kurulumunda
en çok işe yarayan adım buydu.)

### 5.1 Önce portun boş olduğunu doğrulayın

Servis meşgul portta başka porta kaymaz, açık hatayla durur — ama hangi
uygulamanın orada olduğunu önceden bilmek daha iyi:

```powershell
$port = 8001
$d = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue
if ($d) {
  "PORT $port MESGUL:"
  $d | Select-Object LocalAddress, OwningProcess,
      @{n='Surec'; e={ (Get-Process -Id $_.OwningProcess -ErrorAction SilentlyContinue).ProcessName }}
} else { "PORT $port BOS - kullanilabilir." }
```

Eski sistemlerde `Get-NetTCPConnection` yoksa:

```powershell
netstat -ano | findstr ":8001"
```

**Port meşgulse oradaki uygulamayı DURDURMAYIN.** Başka bir port seçmek her
zaman daha güvenli; hangi servisin neye bağımlı olduğunu bilemezsiniz. Boş bir
port bulmak için:

```powershell
$dolu = (Get-NetTCPConnection -State Listen).LocalPort | Sort-Object -Unique
8001..8100 | Where-Object { $_ -notin $dolu } | Select-Object -First 5
```

Seçtiğiniz portu **not edin**: aynı numara 6. adımda (NSSM Arguments),
7. adımda (güvenlik duvarı kuralı) ve çağıran sisteme verilecek adreste
kullanılacak.

> Aynı sunucuda eski OCR servisi varsa **8000 zaten dolu** olacaktır (bkz.
> 0. bölümdeki çakışma uyarısı). Bu belgedeki `8001` örnekleri yerine
> seçtiğiniz portu kullanın.

> **Boş görünüyor ama bağlanamıyorsa:** Windows'ta `http.sys` bir portu
> *rezerve* etmiş olabilir (IIS ya da WinRM); o zaman `netstat` boş gösterir
> ama bağlanma başarısız olur. Kontrol:
>
> ```powershell
> netsh http show urlacl | Select-String ":8001"
> ```
>
> Bir satır dönerse o portu bırakın, başka bir port seçin.

### 5.2 Servisi elle başlatın

```powershell
cd C:\Services\fis-okuma
python servis.py --host 0.0.0.0 --port 8001
```

### 5.3 Sağlık ucunu kontrol edin

Başka bir pencerede:

```powershell
Invoke-RestMethod http://127.0.0.1:8001/saglik
```

Beklenen:

```
status catalogRows catalogIssues model  concurrencyLimit
------ ----------- ------------- -----  ----------------
ok             151             2 gpt-4o                8
```

`catalogRows` sıfır ya da hata dönüyorsa katalog yolu yanlıştır — servise
geçmeden düzeltin.

### 5.4 Gerçek bir fişle deneyin

(`test.jpg` sunucuda bir yerde olsun)

```powershell
$b = [Convert]::ToBase64String([IO.File]::ReadAllBytes("C:\gecici\test.jpg"))
Invoke-RestMethod -Uri "http://127.0.0.1:8001/fis" -Method Post -TimeoutSec 60 `
    -ContentType "application/json" `
    -Body (@{image=$b; expenseType="p"} | ConvertTo-Json)
```

`receiptCount` ve `receipts` dolu geliyorsa boru hattı çalışıyor demektir.
Pencereyi **Ctrl+C** ile kapatın.

> `--host 0.0.0.0` olmadan servis yalnızca `127.0.0.1` dinler ve başka
> makineden erişilemez. Port meşgulse servis **başka porta kaymaz**, açık bir
> hatayla durur: kaysaydı çağıran sistem 8001'e yapılandırılmışken servis
> sessizce 8001'e geçer, entegrasyon kırılır ve kimse fark etmezdi.

---

## 6. Windows Service olarak kaydetme — GUI ile

**Bu adım atlanırsa sunucu ilk yeniden başlatmada servis ölür ve entegrasyon
sessizce çalışmaz olur.** Kurulumun en kritik adımı budur.

`python.exe` doğrudan Windows servisi olamaz; bir sarmalayıcı gerekir.

### Seçenek A — NSSM (önerilen)

[nssm.cc](https://nssm.cc/download) → indirip `nssm.exe`'yi
`C:\Services\nssm.exe` konumuna koyun (64-bit sürüm: `win64\nssm.exe`).

**Yönetici** olarak bir komut istemi açın ve tek satır yazın — bu komut bir
**pencere açar**, gerisi arayüzden:

```
C:\Services\nssm.exe install FisOkumaServisi
```

> Bu komut yalnızca yeni servisi oluşturur. **Mevcut hiçbir servise
> dokunmaz**, hiçbirini durdurmaz.

Açılan pencerede:

**Application sekmesi**

| alan | değer |
|---|---|
| Path | `C:\Users\...\python.exe` — hangi python olduğunu `where python` ile bulun |
| Startup directory | `C:\Services\fis-okuma` |
| Arguments | `servis.py --host 0.0.0.0 --port 8001` |

**Details sekmesi**

| alan | değer |
|---|---|
| Display name | `Fiş Okuma Servisi` |
| Description | `Fiş fotoğrafından masraf kodu üretir` |
| Startup type | `Automatic` |

**I/O sekmesi** (isteğe bağlı ama önerilir)

| alan | değer |
|---|---|
| Output (stdout) | `C:\Services\fis-okuma\log\servis.log` |
| Error (stderr) | `C:\Services\fis-okuma\log\hata.log` |

`log` klasörünü önceden oluşturun.

> ### ⚠️ Bu dosyalarda ne var, ne yok
>
> Servis **istek başına günlük yazmıyor** (bilerek alınmış karar). Dolayısıyla:
>
> | | |
> |---|---|
> | `servis.log` | yalnızca **açılış yazısı** — model, eşzamanlılık sınırı, uyarı. Servis ayakta mı, hangi ayarlarla açıldı: bunu söyler. |
> | `hata.log` | yalnızca servisin **çöktüğü** durumlar (Python hata izi). Başlangıçta `.env` bulunamaması gibi. |
>
> **Tek tek isteklerin izi tutulmuyor.** "Şu fiş neden 502 aldı", "bu masraf
> kodu hangi çağrıdan çıktı" sorularının sunucuda cevabı yok; yanıttaki
> `X-Request-ID` başlığı da boş gelir. Kayıt gerekiyorsa **çağıran sistem
> tutmalı**: gönderdiği görseli, aldığı JSON'u ve zamanı.
>
> (Referans: OCR servisi bunu yapıyor — `[9b92e0b4e82b] [fis] OK kod=... 3270ms`.
> Bu serviste bilinçli olarak yok; gerekirse sonradan eklenebilir.)

**Exit actions sekmesi**

- Restart: `Restart application` — çökerse kendini toparlasın
- Delay: `5000` ms

Son olarak **Install service** düğmesine basın.

### Seçenek B — Görev Zamanlayıcı (NSSM kurulamıyorsa)

Tamamen arayüzden, ek program gerektirmez. Başlat → **Görev Zamanlayıcı**
(`taskschd.msc`) → **Görev Oluştur**:

- **Genel:** ad `FisOkumaServisi`; "Kullanıcı oturum açmış olsun veya olmasın
  çalıştır"; ☑ "En yüksek ayrıcalıklarla çalıştır"
- **Tetikleyiciler** → Yeni → "Başlangıçta"
- **Eylemler** → Yeni → Program: `python.exe`'nin tam yolu; Bağımsız
  değişkenler: `servis.py --host 0.0.0.0 --port 8001`; Başlangıç yeri:
  `C:\Services\fis-okuma`
- **Ayarlar:** ☑ "Görev başarısız olursa yeniden başlat" (her 1 dakikada, 3 kez)

> Görev Zamanlayıcı servise göre daha zayıf: çökme toparlaması daha kaba ve
> `services.msc`'de görünmez. NSSM kurulabiliyorsa A seçeneğini tercih edin.

### Servisi başlatma — `services.msc`

Başlat → **Hizmetler** (`services.msc`) → listede **Fiş Okuma Servisi** →
sağ tık → **Başlat**.

Durumu "Çalışıyor" olmalı. Başlamıyorsa 9. bölüme bakın.

> `services.msc` bir listedir; yalnızca tıkladığınız servise işlem uygular.
> Başka bir servisi durdurmaz.

---

## 7. Güvenlik duvarı — GUI ile

Kimlik doğrulama olmadığı için **bu adım zorunludur**.

Başlat → **Gelişmiş Güvenlik Özellikli Windows Defender Güvenlik Duvarı**
(`wf.msc`) → **Gelen Kuralları** → sağdan **Yeni Kural**:

1. Kural türü: **Bağlantı Noktası**
2. **TCP**, Belirli yerel bağlantı noktaları: `8001`
3. **Bağlantıya izin ver**
4. Profil: **Etki Alanı** ve **Özel** (Genel'i işaretlemeyin)
5. Ad: `Fis Okuma Servisi 8001 - <cagiran-makine>`

Kural oluştuktan sonra **çift tıklayın** → **Kapsam** sekmesi → "Uzak IP
adresi" altında **Bu IP adresleri** → çağıran makinelerin IP'lerini ekleyin.

> **"Herhangi bir IP adresi" bırakmayın.** Kimlik doğrulama olmadığı için bu,
> ağdaki herkese OpenAI kontörünüzü açmak demektir. Her çağıran makine için
> ayrı adlandırılmış kural açmak, sonradan kaldırmayı kolaylaştırır.

---

## 8. Kurulum doğrulaması

Başka bir makineden (çağıran sistemin makinesi olmalı):

```powershell
Invoke-RestMethod http://<sunucu>:8001/saglik
```

Kontrol listesi:

- [ ] `/saglik` `status: ok` ve `catalogRows: 151` dönüyor
- [ ] Gerçek bir fişle `POST /fis` çalışıyor (bölüm 5'teki komut)
- [ ] Sunucu **yeniden başlatıldıktan sonra** servis kendiliğinden ayağa
      kalkıyor — bunu mutlaka deneyin, en sık atlanan adım budur
- [ ] İzin verilmeyen bir makineden erişim **kapalı**
- [ ] `servis.log` içinde açılış yazısı görünüyor (NSSM I/O ayarlandıysa).
      **Dosyanın bundan sonra büyümemesi normaldir** — istek günlüğü yok

---

## 9. Sorun giderme

| belirti | bakılacak yer |
|---|---|
| Servis başlıyor, hemen duruyor | `log\hata.log`. En sık sebep: `.env` yok ya da `OPENAI_API_KEY` boş |
| **Tek bir istek hata verdi, sebebini arıyorum** | **Sunucuda iz yok** — istek günlüğü tutulmuyor (bkz. 6. bölüm). Yanıt gövdesindeki `error.code` tek bilgidir; onu çağıran sistemden isteyin. Tekrar üretmek için aynı görselle 5.4'teki komutu elle çalıştırın |
| `/saglik` 503, `catalogRows` yok | `data\Masraf Listesi.xlsx` yolu yanlış ya da dosya okunamıyor |
| Başka makineden erişilemiyor | Güvenlik duvarı kuralının **Kapsam** sekmesindeki IP listesi; ayrıca servisin `--host 0.0.0.0` ile çalıştığından emin olun (verilmezse yalnızca `127.0.0.1` dinler) |
| İstekler 502 `MODEL_HATASI` | `api.openai.com:443` çıkış izni yok, anahtar geçersiz ya da kota bitmiş |
| İstekler 503 `MESGUL` | Aynı anda 8'den fazla istek geliyor; çağıran taraf `Retry-After`'a uymalı |
| Servis "8001 portu meşgul" deyip duruyor | Port başka bir uygulamada. `netstat -ano | findstr :8001` ile bulun ya da başka port verin |
| Türkçe karakterler bozuk | NSSM Environment sekmesine `PYTHONUTF8=1` ekleyin |

---

## 10. Güncelleme

1. `services.msc` → **Fiş Okuma Servisi** → sağ tık → **Durdur**
2. Kod dosyalarını yenileriyle değiştirin (`.env` ve `data\` klasörüne
   dokunmayın)
3. `python -m pip install pillow --upgrade` (gerekiyorsa)
4. Bölüm 5'teki elle çalıştırma ve `/saglik` kontrolünü **tekrar yapın**
5. `services.msc` → **Başlat**

İstem dosyaları (`fis_sistem_istemi.txt`) her istekte diskten okunur; onları
değiştirmek için servisi yeniden başlatmak gerekmez.

---

## 11. Kurulumdan sonra kalanlar

Bu kılavuz servisi ayağa kaldırır ama şunlar hâlâ eksik:

- **Kimlik doğrulama** — tek koruma güvenlik duvarı kuralı
- **TLS** — trafik düz HTTP; ters vekil eklenmedi
- **Maliyet sınırı** — OpenAI hesabında aylık limit tanımlayın
- **İzleme** — `/saglik` ucunu kurumsal izleme aracına ekletin
- **Denetim izi** — servis hiçbir şey saklamıyor
- **Mükerrer koruması** — aynı fiş iki kez gönderilirse iki kez işlenir

---

## 12. OCR kurulumundan taşınan tuzaklar

11 Ağustos 2026'daki OCR servisi kurulumunda çıkanlardan bu projede de geçerli
olanlar (`PycharmProjects/OCR/KURULUM-WINDOWS.md` §12):

**Katalog yolunda boşluk var.** `Masraf Listesi.xlsx`. PowerShell 5.1 boşluklu
argümanı ikiye bölebiliyor. NSSM'i GUI'den kullanmak bu sorunu tamamen
atlatıyor — komut satırı tırnak yapısı devreye girmiyor.

**API anahtarı yer tutucu olarak kalabiliyor.** Servis yanlış anahtarla da
sorunsuz kaydolur; hata ancak ilk gerçek istekte görülür. Bölüm 5'teki elle
çalıştırma bunu yakalar.

**Servis sarmalayıcısından önce elle çalıştırın.** Kod/katalog/bağımlılık
sorunlarını servis katmanının karmaşası olmadan görürsünüz.

**Bağlanma adresi.** Servis `--host 0.0.0.0` verilmezse yalnızca `127.0.0.1`
dinler ve başka makineden erişilemez. Ama dikkat: `0.0.0.0` dinleyen bir süreç
varken `127.0.0.1`'e ikinci bir süreç bağlanabiliyor — iki servis aynı portta
görünmeden çalışabilir. Kurulumdan sonra `netstat -ano | findstr :8001` ile
**tek** bir dinleyici olduğunu doğrulayın.

**Kurulumdan sonra sunucuyu yeniden başlatıp deneyin.** Servisin kendiliğinden
ayağa kalktığını görmeden kurulum bitmiş sayılmaz.
