"""Modelin okuduğu fişleri şirketin masraf koduna (expenseCode) bağlar.

    kategori + masraf tipi + KDV oranı  ->  Excel'den gerçek ExpenseCode satırı

Kodu MODEL ÜRETMİYOR: model yalnızca kategoriyi (sabit listeden) ve tutar/KDV/
tarihi veriyor, kodun kendisi katalog.py ile Excel'den aranıyor. Modelin var
olmayan bir masraf kodu uydurması vergiye giden bir alanda kabul edilemez.

OCR projesindeki masraf.llm_hesapla'dan taşındı; fark, burada tek fiş değil
bir fotoğraftaki BÜTÜN fişlerin işlenmesi.
"""

import ayarlar
import katalog
import metin


# Arayüzdeki kart görünümü ve komut satırı özeti bu SABİT adlarla çiziliyor.
# Kullanıcı ayarlar.MASRAF_CIKTI_ALANLARI'nı değiştirdiğinde ekran bozulmasın
# diye görünüm, yapılandırılabilir çıktıdan ayrı tutuluyor. Buradaki uyarılar
# LİSTE hâlinde: kartların altında tek tek gösteriliyorlar.
GORUNUM_ALANLARI = [
    ("index", "sira"), ("position", "konum"), ("supplier", "saglayici"),
    ("expenseCode", "kod"), ("expenseDescription", "aciklama"),
    ("date", "tarih"), ("totalAmount", "toplam"), ("vatAmount", "kdv"),
    ("vatRate", "oran"), ("category", "kategori"), ("confidence", "guven"),
    ("warnings", "uyarilar"),
]


def _aciklama_uret(sebep, oran=None, beklenen=None, gelen=None):
    """Kod atanamama sebebini kullanıcıya gösterilecek metne çevirir."""
    kalip = ayarlar.KOD_YOK_ACIKLAMALARI.get(sebep) or ayarlar.KOD_YOK_ACIKLAMALARI["bilinmiyor"]
    return kalip.format(oran=oran, beklenen=beklenen, gelen=gelen)


def cikti_olustur(havuz, alanlar=None):
    """ayarlar.MASRAF_CIKTI_ALANLARI'na göre çıktı sözlüğünü kurar.

    Tanınmayan bir iç ad yazılmışsa sessizce atlamıyoruz: yapılandırma hatası
    çıktıda eksik alan olarak görünmesin diye açık hata veriyoruz.
    """
    alanlar = ayarlar.MASRAF_CIKTI_ALANLARI if alanlar is None else alanlar
    tanimsiz = [ic for _, ic in alanlar if ic not in havuz]
    if tanimsiz:
        raise KeyError(
            f"ayarlar.MASRAF_CIKTI_ALANLARI içinde tanınmayan alan(lar): {tanimsiz}. "
            f"Kullanılabilir adlar: {sorted(havuz)}")
    return {dis_ad: havuz[ic_ad] for dis_ad, ic_ad in alanlar}


def fis_havuzu(fis, kat=None, tip=None):
    """Tek bir fiş sözlüğünü DEĞER HAVUZUNA çevirir (sabit iç adlarla).

    Çıktının hangi alanları taşıyacağı burada değil cikti_olustur'da belirlenir;
    böylece aynı hesaplama hem yapılandırılabilir JSON'u hem ekran görünümünü
    besliyor.

    fis: modelin döndürdüğü kayıt (saglayici, tarih, toplam_tutar, kdv_tutari,
         kdv_orani, karma_kdv, kategori, guven ...)
    """
    kat = kat if kat is not None else katalog.yukle()
    tip = (tip or ayarlar.VARSAYILAN_TIP).strip().upper()[:1]
    uyarilar = []

    kategori = fis.get("kategori") or ayarlar.FALLBACK_KATEGORI
    if kategori not in ayarlar.KATEGORI_GRUPLARI:
        # Model listede olmayan bir kategori uydurduysa sessizce kabul etmiyoruz.
        uyarilar.append(f"Model '{kategori}' kategorisini verdi, listede yok; "
                        f"'{ayarlar.FALLBACK_KATEGORI}' kullanıldı.")
        kategori = ayarlar.FALLBACK_KATEGORI

    oran = fis.get("kdv_orani")
    toplam = fis.get("toplam_tutar")
    kdv_tutar = fis.get("kdv_tutari")
    guven = fis.get("guven") or "orta"

    # Sebep makine okunur tutuluyor; gösterilecek metin _aciklama_uret'te üretilir.
    sebep = None
    ham_oran = oran            # açıklamada göstermek için; oran birazdan None olabilir
    beklenen_kdv = None

    if fis.get("karma_kdv"):
        uyarilar.append("Belgede birden çok KDV oranı var; tek bir masraf koduna "
                        "sığmıyor. Oran atanmadı.")
        oran, sebep = None, "karma_kdv"

    if oran is not None and oran not in ayarlar.KDV_ORANLARI:
        uyarilar.append(f"Fişteki %{oran} oranı masraf listesinde yok "
                        f"(listedekiler: {list(ayarlar.KDV_ORANLARI)}). Kod atanamadı.")
        oran, sebep = None, "oran_listede_yok"

    # Oran ile KDV tutarı birbirini doğrulamalı. Tutmuyorsa orana güvenilmez:
    # model karma KDV'li bir fişi tek oranlı sanmış olabilir. Aritmetik kontrol,
    # modelin özgüveninden bağımsız çalışan tek güvencemiz.
    if (ayarlar.KDV_TUTARLILIK_KONTROLU and oran is not None
            and kdv_tutar is not None and toplam and toplam > 0):
        beklenen_kdv = round(toplam * oran / (100 + oran), 2)
        tolerans = max(ayarlar.KDV_TOLERANS_TL, ayarlar.KDV_TOLERANS_ORAN * beklenen_kdv)
        if abs(beklenen_kdv - kdv_tutar) > tolerans:
            uyarilar.append(
                f"KDV tutarı orana uymuyor: %{oran} için {beklenen_kdv} TL "
                f"beklenirken fişte {kdv_tutar} TL yazıyor. Orana güvenilmedi.")
            oran, sebep = None, "kdv_tutmuyor"

    satir = None
    if oran is None:
        uyarilar.append("KDV oranı belirlenemediği için masraf kodu atanamadı.")
        if sebep is None:
            sebep = "oran_okunamadi"
    else:
        grup, alt = ayarlar.KATEGORI_GRUPLARI[kategori]
        satir = katalog.kod_bul(kat, tip, grup, alt, oran)
        if satir is None:
            mevcut = katalog.oranlar(kat, tip, grup, alt)
            uyarilar.append(f"Katalogda {tip}.{grup}.{alt} için %{oran} yok "
                            f"(mevcut: {mevcut or 'hiç'}). "
                            f"'{ayarlar.FALLBACK_KATEGORI}' denendi.")
            kategori, guven = ayarlar.FALLBACK_KATEGORI, "dusuk"
            grup, alt = ayarlar.KATEGORI_GRUPLARI[kategori]
            satir = katalog.kod_bul(kat, tip, grup, alt, oran)
            if satir is None:
                uyarilar.append(f"Genel gider kodu da %{oran} için yok. Kod atanamadı.")
                sebep = "katalogda_yok"

    tarih = metin.parse_date(fis.get("tarih"))

    return {
        "sira": fis.get("sira"),
        "konum": fis.get("konum"),
        "saglayici": fis.get("saglayici"),
        # Kod atanamadığında null değil açık bir uyarı işareti dönüyoruz ki
        # karşı taraf boş alana bakıp "veri gelmemiş" sanmasın.
        "kod": satir.kod if satir else ayarlar.KOD_YOK_ISARETI,
        "aciklama": (satir.aciklama if satir
                     else _aciklama_uret(sebep, ham_oran, beklenen_kdv, kdv_tutar)),
        "tarih": tarih.strftime(ayarlar.TARIH_BICIMI) if tarih else None,
        "toplam": toplam,
        "kdv": kdv_tutar,
        # DİKKAT: kod atanamadığında oran da bilerek None. Güvenmediğimiz bir
        # oranı çıktıya koymak, muhasebenin ona güvenmesine yol açardı.
        "oran": oran,
        "beklenen_kdv": beklenen_kdv,
        "kategori": kategori,
        "tip": tip,
        "guven": guven,
        "uyarilar": uyarilar,
        # Uyarı METNİ zaten aciklama alanında (kod atanamadıysa sebebi orada
        # yazıyor); bu yüzden çıktıda tek bir bayrak yetiyor.
        "uyari_var": bool(uyarilar),
    }


def fis_isle(fis, kat=None, tip=None, alanlar=None):
    """Tek bir fişi yapılandırılmış çıktı sözlüğüne çevirir."""
    return cikti_olustur(fis_havuzu(fis, kat, tip), alanlar)


def hepsini_isle(cevap, tip=None, alanlar=None):
    """Modelin {fis_sayisi, fisler} çıktısını masraf kayıtlarına çevirir.

    alanlar verilmezse ayarlar.MASRAF_CIKTI_ALANLARI kullanılır.
    Katalog bir kez yüklenip bütün fişlerde paylaşılıyor.
    """
    fisler = cevap.get("fisler") or []
    kat = katalog.yukle()
    havuzlar = [fis_havuzu(f, kat, tip) for f in fisler]

    bildirilen = cevap.get("fis_sayisi")
    genel_uyarilar = []
    if bildirilen is not None and bildirilen != len(fisler):
        # Model kendi saydığı sayıyla listesini tutturamamışsa listeye güveniyoruz
        # ama sessiz geçmiyoruz.
        genel_uyarilar.append(
            f"Model fis_sayisi={bildirilen} dedi ama listede {len(fisler)} kayıt var.")

    # kod_atanan, çıktıda "kod" alanı olmasa bile doğru sayılsın diye havuzdan
    # hesaplanıyor; kullanıcı alanı listeden çıkarabiliyor.
    kod_alan = sum(1 for h in havuzlar if h["kod"] != ayarlar.KOD_YOK_ISARETI)
    ozet = {"fis_sayisi": len(havuzlar), "kod_atanan": kod_alan,
            "uyarilar": genel_uyarilar}

    ad = ayarlar.UST_DUZEY_ADLARI
    return {
        ad["fis_sayisi"]: ozet["fis_sayisi"],
        ad["kod_atanan"]: ozet["kod_atanan"],
        ad["uyarilar"]: ozet["uyarilar"],
        ad["fisler"]: [cikti_olustur(h, alanlar) for h in havuzlar],
        # Ekran görünümü ve özet sabit adlara ihtiyaç duyuyor: kullanıcı üst
        # düzey adları da değiştirebildiği için arayüz bunlara bakamaz.
        # Yapılandırılabilir çıktıya karışmasınlar diye alt çizgili anahtarlarda.
        "_gorunum": [cikti_olustur(h, GORUNUM_ALANLARI) for h in havuzlar],
        "_ozet": ozet,
    }
