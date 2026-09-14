"""fis_okuma ayarları — OCR projesinden taşınan değerler.

Buradaki eşikler ve eşlemeler OCR projesinin config.py'sinden birebir alındı;
oradaki gerekçeler (ölçümler dahil) korunmuştur. Değer değiştirmek isterseniz
önce ilgili yorumu okuyun.
"""

import os

TEMEL_DIZIN = os.path.dirname(os.path.abspath(__file__))

# ------------------------------------------------------ Masraf kataloğu -----
# Excel sırayla buralarda aranır, ilk bulunan kullanılır. MASRAF_KATALOGU
# ortam değişkeni her şeyi ezer.
KATALOG_YOLLARI = [
    os.environ.get("MASRAF_KATALOGU"),
    os.path.join(TEMEL_DIZIN, "data", "Masraf Listesi.xlsx"),
]

# Kategori -> Excel'deki ExpenseCode'un orta kısmı (P.007.0005.20 -> 007/0005).
# Kod string birleştirilerek ÜRETİLMİYOR; grup + KDV oranı ile Excel'den gerçek
# satır aranıyor. Böylece model var olmayan bir masraf kodu uyduramıyor.
KATEGORI_GRUPLARI = {
    "otopark": ("007", "0005"),
    "yakit": ("014", "0001"),
    "noter": ("020", "0002"),
    "saglik": ("001", "0014"),
    "kirtasiye": ("006", "0001"),
    "terzi_kuru_temizleme": ("009", "0004"),
    "temizlik_yikama": ("005", "0001"),
    "nakliye": ("016", "0001"),
    "yurtdisi_seyahat": ("007", "0002"),
    "yurtici_seyahat": ("007", "0001"),
    "ulasim_taksi": ("007", "0004"),
    "personel_kiyafet": ("001", "0013"),
    "yemek_icecek": ("001", "0011"),
    "cep_telefonu": ("003", "0003"),
    "fotograf": ("008", "0004"),
    "tasit_bakim": ("010", "0001"),
    "bina_bakim": ("010", "0003"),
    "demirbas_bakim": ("010", "0004"),
    "temsil_agirlama": ("011", "0001"),
    "magaza_malzeme": ("012", "0001"),
    "vergi_harc": ("022", "0001"),
    "diger_giderler": ("001", "0016"),
}

FALLBACK_KATEGORI = "diger_giderler"

# Katalogda bulunan KDV oranları. 18 bilerek yok: Türkiye 18'den 20'ye geçti,
# Excel'de %18 satırı bulunmuyor. %18 okunan fiş "listede yok" uyarısı alır.
KDV_ORANLARI = (0, 1, 8, 10, 20)

# Masraf tipi: "P" personel, "Y" yönetici. Fişten okunmaz, dışarıdan verilir.
VARSAYILAN_TIP = "P"

# --- KDV tutarlılık kontrolü ----------------------------------------------
# beklenen KDV = toplam x oran / (100 + oran).  Tutmuyorsa ORAN yanlıştır.
# Tamamen aritmetik: modelin görüşüne dayanmıyor, ek API çağrısı gerektirmiyor.
#
# Neden gerekli (OCR projesinde ÖLÇÜLDÜ): ŞOK fişinde model karma KDV'yi fark
# etmedi, "%1" deyip kendinden emin oldu ve sistem sessizce YANLIŞ kod üretti.
#     TOPLAM 427,42  TOPKDV 46,60  ->  %1 olsaydı KDV 4,23 olurdu (10 kat sapma)
#
# Tolerans gevşek çünkü fişlerde satır bazında yuvarlama ve KDV sonrası indirim
# olabiliyor. Amaç kuruş avcılığı değil, "oran tamamen yanlış"ı yakalamak.
KDV_TUTARLILIK_KONTROLU = True
KDV_TOLERANS_TL = 0.5
KDV_TOLERANS_ORAN = 0.05

# --- Karma KDV'li belgeyi oranlara bölme ----------------------------------
# Market fişlerinde gıda %1, temizlik %20 olur. Eskiden böyle bir belge tek bir
# koda sığmadığı için tamamen "Uyarı" dönüyordu (ölçüldü: 15 fişin 10-11'i).
# Artık belge oranlara bölünüp her parçaya kendi kodu atanıyor — masraf kodunun
# son bileşeni zaten KDV oranı (P.001.0011.01 = Yemek %1).
#
# False yapılırsa sistem birebir eski davranışa döner; üretimde sürpriz çıkarsa
# geri alma yolu kod değişikliği gerektirmesin diye.
KARMA_KDV_BOLME = True

# Bölmenin kabul edilmesi için iki bağımsız denklem tutmalı:
#   Σ parça tutarı  == belge toplamı        (para bütünlüğü)
#   Σ parça KDV'si  == belge TOPKDV'si      (oran dağılımı bütünlüğü)
# Tutmuyorsa model bir yeri yanlış okumuştur; bölme iptal edilip tek "Uyarı"
# kaydına dönülür. Çift kayıt riskine karşı asıl koruma bu.
#
# Toleranslar dar: burada satır bazında yuvarlama değil, TOPLAM ile parçaların
# toplamı karşılaştırılıyor; bunların kuruşu kuruşuna tutması beklenir.
# (Doğrulandı — Migros: 220,85+268,19 = 489,04 = TOPLAM, 2,19+40,91 = 43,10 =
#  TOPKDV. ŞOK: 157,17+270,25 = 427,42, türetilen 1,56+45,04 = 46,60.)
BOLME_TOPLAM_TOLERANS_TL = 0.05
BOLME_KDV_TOLERANS_TL = 0.10

# Parça KDV'si belgede YAZMIYORSA sistem onu orandan türetiyor. O zaman Kapı 2
# "belgedeki iki sayı tutuyor mu" değil, "bizim aritmetiğimiz fişin TOPKDV'sini
# tutturuyor mu" sorusuna dönüyor.
#
# BİR KEZ 0,50'YE GEVŞETİLDİ, GERÇEK VERİYLE GERİ ALINDI.
# Gevşetme gerekçesi şuydu: fişin TOPKDV'si satır satır yuvarlanarak toplanıyor,
# 60 kalemde en kötü kayma 0,30 TL olabilir. Teoride doğru, pratikte yanlış:
#
#   9 gerçek fotoğrafla yapılan turda MACROCENTER fişinde model OLMAYAN bir
#   %8 dilimi uydurdu: 285,00 (%1) + 965,00 (%8) + 88,06 (%20). Toplam
#   1.338,06'yı tutturduğu için Kapı 1 geçti; türetilen KDV 88,98 iken belgenin
#   TOPKDV'si 88,80'di, yani sapma 0,18 TL. 0,50'lik tolerans bunu KABUL ETTİ
#   ve ÜÇ YANLIŞ masraf kodu üretti. 0,10 ile reddedilip tek "Uyarı" dönüyor —
#   doğru davranış.
#
# Yani 0,10-0,50 bandına gerçek hatalar düşüyor; yuvarlama payı ise pratikte o
# kadar büyümüyor (ŞOK fişinde türetilen KDV, TOPKDV'yi kuruşu kuruşuna
# tutturmuştu). Tekrar gevşetmek isteyen önce bu vakayı açıklamalı.
BOLME_KDV_TURETILMIS_TOLERANS_TL = 0.10

# --- Masraf kodu atanamadığında ------------------------------------------
# OCR projesinde ölçüldü: 16 gerçek fişin 9'unda kod atanamıyor (çoğunlukla
# karma KDV). Bu bir hata değil, sık görülen normal bir sonuç. null yerine açık
# bir uyarı metni dönüyoruz ki karşı taraf boş alana bakıp "veri gelmemiş"
# sanmasın.
KOD_YOK_ISARETI = "Uyarı"

KOD_YOK_ACIKLAMALARI = {
    "karma_kdv": "Fişte birden fazla KDV oranı var, tek masraf koduna bağlanamadı",
    "oran_okunamadi": "KDV oranı okunamadı",
    "oran_listede_yok": "Fişteki %{oran} KDV oranı masraf listesinde yok",
    "katalogda_yok": "Bu kategori ve %{oran} KDV oranı için masraf listesinde kod yok",
    "kdv_tutmuyor": "KDV tutarı orana uymuyor (%{oran} için {beklenen} TL beklenirken fişte {gelen} TL yazıyor); fişte birden fazla KDV oranı olabilir",
    "bolme_tutmadi": "Belge KDV oranlarına bölünemedi: parçaların toplamı {beklenen} TL olmalıyken {gelen} TL çıktı. Bir kalem atlanmış veya iki kez sayılmış olabilir",
    "bolme_parca_tutmuyor": "Belge KDV oranlarına bölünemedi: %{oran} parçasının KDV'si oranına uymuyor ({beklenen} TL beklenirken {gelen} TL). Model okuyamadığı dilimi toplamdan hesaplamış olabilir",
    "bilinmiyor": "KDV okunamadı veya birden fazla KDV oranı var",
}

TARIH_BICIMI = "%Y-%m-%d"

# ------------------------------------------------------ Çıktı JSON biçimi ---
# JSON'un üst düzey anahtar adları. Soldakiler iç adlar (kod bunları kullanır),
# sağdakiler JSON'da görünen adlar — istediğiniz gibi değiştirebilirsiniz.
# Dördü de her zaman çıktıda bulunur.
UST_DUZEY_ADLARI = {
    "fis_sayisi":   "receiptCount",  # fotoğrafta bulunan BELGE sayısı
    # Karma KDV'li bir belge birden fazla kayıt üretir, o yüzden bu ikisi artık
    # farklı sayılar: 1 belge -> 2 kayıt olabilir.
    "kayit_sayisi": "recordCount",   # üretilen KAYIT sayısı
    "kod_atanan":   "codedCount",    # KAYITLARDAN kaçına masraf kodu atanabildi
    "uyarilar":     "warnings",      # fiş bazında değil, OKUMANIN TAMAMINA dair uyarılar
    "fisler":       "receipts",      # kayıtların kendisi
}

# Her fiş kaydında hangi alan, hangi isimle, hangi sırayla yer alacak.
#   Soldaki  = JSON'daki anahtar (istediğiniz gibi adlandırın)
#   Sağdaki  = değerin iç adı (aşağıdaki listeden biri olmak zorunda)
#
#   Alan eklemek       -> listeye bir satır ekleyin
#   Alan çıkarmak      -> satırı silin veya başına # koyun
#   Sırayı değiştirmek -> satırı yukarı/aşağı taşıyın
#   İsmi değiştirmek   -> soldaki metni değiştirin ("date" -> "fisTarihi")
#
# Kullanılabilir iç adlar (kaynağı: masraf.fis_havuzu):
#   sira         fotoğraftaki kaçıncı BELGE (1'den başlar). SUNUCU veriyor,
#                modelden istenmiyor. Karma KDV'li bir belgenin bütün
#                parçaları AYNI numarayı taşır.
#   parca        o belgenin kaçıncı KDV parçası (1'den başlar)
#   parca_sayisi belgenin kaç parçaya bölündüğü (bölünmediyse 1)
#   belge_toplam belgenin genel toplamı — DİKKAT: bunu çıktıya koyarsanız her
#                parçada tekrar eder; toplarsanız belge birden çok kez sayılır
#   belge_kdv    belgenin TOPKDV'si (aynı uyarı geçerli)
#   kdv_turetildi bu parçanın KDV'si belgede yazmıyordu, orandan hesaplandı
#   saglayici    işletmenin ticari unvanı
#   kod          Excel'den gelen ExpenseCode (atanamadıysa KOD_YOK_ISARETI)
#   aciklama     Excel'den gelen ExpenseDescription, ya da kod yoksa sebebi
#   tarih        fiş tarihi, TARIH_BICIMI ile biçimlendirilir
#   toplam       toplam tutar (KDV dahil)
#   kdv          KDV tutarı
#   oran         KDV oranı, tam sayı (20)
#   beklenen_kdv aritmetik kontrolün hesapladığı KDV (kontrol çalışmadıysa None)
#   kategori     tespit edilen kategori ("otopark")
#   tip          masraf tipi "P" / "Y"
#   guven        okuma güveni. Modelden İSTENMİYOR (modelin özgüveni ölçümde
#                güvenilmez çıktı): "orta" başlar, kod bir sorun görürse
#                "dusuk"a çeker.
#   uyari_var    o fişte bir sorun var mı (true/false) — sebebi aciklama'da yazar
#   uyarilar     aynı sorunların uzun metinleri (liste); ayrıntı isterseniz
#
# Tanımadığı bir iç ad yazarsanız program açık bir hata mesajıyla durur.
#
# DİKKAT — oran, kod atanamadığında null döner: karma KDV'de, listede olmayan
# oranda ve KDV tutarı orana uymadığında bilerek None'a çekiliyor
# (bkz. masraf.fis_havuzu). Yani kod = "Uyarı" olan bir kayıtta oran da daima
# null olur. Bu kasıtlı: güvenmediğimiz bir oranı çıktıya koymak, muhasebenin
# ona güvenmesine yol açardı.
MASRAF_CIKTI_ALANLARI = [
    # index + part birlikte kaydın KİMLİĞİDİR. Karma KDV'li bir belge birden
    # fazla kayıt ürettiği için kayıtlar artık belgelerle 1:1 değil; bu ikisi
    # olmadan hangi satırın hangi belgeden geldiği çıktıdan anlaşılmaz.
    ("index",              "sira"),
    ("part",               "parca"),
    #("supplier",           "saglayici"),
    ("expenseCode",        "kod"),
    ("expenseDescription", "aciklama"),
    # Fişin kendi özeti: numarası (okunabildiyse) + ne gideri olduğu.
    # expenseDescription ile karıştırmayın: o, masraf KODUNUN açıklaması
    # ya da kod atanamama sebebidir. Bu alan BELGEYİ anlatır.
    # Model dolduramazsa null gelir, kaydın geri kalanı etkilenmez.
    ("receiptDescription", "fis_aciklamasi"),
    ("date",               "tarih"),
    ("totalAmount",        "toplam"),
    #("vatAmount",          "kdv"),
    ("vatRate",            "oran"),
    #("category",           "kategori"),
    #("confidence",         "guven"),
    ("hasWarning",         "uyari_var"),
    # Örnekler — başındaki # işaretini kaldırınca çıktıya eklenirler:
    # ("expenseType",      "tip"),
    # ("expectedVat",      "beklenen_kdv"),
    # ("warnings",         "uyarilar"),   # bayrak yerine uzun metinler
    # ("partCount",        "parca_sayisi"),
    # ("vatDerived",       "kdv_turetildi"),
    # DİKKAT: belge_toplam/belge_kdv her parçada TEKRAR EDER. Çıktıya koyup
    # toplarsanız aynı belgeyi birden çok kez saymış olursunuz.
    # ("documentTotal",    "belge_toplam"),
]
