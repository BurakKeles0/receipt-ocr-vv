# Kararlar ve gerekçeleri

Bu dosya, projede alınan kararları **neden** alındıklarıyla birlikte tutar.
Buradaki sayıların hepsi ölçüldü; tahmin değil. Bir değeri değiştirmeden önce
ilgili maddeyi okuyun.

Kod nasıl çalışıyor sorusunun cevabı [README.md](README.md)'de. Bu dosya
"neden böyle" ve "sırada ne var" sorularının cevabı.

---

## 1. Çalışma düzeni

İki ayrı çalışma kopyası var, çakışmasınlar diye:

| Klasör | Dal | Ne için |
|---|---|---|
| `C:\Users\Burak.keles\fis_okuma` | `main` | Kararlı sürüm |
| `C:\Users\Burak.keles\fis_okuma_deneme` | `deneme` | Karma KDV ve sonrası |

`git worktree` ile ayrıldılar. Ayrı klasör şart: tek klasörde dal değiştirince
çalışan sunucunun belleğindeki Python ile diskten okuduğu HTML farklı sürüm
oluyor ve sayfa sessizce bozuluyor (bu bir kez yaşandı).

Depo: <https://github.com/BurakKeles0/fis-okuma> — **private**. İçinde şirketin
masraf kataloğu (`data/Masraf Listesi.xlsx`, 151 satır gerçek kod) ve 22 masraf
kategorisi var; public yapılacaksa önce o dosya depodan çıkarılmalı (araç
`MASRAF_KATALOGU` ortam değişkeniyle Excel'i dışarıdan okuyabiliyor).

Sunucular farklı portlarda: `main` 8765, `deneme` 8790 (`--port` ile).

`.env` gitignore'da, worktree'ye elle kopyalandı.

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
| `GORSEL_DETAYI` | `"auto"` (main'de `"high"`) | Ölçüldü: gpt-4o'da `auto` hep `high` seçiyor — 64×64'lük görselde bile ikisi de 269 token. `low` (99 token) fiş satırlarını okunamaz yapıyor. Ayarlanabilir olmaktan çıkarıldı: üç değerden ikisi ya nötr ya zararlı. |
| Görsel küçültme | **YOK** | Ölçüldü: 4032×3024 ve 2048×1536 aynı görsel için ikisi de 784 token. OpenAI zaten kendi tarafında 2048'e indiriyor. Küçültmek token kazandırmadığı gibi metni bozma riski taşıyor (OCR projesinde 1400px'te "TOPLAM" → "OPLA"). |
| `ARKA_PLAN_KIRP` | `True` | Aşağıda. |
| Varsayılan model | `gpt-4o` | **Kullanıcı kararı.** gpt-5.4 ölçümde daha iyi (ters duran fişte 4o yanlış, 5.4 doğru) ama maliyet tercihi kullanıcının. |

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
kalıyor ve elle kırpılmış fotoğraf ikinci kez kırpılmıyor.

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
| 3 — Parça | parça KDV'si oranına uyuyor mu | Bölme korunur, o parça "Uyarı" |

Kapı 2 asıl korumadır: model tutarları toplama uyacak şekilde uydursa bile aynı
anda TOPKDV denklemini de tutturmak zorunda. **İki bağımsız denklem.**

**Kapı 2'nin istisnası:** kırılımın her satırı kendi oranıyla tutarlıysa (KDV'si
belgeden okunmuş, türetilmemiş) ve Σ tutar belgenin toplamını tutturuyorsa,
kırılım kendi içinde çapraz doğrulanmış demektir; TOPKDV uyuşmazlığı TOPKDV'nin
yanlış okunduğuna işaret eder. Ölçüldü (KOTON): kırılım %10→749,99/68,18 ve
%20→8,00/1,33 ile kusursuzken model belge TOPKDV'sini 68,18 okuyordu ve Kapı 2
mükemmel bir bölmeyi iptal ediyordu.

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

---

## 6. Bilinen sınırlar

**Çok fişli fotoğraflar çalışmıyor.** 4 fişlik bir karede hiçbiri doğru
okunmuyor — hem eski hem yeni istemle aynı. Sebep çözünürlük: 3024×4032'lik
fotoğraf modele fiilen 1024×768 olarak gidiyor, dört fiş bu genişliği paylaşınca
her birine ~250 piksel düşüyor. Kırpma burada devreye girmiyor çünkü fişler
kareyi zaten dolduruyor. **Daha yüksek çözünürlüklü çekmek çözmez** (2048 sınırı
zaten devrede); kadraj çözer.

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
- MACROCENTER: parçalar 1334,06 topluyor, fiş 1338,06 — 4 TL'lik kalem kaçıyor
- Migros (eski test fişi): tarih 28/02/2023 iken 2023-02-20 okundu

---

## 7. Sırada ne var

**Bir sonraki adım: çok fişli fotoğrafı fiş fiş bölüp her birini ayrı istekte
göndermek.** Kullanıcı "oraya geçmeden önce beni bekle" dedi — **onay
bekleniyor.**

Beklenen kazanç: tek fişe kırpılmış GÜRMEN 0/3 → 3/3 olmuştu; çok fişli karede
her fişe aynı muameleyi yapmak benzer bir sıçrama getirmeli. Bedeli: istek sayısı
(dolayısıyla maliyet) fiş sayısı kadar artar. Ama bugünkü tabloda çok fişli
fotoğrafta zaten hiçbiri okunamıyor, yani karşılaştırma "pahalı ama doğru" ile
"ucuz ama kullanılamaz" arasında.

Açık sorular:
1. Muhasebe Excel'e `%18` satırları ekleyecek mi?
2. `Y` tipi kullanılıyor mu? Kullanılıyorsa `Y.001.0016` için `%1` ve `%10`
   satırları eklenmeli.
3. Aşağı akışta `index`'in benzersiz olduğunu varsayan bir entegrasyon var mı?

---

## 8. Çalışma biçimi notları

- **Varsayılanlar sorulmadan değiştirilmiyor.** Ölçüm sunulur, kararı kullanıcı
  verir. (Model varsayılanı bir kez habersiz değiştirildi, geri alındı.)
- **Testler ücretsiz/ücretli ayrımıyla.** `python test_fis.py` sahte sağlayıcıyla
  çalışır, API'ye hiç istek gitmez — şu an **155 kontrol**. Gerçek fişler
  `--gorsel` ile, her görsel bir API çağrısı.
- Her düzeltme için gerileme testi yazılıyor; gerekçe koda yorum olarak
  düşülüyor ki altı ay sonra "bu eşik neden böyle" sorusunun cevabı orada olsun.
