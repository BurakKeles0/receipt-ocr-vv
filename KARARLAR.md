# Kararlar ve gerekçeleri

Bu dosya, projede alınan kararları **neden** alındıklarıyla birlikte tutar.
Buradaki sayıların hepsi ölçüldü; tahmin değil. Bir değeri değiştirmeden önce
ilgili maddeyi okuyun.

Kod nasıl çalışıyor sorusunun cevabı [README.md](README.md)'de. Bu dosya
"neden böyle" ve "sırada ne var" sorularının cevabı.

---

## 1. Çalışma düzeni

İki ayrı çalışma kopyası var, çakışmasınlar diye:

| Klasör | Dal | Ne için | Port |
|---|---|---|---|
| `C:\Users\Burak.keles\fis_okuma` | `main` | Kararlı sürüm | 8765 |
| `C:\Users\Burak.keles\fis_okuma_deneme` | `deneme` | Karma KDV ve sonrası | 8790 |
| `C:\Users\Burak.keles\fis_okuma_soluk` | `soluk-satir` | AXİS'in soluk satırı (§7) | 8795 |

`git worktree` ile ayrıldılar. Ayrı klasör şart: tek klasörde dal değiştirince
çalışan sunucunun belleğindeki Python ile diskten okuduğu HTML farklı sürüm
oluyor ve sayfa sessizce bozuluyor (bu bir kez yaşandı).

Depo: <https://github.com/BurakKeles0/fis-okuma> — **private**. İçinde şirketin
masraf kataloğu (`data/Masraf Listesi.xlsx`, 151 satır gerçek kod) ve 22 masraf
kategorisi var; public yapılacaksa önce o dosya depodan çıkarılmalı (araç
`MASRAF_KATALOGU` ortam değişkeniyle Excel'i dışarıdan okuyabiliyor).

Sunucular farklı portlarda: `main` 8765, `deneme` 8790 (`--port` ile).

`.env` gitignore'da, worktree'ye elle kopyalandı.

Son iş: çok fişli fotoğrafı belge belge bölme (§5d), üç commit —
`19156e8` motor, `8a148d8` bağlantı + istem, `34044b4` arayüz — ve bu kayıt.
Ardından ikinci tur (14 yeni fotoğraf, §5e) ve iki düzeltme: `98f32c5` Kapı 3'te
bölme iptali, `47aa05e` kesim çizgisinin gerçek masaya taşınması. Ardından
`83c522c`: kıymık süzgecinin sessiz kayıp açığı (§5f). En son uzun parça
bölmesi (§5g): `bb25b6e` motor, `ff38434` bağlantı + istem, `2d5740d` arayüz.
Son olarak istem düzeltmeleri (§5h): `653506e`. Ardından servis turu (§9):
`6ae5584`'ten `715b9f7`'ye 15 commit.

**`main` artık `deneme`'ye eşit değil**: birleştirme `9e8a772`'de yapıldı, ondan
sonraki 12 commit yalnızca `deneme`'de ve **hiçbiri push edilmedi**.
`c38cfbe`'ye kadar push edildi; sonrası **henüz push edilmedi**. `main`'e
birleştirilmedi (§7).

---

## 2. Temel tasarım kararları

### Masraf kodunu model ÜRETMİYOR

Model yalnızca kategoriyi sabit bir listeden seçiyor; kodun kendisi Excel'den
aranıyor (`kategori + tip + KDV oranı` → gerçek `ExpenseCode` satırı). Modelin
var olmayan bir masraf kodu uydurması vergiye giden bir alanda kabul edilemez.
Kod string birleştirilerek de üretilmiyor — sayfadaki gerçek değer dönüyor, o
yüzden Excel'deki bozuk kodlar (`Y.022.00020`, `689.01.001.0002`) sorun çıkarmıyor.

### Kod atanamayınca `null` değil `"Uyarı"`

Karşı taraf boş alana bakıp "veri gelmemiş" sanmasın diye. Ölçüldü (OCR
projesi): 16 gerçek fişin 9'unda kod atanamıyor — bu istisna değil, olağan sonuç.
**Dikkat:** `expenseCode` her zaman dolu; tüketen sistem `null` kontrolü değil
`"Uyarı"` kontrolü yapmalı.

### Kod atanamayan kayıtta `vatRate` daima `null`

Güvenmediğimiz bir oranı çıktıya koymak, muhasebenin ona güvenmesine yol açardı.

### KDV aritmetik tutarlılık kontrolü

`beklenen KDV = toplam × oran / (100 + oran)`, tolerans `max(0,50 TL, %5)`.
Tutmuyorsa orana güvenilmiyor. Bu, modelin `guven: "yuksek"` demesine rağmen
yanlış olduğu durumları yakalayan **tek** mekanizma ve ek API çağrısı
gerektirmiyor. Ölçülen vaka (ŞOK fişi): model karma KDV'yi fark etmeyip "%1"
demiş; TOPLAM 427,42 / TOPKDV 46,60 iken %1 olsaydı KDV 4,23 çıkardı — 10 kat
sapma.

---

## 3. Ölçülmüş ayarlar

| Ayar | Değer | Gerekçe |
|---|---|---|
| `VARSAYILAN_SICAKLIK` | `0` | Aynı otopark fişi arka arkaya iki kez okutulduğunda bir seferinde %20, bir seferinde "karma KDV" çıkmıştı. Fiş okuma yaratıcılık işi değil. |
| `EXIF_DUZELT` | `True` | **API EXIF etiketini uygulamıyor.** Aynı fotoğrafın etiketli/etiketsiz hâli gönderildiğinde aynı fişler farklı okundu; sonuç fotoğrafın nasıl çekildiğine bağlı hale geliyordu. |
| `GORSEL_DETAYI` | `"high"` | **Kullanıcı kararı.** Ölçüldü: gpt-4o'da `auto` hep `high` seçiyor — 64×64'lük görselde bile ikisi de 269 token, yani fiş fotoğraflarında fark yok. `high` seviyeyi garantiye alıyor: `auto` küçük bir görselde `low`'a düşebilir ve `low` (99 token) fiş satırlarını okunamaz yapıyor. Ayarlanabilir olmaktan çıkarıldı: üç değerden ikisi ya nötr ya zararlı. |
| Görsel küçültme | **YOK** | Ölçüldü: 4032×3024 ve 2048×1536 aynı görsel için ikisi de 784 token. OpenAI zaten kendi tarafında 2048'e indiriyor. Küçültmek token kazandırmadığı gibi metni bozma riski taşıyor (OCR projesinde 1400px'te "TOPLAM" → "OPLA"). |
| `ARKA_PLAN_KIRP` | `True` | Aşağıda. |
| Varsayılan model | `gpt-4o` | **Kullanıcı kararı.** gpt-5.4 ölçümde daha iyi (ters duran fişte 4o yanlış, 5.4 doğru) ama maliyet tercihi kullanıcının. |
| `VARSAYILAN_MAX_TOKEN` | `4000` | Tavansızken model bir fotoğrafta tekrara girip 16.384 token üretti (tek çağrı $0,17). Ölçülen en yüksek normal çıkış 927 token, yani 4000 dört kat pay bırakıyor. `--max-token 0` sınırı kaldırır. |
| `BELGE_BOLME` | `True` | Çok fişli fotoğraf fiş fiş kesilip parçalar tek istekte gidiyor: aynı 4 fişin 3 fotoğrafında 12 belgenin 4'ü → 11'i doğru. `False` birebir bölmeden önceki boru hattı. Eşikler ve gerekçeleri §5d'de. |
| `UZUN_PARCA_BOL` | `True` | Kesilen parça hâlâ küçültülerek gidiyorsa (uzun kenar >2800) boş banttan ikiye bölünüp iki görsel olarak gidiyor: kırılımı kodlanan belge 6 fotoğrafta 4/15 → 11/15, uydurma belge 0. Tek belgeli fotoğraf bu yola girmiyor. `False` birebir eski parçalar. Gerekçeler §5g'de. |

### Arka planı kırpma

OpenAI görseli 2048'e sığdırıp **kısa kenarı 768 piksele** indiriyor. Fiş karenin
dörtte biri kadarsa o bütçenin ancak ~200 pikseli fişe düşüyor. Arka planı atınca
tamamı fişe ayrılıyor. Çözünürlüğe dokunulmuyor.

Ölçüm (GÜRMEN fişi, 3'er deneme): **kırpma kapalı 0/3 doğru, açık 3/3 doğru.**
Kapalıyken TOPKDV 11.347,82 okunuyordu (gerçeği 1.347,82). Token maliyeti
değişmiyor (ikisi de 4175). Zaten sıkı çekilmiş KOTON fişinde gerileme yok.

Parlaklıkla ayırmak işe yaramıyor — fiş beyaz, masa da beyaz. **Metin dokusu**
aranıyor: morfolojik gradyan (Pillow `MaxFilter - MinFilter`) + Otsu eşiği +
satır/sütun profilleri. OpenCV gerekmedi. Alan %5'ten küçük ya da %92'den
büyükse dokunulmuyor; bu sayede çok fişli fotoğrafta kendiliğinden devre dışı
kalıyor ve elle kırpılmış fotoğraf ikinci kez kırpılmıyor. Çok fişli
fotoğrafta bölmeden sonra her parça ayrıca kırpılıyor; tek fişlik parçada
%92 kuralı artık engel değil (§5d).

---

## 4. Karma KDV bölme

### Ne yapıyor

Karma KDV'li belge oranlarına bölünüp her parça kendi masraf kodunu alıyor.
Katalog buna zaten uygundu: kodun son bileşeni KDV oranı (`P.001.0011.01`).

Önceden ölçülen tablo: 15 gerçek fişin 10-11'i "Uyarı" ile bitiyordu, yani
fişlerin üçte ikisi insan incelemesine gidiyordu.

### Mimari: sentetik tek-oranlı fiş

Belge N adet sentetik tek-oranlı fişe çevrilip mevcut `fis_havuzu` N kez
çağrılıyor. Böylece oran kontrolü, KDV aritmetiği ve katalog araması parçalara
bedavaya uygulanıyor; **tek oranlı fiş sadece `N==1` durumu**, ayrı bir "eski
davranış" dalı yok. "Altın eşitlik" testiyle kilitlendi.

### Kaynak önceliği

Basılı KDV döküm tablosu varsa **o** kullanılıyor (en güvenilir); yoksa kalem
satırlarındaki oranlara göre **Python** topluyor (10 sayıyı toplamak modelin
işi değil). İndirim satırları eksi geldiği için düşülüyor — ŞOK fişinde
ölçüldü: sayılmazsa toplam 427,42 yerine 779,92 çıkıyor.

**Sütun sırası sabit değil.** İki düzen var: `KDV | KDV TUTARI | KDV'Lİ TOPLAM`
ve `KDV Oranı | KDV Dahil Tutar | KDV`. İstem sütunu başlığa göre okumayı
söylüyor; kodda da emniyet var (bir satırda KDV tutardan büyükse yer
değiştiriliyor). Bu düzeltilmeden KOTON fişinde model KDV **hariç** tutarı
yazıyordu (757,99 − 68,91 = 689,08).

### Üç doğrulama kapısı

| Kapı | Kontrol | Çökerse |
|---|---|---|
| 1 — Para | Σ parça tutarı == belge toplamı | Bölme iptal |
| 2 — KDV | Σ parça KDV'si == belge TOPKDV'si | Bölme iptal (istisna var) |
| 3 — Parça | parça KDV'si oranına uyuyor mu | **Bölme iptal** (§5e; eskiden bölme korunuyor, yalnızca o parça "Uyarı" alıyordu) |

Kapı 2 asıl korumadır: model tutarları toplama uyacak şekilde uydursa bile aynı
anda TOPKDV denklemini de tutturmak zorunda. **İki bağımsız denklem.**

**Kapı 2'nin istisnası:** kırılımın her satırı kendi oranıyla tutarlıysa (KDV'si
belgeden okunmuş, türetilmemiş) ve Σ tutar belgenin toplamını tutturuyorsa,
kırılım kendi içinde çapraz doğrulanmış demektir; TOPKDV uyuşmazlığı TOPKDV'nin
yanlış okunduğuna işaret eder. Ölçüldü (KOTON): kırılım %10→749,99/68,18 ve
%20→8,00/1,33 ile kusursuzken model belge TOPKDV'sini 68,18 okuyordu ve Kapı 2
mükemmel bir bölmeyi iptal ediyordu.

### Kapı 3 düşük oranda kör — ve bu tolerans meselesi değil

Kapı 3 parçanın KDV'sini `toplam × oran / (100 + oran)` ile sınıyor,
toleransı `max(0,50 TL, %5)`. ÇAĞRI vakasında (§5e) model KDV **hariç** sütunu
alınca (549,32 yerine 554,81 — 5,49 TL hata) Kapı 3 bunu görmedi. Sebep eşiğin
gevşekliği değil: **aynı hata düşük oranda neredeyse hiç sinyal üretmiyor.**
Brüt yerine net alındığında Kapı 3'ün göreceği sapma:

| Oran | Modelin verdiği tutar | Kapı 3'ün gördüğü sapma | Tolerans | Yakalar mı |
|---|---|---|---|---|
| %1 | 549,32 | **0,05 TL** | 0,50 | hayır |
| %8 | 513,71 | 3,05 TL | 1,90 | evet |
| %10 | 504,37 | 4,59 TL | 2,29 | evet |
| %20 | 462,34 | 15,41 TL | 3,85 | evet |

%1'de tolerans **sıfır** olsa bile yakalanmaz: 0,05 TL, yuvarlama gürültüsünün
içinde (bir belgenin TOPKDV'si satır satır yuvarlanırken 60 kalemde 0,30 TL
kayabiliyor, §5b). Yani eşiği sıkmak bu hatayı çözmez, yalnızca sağlam
bölmeleri reddetmeye başlar.

Önemi: market fişini bölünce **neredeyse her zaman bir %1 parçası çıkıyor**
(§6), yani kör nokta tam da en sık görülen dilimde.

Bugünkü savunma dolaylı: ÇAĞRI'da hata ancak **kardeş** parça (%20, geriye
hesaplanmış) Kapı 3'ten düştüğü için yakalandı — o yüzden bir parça düşünce
bütün bölme iptal ediliyor (`98f32c5`). Model daha temiz bir geriye hesaplama
yapsaydı üç kapı da geçerdi. Gerçek çözüm aritmetikte değil istemde: dört
sütunlu tabloyu tarif etmek (§7). Ölçülmeden eşiğe dokunulmayacak (§8).

**Bölme çökerse belge cezalandırılmıyor.** Bölmeden önceki davranışa dönülüp
karar mevcut mantığa bırakılıyor: gerçekten karma bir belge yine "Uyarı" alıyor,
tek oranlı ve tutarlı olan kodunu koruyor (güveni "dusuk"a çekilerek). Bu
düzeltilmeden %10'luk 14.826,00 TL'lik bir fiş `P.001.0013.10` kodunu
kaybediyordu.

### Sözleşme değişiklikleri

- `receiptCount` **belge** sayar, yeni `recordCount` **kayıt** sayar. Karma
  KDV'li bir belge birden fazla kayıt üretiyor.
- Kaydın birincil anahtarı artık **`index` + `part`**. `index` tek başına
  benzersiz değil. Aşağı akışta benzersiz sanan bir entegrasyon varsa haberi olmalı.
- `sira` modelden alınmıyor, sunucu numaralıyor (birleştirme anahtarı o).
- `belge_toplam`/`belge_kdv` havuzda var ama **varsayılan çıktıda yok**: her
  parçada tekrar ederler, toplanırsa belge birden çok kez sayılır.

### Bölünmüş parçalarda fallback denenmiyor

Normal bir belgede kategori+oran katalogda yoksa `diger_giderler` deneniyor;
bölünmüş bir parçada denenmiyor, doğrudan `"Uyarı"` alıyor. **Kullanıcı kararı.**
Bilinçli asimetri: bir parçanın yanlış kategoriye yazılması belge geneline göre
daha kolay gözden kaçar.

---

## 5. Reddedilen fikirler

| Fikir | Neden reddedildi |
|---|---|
| %18 → %20 eşlemesi | Vergi verisinde kabul edilemez. Kod, oranı kimliğinin parçası olarak taşıyor. |
| Model "karma" deyip tek oranlı kırılım verdiğinde ona güvenmek | Gerçek vakada (GÜRMEN) model o tek satırda oranı da KDV'yi de yanlış vermişti — işe yaramazdı. Karşılığında gerçekten karma bir belgeyi tek orandan kodlama riski getiriyordu. |
| İki aşamalı API çağrısı (karma çıkarsa ikinci detaylı çağrı) | Karma tespiti güvenilmez (ŞOK'ta model karma olduğunu fark etmemişti), 2× gecikme ve maliyet. |
| Komut satırına görsel küçültme eklemek | Token kazandırmıyor (ölçüldü), metni bozma riski var. |
| İç içe `parts[]` çıktı yapısı | Düz liste tercih edildi; ayrıca `MASRAF_CIKTI_ALANLARI` düz kayıt varsayımı üzerine kurulu. |
| `receiptCount`'u kayıt sayısına çevirmek | Modelin `fis_sayisi` beyanıyla karşılaştırma bozulur, her karma fişte sahte uyarı üretirdi. |
| Kapı 2 toleransını türetilmiş KDV'de 0,50'ye gevşetmek | **Denendi ve geri alındı.** Gerekçe teorikti (yuvarlama payı); gerçek veride uydurulmuş bir `%8` dilimini kabul edip üç yanlış kod üretti. Bkz. §5b. |
| Kalem listesini tamamen kaldırmak | Karma KDV bölmesini öldürür: kalemleri Python topluyor, çünkü modelin toplamasına güvenilmiyor. |
| Çözünürlüğü artırıp çok fişli fotoğrafı kurtarmak | OpenAI görseli zaten 2048'e indiriyor; daha yüksek çözünürlük modele hiç ulaşmıyor. Çözüm kadraj, piksel değil. |
| Çok fişli fotoğrafta her parça için ayrı istek (N istek) | **Ölçüldü:** doğruluk tek istekle aynı (11/12), maliyet %50 fazla ($0,035'e karşı $0,023), sırayla daha yavaş; paralel yapmak thread, 429 geri çekilmesi ve `sys.exit` düzeltmesi isterdi. Üstelik fiş ile slibi farklı parçalara düşerse ayrı istekte model onları birleştiremez. Bkz. §5d. |
| Bölmeyi kırpmanın profil kuralıyla yapmak (göreli eşik) | **Ölçüldü:** 9 fotoğrafın 2'si doğru bölündü. Fiş kendi içinde de boş bantlar taşıyor; satır ekseni tek fişi 4-6 parçaya bölüyordu. |
| Şerit sınavını bütün görsele göre ölçmek | **Ölçüldü:** kırpma kapalıyken 4 tek fişli fotoğrafın 4'ü de 3-5 parçaya bölünüyordu. Metin bölgesine göre ölçülüyor. |
| Çöp parçayı (POS cihazı, kablo) yoğunlukla ayıklamak | **Ölçüldü:** çöp parça en yoğun bloğun %60'ı, gerçek ERGÜNEY fişi %52-56'sı — ayıran bir eşik yok. Çöp parçayı istemdeki kural ve arayüzdeki küçük resim karşılıyor. |
| Fiş olamayacak kadar ince bloğu atıp bölmeye devam etmek | Uzun ince bir fiş hiçbir parçaya girmeden **sessizce kaybolurdu**. İnce blok bölmeyi tümden iptal ediyor. |
| Parçaların dik ekseninde daha çok arka plan kırpmak | **Ölçüldü:** ×1,017 kazanç, 51 parçanın hiçbirinde %10'u geçmiyor. Parça kırpması zaten çalışıyor; kayıp arka plandan değil fişin kendi uzunluğundan geliyor (§5g). |
| Parçalara girmeyen kıymık koşuyu kutuyu uzatarak kurtarmak | **Ölçüldü:** dağınık masada ilk parça 1075 piksel büyüyüp §5d'de atıldığı yazan çöpü (POS cihazı, kablo) geri alıyordu; Image (6) +749, Image (7) +711 px. Çözünürlük kazancını yiyor. Fiş kalınlığındaki koşu bunun yerine bölmeyi iptal ediyor (§5f). |
| Image.jpg'yi de doğru bölmek için eşikleri gevşetmek | Aynı 9 fotoğrafa daha sıkı uydurmak olurdu (§8). Bugün 0/4 iken bölmeyle 3/4; kalan hata arayüzde görünüyor. |

---

## 5b. Kusurlu model çıktısına dayanıklılık

Kod incelemesinde çıkan dört bulgu; hepsi çalıştırılarak doğrulandı, hepsine
gerileme testi yazıldı (`test_dayaniklilik`).

### Tek bozuk kayıt fotoğrafın tamamını düşürüyordu

Model bir tutarı `"300,00"` diye **metin** döndürdüğünde ya da `fisler` içine
`null` koyduğunda istisna `hepsini_isle`'den dışarı çıkıyor, arayüzde tek satır
"Fiş işlenemedi" görünüyor ve **doğru okunmuş diğer fişler de gidiyordu.**

İki ayrı sebep vardı: (1) **parça** tutarları `parse_amount`'tan geçiyordu ama
**belge** tutarları geçmiyordu — asimetri `_fis_normalize` ile kapatıldı;
(2) belgeler tek bir liste kavramasında işleniyordu — artık her belge kendi
`try` bloğunda, bozuk olanın yerine `"Uyarı"` yer tutucusu konuyor.

Yer tutucu **boş bir fişten** üretiliyor ki havuz bütün iç adları taşısın:
kullanıcı `MASRAF_CIKTI_ALANLARI`'nda hangi alanı seçmiş olursa olsun
`cikti_olustur` burada patlamasın.

### Kapı 2'nin toleransı: gevşetildi, gerçek veriyle geri alındı

Türetilmiş KDV için tolerans bir ara 0,50 TL'ye çıkarıldı. Gerekçe teorikti:
fişin TOPKDV'si satır satır yuvarlanarak toplanıyor, 60 kalemde en kötü kayma
0,30 TL olabilir.

**9 gerçek fotoğrafla yapılan ilk tur bunu çürüttü.** MACROCENTER fişinde model
olmayan bir `%8` dilimi uydurdu: 285,00 (%1) + 965,00 (%8) + 88,06 (%20).
Σ tutar 1.338,06'yı tutturduğu için Kapı 1 geçti; türetilen KDV 88,98 iken
belgenin TOPKDV'si 88,80'di, yani sapma **0,18 TL**. Gevşek tolerans kabul edip
**üç yanlış masraf kodu** üretti. 0,10 ile reddedilip tek `"Uyarı"` dönüyor —
doğru davranış.

Ders: 0,10–0,50 bandına gerçek hatalar düşüyor, yuvarlama payı ise pratikte o
kadar büyümüyor (ŞOK fişinde türetilen KDV TOPKDV'yi kuruşu kuruşuna
tutturmuştu). **Teorik gerekçeyle eşik gevşetilmez.** Modelin o gerçek cevabı
artık fikstür olarak testte duruyor.

### Çıkış tokenlarının tavanı var

`gpt_gorsel.VARSAYILAN_MAX_TOKEN = 4000`. Önceden tavan yoktu.

ÖLÇÜLDÜ: 9 fotoğraflık turda bir fotoğrafta model tekrara girip
`"338.06": 1, "338.06": 1, ...` satırını **16.384 token** boyunca üretti ve
kendi çıkış tavanına dayandı (`finish_reason: length`). Tek çağrı **$0,17**
tuttu — başarılı 8 fotoğrafın toplamından ($0,126) pahalı. Üstelik cevap
`_json_ayikla`'da `ValueError`'a dönüşüp fotoğrafın tamamını düşürdü, kullanıcı
ekranda yalnızca "Unterminated string" gördü.

4000 cömert: aynı turda ölçülen en yüksek çıkış 927 token'dı. Amaç doğru
cevapları kesmek değil, kaçak üretimi durdurmak. `--max-token 0` sınırı kaldırır.
`fis_oku.oku` artık `finish_reason == "length"` durumunu ayrıca yakalayıp
sebebini söylüyor.

### 0,00 TL'lik kırılım satırı kayıt üretmiyor

E-arşivlerde sık görülen `%0 → 0,00` satırı ayrı bir kayda dönüşüp **gerçek bir
masraf kodu** alıyor, `recordCount`/`codedCount`'u şişiriyor ve muhasebeye
0 TL'lik kodlu bir satır gönderiyordu. Satır kapılardan geçerken sayılıyor
(toplama 0 katkı verir, para bütünlüğü bozulmuyor), sadece yazılmıyor.

Geriye tek parça kalırsa yine yazılıyor: burada "model karma dedi ama tek satır
kırılım verdi" durumundan (bkz. reddedilen fikirler) farklı olarak **iki kapı da
geçilmiş**, yani kırılım belgenin toplamıyla ve TOPKDV'siyle doğrulanmış oluyor.

### Sütun takası tekrar eden oranda da uygulanıyor

Ters sütun düzeltmesi yalnızca bir oranın **ilk** satırına uygulanıyordu; aynı
oran ikinci kez geçtiğinde birleştirme dalı düzeltmeyi atlayıp ters değerleri
topluyor ve sağlam bir bölmeyi Kapı 1'de düşürüyordu. Düzeltme `_sutun_duzelt`
fonksiyonuna alınıp iki yerde de çağrılıyor.

### Çıkış tokenları kısıldı (süre için)

Karma KDV işi süreyi belirgin şekilde uzattı ve sebebi ölçüldü: giriş tokenları
prefill'de paralel işleniyor, **çıkış tokenları tek tek sırayla üretiliyor.**
Süreyi belirleyen çıkış. İstem fiş başına 11 alan yerine 14 alan + kırılım +
kalem listesi istemeye başlayınca çıktı büyüdü.

Önce **fiş fiş ayrı istek atılıp atılmadığı** kontrol edildi — atılmıyor:
4 fişlik fotoğraf 1 API isteği, 1 görsel (testle ölçüldü).

**Neyin kaldırılabileceğine tahminle değil DENETİMLE karar verildi.** Kodun
modelden okuduğu alanların tam listesi çıkarıldı (`fis.get(...)`, `satir.get(...)`,
`kalem.get(...)` taraması) ve istemin zorunlu kıldığı listeyle karşılaştırıldı.

| Kaldırılan | Maliyet | Neden güvenli |
|---|---|---|
| `kalemler` (tek oranlı belgede) | ~%75 | Tek parça kalınca `fis_havuzlari` kırılımı zaten atıp belge alanlarına dönüyordu; kalem listeli ve listesiz çıktı **birebir eşit** (testle kilitli) |
| `ad` (kalem içinde) | ~%37 (market fişi) | Kodun **hiç okumadığı tek alandı** |
| `gerekce` | ~16 tok/fiş + 7/kırılım satırı | Hiçbir yerde gösterilmiyordu; ayrıca JSON'da `kategori`'den SONRA geldiği için doğruluğa katkısı olamaz — karar zaten verilmiş oluyor |
| `guven` | ~6 tok/fiş | Modelin özgüveni ölçümde güvenilmez çıkmıştı (`"yuksek"` deyip yanlış okuyor). Kod kendi `"dusuk"`unu 3 yerde yazmaya devam ediyor |
| `konum` | ~6 tok/fiş | Tek gerçek kayıp: 4 fişli fotoğrafta hangi kaydın hangi fiş olduğu artık `saglayici`+`toplam` ile eşleniyor. **Kullanıcı kararı**, geri alması tek satır |
| `sira` | ~4 tok/fiş | Sunucu zaten kendi numaralıyor (birleştirme anahtarı o); modelinki sadece bir uyarı üretiyordu |

4 fişlik fotoğrafta çıkış **921 → 521 token**, üretim ~13 sn → ~7,5 sn.

`ad` kaldırmanın doğruluğa etkisi bilinmiyordu; **9 fotoğraflık tur bunu
doğruladı** (§5c): kalem yolundan geçen MACROCENTER fişi kuruşu kuruşuna
bölündü.

### Testin kendisi de izole edildi

Bir test fonksiyonu çöktüğünde bütün paket susuyor, sonuç satırı hiç basılmıyor
ve geriye kalan 150+ kontrol çalışmıyordu — araçta düzelttiğimiz hatanın test
tarafındaki eşi. Artık her test kendi `try` bloğunda, çöken test bir `[HATA]`
satırı olarak raporlanıyor.

---

## 5c. Gerçek fişlerle ölçüm (9 fotoğraf, gpt-4o)

İlk geniş ücretli tur. Aynı 4 fiş (KOTON, MACROCENTER, ERGÜNEY, GÜRMEN) hem tek
tek hem bir arada çekilmiş 9 fotoğrafla okutuldu. **Bu turun sayıları projedeki
en güvenilir referans**, tahmin değil.

### Süre, token, maliyet

| | Süre | Giriş | Çıkış | Maliyet |
|---|---|---|---|---|
| **Tek fişli** (4 foto) | **4,45 sn** | 4.485 | 238 | $0,0136 |
| **Çok fişli** (4 foto) | **9,23 sn** | 4.145 | 762 | $0,0180 |
| **Ortalama** | **6,8 sn** | 4.315 | 500 | **$0,0158** |

En hızlı 3,8 sn · en yavaş 10,6 sn. Giriş tokenlarının ~3.840'ı önbellekten
geliyor (`cached_tokens`), o yüzden giriş tarafı hem ucuz hem hızlı —
**süreyi gerçekten çıkış belirliyor.**

### Doğruluk: tek fişli kusursuz, çok fişli kullanılamaz

Tek fişli 4 fotoğrafın **4'ü de tamamen doğru**, karma KDV bölmesi dahil:

| Fotoğraf | Sonuç |
|---|---|
| MACROCENTER tek | %1 → 856,16 + %20 → 481,90 = 1.338,06 ✓ (kalem yolu, kuruşu kuruşuna) |
| KOTON tek | %10 → 749,99 + %20 → 8,00 ✓ (tablo yolu) |
| GÜRMEN tek | 14.826,00 %10 ✓ |
| ERGÜNEY tek | 140,25 %10 ✓ |

Çok fişli fotoğraflarda tablo tersine döndü: 4 fişi **5 belge** sayıyor, olmayan
işletmeler uyduruyor (*"GÜNEŞİN GİYİM"*, *"TANIL İNŞ."*, *"VAKIF KATILIM
BANKASI"*), GÜRMEN'i 14.826,00 yerine 1.426,82 okuyor. Bir fotoğrafta 4 kaydın
**4'ü de yanlış** ve hiçbiri kodlanamadı.

Bu, aynı fişlerle yapılan doğrudan karşılaştırma olduğu için **fiş fiş bölme
için elimizdeki en güçlü kanıt**: tek tek çekilince 4/4, bir arada çekilince
neredeyse tamamen yanlış.

### Turun getirdiği iki düzeltme

Bkz. §5b — ikisi de bu turda ortaya çıktı:
1. `max_tokens` tavanı yoktu; bir fotoğraf 16.384 token yaktı ve kayboldu.
2. Kapı 2'nin gevşetilmiş toleransı uydurulmuş bir `%8` dilimini kabul etti.

### Turun doğruladığı şey

Çıktıdan `ad`/`gerekce`/`konum`/`guven` kaldırmanın doğruluğu **bozmadığı**
görüldü: MACROCENTER kalem yolundan geçti ve kuruşu kuruşuna bölündü. Bu
kaldırmalar ölçülmeden yapılmıştı, artık ölçüldü.

### Düzeltmelerden sonra tekrar

`Image (1)` ve `Image (7)` yeniden çalıştırıldı:
- `Image (1)`: MACROCENTER artık üç yanlış kod yerine tek `"Uyarı"`; KOTON
  kodlarını koruyor. (Bu turda model farklı bir kırılım verdi ve **Kapı 1**
  yakaladı — sonuç aynı: yanlış koda dönüşmedi.)
- `Image (7)`: **çökmedi**, 959 token. Dürüst not: tekrara bu sefer hiç
  girmedi, yani tavanın döngüyü kestiği değil fotoğrafın okunabildiği
  gözlendi. Tavan bundan sonrası için sigorta.

## 5d. Çok fişli fotoğrafı belge belge bölme

§5c'nin kanıtıyla yapıldı (aynı 4 fiş tek tek 4/4, bir arada kullanılamaz).
Kullanıcı kararları: **önce ölç, sonra kur**; bölme arayüzde **gösterilsin**;
eldeki 9 fotoğrafla devam, karşılığında her şey **hızla geri alınabilir** olsun.

### Önce ölçüldü: tek istek mi, N istek mi?

Açık soru şuydu: çoklu karedeki bozulmanın sebebi çözünürlük mü, yoksa modelin
4 belgeyi tek cevapta yönetememesi mi? Parçalar ücretsiz kesilip üç yol
karşılaştırıldı (gpt-4o, aynı 4 fişin 3 fotoğrafı, 17 çağrı, $0,22):

| | A — bütün kare | **B — N parça, tek istek** | D — N parça, N istek |
|---|---|---|---|
| Doğru okunan belge | 4/12 | **11/12** | 11/12 |
| Uydurulan / yanlış belge | 9 | **2** | 2 |
| Kodlanan kayıt | 8 | **12** | 12 |
| Ortalama süre (yalnızca API) | 9,2 sn | **10,5 sn** | 13,8 sn (sırayla) |
| Fotoğraf başına | $0,016 | **$0,023** | $0,035 |

Sebep **çözünürlükmüş**: OpenAI her görseli ayrı karolara böldüğü için parçaları
tek istekte göndermek kazancın tamamını veriyor (fiş başına kısa kenar 192-235
px → 353-571 px). B seçildi: D ile aynı doğruluk, daha ucuz, daha hızlı, thread
gerektirmiyor, `masraf.py`'ye dokunmuyor. §7'deki eski "~$0,054" tahmini N ayrı
istek varsayıyordu, üç kat abartılıydı.

### Bölme kuralı — ve yanlış çıkan varsayım

§7 "`_metin_kutusu`'nun sütun profili zaten fişler arası boşlukları görüyor"
diyordu. **Yanlıştı:** mevcut göreli eşikle koşu-bulmaya çevrilince 9 fotoğrafın
2'si doğru bölündü. Fiş kendi içinde de boş bantlar taşıyor (başlık / kalemler /
toplam arası); satır ekseni tek fişi 4-6 parçaya bölüyordu. Çalışan kural üç
parçadan oluşuyor (`gpt_gorsel._bolme_ekseni`):

1. **Mutlak boşluk:** profil değeri ≤ 20/255 ise orası masa.
2. **Şerit sınavı:** yan yana fişler şerittir. Bölme ekseni boyunca en geniş
   blok, metin bölgesinin öbür boyutunun yarısını geçerse o eksende bölünmez.
   Doğru bölmeler 0,21-0,48; tek fişi bantlarına ayıracak yanlış eksen
   0,63-2,80. Sınav **metin bölgesine** göre ölçülüyor, bütün görsele göre
   değil: bütün görsele göre ölçünce kırpma kapalıyken 4 tek fişli fotoğrafın
   4'ü de 3-5 parçaya bölünüyordu (ölçüldü).
3. **İnce parça sınırı:** en ince blok metin boyunun onda birinden inceyse
   bölme iptal. Bunu test paketinin kendi tek fiş görseli yakaladı: tek fişe
   kırpılmış dar görselde boşluk eşiği ~4 piksele iniyor ve **kelime
   aralıkları** kesim yeri sayılıyordu (0,084'lük üç sütun). Gerçek bölmelerde
   en ince blok 0,117, gerçek fişlerde 0,164-0,203. Boşluk genişliği bu ayrımı
   yapamıyor: fişler arası en dar boşluk (~14 px) kelime aralığıyla (~13 px)
   neredeyse aynı.

İki eksen de aday çıkarsa (ızgara) ya da 6'dan fazla parça çıkarsa bölme yok.
Yönetici kural karma KDV'deki gibi: **şüphede bölme yok** — bugünkü davranışa
dönülür, en kötü durumda kazanç olmaz, zarar olmaz.

| | (1) | (2) | (3) | (4) | (5) | (6) | (7) | (8) | Image |
|---|---|---|---|---|---|---|---|---|---|
| gerçek belge | 2 | 1 | 1 | 1 | 1 | 4 | 4 | 4 | 4 |
| bölme | **2** | **1** | **1** | **1** | **1** | **4** | **4** | **4** | 3 |

**Sayı içeriği gizleyebiliyor.** Parçalar tek tek gözle incelendi: (1), (6),
(7), (8)'de her parça tam olarak bir bütün fiş ve POS slibi fişiyle aynı
parçada. Image.jpg'deki "3" ise sanıldığı gibi zararsız bir az-bölme değil:
1 doğru fiş + 3 fişin birleştiği bir parça + **POS cihazı ve kablodan oluşan,
fiş olmayan bir parça.** Model o parçadan kayıt üretmedi.

### Parça başına kırpma

Bölme kırpmanın önünü de açıyor: çok fişli karede %92 kuralına takılan kırpma,
tek fişlik parçada normal çalışıyor. Dağınık masadaki Image.jpg bütün kare
olarak **hiç kırpılamıyordu** (%93), parçalarının üçü de kırpıldı. Parça kırpma
çoğu zaman hem çözünürlüğü artırıyor hem tokeni düşürüyor (Image (8): 3.060 →
2.720 görsel tokenı).

### Gerçek boru hattında doğrulama

İstemdeki yeni paragraf ("parçalar tek fotoğraftan kesildi; bölünmüş görünen
belge ve ayrı parçaya düşen POS slibi tek kayıttır") Adım 0'da yoktu; commit'ten
önce ölçüldü (3 çağrı, $0,07): (8) 4/4, (6) 4/4 ve 6/6 kodlu, Image.jpg 3/4 —
B ile aynı. Image.jpg'de Adım 0'da çıkan "TANIL İNCİ" kaydı (kart sahibinin
adından uydurulan, slibin çift sayılması) bu sefer çıkmadı; tek koşu, kanıt
sayılmıyor.

Bu turun bir yan bulgusu "kalemleri Python toplar" kararını doğruladı:
MACROCENTER'da modelin kendi kırılımı 856,19 / 481,87; Python kalemlerden
856,16 / 481,90 buldu — fişte yazan bu. O cevap fikstür olarak testte duruyor.

### Süre ve maliyet

- Yerel hazırlık **+0,3-0,45 sn** (bölme, parça kırpma, JPEG). Gönderilen gövde
  **küçülüyor** (Image (6): 6,4 → 4,6 MB), çünkü fişler arasındaki masa atılıyor.
- Görsel tokenı 765 → 3.000-4.400; ön işleme uzuyor. Çok fişli fotoğraflar
  birkaç saniye daha yavaş, fotoğraf başına ~$0,016 → ~$0,024.
- **Tek fişli fotoğrafta hiçbir şey değişmiyor:** istek birebir aynı (testle
  kilitli), hazırlık süresi aynı.

### Arayüzde görünür

Karma KDV'de yanlış bölmeyi aritmetik yakalıyor; burada öyle bir kapı yok,
yanlış kesimi yakalayacak tek şey göz. Fotoğraf bölündüyse sonucun üstünde
parçaların küçük resimleri çiziliyor (uzun kenar 480 px; tam boy geri
gönderilmiyor): "dört fiş, dört parça, dört kayıt" bakışta doğrulanıyor.
Birleşik bir parça geniş, çöp bir parça fiş olmayan bir şey olarak görünüyor.
Gerçek küçük resimlerle tarayıcıda denendi.

### Geri almak

| Katman | Nasıl |
|---|---|
| Davranış | `gpt_gorsel.BELGE_BOLME = False` — birebir bölmeden önceki boru hattı (testle kilitli) |
| Kod | Üç commit, her biri tek başına `git revert` edilebilir: `19156e8` motor, `8a148d8` bağlantı + istem, `34044b4` arayüz |

### Testler

193 → 244 kontrol. 9 gerçek fotoğrafın ve 4 sentetik vakanın metin profilleri
`test_bolme_profilleri.json`'da: kural fotoğraf ve API olmadan sınanıyor
(fotoğrafların kendisi depoda yok; profilden metin, tutar ya da unvan
çıkarılamaz). Gerçek bir 4 fişlik model cevabı da fikstür olarak duruyor.
**Her yeni testin, düzeltmesi geri alınınca ya da kaynağı mutasyona
uğratılınca düştüğü doğrulandı** (16 deneme, hiçbiri kör değil).

## 5e. İkinci tur: 14 yeni fotoğraf ve iki düzeltme

Kullanıcı 14 yeni fotoğraf çekti: üç fiş (ÇAĞRI, AXİS ECZANESİ, MACROCENTER),
koyu ve beyaz masa, yan yatık dizilim, birbirine değen ve üst üste binen fişler,
metinli dağınıklık (diyagram kâğıdı, kılavuz), kadrajda el. İlk 9 fotoğrafa
bakılarak seçilen eşiklerin dış-örneklem sınavı buydu.

### Sonuç (gpt-4o, 14 çağrı, $0,27)

| | |
|---|---|
| Toplamı doğru okunan belge | **36/36** — uydurma 0, eksik 0 |
| Kırılımı ve kodu tam doğru | 10/36 (ÇAĞRI 6/12, MACROCENTER 3/12, AXİS 1/12) |
| "Uyarı" ile incelemeye düşen | 24 |
| Kapıları geçip yanlış kodlanan | 2 (aşağıda: Kapı 3 açığı) |

Belgeyi bulma ve toplamını okuma çözüldü; darboğaz artık karma KDV kırılımı.

### Bölme: 14'te 11 doğru sayı, ama üç kesim

Birbirine değen fişler (9) ve yan yatık dizilim (10, 22) doğru bölündü.
Sayısı yanlış olanlar: (12) diyagram kâğıdı ayrı bir parça oldu; (14) ince bir
blok — AXİS'in tutar sütunu — bölmeyi iptal etti (fişin ikiye kesilmesini
önledi); (15) üst üste binen AXİS ile ÇAĞRI tek parçada kaldı.

Sayıya bakmak yetmedi. Parça kenarları tek tek ölçülünce (kenardan masaya kadar
zayıf metin kalıyor mu) üç **kesim** çıktı: (12) ÇAĞRI'nın tutar sütunu ve
tablonun KDV dahil sütunu, (12) AXİS'in sol 2-3 karakteri, (18) AXİS
tutarlarının son hanesi. Sebep: fişin seyrek kenar sütunları (profil değeri
13-25) mutlak eşiğin (20) altında kalıp masa sayılıyordu; (12)'de kırpma
dağınıklık yüzünden atlandığı için profil bütün karenin yüksekliğine göre
ortalanıyordu. Kapılar üçünü de yakaladı, hiçbiri yanlış koda dönüşmedi.

**Düzeltme:** kesim çizgisi artık blok kenarında değil, zayıf metinden geçip
gerçek masaya ulaşılan yerde (`BOLME_MASA_ESIGI = 10`; masa 1-8 değer veriyor).
Uzatma ve pay komşu bloğa olan boşluğun ortasını geçmiyor. Hangi fotoğrafın
kaç parçaya bölüneceği değişmiyor. (12) ÇAĞRI parçası 486 → 692 px, (18) AXİS
594 → 632 px; üç kesim de kapandı (gözle doğrulandı).

### Kapı 3 açığı: kısmi bölmeye güvenilmiyor

ÇAĞRI'nın tablosu dört sütunlu: oran · KDV hariç · KDV · KDV dahil. (9) ve
(13)'te model KDV **hariç** sütunu (549,32) alıp %20'yi toplam tutsun diye
geriye hesapladı (7,49). KDV sütunu doğru okunduğu için Kapı 2 geçti; %1'de KDV
hariç ile dahil arasındaki fark Kapı 3'ün toleransına sığdı. Sonuç: %1 kaydı
**549,32 ile uyarısız kodlandı** (doğrusu 554,81), yalnızca %20 parçası
"Uyarı" aldı.

Gözlenen **beş** kısmi bölmenin (bir parça Kapı 3'ten düşüp kardeşi kodlu
kalan) **beşinde de** kodlu kardeş yanlıştı: MACROCENTER 206,00 (ilk tur),
ÇAĞRI 549,32 (iki kez), yan yatık ölçümde ÇAĞRI 49,90 ve MACROCENTER 314,97.
Geriye hesaplanan bir dilim, kardeşinin tutarını da güvenilmez yapıyor.

**Düzeltme (`98f32c5`):** KDV'si okunmuş bir parça oranına uymuyorsa bütün
bölme iptal, belge tek "Uyarı" kaydına dönüyor. Türetilmiş KDV, %18 ya da
katalogda karşılığı olmayan oran bölmeyi iptal etmez; orada kırılım doğru,
yalnızca kod yok. Bu, ilk planda onaylanan "bölme korunur, o parça Uyarı"
davranışını değiştirdi; kullanıcı onayladı.

### Kırılım hataları, fiş fiş

- **MACROCENTER:** iki özdeş 239,95 kaleminden biri atlanıyor (üç koşuda da
  1.098,11). Python kalemleri kendisi topladığı için Kapı 1 yakalıyor.
- **AXİS:** soluk basılmış PAROL satırı (736,12) atlanıyor; birim fiyat satırları
  ("3Adt X *360,00") kalem sanılıyor; ürün adındaki "%1 40g" oran sanılıyor; bir
  koşuda olmayan bir %8 uyduruldu. Hepsi kapılarda yakalandı.
- **ÇAĞRI:** yukarıdaki dört sütunlu tablo.

### Yan yatık dizilen fişler dikleştirilmiyor

EXIF yalnızca telefonun tutuluş yönünü düzeltiyor; masada yan yatan fiş modele
yan yatık gidiyor. Yan yatık iki fotoğrafta (10, 22) toplamların 6'sı da doğru
ama kırılım 0/6. Aynı parçalar elle dikleştirilip yeniden okutuldu (6 çağrı,
$0,12):

| (10) ve (22) | Kırılım + kod tam |
|---|---|
| Yan yatık (iki koşu) | **0/12** |
| Dikleştirilmiş (iki koşu) | **3/12** |

Hata türü de değişiyor: yan yatıkta model olmayan tablolar uyduruyor ve son
kalemi dilim toplamı sanıyor; dikleştirilince hatalar dik fotoğraflardakilerle
aynı (soluk satır, tekrar eden kalem). Örnek küçük (iki fotoğraf) ama yön
tutarlı. **Açık sorun yön:** bu iki fotoğrafta saat yönünün tersine çevirmek
doğruydu, ama genelde iki yön de mümkün ve yanlış tahmin yazıyı baş aşağı yapar
— bu da yan yatıktan kötü. Henüz yapılmadı (§7).

### Testler

244 → 267 kontrol. Fikstüre 14 yeni fotoğrafın profili eklendi (23 gerçek + 4
sentetik); (12) ve (18)'deki üç kesimin kapandığı gerçek profillerle sınanıyor.
Gerçek ÇAĞRI cevabı Kapı 3 fikstürü oldu. İki düzeltmenin testleri de düzeltme
kapatılınca düşüyor.

İkinci turun ham model cevapları, kenar ölçümleri ve yama betikleri oturumun
geçici klasöründe kaldı; kalıcı olması gerekenler fikstüre, testlere ve bu
kayda taşındı.

## 5f. Bölmede sessiz kayıp: kıymık süzgecinin açığı

Kod ve belge incelemesinde çıktı, ücretsiz ölçüldü, düzeltildi (`83c522c`).
Bu 23 fotoğrafta kaybolan gerçek bir fiş **yok**; açık okuyarak bulundu,
düzeltmesi de ölçülüp bedava olduğu görüldüğü için yapıldı.

`_bloklar` eksenin %4'ünden (`BOLME_MIN_BLOK`) dar koşuları kıymık/gürültü
sayıp atıyordu. Atılan koşu ince parça sınavına (`BOLME_MIN_SERIT_ORANI`) hiç
ulaşmıyor, **parçalara da girmiyor**: parça kutuları blok kenarında + pay
bitiyor, komşu bloğa olan boşluğun ortasında *buluşmuyor* — ortayı yalnızca üst
sınır olarak kullanıyorlar. Yani fiş kalınlığında ama süzgeç altında kalan bir
metin hiçbir parçaya girmeden kayboluyordu. §5'te "ince bloğu atıp bölmeye devam
etmek" fikri tam bu yüzden reddedilmişti; koruma yalnızca süzgeçten **geçen**
bloklara kurulmuştu.

İlk teşhis eksikti: "iki bloğun arasında kalan kıymık zararsız, komşu parçaya
girer" diye yazmıştım. Test bunu çürüttü — 200 birimlik profilde iki parça 33'te
bitip 57'de başlıyor, aradaki şerit hiçbir parçada değil (§8).

**Düzeltme:** düşen koşulardan biri fiş kalınlığındaysa o eksende bölme yok.
Yönetici kuralın aynısı — şüphede bölme yok: bölmeden önceki davranışta bütün
kare gittiği için orada hiçbir şey kaybolmuyor.

**Sınav gerçek veride hiç tetiklenmiyor.** 23 gerçek + 4 sentetik profil, iki
eksen: sıfır tetikleme, yani bugünkü 19/23 kararın hiçbiri değişmiyor. Ayrım
bıçak sırtı da değil: bölünen eksenlerde en geniş düşen koşu eşiğin **0,41
katı** (dağınık masa), ikincisi 0,39, gerisi 0,27 ve altı. Düşen koşular
gürültü — masadaki leke, kadrajdaki el, kablo.

267 → 275 kontrol. İki iptal testinin de (kenarda ve bloklar arasında) düzeltme
geri alınınca düştüğü doğrulandı.

---

## 5g. Uzun parçayı ikiye bölme

Kullanıcının sorusuyla başladı: *"dikey kesince fişlerin altında ve üstünde
fiş olmayan arka planlar kalıyor, onunla ilgili bir geliştirme doğruluğu
değiştirir mi?"*

### Arka plan fikri ölçüldü ve reddedildi

O iş **zaten yapılıyor**: `belgelere_bol` her parçayı kestikten sonra
`arka_plani_kirp`'ten geçiriyor (ör. `475x2115 -> 475x1360`, altındaki 755
piksel masa şimdiden atılıyor). 51 parçanın hepsinde dik eksende daha da
sıkıştırma denendi:

| Dik eksende daha fazla kırpmanın kazancı | |
|---|---|
| Ortalama | **×1,017** |
| En yüksek | ×1,08 |
| %10'dan fazla kazanan parça | **0 / 51** |

En kötü parçaların kırpma notu zaten **"kırpacak boş alan yok (%100)"**:
kesecek arka plan kalmamış, parça uzun çünkü *fiş* uzun.

### Kayıp nerede

OpenAI iki adım uyguluyor: (1) uzun kenarı 2048 kutusuna sığdırıyor,
(2) kısa kenarı 768'e ölçekliyor. İkincisi şerit biçimli parçalarda **büyütme**
olduğu için bilgi eksiltmiyor — geriye tek kayıp olarak **2048 tavanı**
kalıyor ve uzun bir market fişi 3.000-4.000 piksel olduğu için tam da o tavana
çarpıyor.

| Parçanın modele ulaşan detay oranı | Parça |
|---|---|
| 0,90-1,00 (kayıpsız) | 7 |
| 0,75-0,90 | 13 |
| 0,60-0,75 | 22 |
| 0,51-0,60 | 9 |

Ortalama **0,73**, en kötü 0,51. (Bölmeden önce bütün kare **0,30** alıyordu ve
o oranı ortalama 2,8 fiş paylaşıyordu — §5d'nin kazancı orada.)

### Kural

Uzun kenarı **2800** pikseli aşan parça, ortadan ±%15'lik penceredeki **en boş
profil indisinden** ikiye bölünüp iki görsel olarak gidiyor; iki yarı %6
bindiriliyor ki banda denk gelen satır ikisinde de tam görünsün. Kesim yeri
gözle doğrulandı: **22 gerçek kesimin hiçbiri bir metin satırının ortasından
geçmiyor** (kesim noktalarının profil değeri 0-5/255, metin satırları ~224).

İki sınırı var:

- **Kazanç sınavı (`UZUN_PARCA_MIN_KAZANC = 1.15`).** Geniş bir parçada kısa
  kenar 768 adımına takıldığı için kesmek hiç kazandırmıyor — gerçek vaka
  1482×3399: 0,52 → 0,52. Kazanç sınanmadan kesilirse risk bedavaya alınmış
  olurdu.
- **Tek belgeli fotoğraf bu yola hiç girmiyor** (kullanıcı kararı). Uzun da olsa
  tek fişli akış birebir korunuyor; altın eşitlik testi bunu kilitliyor.

Eşik seçimi ölçümle: 2048 eşiği 51 parçanın 45'ini keserdi ama parça başına
kazanç ×1,33'e düşüyor; 2800'de 26 parça kesiliyor ve kazanç ×1,46. Her kesim
bir çift kayıt riski taşıdığı için kazancın büyük olduğu yerlerle sınırlandı.

### Asıl risk: çift / uydurma belge

Çözünürlük değil, **bir fişin iki KAYDA dönüşmesi**. Bunu yakalayan aritmetik
kapı **yok**: üç kapı da tek bir belgenin içini sınıyor, uydurulmuş ikinci bir
belge kendi içinde tutarlı olup kod alabilir — §5c'de uydurulan işletmeler
(*"GÜNEŞİN GİYİM"*, *"TANIL İNŞ."*) tam da böyle geçmişti. İstemdeki
"toplam_tutar belgedeki EN BÜYÜK tutardır" kuralı riski büyütüyor, çünkü bir
fişin üst yarısında TOPLAM satırı yoktur.

Üç savunma kuruldu:

1. **İstem:** üst/alt yarı çiftinin tek kayıt olduğu, üst yarıdaki en büyük
   kalemin toplam sanılmaması gerektiği açıkça yazıldı.
2. **Sayı uyarısı:** `hepsini_isle(beklenen_belge=...)` — model kesilen belge
   sayısından fazla belge döndürürse üst düzey uyarı. Yalnızca gerçekten kesim
   yapıldıysa soruluyor (az bölünen fotoğrafta belge > parça normaldir).
3. **Arayüz:** şerit "3 belgeye bölündü, 5 görsel gönderildi" diyor,
   etiketler `belge 1 · 1/2`.

### A/B ölçümü (6 fotoğraf, 12 çağrı, $0,32)

Üretim koduna dokunmadan, scratchpad'de (Adım 0 yöntemi). Ücretli tura
geçilmeden önce 22 kesimin hepsi kontak sayfasında gözle incelendi.

| | A — bugünkü parçalar | B — uzun parça ikiye bölünmüş |
|---|---|---|
| Bulunan belge | 15 (doğrusu 15) | 15 (doğrusu 15) |
| **Uydurma / çift belge** | 0 | **0** ← geçme çubuğu |
| **Kırılımı kodlanan belge** | 4/15 | **11/15** |
| Kodlanan kayıt | 8 | **22** |
| Yanlış kodlanan kayıt | 0 | **0** |
| Fotoğraf başına maliyet | $0,022 | $0,031 |
| Ortalama süre | 10,1 sn | 12,4 sn |

Kodlanan her kayıt bilinen doğru değerlerle denetlendi: MACROCENTER
856,16 + 481,90, ÇAĞRI 554,81 + 2,00, KOTON 749,99 + 8,00.

**AXİS'in doğru kırılımı elimizde yoktu**, B onu iki fotoğrafta birbirinden
bağımsız olarak aynı okudu: %10 → 3.293,66 · %20 → 3.316,00. Toplamı belgenin
toplamını (6.609,66), türetilen KDV'si belgenin TOPKDV'sini (852,09) kuruşu
kuruşuna tutturuyor. İki oran için bu denklem sisteminin **tek çözümü** var,
yani kırılım doğru. A hiçbir koşuda AXİS'i kodlayamamıştı.

Maliyet tahmini şaştı, dürüst not: plan +%8 diyordu, gerçek **+%41**. Karo
sayımı OpenAI'nin gerçek ölçümünü tutturmuyor; bundan sonra maliyet karo
hesabıyla değil `usage` alanıyla tahmin edilecek.

### Geri almak

| Katman | Nasıl |
|---|---|
| Davranış | `gpt_gorsel.UZUN_PARCA_BOL = False` — birebir eski parçalar (testle kilitli) |
| Tek fişli akış | Hiç dokunulmadı; altın eşitlik testi kilitliyor |
| Kod | Üç commit: `bb25b6e` motor, `ff38434` bağlantı + istem, `2d5740d` arayüz |

275 → 294 kontrol. Yeni testlerin düzeltme geri alınınca düştüğü doğrulandı.

---

## 5h. İstem düzeltmeleri

§7'de bekleyen iş. §5e'de fiş fiş teşhis edilen hatalara karşılık dört düzeltme
yazıldı ve **ölçülmeden dosyaya dokunulmadı**.

| Düzeltme | Hangi hataya karşılık |
|---|---|
| DÖRT sütunlu KDV tablosu örnekle tarif edildi | ÇAĞRI: model KDV **hariç** sütunu (549,32) alıp %20'yi geriye hesaplıyordu |
| Geriye hesaplama yasağı | eski "geri dön ve düzelt" kuralı, tutmayan toplamı çıkarmayla kapatmayı teşvik ediyordu |
| Tekrar eden özdeş kalem | MACROCENTER: iki 239,95'ten biri atlanıyordu |
| Birim fiyat satırı biçimleri, ürün adındaki "%1 40g", ARA TOPLAM | AXİS: birim fiyat satırları kalem sanılıyor, ürün adındaki ifade oran sanılıyordu |

Dört sütunlu tablo maddesi sayı da veriyor: *"örnekte %1 satırının tutarı
554,81'dir, 549,32 DEĞİLDİR."* Kuralı soyut bırakmak yerine modelin yaptığı
hatayı doğrudan göstermek.

### Ölçüm (6 fotoğraf, 12 çağrı, $0,38)

A ve B **aynı oturumda**, aynı parçalarla, yalnızca sistem istemi farklı.

| | A — mevcut istem | B — yeni istem |
|---|---|---|
| Kırılımı kodlanan belge | 9/15 | **11/15** |
| Kodlanan kayıt | 18 | **22** |
| Yanlış değerle kodlanan | 0 | **0** |
| Süre | 10,2 sn/foto | 9,9 sn/foto |
| Maliyet | $0,184 | $0,191 |

**B, altı fotoğrafın hepsinde A'nın kodladığı belgelerin üst kümesini kodladı** —
hiçbir fotoğrafta gerileme yok. İstem +332 token büyüdü ama önbellekten geldiği
için fatura pratikte aynı.

Asıl kanıt sayıda değil **hata imzasında**: ham cevaplarda 549,32 arandı,
A'da **1 kez** geçti, B'de **hiç** geçmedi. Düzeltmenin hedeflediği hata tam
olarak kayboldu.

### Ölçülüp ALINMAYAN sürüm

Birim fiyat kuralının keskin hâli ("kalem satırında oran yazar; oranı olmayan
satırın tutarını alma") ayrı ölçüldü (4 çağrı, $0,14). Sızıntıyı azaltıyor ama
bir fotoğrafta AXİS'i kodlanır durumdan çıkardı. Gürültü bandında bir iyileşme
için gerileme riski alınmadı; dosyaya **ölçülen B** girdi, keskin sürüm değil.

### Öğrenilen: AXİS'in sorunu istem değil

Ham kalem listeleri açıldığında görüldü: AXİS'in soluk basılmış **PAROL 736,12**
satırı ya hiç okunmuyor ya da **36,12** okunuyor (baştaki 7 kayboluyor). Dört
koşunun üçünde kalem toplamı bu yüzden tutmuyor ve Kapı 1 belgeyi düşürüyor.
Hiçbir istem kuralı okunamayan bir satırı okutamaz — bu bir çözünürlük/baskı
kalitesi sorunu. §7'deki "birim fiyat satırı" maddesi kapandı, AXİS maddesi
kapanmadı.

---

## 6. Bilinen sınırlar

**Çok fişli fotoğraf: yalnızca yan yana, arası boş dizilmiş fişler bölünüyor**
(§5d). Eşikler ilk 9 fotoğrafa bakılarak seçildi; 14 yeni fotoğrafla yapılan
dış-örneklem sınavında 11'i doğru bölündü (§5e). Bilinen durumlar:
- **Birbirine değen / üst üste binen fişler** aynı parçada kalıyor (Image.jpg'de
  3 fiş). O parça eskisi gibi düşük çözünürlükte okunuyor; GÜRMEN'in tutarı
  orada yine 1.426,80 okundu.
- **Fiş olmayan nesneler** (POS cihazı, kablo) ayrı bir parça olabiliyor; model
  onu atlıyor, arayüzde görünüyor.
- **Izgara düzeni** (2×2 gibi) belirsiz sayılıp hiç bölünmüyor.
- **Fişinden ayrı parçaya düşen POS slibi hâlâ hiç test edilmedi** — 23
  fotoğrafın hiçbirinde slip fişinden ayrı düşmedi. İstemde tek kayıt kuralı var.
- **Parçalara girmeyecek, fiş kalınlığında bir metin varsa bölme iptal**
  ediliyor (§5f). 23 fotoğrafın hiçbirinde tetiklenmedi.
- Çok fişli fotoğraf birkaç saniye daha yavaş (görsel tokenı artıyor).
- **Uzun parça ikiye bölününce model iki yarıyı iki belge sanabilir.** Bunu
  yakalayan aritmetik kapı yok; savunma istem, sayı uyarısı ve arayüz (§5g).
  6 fotoğraflık ölçümde hiç olmadı ama örneklem küçük.
- **Yan yatık dizilmiş fişler** (satır ekseninde bölünenler) modele yan yatık
  gidiyor, parça dikleştirilmiyor. İkinci turda kırılım 12'de 0, aynı parçalar
  dikleştirilince 12'de 3 (§5e).

**Daha yüksek çözünürlüklü çekmek çözmez** (2048 sınırı zaten devrede); kadraj
çözer. Fişleri tek tek çekmek hâlâ en güvenilir yol (§5c: 4/4).

**Katalog kapsamı asıl darboğaz.** `%1` oranı 22 kategoriden sadece 7'sinde var
(P tarafında): `saglik`, `kirtasiye`, `temizlik_yikama`, `yurtici_seyahat`,
`yemek_icecek`, `temsil_agirlama`, `diger_giderler`. Market fişini bölünce
neredeyse her zaman bir %1 parçası çıkıyor; o parça bu 7'den birine düşmezse
kodsuz kalıyor.

- **`%18` katalogda hiç yok** — 2023 öncesi fişlerin bir dilimi hep kodsuz kalır
- **Y tipinde `diger_giderler`'in kendisinde `%1` ve `%10` yok** — fallback bile eksik
- `demirbas_bakim` P tarafında hiç kod yok; Y tarafında `nakliye`, `cep_telefonu`,
  `fotograf` boş

Bunların çözümü kodda değil, muhasebenin Excel'i genişletmesinde.

**Model okuma hataları (kırpmadan sonra da kalanlar):**
- Çok fişli karede uydurulan işletme adları ve 10 kat şaşan tutarlar (§5c) —
  bölmeyle 3 fotoğrafta 9 yanlış belgeden 1'e indi (§5d); birleşik parçada sürüyor
- Karma bölme çok fişli fotoğrafta kırılgan: MACROCENTER, bölmeli 4 koşunun
  yalnızca birinde kodlandı, diğerlerinde kapılar reddetti (yanlış kod üretilmedi)
- Karma fişte olmayan bir KDV dilimi uydurma (MACROCENTER `%8`) — Kapı 1/2
  yakalıyor ama kayıt "Uyarı"ya düşüyor
- Migros (eski test fişi): tarih 28/02/2023 iken 2023-02-20 okundu

**Kapı 3 %1'de net/brüt sütun karışıklığını göremiyor** — sinyal 0,05 TL,
yuvarlama gürültüsünün altında (§4). Eşik meselesi değil; savunma, kardeş parça
düşünce bütün bölmenin iptal edilmesi ve istemdeki dört sütunlu tablo tarifi
(§7, henüz yapılmadı).

**Servis tarafının bilinen eksikleri** (§9): kimlik doğrulama yok (tek koruma
güvenlik duvarı + kaynak IP), TLS yok (düz HTTP), mükerrer koruması yok (aynı
fiş iki kez gönderilirse iki kez işlenir ve iki kez ücret ödenir), denetim izi
yok (servis hiçbir şey saklamıyor).

**Kategori seçimi zayıf olabiliyor.** ERGÜNEY (kahve) bir turda `yemek_icecek`,
başka turda `yurtici_seyahat` seçildi. İkisi de kod üretiyor, yani sessiz bir
hata — `hasWarning` false kalıyor.

---

## 7. Sırada ne var

### Yapıldı: bölme (§5d), dış-örneklem sınavı (§5e), sessiz kayıp (§5f)

Bölme kuruldu, 14 yeni fotoğrafla sınandı ve üç düzeltme aldı (Kapı 3, kesim
çizgisi, kıymık süzgeci). Hâlâ görülmemiş dizilimler: **fişinden ayrı düşen POS
slibi** (23 fotoğrafın hiçbirinde olmadı), 2×2 ızgara, 58 mm'lik dar fişler, çok
uzun market fişi. `test_bolme_profilleri.json`'a yeni vaka eklemek ücretsiz:
fotoğrafın profili çıkarılıp beklenen kararla yazılıyor, fotoğrafın kendisi
depoya girmiyor.

### İkinci turun açık bıraktıkları (§5e)

- **Yan yatık parçaları dikleştirmek.** Ölçüm yönü gösteriyor (0/12 → 3/12);
  çözülmesi gereken yön tespiti. Seçenekler: fişleri dik dizmek (kodsuz),
  satır ekseninde bölünen parçalar için düşük detaylı ucuz bir yön sorusu, ya
  da arayüzde elle döndürme.
- ~~**İstem:** dört sütunlu tablo, tekrar eden kalem, birim fiyat satırı,
  geriye hesaplama yasağı~~ — **yapıldı (§5h)**, 9/15 → 11/15. Geriye kalan:
  AXİS'in soluk **PAROL 736,12** satırı hâlâ okunamıyor (36,12 okunuyor); bu
  istemle değil görüntü kalitesiyle ilgili, ayrı bir iş.
- **Parça kutularını boşluğun ortasında buluşturmak.** Bugün kutular blok
  kenarında bitiyor, ortayı yalnızca üst sınır olarak kullanıyor; aradaki şerit
  hiçbir parçada değil (§5f). Buluşturmak kaybı tümden kapatırdı ve parça
  kırpması fazlalığı zaten geri keserdi — ama bölünen 17 eksenin *her* iç
  kenarını değiştirir, o yüzden fotoğraflarla gözle doğrulanmadan yapılmamalı.
- **İnce bloğu komşusuna katmak:** (14)'te bölmeyi iptal eden ince blok AXİS'in
  tutar sütunuydu; en yakın komşusuna katılsaydı iki fiş doğru ayrılırdı.
- Üst üste binen fişler (15) profille ayrılamıyor.

### Daha küçük açık işler

- ~~`main`'de commit edilmemiş değişiklik~~ ve ~~birleştirme~~: **yapıldı.**
  `main` hızlı ileri sarma ile `deneme`'ye eşitlendi (27 commit, çakışma yok —
  `main`'in kendi commit'i yoktu). `main`'deki test düzeltmesi zaten
  `deneme`'de vardı, atıldı; `GORSEL_DETAYI = "high"` kullanıcı kararıyla
  benimsendi (§3).
- `kirilim_al`'ın döndürdüğü `kaynak` hiçbir yerde kullanılmıyor (`_kaynak`).
- Kategori seçimi sessizce yanlış olabiliyor (§6) — bunun bir kontrolü yok.
- Karma bölme çok fişli fotoğrafta kırılgan (MACROCENTER, §6) — ayrı iş.
- `Image.getdata()` Pillow 14'te (2027-10) kalkıyor; kırpma ve bölme profili
  onu kullanıyor (`get_flattened_data`'ya geçilmeli).

### Servis kurulumu (§9)

- **Cevap bekliyor:** eski OCR servisi (8000) ile yenisi birlikte mi çalışacak,
  yoksa yenisi yerini mi alacak? İkisi birden açık kalırsa aynı fiş iki sistemde
  iki farklı masraf kaydı üretebilir.
- **12 commit push edilmedi**, `main` `9e8a772`'de kaldı. Sunucuya depodan
  çekilecekse önce push ve birleştirme gerekir.
- `soluk-satir` dalı `6ae5584`'te; iş başlarken `deneme`'nin üstüne alınmalı.

### Sektör taramasından çıkan seçenekler (§9)

Ölçülmediler, sıraya girmeye aday:

- **Kaskat: kapı çökerse güçlü modele yükselt.** Tetiğimiz zaten var (üç
  aritmetik kapı); para yalnızca çöken fotoğrafta harcanır. Planı yazıldı,
  kullanıcı onaylamadı, dosyası duruyor.
- **Satıcı → kategori tutarlılığı.** Kalan tek sessiz yanlış kod sınıfını
  görünür yapar; API parası gerektirmez, tamamen yerel.
- **Çift fiş tespiti.** Araç durumsuz; yerel bir kayıt defteri gerektirir.
- **Structured Outputs (`json_schema` strict).** `fis_sema.json` zaten yazılmış
  ve kullanılmıyor; §5b'deki bozuk tür/null sınıfını kaynağında bitirir.

### Kullanıcıya sorulacaklar

1. Muhasebe Excel'e `%18` satırları ekleyecek mi?
2. `Y` tipi kullanılıyor mu? Kullanılıyorsa `Y.001.0016` için `%1` ve `%10`
   satırları eklenmeli.
3. Aşağı akışta `index`'in benzersiz olduğunu varsayan bir entegrasyon var mı?
4. `konum` alanı çıktıdan kalktı; 4 fişli fotoğrafta eşleştirme için geri
   istenir mi?
5. **Cevap bekliyor:** sıradaki iş hangisi — istem düzeltmelerinin ölçümü
   (dört sütunlu tablo, tekrar eden kalem, birim fiyat satırı, "toplam
   tutmuyorsa dilim uydurma"; ~$0,30) mi, yan yatık parçalar için yön
   sorusu mu? (§5e) Araya uzun parça bölmesi girdi ve yapıldı (§5g); bu iki
   iş hâlâ açık.

---

## 8. Çalışma biçimi notları

- **Varsayılanlar sorulmadan değiştirilmiyor.** Ölçüm sunulur, kararı kullanıcı
  verir. (Model varsayılanı bir kez habersiz değiştirildi, geri alındı.)
- **Testler ücretsiz/ücretli ayrımıyla.** `python test_fis.py` sahte sağlayıcıyla
  çalışır, API'ye hiç istek gitmez — şu an **294 kontrol**. Gerçek fişler
  `--gorsel` ile, her görsel bir API çağrısı.
- Her düzeltme için gerileme testi yazılıyor; gerekçe koda yorum olarak
  düşülüyor ki altı ay sonra "bu eşik neden böyle" sorusunun cevabı orada olsun.
- **Testin gerçekten sınadığı doğrulanıyor.** Yeni yazılan her gerileme testi,
  düzeltme geçici olarak geri alınıp çalıştırılıyor; düşmüyorsa test kördür.
  (Bir kez yaşandı: test düzeltilen değeri değil belgeden gelen değeri
  okuyordu, yani hiçbir şeyi sınamıyordu.)
- **Teorik gerekçeyle eşik gevşetilmez.** Kapı 2 toleransı yuvarlama payı
  hesabıyla 0,50'ye çıkarıldı; ilk gerçek turda yanlış bir bölmeyi kabul etti
  ve geri alındı. Eşik değiştirmek için ölçüm gerekiyor.
- **Ne silineceğine denetimle karar veriliyor.** İstemden alan çıkarmadan önce
  kodun modelden okuduğu alanların tam listesi taranıyor; "herhalde
  kullanılmıyor" yetmiyor.
- **Ücretli ölçüm önce ücretsiz kanıtla destekleniyor.** Sahte sağlayıcıyla
  kanıtlanabilen şey (kaç istek atıldığı, hangi gövde gittiği) API parasıyla
  ölçülmüyor.
- **Sayı doğru, içerik yanlış olabilir.** Bölme kararları sayıyla 8/9 idi;
  parçalar gözle açılınca Image.jpg'nin "3"ünün içinden fiş olmayan bir parça
  çıktı. Görsel bir işin sonucu görselle doğrulanıyor.
- **Test kendi standart girdisinde kusur bulursa test değil kod düzeltilir.**
  Test paketinin tek fiş görseli bölücüde ölçeğe bağlı bir kusuru ortaya
  çıkardı; görseli değiştirmek kolaydı ama kusuru saklardı.
- **Eksene göre ölçeklenen eşiklere dikkat.** `BOLME_MIN_BOSLUK` eksenin %1,5'i;
  dar görselde birkaç piksele iniyor. Ayrımı yapan özellik (blok inceliği)
  tahminle değil, iki sınıfın ölçümüyle bulundu.
- **Ücretsiz kısım önce doğrulanıyor.** Parçalar kontak sayfalarında gözle
  incelenmeden API'ye para harcanmadı; yeni istem paragrafı da commit'ten önce
  ölçüldü.
- **Kısmi sonuca güvenilmiyor.** Bir bölmenin bir parçası tutarsızsa kardeşleri
  de geriye hesaplamayla üretilmiş olabilir: gözlenen beş kısmi bölmenin beşinde
  kodlu kardeş yanlıştı.
- **Tek koşuluk A/B'nin gürültü bandı var.** 15 belgelik örneklemde aynı
  yapılandırma iki farklı oturumda 9 ve 11 belge kodladı. Sonuç bu yüzden
  toplam sayıya değil iki şeye dayandırıldı: fotoğraf fotoğraf **sıra koruma**
  (B hiçbir fotoğrafta A'dan kötü değil) ve ham cevaplarda **hata imzası**
  arama (549,32 A'da 1, B'de 0). Toplam sayı tek başına kanıt değil.
- **Maliyet tahmini ölçümle doğrulanır.** Uzun parça bölmesinin görsel token
  artışını karo hesabıyla +%8 tahmin etmiştim; gerçek fatura +%41 çıktı. Karo
  sayımı OpenAI'nin gerçek ölçümünü tutturmuyor, `usage` alanı tutturuyor.
- **"Zararsız" demeden önce ölç.** Bloklar arasında kalan kıymığın komşu
  parçaya gireceğini varsaymıştım; kutuların boşluğun ortasında buluşmadığı
  ancak iddiayı teste çevirince ortaya çıktı (§5f). Gerekçe yazarken kodun ne
  yaptığını değil ne yapacağını sandığımı yazmak en kolay hata.
- **Parça sınırları sayıyla değil kenarla doğrulanıyor.** İkinci turda sayılar
  14'te 11 doğruydu; kenarlar tek tek ölçülünce üç kesim çıktı.
- **Arayüz için doğru olan, servis için yanlış olabilir.** Hataları 200 ile
  döndürmek tarayıcıda sorun değil, çağıran sistemde sözleşme ihlali. Aynı
  boru hattının iki farklı kabuğa ihtiyacı oldu (§9).
- **Belgeyi koda karşı denetle.** SERVIS.md yazılırken her sayı koda
  bakılarak doğrulandı; iki hata çıktı (%8 eksik, BMP fazla) ve biri çağıranı
  sonsuz yeniden denemeye sokacaktı.
- **Bir kolaylık, başka bağlamda tehlike olabilir.** Meşgul portta boş porta
  kaymak elde iyi; serviste sessiz entegrasyon kırılması demek.

---

## 9. Araçtan servise

Bu tur doğrulukla ilgili değil: araç bir sunucuya **servis** olarak kuruluyor,
başka bir sistem ona istek atacak. Kullanıcının cümlesi belirleyiciydi:
*"ui istemiyorum, servis istek atacak ve JSON formatında cevap dönecek, her şey
otomatik."*

### Arayüz üretime kurulmuyor — `servis.py` kuruluyor

Önce `arayuz.py`'ye bir `/fis` ucu eklemiştim; yanlıştı. Arayüz ucu tarayıcı
için tasarlanmış ve çağıran bir SİSTEM için üç yeri bozuk:

- hataları **HTTP 200** ile döndürüyor (istemci durum koduna göre yeniden
  deneme kararı veremez),
- cevapta **megabaytlarca küçük resim** taşıyor,
- yalnızca `data:` önekli görsel kabul ediyor.

`servis.py` ayrı bir dosya: HTML yok, tarayıcı yok, `/api/*` yok. Yalnızca
`POST /fis` ve `GET /saglik`; yanlış yol `404 YOL_YOK` alıyor. `arayuz.py`
servis eklenmeden önceki hâline döndürüldü ve **sunucuya kopyalanmıyor** —
elle deneme aracı olarak kaldı.

Aynı boru hattını (`fis_oku.oku`) kullanıyorlar; ayrılan tek şey HTTP kabuğu.

### Sözleşme kararları

| Karar | Neden |
|---|---|
| Gerçek HTTP kodları + makine okunur `code` | Çağıran, yeniden deneme kararını koda göre verecek: 4xx düzeltilmeden gönderilmemeli, 5xx geçici |
| Cevap **kayıt LİSTESİ** | Bir fotoğrafta birden fazla fiş olabilir, karma KDV'li fiş birkaç kayda bölünür. OCR servisi tek kayıt döndürüyordu; bu fark SERVIS.md'nin en başına yazıldı |
| `expenseCode` asla `null` değil, `"Uyarı"` | §2'deki karar burada da geçerli; çağıranın en kritik kontrolü bu |
| Eşzamanlılık 8, aşılırsa kuyruk yok, `503 + Retry-After` | Bekleyen istek OpenAI tarafında da sıra beklerdi; çağıranın geri çekilmesi daha iyi |
| Görsel biçimi **bayt imzasından** | Pillow isteğe bağlı, ona güvenilemez; uzantı da yalan söyleyebilir |
| BMP ve HEIC **tanınıyor ama desteklenmiyor** | Tanımasak BMP biçim kontrolünden geçer, OpenAI reddeder ve çağıran **502 MODEL_HATASI** alırdı — sözleşmede "tekrar denenebilir" yazan kod. Asla başarılı olmayacak bir isteği tekrar tekrar denerdi. Şimdi `415` ve mesaj biçimin adını söylüyor |
| Servis kipinde port **kaymıyor** | Elde kullanımda boş porta kaymak kolaylık; serviste tehlike — çağıran 8001'e yapılandırılmışken servis sessizce 8002'ye geçerse entegrasyon kırılır ve kimse fark etmez |

### Kimlik doğrulama kaldırıldı — kullanıcı kararı

`--parola`, `FIS_OKUMA_PAROLA` ve HTTP Basic kaldırıldı. Sonucu açık: porta
erişebilen herkes fiş okutabilir ve sunucunun OpenAI anahtarıyla istek atabilir.
**Tek koruma güvenlik duvarı kuralının KAYNAK IP ile kısıtlanmasıdır**; bu,
KURULUM.md'de zorunlu adım olarak işaretlendi ve açılış uyarısı da söylüyor.

`_yetkili()` bilerek duruyor (artık hep `True`): bütün GET ve POST yolları
oradan geçiyor, koruma geri istenirse tek yerden eklenir.

### Port 8001 — OCR servisiyle çakışma

Şirkette **zaten çalışan bir fiş servisi var**: OCR projesi, `YRGCWEBSRV1`
(172.16.1.50), **port 8000**, Windows servisi `FisServisi`, ucu da **`POST /fis`**.

Çakışma yalnızca portta değil: ikisinin de ucu aynı ve ikisi de "fiş servisi"
diye anılıyor. Çağıran yanlışlıkla eskisine bağlanırsa **hata almaz**, sessizce
farklı biçimde cevap alır (tek kayıt / kayıt listesi). Bu yüzden üçü birden
ayrıştırıldı: port **8001**, servis adı `FisOkumaV2`, ayrı güvenlik duvarı
kuralı adı.

**Açık soru (kullanıcıya):** ikisi birlikte mi çalışacak, yoksa yenisi
eskisinin yerini mi alacak? İkisi birden açık kalırsa aynı fiş iki sistemde iki
farklı masraf kaydı üretebilir.

### Kurulum arayüzlerden

Kullanıcı kararı: *"gui üzerinden kuralım, PowerShell'le yapıp aktif olan
servisleri kapatmak istemiyorum."* KURULUM.md buna göre yazıldı — NSSM'in kendi
penceresi (tek komut onu açıyor), başlatma `services.msc`, güvenlik duvarı
`wf.msc`. PowerShell yalnızca dosya kopyalama ve `pip install pillow` için ve
hiçbir servise dokunmuyor; belge bunu açıkça söylüyor.

Kılavuz OCR'in runbook'undan besleniyor (`PycharmProjects/OCR/KURULUM-WINDOWS.md`),
özellikle §12 "gerçek kurulumda çıkanlar": servis sarmalayıcısından önce elle
çalıştırma, bağlanma adresi, katalog yolundaki boşluk, yer tutucu API anahtarı.
Bağımlılık bölümü ise çok kısaldı — OCR'de sabitlenmiş fastapi/uvicorn/numpy/
opencv vardı, burada zorunlu bağımlılık yok.

### Yazarken çıkan iki hata

**Gövdeyi okumadan 404 dönmek bağlantıyı bozuyor.** Windows okunmamış veri
varken soket kapanınca RST atıyor; yanlış yola 6 MB'lık istek atan çağıran,
temiz bir 404 yerine `WinError 10053` görüyordu. Gövde artık okunup atılıyor.
413'te okumuyoruz (40 MB'ı reddetmek için okumak anlamsız), orada
`Connection: close` gönderiliyor.

**`/saglik` katalog satırını 5 gösteriyordu.** `Katalog` bir namedtuple;
`len()` alan sayısını sayıyordu. Doğrusu `len(kat.satirlar)` — 151.

Belgeyi koda karşı denetlerken de iki şey çıktı: `vatRate` listesinde **%8**
eksikti ve desteklenen biçimlere **BMP** yazmıştım (OpenAI kabul etmiyor).

### `receiptDescription` alanı

Kullanıcı isteği: çıktıda fişin kendisini anlatan bir alan olsun, okunabiliyorsa
fiş numarası ve kısaca ne gideri olduğu yazsın, **alan dolmazsa uygulama
çökmesin**.

Model iki ham alan veriyor (`fis_no`, `gider_ozeti`); metni **Python
birleştiriyor** — masraf kodunu ve `sira`yı modele bırakmama kararının aynısı.
`_fis_aciklamasi` her iki alanı tip kontrolünden geçiriyor: eksik, `null`, boş,
yanlış tipte (liste/sözlük/bool) ya da aşırı uzun değerlerin hepsinde ya güvenli
bir metin ya `None` dönüyor, hiçbir durumda istisna atmıyor. Alan `null` olduğunda
kaydın geri kalanı etkilenmiyor. Bedeli fiş başına ~20 çıkış tokenı.

`expenseDescription` ile karıştırılmasın diye ayrı ad: o masraf **kodunu**,
bu **belgeyi** anlatıyor.

### Araştırma: sektörde ne yapılıyor

Kullanıcı sorusuyla bir tur tarama yapıldı. Elenenler ve sebepleri:

| Fikir | Neden elendi |
|---|---|
| Karekod okuyup tutarı kaynağından almak | GİB karekod zorunluluğu **ÖKC'nin bastığı bilgi fişini kapsamıyor**. Gerçek fişe bakıldı (MACROCENTER e-Arşiv bilgi fişi): yalnızca fatura sıra numarasını taşıyan 1D barkod var, tutar yok |
| n-örnekli oylama (self-consistency) | `VARSAYILAN_SICAKLIK = 0`, örnekler arası çeşitlilik yok |
| logprobs tabanlı alan güveni | Kalibrasyon verisi ister; bizim aritmetik kapılarımız zaten daha sert sinyal |

Sırada duranlar (§7'ye taşındı): kaskat (kapı çökerse güçlü modele yükselt),
satıcı → kategori tutarlılığı, çift fiş tespiti, Structured Outputs.

### Kullanıcının reddettiği plan

Kaskat için tam bir plan yazıldı ve **kullanıcı onaylamadı**; onun yerine istem
düzeltmeleri seçildi (§5h). Plan dosyası duruyor, istenirse oradan devam edilir.
Kaskatın değerli yanı kaydedildi: yükseltme tetiği olarak **üç aritmetik kapı**
zaten elimizde — çoğu sistem bunun için güven eşiği uydurmak zorunda.
