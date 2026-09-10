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
    "bilinmiyor": "KDV okunamadı veya birden fazla KDV oranı var",
}

TARIH_BICIMI = "%Y-%m-%d"

# ------------------------------------------------------ Çıktı JSON biçimi ---
# JSON'un üst düzey anahtar adları. Soldakiler iç adlar (kod bunları kullanır),
# sağdakiler JSON'da görünen adlar — istediğiniz gibi değiştirebilirsiniz.
# Dördü de her zaman çıktıda bulunur.
UST_DUZEY_ADLARI = {
    "fis_sayisi": "receiptCount",   # fotoğrafta bulunan belge sayısı
    "kod_atanan": "codedCount",     # bunlardan kaçına masraf kodu atanabildi
    "uyarilar":   "warnings",       # fiş bazında değil, OKUMANIN TAMAMINA dair uyarılar
    "fisler":     "receipts",       # kayıtların kendisi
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
#   sira         fotoğraftaki kaçıncı fiş (1'den başlar)
#   konum        fişin fotoğraftaki yeri ("sol üst")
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
#   guven        modelin okuma güveni ("yuksek" / "orta" / "dusuk")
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
    #("index",              "sira"),
    #("position",           "konum"),
    #("supplier",           "saglayici"),
    ("expenseCode",        "kod"),
    ("expenseDescription", "aciklama"),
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
]
