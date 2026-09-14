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
    ("index", "sira"), ("part", "parca"), ("partCount", "parca_sayisi"),
    ("supplier", "saglayici"),
    ("expenseCode", "kod"), ("expenseDescription", "aciklama"),
    ("receiptDescription", "fis_aciklamasi"),
    ("date", "tarih"), ("totalAmount", "toplam"), ("vatAmount", "kdv"),
    ("vatRate", "oran"), ("category", "kategori"), ("confidence", "guven"),
    ("warnings", "uyarilar"),
]


def _fis_aciklamasi(fis):
    """Fişin insan okur özeti: "Fiş no 0013 · market alışverişi, gıda".

    İki parçadan kuruluyor: belgenin kendi numarası (okunabildiyse) ve modelin
    tek cümlelik gider özeti. İKİSİ DE modelden geliyor, yani ikisi de
    eksik/bozuk/yanlış tipte gelebilir — bu fonksiyon hiçbir durumda
    patlamıyor, en kötü ihtimalle None döner. Alanın boş kalması kaydın geri
    kalanını etkilemez: kod, tutar ve oran kendi yollarından geliyor.
    """
    parcalar = []
    no = fis.get("fis_no")
    if isinstance(no, (str, int, float)) and not isinstance(no, bool):
        no = str(no).strip()
        if no and no.lower() not in ("none", "null", "-"):
            parcalar.append(f"Fiş no {no[:40]}")
    ozet = fis.get("gider_ozeti")
    if isinstance(ozet, str) and ozet.strip():
        parcalar.append(ozet.strip()[:160])
    return " · ".join(parcalar) or None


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


# ---------------------------------------------------------------------------
# Karma KDV: belgeyi oranlara bölme
# ---------------------------------------------------------------------------
#
# Yönetici kural: karma_kdv TAVSİYEDİR, kdv_kirilimi GERÇEKTİR, aritmetik
# HAKEMDİR. Model "karma değil" deyip iki kırılım verirse bölünür; "karma" deyip
# tek kırılım verirse bölünmez. Her iki durumda uyarı yazılır.

def _oran_normalize(deger):
    """'%18' / '18' / 18.0 -> 18. Çözülemezse None."""
    if deger is None:
        return None
    if isinstance(deger, bool):          # True/False sayı sayılmasın
        return None
    sayi = metin.parse_amount(deger)
    if sayi is None:
        return None
    return int(round(sayi))


_YANLIS_METINLER = {"", "false", "hayir", "hayır", "yok", "0", "no", "none", "null"}


def _bool_normalize(deger):
    """Bayrağı okur. Model "false" diye METİN döndürürse bunu True saymayalım."""
    if isinstance(deger, str):
        return deger.strip().lower() not in _YANLIS_METINLER
    return bool(deger)


def _fis_normalize(fis):
    """Modelin belge düzeyindeki sayı alanlarını gerçek sayıya çevirir.

    Model şemayı zorlamıyor: bir tutarı "300,00" diye METİN döndürdüğünde
    aşağıdaki aritmetik TypeError fırlatıyor, istisna hepsini_isle'den dışarı
    çıkıyor ve FOTOĞRAFIN TAMAMI kayboluyordu — doğru okunmuş diğer fişler
    dahil. Parça tutarları zaten parse_amount'tan geçiyordu, belge tutarları
    geçmiyordu; bu asimetriyi kapatıyoruz.
    """
    return {**fis,
            "toplam_tutar": metin.parse_amount(fis.get("toplam_tutar")),
            "kdv_tutari": metin.parse_amount(fis.get("kdv_tutari")),
            "kdv_orani": _oran_normalize(fis.get("kdv_orani")),
            "karma_kdv": _bool_normalize(fis.get("karma_kdv"))}


def _sutun_duzelt(oran, tutar, kdv):
    """Ters okunmuş "tutar / KDV" sütunlarını yerine koyar. (tutar, kdv, uyari).

    Döküm tablosunun sütun sırası belgeden belgeye değişiyor:
    "KDV | KDV TUTARI | KDV'Lİ TOPLAM" ya da "KDV Oranı | KDV Dahil Tutar | KDV".
    tutar KDV DAHİL olduğu için her zaman KDV'den büyüktür; değilse ikisi yer
    değiştirmiş demektir. (ÖLÇÜLDÜ: KOTON fişinde model bu iki sütunu karıştırıp
    KDV hariç tutarı yazıyordu.)

    Ayrı fonksiyon çünkü aynı oranın İKİNCİ satırında da gerekiyor: düzeltmeyi
    yalnızca ilk satıra uygulamak, ters okunmuş bir ikinci satırı olduğu gibi
    toplama sokup sağlam bir bölmeyi Kapı 1'de düşürüyordu.
    """
    if tutar is None or kdv is None or kdv <= tutar:
        return tutar, kdv, None
    return kdv, tutar, (f"%{oran} satırında KDV ({kdv}) tutardan ({tutar}) büyük; "
                        f"sütunlar ters okunmuş, yer değiştirildi.")


def _kalemlerden_grupla(kalemler):
    """Kalem satırlarını KDV oranına göre toplar. (parcalar, uyarilar) döner.

    Tutarları PYTHON topluyor, modelin verdiği grup toplamı kullanılmıyor:
    10 sayıyı toplamak Python'un işi, modelin değil. İndirim satırları eksi
    tutarla geldiği için doğal olarak düşülüyor (ŞOK fişinde ölçüldü:
    indirimler sayılmazsa toplam 427,42 yerine 779,92 çıkıyor).
    """
    gruplar, uyarilar, atlanan = {}, [], 0
    for kalem in kalemler or []:
        if not isinstance(kalem, dict):
            atlanan += 1
            continue
        oran = _oran_normalize(kalem.get("oran"))
        tutar = metin.parse_amount(kalem.get("tutar"))
        if oran is None or tutar is None:
            atlanan += 1
            continue
        g = gruplar.setdefault(oran, {"oran": oran, "toplam": 0.0,
                                      "kategori": None, "kdv": None})
        g["toplam"] += tutar
        if not g["kategori"] and kalem.get("kategori"):
            g["kategori"] = kalem["kategori"]
    if atlanan:
        uyarilar.append(f"{atlanan} kalem satırı okunamadı (oran veya tutar eksik).")
    for g in gruplar.values():
        g["toplam"] = round(g["toplam"], 2)
    return [gruplar[o] for o in sorted(gruplar)], uyarilar


def kirilim_al(fis):
    """Belgeyi KDV oranı parçalarına ayırır. (parcalar, uyarilar, kaynak) döner.

    kaynak: "tablo" | "kalemler" | "tek"
    Parça: {"oran", "toplam", "kdv"|None, "kategori"|None, "turetildi": bool}
    """
    uyarilar = []
    ham = fis.get("kdv_kirilimi")
    kalemler = fis.get("kalemler")
    kaynak = (fis.get("kirilim_kaynagi") or "").strip().lower()

    parcalar = []
    if isinstance(ham, list) and ham:
        gruplar = {}
        for satir in ham:
            if not isinstance(satir, dict):
                continue
            oran = _oran_normalize(satir.get("oran"))
            tutar = metin.parse_amount(satir.get("tutar"))
            if oran is None or tutar is None:
                uyarilar.append("Kırılım satırında oran veya tutar okunamadı, atlandı.")
                continue
            kdv = metin.parse_amount(satir.get("kdv_tutari"))
            tutar, kdv, ters_uyari = _sutun_duzelt(oran, tutar, kdv)
            if ters_uyari:
                uyarilar.append(ters_uyari)
            if oran in gruplar:
                # Aynı oran iki kez yazılmışsa birleştiriyoruz; ayrı kayıt
                # üretmek aynı kodu iki kez yazmak olurdu. KDV'leri de toplamak
                # şart: yalnızca tutarı toplarsak Σ KDV eksik kalır ve Kapı 2
                # haksız yere çöküp bölmeyi iptal eder.
                uyarilar.append(f"%{oran} kırılımda iki kez geçiyor, birleştirildi.")
                onceki = gruplar[oran]
                onceki["toplam"] = round(onceki["toplam"] + tutar, 2)
                if kdv is not None:
                    onceki["kdv"] = round((onceki["kdv"] or 0) + kdv, 2)
                continue
            gruplar[oran] = {
                "oran": oran, "toplam": round(tutar, 2),
                "kdv": kdv,
                "kategori": satir.get("kategori"),
            }
        parcalar = [gruplar[o] for o in sorted(gruplar)]

    if parcalar and kaynak == "kalemler" and kalemler:
        # Model "kalemlerden türettim" diyorsa toplamı biz yeniden hesaplarız.
        yeniden, ek = _kalemlerden_grupla(kalemler)
        if yeniden:
            eski = {p["oran"]: p for p in parcalar}
            for p in yeniden:                       # oran + kategori modelden, tutar bizden
                onceki = eski.get(p["oran"])
                if onceki:
                    p["kdv"] = onceki.get("kdv")
                    p["kategori"] = p["kategori"] or onceki.get("kategori")
            parcalar, uyarilar = yeniden, uyarilar + ek

    elif parcalar and kalemler:
        # Tablo yolu: kalemleri yalnızca ÇAPRAZ KONTROL olarak kullanıyoruz.
        # Basılı döküm tablosu kalem toplamından üstündür (Migros'ta kalem
        # toplamı 4,00 TL saptı, tablo doğruydu).
        capraz, _ = _kalemlerden_grupla(kalemler)
        if capraz:
            a = round(sum(p["toplam"] for p in parcalar), 2)
            b = round(sum(p["toplam"] for p in capraz), 2)
            if abs(a - b) > ayarlar.BOLME_TOPLAM_TOLERANS_TL:
                uyarilar.append(
                    f"Kırılım tablosu {a} TL diyor, kalemlerin toplamı {b} TL. "
                    f"Tabloya güvenildi.")
        kaynak = "tablo"

    if not parcalar and kalemler:
        parcalar, ek = _kalemlerden_grupla(kalemler)
        uyarilar += ek
        kaynak = "kalemler"

    if not parcalar:
        # Kırılım yok: bugünkü tek parçalı davranış. karma_kdv True ise oran
        # zaten None gelir ve fis_havuzu eskisi gibi "Uyarı" üretir.
        return [], uyarilar, "tek"

    for p in parcalar:
        p.setdefault("turetildi", False)
        if p.get("kdv") is None and p["oran"] is not None and p["toplam"]:
            p["kdv"] = round(p["toplam"] * p["oran"] / (100 + p["oran"]), 2)
            p["turetildi"] = True
    return parcalar, uyarilar, (kaynak or "tablo")


def _parca_kendi_icinde_tutarli(parca):
    """Parçanın KDV'si kendi oranına uyuyor mu? Türetilmişse anlamsız (False)."""
    if parca.get("turetildi") or parca.get("kdv") is None or not parca.get("toplam"):
        return False
    beklenen = round(parca["toplam"] * parca["oran"] / (100 + parca["oran"]), 2)
    tolerans = max(ayarlar.KDV_TOLERANS_TL, ayarlar.KDV_TOLERANS_ORAN * beklenen)
    return abs(beklenen - parca["kdv"]) <= tolerans


def kirilim_dogrula(parcalar, belge_toplam, belge_kdv):
    """İki bağımsız denklem. (gecerli, uyarilar, sebep, beklenen, gelen) döner.

    Kapı 1 — para bütünlüğü : Σ parça tutarı == belge toplamı
    Kapı 2 — KDV bütünlüğü  : Σ parça KDV'si == belge TOPKDV'si

    İkisini birden tutturmak için model tesadüfen doğru olmak zorunda; tek
    denklem olsaydı tutarları toplama uyacak şekilde uydurabilirdi.

    Kapı 2'nin bir istisnası var: kırılımın HER satırı kendi oranıyla tutarlıysa
    (KDV'si belgeden okunmuş, türetilmemiş) ve Σ tutar belgenin toplamını
    tutturuyorsa, kırılım kendi içinde çapraz doğrulanmış demektir. Böyle bir
    durumda TOPKDV ile uyuşmazlık, TOPKDV'nin yanlış okunduğuna işaret eder —
    kırılımı öldürmek yerine uyarıyoruz.
    (ÖLÇÜLDÜ: KOTON fişinde kırılım %10->749,99/68,18 ve %20->8,00/1,33 ile
     kusursuzdu, toplamları 757,99 ve 69,51 tutuyordu; ama model belge TOPKDV'sini
     68,18 okuduğu için bölme iptal ediliyordu.)
    """
    uyarilar = []
    toplam = round(sum(p["toplam"] for p in parcalar), 2)

    if any(p["toplam"] < 0 for p in parcalar):
        return (False, ["Bir parçanın tutarı eksi çıktı; bölme yapılmadı."],
                "bolme_tutmadi", belge_toplam, toplam)

    toplam_tutuyor = False
    if belge_toplam is not None:
        if abs(toplam - belge_toplam) > ayarlar.BOLME_TOPLAM_TOLERANS_TL:
            return (False,
                    [f"Parçaların toplamı {toplam} TL, belgenin toplamı {belge_toplam} TL. "
                     f"Bölme yapılmadı."],
                    "bolme_tutmadi", belge_toplam, toplam)
        toplam_tutuyor = True
    else:
        uyarilar.append("Belgenin genel toplamı okunamadı; bölme doğrulanamadı.")

    if belge_kdv is not None:
        kdv_toplam = round(sum(p["kdv"] or 0 for p in parcalar), 2)
        sapma = round(abs(kdv_toplam - belge_kdv), 2)
        # Parça KDV'si BELGEDEN okunmuşsa Kapı 2 belgedeki iki sayıyı
        # karşılaştırır; kuruşu kuruşuna tutması beklenir. TÜRETİLMİŞSE bizim
        # aritmetiğimizi fişin TOPKDV'siyle karşılaştırıyoruz ve fişin TOPKDV'si
        # satır satır yuvarlanarak toplandığı için kayabiliyor — bu yüzden
        # tolerans genişliyor (gerekçesi ayarlar.py'de, üst sınırıyla birlikte).
        turetilmis = any(p.get("turetildi") for p in parcalar)
        tolerans = (ayarlar.BOLME_KDV_TURETILMIS_TOLERANS_TL if turetilmis
                    else ayarlar.BOLME_KDV_TOLERANS_TL)
        if sapma > ayarlar.BOLME_KDV_TOLERANS_TL and sapma <= tolerans:
            uyarilar.append(
                f"Parçaların KDV toplamı {kdv_toplam} TL, belgenin TOPKDV'si "
                f"{belge_kdv} TL — {sapma} TL fark. KDV türetildiği için bu kadarı "
                f"satır bazında yuvarlamayla açıklanabilir; bölme kabul edildi.")
        if sapma > tolerans:
            kendi_icinde_saglam = (toplam_tutuyor and len(parcalar) > 1
                                   and all(_parca_kendi_icinde_tutarli(p) for p in parcalar))
            if kendi_icinde_saglam:
                # Kırılım kendi içinde çapraz doğrulanmış ve belgenin toplamını
                # tutturuyor; şüphe TOPKDV'nin üzerinde. Bölmeyi öldürmüyoruz.
                uyarilar.append(
                    f"Parçaların KDV toplamı {kdv_toplam} TL ama belgenin TOPKDV'si "
                    f"{belge_kdv} TL okunmuş. Kırılım kendi içinde tutarlı olduğu için "
                    f"ona güvenildi; TOPKDV yanlış okunmuş olabilir.")
            else:
                return (False,
                        [f"Parçaların KDV toplamı {kdv_toplam} TL, belgenin TOPKDV'si "
                         f"{belge_kdv} TL. Bölme yapılmadı."],
                        "bolme_tutmadi", belge_kdv, kdv_toplam)

    return True, uyarilar, None, belge_toplam, toplam


def _parca_fisi(fis, parca, parca_no, parca_sayisi):
    """Bir parçayı, fis_havuzu'nun anlayacağı SENTETİK TEK ORANLI fişe çevirir.

    Böylece fis_havuzu'nun tamamı (oran listesi kontrolü, KDV aritmetiği,
    katalog araması) parçalara bedavaya uygulanıyor ve tek oranlı fiş sadece
    "N==1" durumu oluyor — ayrı bir eski davranış dalı yok.
    """
    return {**fis,
            "toplam_tutar": parca["toplam"],
            "kdv_tutari": parca["kdv"],
            "kdv_orani": parca["oran"],
            "karma_kdv": False,                  # parça artık tek oranlı
            "kategori": parca.get("kategori") or fis.get("kategori"),
            "_parca": parca_no,
            "_parca_sayisi": parca_sayisi,
            "_belge_toplam": fis.get("toplam_tutar"),
            "_belge_kdv": fis.get("kdv_tutari"),
            "_kdv_turetildi": parca.get("turetildi", False)}


def fis_havuzlari(fis, kat=None, tip=None, belge_no=None):
    """Bir BELGEDEN bir veya daha fazla havuz üretir.

    Tek oranlı belgede liste uzunluğu 1'dir ve sonuç bölme öncesiyle birebir
    aynıdır (test: "altın eşitlik").
    """
    kat = kat if kat is not None else katalog.yukle()
    fis = _fis_normalize(fis)
    fis["sira"] = belge_no if belge_no is not None else fis.get("sira")

    if not ayarlar.KARMA_KDV_BOLME:
        return [fis_havuzu(fis, kat, tip)]

    parcalar, uyarilar, _kaynak = kirilim_al(fis)

    if len(parcalar) <= 1:
        # Tek parça bölmeye değmez; belgeyi olduğu gibi işliyoruz ki tek oranlı
        # fişlerin çıktısı bugünküyle birebir aynı kalsın.
        havuz = fis_havuzu(fis, kat, tip)
        havuz["uyarilar"] = uyarilar + havuz["uyarilar"]
        havuz["uyari_var"] = bool(havuz["uyarilar"])
        return [havuz]

    gecerli, dogrulama_uyarilari, sebep, beklenen, gelen = kirilim_dogrula(
        parcalar, fis.get("toplam_tutar"), fis.get("kdv_tutari"))

    if not gecerli:
        # Kapı 1 veya 2 çöktü: kırılıma güvenilmiyor, bölme yapılmıyor.
        #
        # Ama kırılımı çöpe atmak, BELGEYİ cezalandırmak demek değil. Belge
        # kendi başına tek oranlı ve aritmetiği tutuyorsa eskiden kodlanıyordu;
        # kodlanmaya devam etmeli. Bu yüzden bölmeden ÖNCEKİ davranışa dönüp
        # kararı mevcut mantığa bırakıyoruz: karma bir belgeyse zaten "Uyarı"
        # dönecek, tek oranlı ve tutarlıysa kodunu alacak.
        #
        # (ÖLÇÜLDÜ: burada "Uyarı" dayatınca, %10'luk tek oranlı 14.826,00 TL'lik
        #  bir e-arşiv fişi -- model indirimleri düşmeden kırılım verdiği için --
        #  eskiden aldığı P.001.0013.10 kodunu kaybediyordu.)
        havuz = fis_havuzu(fis, kat, tip)
        havuz["uyarilar"] = uyarilar + dogrulama_uyarilari + havuz["uyarilar"]
        havuz["uyari_var"] = True
        if havuz["kod"] == ayarlar.KOD_YOK_ISARETI:
            # beklenen/gelen HANGİ kapının çöktüğüne göre geliyor; belge
            # toplamını sabit yazarsak Kapı 2 çökmesinde "757.99 olmalıyken
            # 757.99 çıktı" gibi anlamsız bir mesaj üretiyorduk.
            havuz["aciklama"] = _aciklama_uret(sebep, fis.get("kdv_orani"),
                                               beklenen, gelen)
        else:
            # Kod atandı ama model çelişkili bir kırılım verdi: güveni düşürüyoruz
            # ki insan gözü bu kayda ayrıca baksın.
            havuz["guven"] = "dusuk"
        return [havuz]

    # 0,00 TL'lik kırılım satırı KAYIT ÜRETMEMELİ. E-arşivlerde sık görülen
    # "%0 -> 0,00" satırı ayrı bir kayda dönüşüp gerçek bir masraf kodu alıyor,
    # recordCount/codedCount'u şişiriyor ve muhasebeye 0 TL'lik kodlu bir satır
    # gönderiyordu. Kapılar bu satırları GÖREREK geçti (toplama 0 katkı
    # verirler, yani para bütünlüğü bozulmuyor); yalnızca yazmıyoruz.
    #
    # Geriye tek parça kalırsa onu yine de yazıyoruz: burada "model karma dedi
    # ama tek satır kırılım verdi" durumundan farklı olarak İKİ KAPI da geçildi,
    # yani kırılım belgenin toplamıyla ve TOPKDV'siyle doğrulanmış durumda.
    yazilacak = [p for p in parcalar if round(p["toplam"], 2) != 0] or parcalar
    atlanan = len(parcalar) - len(yazilacak)
    if atlanan:
        uyarilar = uyarilar + [f"{atlanan} kırılım satırı 0,00 TL olduğu için "
                               f"kayıt üretilmedi."]

    # Kapı 3 bir parçayı düşürürse BÜTÜN bölme iptal. Eskiden yalnızca o parça
    # "Uyarı" alıyor, kardeşleri kodlarını koruyordu. ÖLÇÜLDÜ: gözlenen beş
    # kısmi bölmenin beşinde de kodlu kardeş YANLIŞTI — MACROCENTER 206,00
    # (doğrusu 856,16), ÇAĞRI 549,32 iki kez (doğrusu 554,81; model dört
    # sütunlu tablodan KDV hariç sütunu almış), yan yatık ölçümde ÇAĞRI 49,90
    # ve MACROCENTER 314,97. Model okuyamadığı dilimi toplam tutsun
    # diye geriye hesaplıyor: Kapı 1 geçiyor, KDV sütunu doğru okunduğu için
    # Kapı 2 de. Tutarsızlık yalnızca geriye hesaplanan parçada görünüyor ama
    # kardeşinin tutarını da güvenilmez yapıyor.
    # İptal yalnızca KDV'si OKUNMUŞ ve oranına UYMAYAN parçada: türetilmiş KDV
    # oranından hesaplandığı için sınanamaz; %18 gibi listede ya da katalogda
    # karşılığı olmayan oranlar bölmeyi iptal ETMEZ — orada kırılım doğru,
    # yalnızca kod yok.
    bozuk = next((p for p in yazilacak
                  if not p.get("turetildi") and p.get("kdv") is not None
                  and p.get("toplam") and not _parca_kendi_icinde_tutarli(p)), None)
    if bozuk is not None:
        beklenen_kdv = round(bozuk["toplam"] * bozuk["oran"] / (100 + bozuk["oran"]), 2)
        havuz = fis_havuzu(fis, kat, tip)
        havuz["uyarilar"] = (uyarilar + dogrulama_uyarilari
                             + [f"%{bozuk['oran']} parçasının KDV'si oranına uymuyor: "
                                f"{beklenen_kdv} TL beklenirken {bozuk['kdv']} TL. "
                                f"Kırılıma güvenilmedi, bölme yapılmadı."]
                             + havuz["uyarilar"])
        havuz["uyari_var"] = True
        if havuz["kod"] == ayarlar.KOD_YOK_ISARETI:
            havuz["aciklama"] = _aciklama_uret("bolme_parca_tutmuyor", bozuk["oran"],
                                               beklenen_kdv, bozuk["kdv"])
        else:
            # Tek oranlı sayılıp kodlandı ama model çelişkili bir kırılım
            # verdi: Kapı 1/2 çöküşündeki gibi insan gözü ayrıca baksın.
            havuz["guven"] = "dusuk"
        return [havuz]

    havuzlar = []
    for no, parca in enumerate(yazilacak, 1):
        # fallback=False: kullanıcı kararı — bir parçanın kategori+oranı
        # katalogda yoksa 'diger_giderler'e düşmez, "Uyarı" alır.
        havuz = fis_havuzu(_parca_fisi(fis, parca, no, len(yazilacak)),
                           kat, tip, fallback=False)
        if no == 1:
            havuz["uyarilar"] = uyarilar + dogrulama_uyarilari + havuz["uyarilar"]
            havuz["uyari_var"] = bool(havuz["uyarilar"])
        havuzlar.append(havuz)
    return havuzlar


def fis_havuzu(fis, kat=None, tip=None, fallback=True):
    """Tek bir fiş sözlüğünü DEĞER HAVUZUNA çevirir (sabit iç adlarla).

    Çıktının hangi alanları taşıyacağı burada değil cikti_olustur'da belirlenir;
    böylece aynı hesaplama hem yapılandırılabilir JSON'u hem ekran görünümünü
    besliyor.

    fis: modelin döndürdüğü kayıt (saglayici, tarih, toplam_tutar, kdv_tutari,
         kdv_orani, karma_kdv, kategori, guven ...)
    """
    kat = kat if kat is not None else katalog.yukle()
    tip = (tip or ayarlar.VARSAYILAN_TIP).strip().upper()[:1]
    # fis_havuzlari zaten normalleştiriyor ama fis_isle buraya doğrudan
    # girebiliyor; normalleştirme aynı değere ikinci kez uygulanınca değişmiyor.
    fis = _fis_normalize(fis)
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
            if not fallback:
                # Bölünmüş parçalarda fallback denenmiyor (kullanıcı kararı):
                # bir parçanın yanlış kategoriye yazılması, belge genelinde
                # olduğundan daha kolay gözden kaçar.
                uyarilar.append(f"Katalogda {tip}.{grup}.{alt} için %{oran} yok "
                                f"(mevcut: {mevcut or 'hiç'}). Kod atanamadı.")
                guven = "dusuk"
                sebep = "katalogda_yok"
            else:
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
        "parca": fis.get("_parca", 1),
        "parca_sayisi": fis.get("_parca_sayisi", 1),
        # Belge geneli: parçalarda TEKRAR EDER, toplanmamalı (bkz. ayarlar.py).
        "belge_toplam": fis.get("_belge_toplam", fis.get("toplam_tutar")),
        "belge_kdv": fis.get("_belge_kdv", fis.get("kdv_tutari")),
        "kdv_turetildi": fis.get("_kdv_turetildi", False),
        "saglayici": fis.get("saglayici"),
        # Fişin kendi kimliği ve ne gideri olduğu. Belge düzeyindedir,
        # bölünmüş belgenin HER parçasında tekrar eder (bkz. belge_toplam).
        "fis_no": fis.get("fis_no"),
        "fis_aciklamasi": _fis_aciklamasi(fis),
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


def _bozuk_kayit(belge_no, kat, tip, hata):
    """İşlenemeyen bir belgenin yerine geçen "Uyarı" kaydı.

    BOŞ bir fişten üretiliyor: havuz böylece bütün iç adları taşır ve kullanıcı
    ayarlar.MASRAF_CIKTI_ALANLARI'nda hangi alanı seçmiş olursa olsun
    cikti_olustur burada patlamaz.
    """
    havuz = fis_havuzu({}, kat, tip)
    havuz["sira"] = belge_no
    havuz["guven"] = "dusuk"
    havuz["aciklama"] = f"Belge işlenemedi, kayıt üretilemedi ({hata})"
    havuz["uyarilar"] = [f"Modelin bu belge için döndürdüğü veri işlenemedi: {hata}"]
    havuz["uyari_var"] = True
    return havuz


def hepsini_isle(cevap, tip=None, alanlar=None, beklenen_belge=None):
    """Modelin {fis_sayisi, fisler} çıktısını masraf kayıtlarına çevirir.

    alanlar verilmezse ayarlar.MASRAF_CIKTI_ALANLARI kullanılır.
    Katalog bir kez yüklenip bütün fişlerde paylaşılıyor.

    beklenen_belge: fotoğraf kaç BELGEYE kesildiyse o sayı. Uzun bir parça iki
    görsele bölündüğünde model iki yarıyı iki belge sanabilir; modelin bundan
    fazla belge döndürmesi uyarı üretiyor. None ise kontrol yapılmıyor.
    """
    fisler = cevap.get("fisler") or []
    kat = katalog.yukle()

    # Belge numarasını MODELDEN İSTEMİYORUZ: kayıtlar artık belgelerle 1:1
    # değil ve bu numara kardeş kayıtları birleştiren anahtar — sunucunun
    # kendi sayması hem daha güvenilir hem de fiş başına 4 çıkış tokeni ucuz.
    genel_uyarilar = []

    # Her belge KENDİ BAŞINA işleniyor. Tek bir bozuk kayıt yüzünden fotoğrafın
    # tamamını kaybetmiyoruz: doğru okunmuş kardeşleri ayakta tutup bunun yerine
    # bir "Uyarı" kaydı koyuyoruz.
    # (ÖLÇÜLDÜ: model bir tutarı "300,00" diye metin döndürdüğünde ya da listeye
    #  null koyduğunda istisna buradan dışarı çıkıyor, arayüzde tek satır
    #  "Fiş işlenemedi" görünüyor ve 4 fişin 4'ü birden gidiyordu.)
    havuzlar = []
    for i, f in enumerate(fisler, 1):
        try:
            if not isinstance(f, dict):
                raise TypeError(f"kayıt sözlük değil ({type(f).__name__})")
            havuzlar += fis_havuzlari(f, kat, tip, belge_no=i)
        except Exception as hata:
            genel_uyarilar.append(f"{i}. belge işlenemedi: {hata}")
            havuzlar.append(_bozuk_kayit(i, kat, tip, hata))

    # Uzun parça ikiye bölündüğünde model iki yarıyı İKİ BELGE sanabilir.
    # Aritmetik kapılar bunu göremez: üçü de TEK belgenin içini sınıyor, yani
    # uydurulmuş ikinci bir belge kendi içinde tutarlı olup kod alabilir
    # (ÖLÇÜLDÜ §5c: uydurulan işletmeler kapılardan geçmişti). Onun için sayıya
    # bakan ayrı bir uyarı var; bölme yapılmadıysa hiç sorulmuyor.
    if beklenen_belge is not None and len(fisler) > beklenen_belge:
        genel_uyarilar.append(
            f"Fotoğraf {beklenen_belge} belgeye kesilmişti ama model "
            f"{len(fisler)} belge döndürdü: bir fişin iki yarısı iki ayrı kayıt "
            f"olmuş olabilir.")

    bildirilen = cevap.get("fis_sayisi")
    if bildirilen is not None and bildirilen != len(fisler):
        # Model kendi saydığı sayıyla listesini tutturamamışsa listeye güveniyoruz
        # ama sessiz geçmiyoruz. Bu sayı BELGE sayısıdır, kayıt sayısı değil.
        genel_uyarilar.append(
            f"Model fis_sayisi={bildirilen} dedi ama listede {len(fisler)} belge var.")

    # kod_atanan, çıktıda "kod" alanı olmasa bile doğru sayılsın diye havuzdan
    # hesaplanıyor; kullanıcı alanı listeden çıkarabiliyor.
    kod_alan = sum(1 for h in havuzlar if h["kod"] != ayarlar.KOD_YOK_ISARETI)
    ozet = {"fis_sayisi": len(fisler), "kayit_sayisi": len(havuzlar),
            "kod_atanan": kod_alan, "uyarilar": genel_uyarilar}

    ad = ayarlar.UST_DUZEY_ADLARI
    eksik = [a for a in ("fis_sayisi", "kayit_sayisi", "kod_atanan", "uyarilar", "fisler")
             if a not in ad]
    if eksik:
        raise KeyError(f"ayarlar.UST_DUZEY_ADLARI içinde eksik anahtar(lar): {eksik}")

    return {
        ad["fis_sayisi"]: ozet["fis_sayisi"],
        ad["kayit_sayisi"]: ozet["kayit_sayisi"],
        ad["kod_atanan"]: ozet["kod_atanan"],
        ad["uyarilar"]: ozet["uyarilar"],
        ad["fisler"]: [cikti_olustur(h, alanlar) for h in havuzlar],
        # Ekran görünümü ve özet sabit adlara ihtiyaç duyuyor: kullanıcı üst
        # düzey adları da değiştirebildiği için arayüz bunlara bakamaz.
        # Yapılandırılabilir çıktıya karışmasınlar diye alt çizgili anahtarlarda.
        "_gorunum": [cikti_olustur(h, GORUNUM_ALANLARI) for h in havuzlar],
        "_ozet": ozet,
    }
