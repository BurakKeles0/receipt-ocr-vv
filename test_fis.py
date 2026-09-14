#!/usr/bin/env python3
"""fis_okuma'nın tek test dosyası.

İKİ MOD VAR:

1) Otomatik testler — ÜCRETSİZ, varsayılan
       python test_fis.py
   Sahte bir sağlayıcıyla bütün akışı denetler; OpenAI'a hiç istek gitmez.
   Sözleşmeyi (JSON modu, uyarlama döngüsü, EXIF, KDV tutarlılık kontrolü,
   katalog araması, arayüz uçları) her değişiklikten sonra bedava doğrulamak
   için böyle.

2) Gerçek fişler — ÜCRETLİ, her görsel bir OpenAI çağrısıdır
       python test_fis.py --gorsel
       python test_fis.py --gorsel C:\\yol\\masa.jpg
       python test_fis.py --gorsel --model gpt-4o

   Görsel verilmezse aşağıdaki GORSELLER listesi kullanılır.
"""

# =============================================================================
# GERÇEK FİŞ TESTİNDE KULLANILACAK GÖRSELLER
# Göreli yollar bu dosyanın klasöründen çözülür. Kendi fotoğraflarınızı
# denemek için satır ekleyin.
# =============================================================================
GORSELLER = [
    # "data/ornek_masa.jpg",   # birden çok fişin bir arada olduğu fotoğraf
]

import argparse
import base64
import io
import json
import sys
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

KLASOR = Path(__file__).resolve().parent
sys.path.insert(0, str(KLASOR))

import ayarlar
import gpt_gorsel
import katalog
import masraf
import metin

GECTI = 0
KALDI = 0


def kontrol(ad, kosul, ayrinti=""):
    global GECTI, KALDI
    if kosul:
        GECTI += 1
        print(f"  [OK ] {ad}")
    else:
        KALDI += 1
        print(f"  [HATA] {ad}  {ayrinti}")


def baslik(metin_):
    print(f"\n{metin_}")


# --------------------------------------------------------- sahte sağlayıcı ---

SAHTE_CEVAP = {
    "fis_sayisi": 2,
    "fisler": [
        {"sira": 1, "konum": "sol üst", "saglayici": "ÖZKAN LOKANTASI",
         "tarih": "19-02-2026", "toplam_tutar": 291.50, "kdv_tutari": 26.50,
         "kdv_orani": 10, "karma_kdv": False, "kategori": "yemek_icecek",
         "gerekce": "Lokanta", "guven": "yuksek"},
        {"sira": 2, "konum": "sağ alt", "saglayici": "ISPARK A.Ş.",
         "tarih": "2026-02-21", "toplam_tutar": 90.0, "kdv_tutari": 15.0,
         "kdv_orani": 20, "karma_kdv": False, "kategori": "otopark",
         "gerekce": "Otopark", "guven": "yuksek"},
    ],
}


def sahte_saglayici(hatalar=(), icerik=None, bitis=None):
    """Sırayla verilen hataları fırlatan, sonra sabit cevap dönen transport."""
    cagrilar = []
    kalan = list(hatalar)

    def sahte(yol, key, govde=None, zaman_asimi=180):
        kayit = {k: v for k, v in (govde or {}).items() if k != "messages"}
        # Sistem mesajını ayrıca saklıyoruz: istem gerçekten modele gidiyor mu
        # diye bakabilmek için (messages'ın tamamı çok büyük, base64 içeriyor).
        for mesaj in (govde or {}).get("messages", []):
            if mesaj.get("role") == "system":
                kayit["_sistem"] = mesaj.get("content")
            for parca in mesaj.get("content") or []:
                if isinstance(parca, dict) and parca.get("type") == "image_url":
                    kayit["_detay"] = parca["image_url"].get("detail")
                    kayit["_gorsel_sayisi"] = kayit.get("_gorsel_sayisi", 0) + 1
        cagrilar.append(kayit)
        if kalan:
            kod, mesaj = kalan.pop(0)
            raise gpt_gorsel.ApiHatasi(kod, mesaj)
        secim = {"message": {"content":
            icerik if icerik is not None else json.dumps(SAHTE_CEVAP)}}
        if bitis:
            secim["finish_reason"] = bitis      # "length" = tavanda kesildi
        return {
            "model": (govde or {}).get("model"),
            "choices": [secim],
            "usage": {"prompt_tokens": 800, "completion_tokens": 120},
        }
    return sahte, cagrilar


# ------------------------------------------------------------------ testler ---

def test_metin():
    baslik("1) Metin / sayı / tarih ayrıştırma")
    kontrol("Türkçe tarih gün-ay-yıl", str(metin.parse_date("19-02-2026")) == "2026-02-19")
    kontrol("ISO tarih olduğu gibi", str(metin.parse_date("2026-02-19")) == "2026-02-19")
    kontrol("geçersiz ay None döner", metin.parse_date("35-13-2026") is None,
            metin.parse_date("35-13-2026"))
    kontrol("binlik nokta + ondalık virgül", metin.parse_amount("1.147,50") == 1147.50,
            metin.parse_amount("1.147,50"))
    kontrol("sadece nokta ondalık", metin.parse_amount("100.0") == 100.0)
    kontrol("Türkçe normalize", metin.normalize("İŞLETMESİ") == metin.normalize("ISLETMESI"))


def test_katalog():
    baslik("2) Excel katalog")
    kat = katalog.yukle()
    kontrol("katalog yüklendi", len(kat.satirlar) > 100, len(kat.satirlar))
    kontrol("otopark %20 kodu bulundu",
            katalog.kod_bul(kat, "P", "007", "0005", 20) is not None)
    kontrol("olmayan oran None döner",
            katalog.kod_bul(kat, "P", "007", "0005", 99) is None)
    kontrol("bozuk kodlar tolere edildi (sorun listesi tutuluyor)",
            isinstance(kat.sorunlar, list))
    kontrol("her kategori için grup tanımlı",
            all(k in ayarlar.KATEGORI_GRUPLARI for k in ayarlar.KATEGORI_GRUPLARI))


def test_masraf():
    baslik("3) Masraf kodu ataması ve KDV tutarlılık kontrolü")
    kat = katalog.yukle()
    # Sabit alan listesiyle çalışıyoruz: bu testler mantığı denetliyor,
    # kullanıcının ayarlar.MASRAF_CIKTI_ALANLARI tercihini değil.
    A = masraf.GORUNUM_ALANLARI

    temiz = masraf.fis_isle(SAHTE_CEVAP["fisler"][1], kat, alanlar=A)
    kontrol("temiz fiş kod aldı", temiz["expenseCode"] != ayarlar.KOD_YOK_ISARETI,
            temiz["expenseCode"])
    kontrol("tarih biçimlendi", temiz["date"] == "2026-02-21", temiz["date"])
    kontrol("oran korundu", temiz["vatRate"] == 20)

    karma = masraf.fis_isle({**SAHTE_CEVAP["fisler"][1], "karma_kdv": True}, kat, alanlar=A)
    kontrol("karma KDV kod almaz", karma["expenseCode"] == ayarlar.KOD_YOK_ISARETI)
    kontrol("karma KDV'de oran null", karma["vatRate"] is None)
    kontrol("karma KDV açıklaması anlamlı", "birden fazla" in karma["expenseDescription"].lower(),
            karma["expenseDescription"])

    # ŞOK vakası: model %1 dedi ama aritmetik 10 kat sapma gösteriyor.
    sok = masraf.fis_isle({**SAHTE_CEVAP["fisler"][1], "toplam_tutar": 427.42,
                           "kdv_tutari": 46.60, "kdv_orani": 1}, kat, alanlar=A)
    kontrol("aritmetik yanlış oranı yakaladı",
            sok["expenseCode"] == ayarlar.KOD_YOK_ISARETI, sok["expenseCode"])
    kontrol("sebep KDV uyuşmazlığı", "uymuyor" in sok["expenseDescription"].lower(),
            sok["expenseDescription"])

    # Küçük yuvarlama farkı kabul edilmeli (kuruş avcılığı yapmıyoruz).
    yuvarlama = masraf.fis_isle({**SAHTE_CEVAP["fisler"][1], "kdv_tutari": 15.25}, kat, alanlar=A)
    kontrol("küçük sapma tolere edildi",
            yuvarlama["expenseCode"] != ayarlar.KOD_YOK_ISARETI, yuvarlama["expenseCode"])

    listede_yok = masraf.fis_isle({**SAHTE_CEVAP["fisler"][1], "kdv_orani": 18}, kat, alanlar=A)
    kontrol("listede olmayan oran (%18) kod almaz",
            listede_yok["expenseCode"] == ayarlar.KOD_YOK_ISARETI)

    uydurma = masraf.fis_isle({**SAHTE_CEVAP["fisler"][1], "kategori": "uzay_yolculugu"}, kat, alanlar=A)
    kontrol("uydurma kategori fallback'e düştü",
            uydurma["category"] == ayarlar.FALLBACK_KATEGORI, uydurma["category"])

    hepsi = masraf.hepsini_isle(SAHTE_CEVAP, alanlar=A)["_ozet"]
    kontrol("iki fiş de işlendi", hepsi["fis_sayisi"] == 2, hepsi["fis_sayisi"])
    kontrol("kod_atanan sayılıyor", hepsi["kod_atanan"] == 2, hepsi["kod_atanan"])

    # Üst düzey uyarı SADECE burada doluyor: model kendi saydığı fiş sayısıyla
    # döndürdüğü liste uyuşmadığında. Listeye güveniyoruz ama sessiz geçmiyoruz.
    tutarsiz = masraf.hepsini_isle({**SAHTE_CEVAP, "fis_sayisi": 5})["_ozet"]
    kontrol("fis_sayisi tutmazsa uyarı verilir", len(tutarsiz["uyarilar"]) == 1,
            tutarsiz["uyarilar"])
    kontrol("fis_sayisi tutuyorsa uyarı yok",
            masraf.hepsini_isle(SAHTE_CEVAP)["_ozet"]["uyarilar"] == [])


def test_cikti_bicimi():
    baslik("4) Yapılandırılabilir çıktı biçimi (ayarlar.MASRAF_CIKTI_ALANLARI)")
    kat = katalog.yukle()
    havuz = masraf.fis_havuzu(SAHTE_CEVAP["fisler"][1], kat, "P")

    # Üst düzey anahtarlar ayarlar.UST_DUZEY_ADLARI'ndan geliyor.
    hepsi = masraf.hepsini_isle(SAHTE_CEVAP)
    kontrol("üst düzey anahtarlar yapılandırmadan geliyor",
            all(ayarlar.UST_DUZEY_ADLARI[a] in hepsi
                for a in ("fis_sayisi", "kod_atanan", "uyarilar", "fisler")),
            sorted(hepsi))
    kontrol("üst düzey adlar İngilizce",
            set(ayarlar.UST_DUZEY_ADLARI.values())
            == {"receiptCount", "recordCount", "codedCount", "warnings", "receipts"},
            ayarlar.UST_DUZEY_ADLARI)

    # Kullanıcının o anki yapılandırması geçerli mi? Yazım hatası olan bir iç ad
    # ancak fiş okunurken patlardı; burada bedavaya yakalıyoruz.
    kontrol("ayarlar.MASRAF_CIKTI_ALANLARI geçerli",
            all(ic in havuz for _, ic in ayarlar.MASRAF_CIKTI_ALANLARI),
            [ic for _, ic in ayarlar.MASRAF_CIKTI_ALANLARI if ic not in havuz])
    kayitlar = hepsi[ayarlar.UST_DUZEY_ADLARI["fisler"]]
    kontrol("yapılandırılan alanlar çıktıya yansıyor",
            list(kayitlar[0]) == [d for d, _ in ayarlar.MASRAF_CIKTI_ALANLARI],
            list(kayitlar[0]))

    # Ekran görünümü sabit 12 alanı taşımalı (config ne olursa olsun).
    # "position" burada YOK: konum artık modelden istenmiyor (çıkış tokeni).
    beklenen = ["index", "part", "partCount", "supplier",
                "expenseCode", "expenseDescription", "receiptDescription",
                "date", "totalAmount", "vatAmount", "vatRate", "category",
                "confidence", "warnings"]

    # Yeniden adlandırma + sıra değiştirme + alan çıkarma
    ozel = [("fisTarihi", "tarih"), ("tutar", "toplam"), ("kod", "kod")]
    cikti = masraf.cikti_olustur(havuz, ozel)
    kontrol("özel alan adları uygulandı", list(cikti) == ["fisTarihi", "tutar", "kod"], list(cikti))
    kontrol("değerler doğru taşındı",
            cikti["fisTarihi"] == "2026-02-21" and cikti["tutar"] == 90.0, cikti)

    # Listede olmayan alanlar eklenebiliyor
    ek = masraf.cikti_olustur(havuz, [("expenseType", "tip"), ("expectedVat", "beklenen_kdv")])
    kontrol("tip alanı eklenebiliyor", ek["expenseType"] == "P", ek)
    kontrol("beklenen_kdv eklenebiliyor", ek["expectedVat"] == 15.0, ek)

    # Yanlış iç ad sessizce atlanmamalı
    try:
        masraf.cikti_olustur(havuz, [("x", "boyle_bir_alan_yok")])
        kontrol("tanınmayan alan hata veriyor", False, "hata gelmedi")
    except KeyError as hata:
        kontrol("tanınmayan alan hata veriyor", "boyle_bir_alan_yok" in str(hata), hata)

    # Görünüm, çıktı yapılandırmasından bağımsız olmalı
    kontrol("_gorunum sabit adları taşıyor",
            list(hepsi["_gorunum"][0]) == beklenen, list(hepsi["_gorunum"][0]))
    ozel_sonuc = masraf.hepsini_isle(SAHTE_CEVAP, alanlar=ozel)
    ozel_kayitlar = ozel_sonuc[ayarlar.UST_DUZEY_ADLARI["fisler"]]
    kontrol("çıktı özelleşse de görünüm bozulmuyor",
            list(ozel_kayitlar[0]) == ["fisTarihi", "tutar", "kod"]
            and list(ozel_sonuc["_gorunum"][0]) == beklenen,
            (list(ozel_kayitlar[0]), list(ozel_sonuc["_gorunum"][0])))
    kontrol("kod_atanan, kod alanı çıkarılsa da doğru",
            masraf.hepsini_isle(SAHTE_CEVAP, alanlar=[("t", "toplam")])["_ozet"]["kod_atanan"] == 2)

    # uyari_var: uyarı METNİ zaten aciklama'da, çıktıda bayrak yetiyor.
    bayrak = [("hasWarning", "uyari_var")]
    temiz_h = masraf.fis_havuzu(SAHTE_CEVAP["fisler"][1], kat, "P")
    sorunlu_h = masraf.fis_havuzu({**SAHTE_CEVAP["fisler"][1], "karma_kdv": True}, kat, "P")
    kontrol("sorunsuz fişte hasWarning false",
            masraf.cikti_olustur(temiz_h, bayrak) == {"hasWarning": False})
    kontrol("sorunlu fişte hasWarning true",
            masraf.cikti_olustur(sorunlu_h, bayrak) == {"hasWarning": True})
    kontrol("sebep yine de aciklama alanında",
            "birden fazla" in sorunlu_h["aciklama"].lower(), sorunlu_h["aciklama"])

    # Çalıştırma bilgileri (model, süre, token) çıktıya sızmamalı: JSON yalnızca
    # fiş verisi taşısın, dış sisteme giden yükte gürültü olmasın.
    asil = gpt_gorsel.istek_gonder
    try:
        gpt_gorsel.istek_gonder, _ = sahte_saglayici()
        import fis_oku
        cikti, ek = fis_oku.oku("https://ornek.com/masa.jpg", api_anahtari="k", ayrinti=True)
        kontrol("çıktıda alt çizgili alan kalmadı",
                [a for a in cikti if a.startswith("_")] == [], sorted(cikti))
        kontrol("çıktı tam olarak dört anahtar",
                sorted(cikti) == sorted(ayarlar.UST_DUZEY_ADLARI.values()), sorted(cikti))
        kontrol("model/süre/token/özet ayrı pakette",
                sorted(ek) == ["bolme", "gorunum", "gruplar", "kullanim", "model", "ozet",
                               "parcalar", "saniye"], sorted(ek))
        kontrol("token bilgisi ek'te duruyor", ek["kullanim"]["giris"] == 800, ek["kullanim"])
        kontrol("ayrinti verilmezse tek sözlük döner",
                isinstance(fis_oku.oku("https://ornek.com/x.jpg", api_anahtari="k"), dict))
    finally:
        gpt_gorsel.istek_gonder = asil


def test_istek():
    baslik("6) İstek kurulumu, JSON modu, uyarlama döngüsü")
    asil = gpt_gorsel.istek_gonder
    try:
        gpt_gorsel.istek_gonder, cagrilar = sahte_saglayici()
        gpt_gorsel.sor("k", "gpt-4o", "oku", [], json_modu=True)
        kontrol("JSON modu gönderildi",
                cagrilar[0].get("response_format") == {"type": "json_object"})
        kontrol("temperature=0 varsayılan", cagrilar[0].get("temperature") == 0,
                cagrilar[0].get("temperature"))

        # Çıkış tavanı: sınırsız bırakılınca model tekrara girip kendi
        # tavanına kadar üretiyor (ÖLÇÜLDÜ: 16.384 token, tek çağrı $0,17).
        kontrol("max_tokens tavanı varsayılan olarak konuyor",
                cagrilar[0].get("max_tokens") == gpt_gorsel.VARSAYILAN_MAX_TOKEN,
                cagrilar[0].get("max_tokens"))
        gpt_gorsel.sor("k", "gpt-4o", "oku", [], max_token=123)
        kontrol("verilen max_token varsayılanı eziyor",
                cagrilar[-1].get("max_tokens") == 123, cagrilar[-1].get("max_tokens"))
        gpt_gorsel.sor("k", "gpt-4o", "oku", [], max_token=0)
        kontrol("max_token=0 tavanı kaldırıyor",
                "max_tokens" not in cagrilar[-1], cagrilar[-1])
        kontrol("tavan normal cevabın çok üstünde (ölçülen en yüksek çıkış 927)",
                gpt_gorsel.VARSAYILAN_MAX_TOKEN >= 2000,
                gpt_gorsel.VARSAYILAN_MAX_TOKEN)

        gpt_gorsel.istek_gonder, cagrilar = sahte_saglayici([
            (400, "Unsupported parameter: 'max_tokens'. Use 'max_completion_tokens'."),
            (400, "'response_format' is not supported with this model."),
            (400, "temperature does not support 0 with this model."),
        ])
        gpt_gorsel.sor("k", "inatci", "oku", [], json_modu=True, max_token=500)
        son = cagrilar[-1]
        kontrol("üç uyarlama da uygulandı",
                "max_completion_tokens" in son and "response_format" not in son
                and "temperature" not in son, son)

        gpt_gorsel.istek_gonder, cagrilar = sahte_saglayici([(404, "model does not exist")])
        try:
            gpt_gorsel.sor("k", "yok", "oku", [])
            kontrol("uyarlanamayan hata fırlatıldı", False)
        except gpt_gorsel.ApiHatasi:
            kontrol("uyarlanamayan hata fırlatıldı", len(cagrilar) == 1, len(cagrilar))
    finally:
        gpt_gorsel.istek_gonder = asil


def test_exif():
    baslik("7) EXIF dönüşü düzeltmesi")
    try:
        from PIL import Image
    except ImportError:
        kontrol("Pillow kurulu (EXIF düzeltmesi için gerekli)", False, "pip install pillow")
        return

    im = Image.new("RGB", (120, 40), (240, 240, 240))
    exif = Image.Exif()
    exif[274] = 6                      # "görüntülerken 90 derece çevir"
    tampon = io.BytesIO()
    im.save(tampon, "JPEG", exif=exif)
    egik = tampon.getvalue()

    duzgun, mime = gpt_gorsel.exif_duzelt_bayt(egik, "image/jpeg")
    kontrol("EXIF uygulandı, boyut takas edildi",
            Image.open(io.BytesIO(duzgun)).size == (40, 120),
            Image.open(io.BytesIO(duzgun)).size)
    kontrol("düzeltilen görselde artık dönüş etiketi yok",
            Image.open(io.BytesIO(duzgun)).getexif().get(274) in (None, 1))

    # Etiketsiz görsel gereksiz yere yeniden kodlanmamalı (kalite kaybı olmasın).
    tampon2 = io.BytesIO()
    im.save(tampon2, "JPEG")
    duz = tampon2.getvalue()
    ayni, _ = gpt_gorsel.exif_duzelt_bayt(duz, "image/jpeg")
    kontrol("etiketsiz görsel olduğu gibi bırakıldı", ayni == duz)

    # data URI yolu (tarayıcıdan gelen) da düzeltilmeli.
    uri = "data:image/jpeg;base64," + base64.b64encode(egik).decode()
    sonuc = gpt_gorsel.gorseli_data_uri_yap(uri)
    govde = base64.b64decode(sonuc.split(",", 1)[1])
    kontrol("data URI yolunda da düzeltildi",
            Image.open(io.BytesIO(govde)).size == (40, 120))

    kontrol("http linki değiştirilmeden geçer",
            gpt_gorsel.gorseli_data_uri_yap("https://x.com/a.jpg") == "https://x.com/a.jpg")


def _metinli_gorsel(g, y, metin_kutusu, arka=(238, 238, 238)):
    """Belirtilen dikdörtgene yazı basılmış bir test görseli üretir.

    Arka planı da AÇIK renk yapıyoruz: fiş beyaz masada beyazdır, kırpmanın
    parlaklığa değil metin dokusuna bakması gerektiğini test etsin diye.
    """
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (g, y), arka)
    d = ImageDraw.Draw(im)
    x0, y0, x1, y1 = metin_kutusu
    d.rectangle([x0, y0, x1, y1], fill=(252, 252, 250))
    # Yazıyı kutunun GENİŞLİĞİNCE yayıyoruz: kırpma kağıdı değil METNİ arıyor,
    # dar bir yazı bloğu bıraksak kırpma haklı olarak ondan dar bir kutu bulur.
    satir = y0 + 8
    while satir < y1 - 12:
        sut = x0 + 8
        while sut < x1 - 60:
            d.text((sut, satir), "URUN %10 *12,34", fill=(10, 10, 10))
            sut += 90
        satir += 16
    return im


def _bayt(im, bicim="JPEG"):
    import io as _io
    t = _io.BytesIO()
    im.save(t, bicim, quality=95)
    return t.getvalue()


def test_kirpma():
    baslik("7) Arka planı kırpma")
    try:
        from PIL import Image
    except ImportError:
        kontrol("Pillow kurulu (kırpma için gerekli)", False, "pip install pillow")
        return

    # 1) Bol arka planlı fotoğraf: metin bölgesine kırpılmalı
    im = _metinli_gorsel(1200, 1600, (500, 300, 760, 1300))
    yeni, mime, not_ = gpt_gorsel.arka_plani_kirp(_bayt(im), "image/jpeg")
    boyut = Image.open(io.BytesIO(yeni)).size
    kontrol("bol arka planlı fotoğraf kırpıldı", boyut != (1200, 1600), boyut)
    kontrol("kırpma notu açıklayıcı", "kırpıldı" in not_, not_)
    # Metin bloğu 260x1000; kırpılan görsel onu tümüyle kapsamalı (kesmemeli)
    # ama orijinalden (1200x1600) belirgin küçük olmalı.
    kontrol("metin kenarları kesilmedi", boyut[0] >= 250 and boyut[1] >= 990, boyut)
    kontrol("boş alan gerçekten atıldı", boyut[0] < 600 and boyut[1] < 1400, boyut)

    # 2) Zaten sıkı bir görsel: tekrar kırpılmamalı (çift kırpma kalite kaybı)
    sik = _metinli_gorsel(400, 1200, (10, 10, 390, 1190))
    ayni, _, not2 = gpt_gorsel.arka_plani_kirp(_bayt(sik), "image/jpeg")
    kontrol("zaten dolu görsel kırpılmadı", "kırpacak boş alan yok" in not2, not2)

    # 3) Kapatma anahtarı
    gpt_gorsel.ARKA_PLAN_KIRP = False
    try:
        b = _bayt(im)
        kapali, _, not3 = gpt_gorsel.arka_plani_kirp(b, "image/jpeg")
        kontrol("ARKA_PLAN_KIRP=False kırpmıyor", kapali == b and "kapalı" in not3, not3)
    finally:
        gpt_gorsel.ARKA_PLAN_KIRP = True

    # 4) Bozuk veri: çökmemeli, görseli olduğu gibi geri vermeli
    bozuk = b"bu bir gorsel degil"
    geri, _, not4 = gpt_gorsel.arka_plani_kirp(bozuk, "image/jpeg")
    kontrol("bozuk veri çökmüyor, olduğu gibi dönüyor", geri == bozuk, not4)

    # 5) Boş/düz görsel: metin yok, kırpma yapılmamalı
    from PIL import Image as _I
    duz = _I.new("RGB", (800, 600), (240, 240, 240))
    dz, _, not5 = gpt_gorsel.arka_plani_kirp(_bayt(duz), "image/jpeg")
    kontrol("düz görselde kırpma yapılmıyor",
            "kırpılmadı" in not5 or dz == _bayt(duz), not5)

    # 6) Sıra: önce EXIF sonra kırpma. Ters duran bir fotoğrafın data URI yolunda
    #    hem döndürülüp hem kırpılmış olması gerekir.
    exif = Image.Exif(); exif[274] = 3          # 180 derece
    ters = _metinli_gorsel(1200, 1600, (500, 300, 760, 1300)).rotate(180)
    t = io.BytesIO(); ters.save(t, "JPEG", quality=95, exif=exif)
    uri = gpt_gorsel.gorseli_data_uri_yap(
        "data:image/jpeg;base64," + base64.b64encode(t.getvalue()).decode())
    son = Image.open(io.BytesIO(base64.b64decode(uri.split(",", 1)[1])))
    kontrol("EXIF ve kırpma birlikte uygulanıyor",
            son.size != (1200, 1600) and son.size[1] > son.size[0], son.size)

    # 7) Otsu eşiği: tek renkli histogramda çökmemeli
    kontrol("Otsu boş histogramda çökmüyor", gpt_gorsel._otsu_esigi([0] * 256) == 0)


def _seritli_gorsel(seritler, g=1200, y=1600, arka=(238, 238, 238)):
    """Yan yana fişleri taklit eden, her biri ayrı metin şeridi olan görsel.

    _metinli_gorsel'den şerit şerit kuruluyor; seritler: [(x0, y0, x1, y1), ...].
    """
    from PIL import Image
    im = Image.new("RGB", (g, y), arka)
    for x0, y0, x1, y1 in seritler:
        g_, y_ = x1 - x0, y1 - y0
        im.paste(_metinli_gorsel(g_, y_, (0, 0, g_ - 1, y_ - 1)), (x0, y0))
    return im


def test_bolme():
    baslik("13) Fotoğrafı belge belge bölme")
    try:
        from PIL import Image, ImageDraw
    except ImportError:
        kontrol("Pillow kurulu (bölme için gerekli)", False, "pip install pillow")
        return

    def uri(im):
        return "data:image/jpeg;base64," + base64.b64encode(_bayt(im)).decode()

    def boyut(data_uri):
        return Image.open(io.BytesIO(base64.b64decode(data_uri.split(",", 1)[1]))).size

    # 1) ALTIN EŞİTLİK. Tek fişli fotoğraf bölmenin N==1 durumu: çıktısı
    #    bölmesiz boru hattınınkiyle (gorseli_data_uri_yap) BİREBİR aynı olmalı.
    tek = uri(_metinli_gorsel(1200, 1600, (500, 300, 760, 1300)))
    parcalar, notu, gruplar = gpt_gorsel.gorsel_parcalari(tek)
    kontrol("tek fiş tek parça kalıyor", len(parcalar) == 1, notu)
    kontrol("tek fişte çıktı bölmesiz boru hattıyla birebir aynı",
            parcalar == [gpt_gorsel.gorseli_data_uri_yap(tek)])

    # 2) Yan yana dört fiş. Boyları farklı: parçaların sırası da sınansın.
    dort = uri(_seritli_gorsel([(60, 150, 300, 1450), (360, 150, 600, 1250),
                                (660, 150, 900, 1050), (960, 150, 1140, 850)]))
    parcalar, notu, gruplar = gpt_gorsel.gorsel_parcalari(dort)
    boylar = [boyut(p) for p in parcalar]
    kontrol("yan yana dört fiş dört parçaya bölündü", len(parcalar) == 4, notu)
    kontrol("parçalar soldan sağa sırada",
            [h for _, h in boylar] == sorted((h for _, h in boylar), reverse=True), boylar)
    kontrol("her parça tek bir şerit kadar dar", all(w < 400 for w, _ in boylar), boylar)
    kontrol("hiçbir parça orijinalden büyük değil",
            all(w <= 1200 and h <= 1600 for w, h in boylar), boylar)

    # 3) Şerit sınavının asıl işi: kendi içinde boş bantları olan TEK fiş
    #    (başlık / kalemler / toplam arası). KIRPILMAMIŞ karede sınanıyor
    #    (ARKA_PLAN_KIRP=False durumu): sınav bütün görsele göre ölçülseydi
    #    bantlar geniş karenin yanında ince şerit gibi görünüp fiş üçe bölünürdü.
    bantli = Image.new("RGB", (1200, 1600), (238, 238, 238))
    d = ImageDraw.Draw(bantli)
    d.rectangle([450, 200, 750, 1400], fill=(252, 252, 250))       # tek kağıt
    for y0, y1 in ((210, 420), (620, 1000), (1200, 1390)):          # arada boşluk
        for satir in range(y0, y1 - 12, 16):
            for sut in range(458, 690, 90):
                d.text((sut, satir), "URUN %10 *12,34", fill=(10, 10, 10))
    b = _bayt(bantli)
    _, satirlar, _ = gpt_gorsel._metin_profilleri(Image.open(io.BytesIO(b)))
    kontrol("(öncül) satır profili bu fişi gerçekten üç bloğa ayırıyor",
            len(gpt_gorsel._bloklar(satirlar)) == 3, len(gpt_gorsel._bloklar(satirlar)))
    parcalar, notu, gruplar = gpt_gorsel.belgelere_bol(b, "image/jpeg")
    kontrol("boş bantlı tek fiş kırpılmamış karede bölünmedi", len(parcalar) == 1, notu)
    kontrol("bölünmeyen görsel yeniden kodlanmadı", parcalar == [(b, "image/jpeg")])

    # 3b) Şeridin öbür ucu (BOLME_MIN_SERIT_ORANI). Tek fişe kırpılmış dar
    #     görselde kelime aralıkları boşluk sayılıp fiş ince sütunlara
    #     kesilebiliyor. Görsel test 1'deki fişin ta kendisi: kırpıldıktan
    #     sonra sütun profili onu gerçekten üç bloğa ayırıyor.
    kirpik, _, _ = gpt_gorsel.arka_plani_kirp(
        _bayt(_metinli_gorsel(1200, 1600, (500, 300, 760, 1300))), "image/jpeg")
    sutunlar, _, _ = gpt_gorsel._metin_profilleri(Image.open(io.BytesIO(kirpik)))
    kontrol("(öncül) kırpılmış tek fişin sütun profili üç bloğa ayrılıyor",
            len(gpt_gorsel._bloklar(sutunlar)) == 3, len(gpt_gorsel._bloklar(sutunlar)))
    parcalar, notu, gruplar = gpt_gorsel.belgelere_bol(kirpik, "image/jpeg")
    kontrol("tek fiş fiş olamayacak kadar ince sütunlara bölünmedi",
            len(parcalar) == 1 and "ince" in notu, notu)

    # 4) Kapatma anahtarı: birebir bölmesiz boru hattı.
    gpt_gorsel.BELGE_BOLME = False
    try:
        parcalar, notu, gruplar = gpt_gorsel.gorsel_parcalari(dort)
        kontrol("BELGE_BOLME=False iken dört fiş de tek parça, bölmesiz çıktıyla aynı",
                parcalar == [gpt_gorsel.gorseli_data_uri_yap(dort)] and "kapalı" in notu, notu)
    finally:
        gpt_gorsel.BELGE_BOLME = True

    # 5) Şüphede bölme yok. Notlar da denetleniyor: yanlış sebeple tek parça
    #    kalsaydı (ör. hiç blok bulunamasaydı) test yine geçerdi.
    izgara = _seritli_gorsel([(x, y, x + 200, y + 200)
                              for x in (100, 500, 900) for y in (200, 700, 1200)])
    parcalar, notu, gruplar = gpt_gorsel.belgelere_bol(_bayt(izgara), "image/jpeg")
    kontrol("iki eksende de bölünebilen ızgara bölünmedi (belirsiz)",
            len(parcalar) == 1 and "belirsiz" in notu, notu)
    # Şeritler kısa tutuldu: uzun olsalar fiş olamayacak kadar ince sayılır
    # ve azami parça kuralı hiç sınanmamış olurdu.
    yedi = _seritli_gorsel([(30 + i * 165, 150, 150 + i * 165, 750) for i in range(7)])
    parcalar, notu, gruplar = gpt_gorsel.belgelere_bol(_bayt(yedi), "image/jpeg")
    kontrol(f"{gpt_gorsel.BOLME_AZAMI_PARCA} parçadan fazlası bölünmedi",
            len(parcalar) == 1 and "çok fazla" in notu, notu)

    # 6) Bozuk veri ve link: çökmeden, dokunulmadan geçmeli.
    parcalar, notu, gruplar = gpt_gorsel.belgelere_bol(b"gorsel degil", "image/jpeg")
    kontrol("bozuk veri çökmüyor, olduğu gibi dönüyor",
            parcalar == [(b"gorsel degil", "image/jpeg")], notu)
    kontrol("http linki bölünmeden geçer",
            gpt_gorsel.gorsel_parcalari("https://x.com/a.jpg")[0] == ["https://x.com/a.jpg"])

    # 7) sor(gorseller_hazir=True) hazır parçaları yeniden işlemiyor.
    asil_istek, asil_hazir = gpt_gorsel.istek_gonder, gpt_gorsel.gorseli_data_uri_yap
    try:
        gpt_gorsel.istek_gonder, cagrilar = sahte_saglayici()
        hazirlanan = []
        gpt_gorsel.gorseli_data_uri_yap = lambda y_: hazirlanan.append(y_) or asil_hazir(y_)
        parcalar, _, _ = gpt_gorsel.gorsel_parcalari(dort)
        gpt_gorsel.sor("k", "gpt-4o", "oku", parcalar, gorseller_hazir=True)
        kontrol("hazır parçalar yeniden işlenmedi", hazirlanan == [], len(hazirlanan))
        kontrol("dört parça tek istekte dört görsel olarak gitti",
                len(cagrilar) == 1 and cagrilar[0].get("_gorsel_sayisi") == 4,
                [c.get("_gorsel_sayisi") for c in cagrilar])
        gpt_gorsel.sor("k", "gpt-4o", "oku", [tek])
        kontrol("varsayılan yolda görsel yine hazırlanıyor", len(hazirlanan) == 1,
                len(hazirlanan))
    finally:
        gpt_gorsel.istek_gonder, gpt_gorsel.gorseli_data_uri_yap = asil_istek, asil_hazir

    # 8) GERÇEK FOTOĞRAFLAR, ücretsiz. 23 gerçek fotoğrafın (iki tur) ve 4
    #    sentetik vakanın metin profilleri fikstürde; karar kuralı fotoğraflara
    #    ve API'ye ihtiyaç duymadan sınanıyor. 'karar' ÖLÇÜLEN karardır
    #    (KARARLAR §5d, §5e) — kural değişirse hangi fotoğrafın etkilendiği tek
    #    bakışta görünsün diye her vaka ayrı kontrol.
    fikstur = json.loads((KLASOR / "test_bolme_profilleri.json").read_text(encoding="utf-8"))
    for f in fikstur["vakalar"]:
        eksen, bloklar, notu = gpt_gorsel._bolme_ekseni(
            list(base64.b64decode(f["sutunlar"])), list(base64.b64decode(f["satirlar"])))
        n = len(bloklar) if eksen else 1
        kontrol(f"profil: {f['aciklama'][:48]} -> {f['karar']} parça",
                n == f["karar"], (f["ad"], n, notu))

    # 8b) KESİM ÇİZGİSİ GERÇEK MASAYA (BOLME_MASA_ESIGI). Blok kenarı fişin
    #     seyrek kenar metninde (sağa yaslı tutarlar, soldaki adet satırları)
    #     bitebiliyor; parça oradan masaya kadar uzatılıyor, komşu bloğa olan
    #     boşluğun ortasını geçmeden.
    p = [0] * 20 + [60] * 40 + [15] * 20 + [0] * 30 + [60] * 40 + [0] * 20
    bl = gpt_gorsel._bloklar(p)
    kontrol("(öncül) zayıf kenar metni bloğun dışında kalıyor", bl == [(20, 59), (110, 149)], bl)
    k = gpt_gorsel._parca_kutulari("x", bl, p, 1.0, len(p), 100)
    kontrol("parça sınırı zayıf metinden geçip masaya uzanıyor", k[0][2] >= 80, k)
    dolu = [0] * 20 + [60] * 40 + [15] * 50 + [60] * 40 + [0] * 20
    bl = gpt_gorsel._bloklar(dolu)
    k = gpt_gorsel._parca_kutulari("x", bl, dolu, 1.0, len(dolu), 100)
    kontrol("boşluk baştan sona zayıf metinse iki parça ortada buluşuyor, üst üste binmiyor",
            len(k) == 2 and k[0][2] <= k[1][0], k)

    # Gerçek fotoğraflarda kesilen üç kenar (14 yeni fotoğraf, KARARLAR §5e).
    # Sayılar gerçek piksel: tutar sütununun sağ kenarı, tablonun başladığı yer.
    def kutular(ad):
        f = next(v for v in fikstur["vakalar"] if v["ad"] == ad)
        s_, r_ = list(base64.b64decode(f["sutunlar"])), list(base64.b64decode(f["satirlar"]))
        eksen, bl_, _ = gpt_gorsel._bolme_ekseni(s_, r_)
        oran = min(gpt_gorsel.KIRPMA_TESPIT_KENARI / max(f["boyut"]), 1.0)
        return gpt_gorsel._parca_kutulari(eksen, bl_, s_ if eksen == "x" else r_, oran, *f["boyut"])
    k12, k18 = kutular("Image (12).jpg"), kutular("Image (18).jpg")
    kontrol("(12) ÇAĞRI parçası sağdaki tutar sütununu içeriyor (eskiden x 1141'de kesiliyordu)",
            k12[1][2] >= 1296, k12[1])
    kontrol("(12) AXİS parçası soldaki barkod/adet sütununu içeriyor (eskiden x 1632'den başlıyordu)",
            k12[2][0] <= 1600, k12[2])
    kontrol("(18) AXİS parçası tutarların son hanesini içeriyor (eskiden x 791'de bitiyordu)",
            k18[0][2] >= 806, k18[0])

    # 8c) PARÇALARA GİRMEYEN KOŞU. Kıymık süzgeci (BOLME_MIN_BLOK) eksenin
    #     %4'ünden dar koşuları atıyor ve atılan koşu HİÇBİR parçaya girmiyor:
    #     kutular blok kenarında (+pay) bitiyor, boşluğun ortasında buluşmuyor.
    #     Fiş kalınlığındaki (BOLME_MIN_SERIT_ORANI) bir koşu düşerse bölme
    #     iptal — yoksa uzun ince bir fiş sessizce kaybolurdu (KARARLAR §5).
    obur = [0] * 65 + [60] * 70 + [0] * 65        # metin bölgesi 70 -> fiş sınırı 7
    kenarda = [60] * 8 + [0] * 6 + [60] * 31 + [0] * 10 + [60] * 31 + [0] * 114
    arada = [60] * 31 + [0] * 10 + [60] * 8 + [0] * 10 + [60] * 31 + [0] * 110
    kontrol("_bloklar, _kosular'ın kıymık süzülmüş hâli",
            gpt_gorsel._bloklar(kenarda)
            == [k for k in gpt_gorsel._kosular(kenarda)
                if k[1] - k[0] >= max(2, int(len(kenarda) * gpt_gorsel.BOLME_MIN_BLOK))],
            (gpt_gorsel._kosular(kenarda), gpt_gorsel._bloklar(kenarda)))
    for ad, p in (("kenardaki", kenarda), ("bloklar arasındaki", arada)):
        kontrol(f"(öncül) {ad} fiş kalınlığında koşu kıymık süzgecine takılıyor",
                len(gpt_gorsel._kosular(p)) == 3 and len(gpt_gorsel._bloklar(p)) == 2,
                (gpt_gorsel._kosular(p), gpt_gorsel._bloklar(p)))
        eksen, _, notu = gpt_gorsel._bolme_ekseni(p, obur)
        kontrol(f"{ad} koşu fiş kalınlığındaysa bölme iptal", 
                eksen is None and "girmeyen" in notu, (eksen, notu))
    # Gürültü (fiş olamayacak kadar ince) bölmeyi ENGELLEMEMELİ: bölünen 17
    # gerçek eksenin hepsinde düşen koşu var, hepsi leke/el/kablo.
    for ad, p in (("kenardaki",
                   [60] * 4 + [0] * 10 + [60] * 31 + [0] * 10 + [60] * 31 + [0] * 114),
                  ("bloklar arasındaki",
                   [60] * 31 + [0] * 10 + [60] * 4 + [0] * 10 + [60] * 31 + [0] * 114)):
        eksen, bl, notu = gpt_gorsel._bolme_ekseni(p, obur)
        kontrol(f"{ad} koşu gürültü genişliğindeyse bölme sürüyor",
                eksen == "x" and len(bl) == 2, (eksen, notu))
    kontrol("yeni sınav gerçek fotoğrafların hiçbirini bölmekten alıkoymuyor",
            not [f["ad"] for f in fikstur["vakalar"]
                 if "girmeyen" in gpt_gorsel._bolme_ekseni(
                     list(base64.b64decode(f["sutunlar"])),
                     list(base64.b64decode(f["satirlar"])))[2]])

    # 8d) UZUN PARÇAYI İKİYE BÖLME. Parça kesildikten sonra hâlâ küçültülerek
    #     gidiyorsa (uzun kenar 2048'i aşıyor) boş bir banttan ikiye bölünüyor.
    #     ÖLÇÜLDÜ (6 fotoğraf, A/B turu): kırılımı kodlanan belge 4/15 -> 11/15,
    #     uydurma/çift belge 0, yanlış kodlanan kayıt 0 (KARARLAR §5g).
    def boyu(bayt):
        return Image.open(io.BytesIO(bayt)).size

    # Ortadan aşağıda GERÇEK bir boş bant olan uzun parça.
    uzunca = _metinli_gorsel(600, 3400, (40, 40, 560, 3360))
    ImageDraw.Draw(uzunca).rectangle([40, 1900, 560, 2100], fill=(252, 252, 250))
    ub = _bayt(uzunca)
    yarimlar = gpt_gorsel._uzun_parcayi_bol(ub, "image/jpeg")
    kontrol("uzun parça ikiye bölündü", len(yarimlar) == 2, len(yarimlar))
    (g1, y1), (g2, y2) = boyu(yarimlar[0][0]), boyu(yarimlar[1][0])
    kontrol("iki yarı BİNDİRMELİ: boyları toplamı orijinalden büyük, satır düşmüyor",
            y1 + y2 > 3400 and y1 < 3400 and y2 < 3400, (y1, y2))
    kontrol("yarıların genişliği değişmedi", g1 == g2 == 600, (g1, g2))
    # Asıl iddia: kesim bir metin satırının ortasından değil, BOŞ banttan geçiyor.
    _, satirlar_, oran_ = gpt_gorsel._metin_profilleri(Image.open(io.BytesIO(ub)))
    kesim_px = y1 - int(3400 * gpt_gorsel.UZUN_PARCA_BINDIRME / 2)
    # Profil indisi piksele int(i/oran) ile çevriliyor; geri çevirirken
    # int(px*oran) bir indis kaydırabiliyor, o yüzden px'e düşen indis aranıyor.
    kesim_i = min((k for k in range(len(satirlar_)) if int(k / oran_) == kesim_px),
                  key=lambda k: satirlar_[k])
    orta_ = len(satirlar_) // 2
    pen_ = max(1, int(len(satirlar_) * gpt_gorsel.UZUN_PARCA_ARAMA))
    pencere_ = satirlar_[max(0, orta_ - pen_):min(len(satirlar_), orta_ + pen_ + 1)]
    kontrol("kesim, arama penceresindeki EN BOŞ indise düştü",
            satirlar_[kesim_i] == min(pencere_), (satirlar_[kesim_i], min(pencere_)))
    kontrol("kesim metin yoğunluğunun çok altında (satır ortasından geçmiyor)",
            satirlar_[kesim_i] * 4 < max(pencere_), (satirlar_[kesim_i], max(pencere_)))
    kontrol("kesim ortayı değil boş bandı takip etti", kesim_px > 1800, kesim_px)

    # Eşiğin altındaki parça kesilmez.
    kisa = _bayt(_metinli_gorsel(600, 2500, (40, 40, 560, 2460)))
    kontrol("eşiğin altındaki parça kesilmiyor",
            gpt_gorsel._uzun_parcayi_bol(kisa, "image/jpeg") == [(kisa, "image/jpeg")])

    # Kazanç sınavı: GENİŞ parçada kısa kenar 768 adımına takıldığı için kesmek
    # hiç kazandırmıyor (gerçek vaka: 1482x3399 parça, detay 0,52 -> 0,52).
    kontrol("(öncül) geniş uzun parçada kesim detay kazandırmıyor",
            gpt_gorsel._detay_orani(1482, 1801) / gpt_gorsel._detay_orani(1482, 3399) < 1.01,
            (gpt_gorsel._detay_orani(1482, 3399), gpt_gorsel._detay_orani(1482, 1801)))
    genis = _bayt(_metinli_gorsel(1500, 3400, (40, 40, 1460, 3360)))
    kontrol("kazandırmayan kesim yapılmıyor",
            gpt_gorsel._uzun_parcayi_bol(genis, "image/jpeg") == [(genis, "image/jpeg")])

    # Kapatma anahtarı.
    gpt_gorsel.UZUN_PARCA_BOL = False
    try:
        kontrol("UZUN_PARCA_BOL=False iken parça birebir olduğu gibi dönüyor",
                gpt_gorsel._uzun_parcayi_bol(ub, "image/jpeg") == [(ub, "image/jpeg")])
    finally:
        gpt_gorsel.UZUN_PARCA_BOL = True

    # TEK FİŞLİ AKIŞ BİREBİR KORUNUYOR (kullanıcı kararı): uzun da olsa tek
    # belgeli fotoğraf uzun parça yoluna HİÇ girmiyor, çıktı bölmesiz boru
    # hattınınkiyle aynı kalıyor.
    tek_uzun = uri(_seritli_gorsel([(300, 150, 900, 3450)], g=1200, y=3600))
    parcalar, notu, gruplar = gpt_gorsel.gorsel_parcalari(tek_uzun)
    kontrol("uzun TEK fiş bölünmüyor, bölmesiz çıktıyla birebir aynı",
            len(parcalar) == 1 and gruplar == [1]
            and parcalar == [gpt_gorsel.gorseli_data_uri_yap(tek_uzun)], notu)

    # Uçtan uca: iki uzun fiş -> iki belge, dört görsel, gruplar eşleşiyor.
    iki_uzun = uri(_seritli_gorsel([(150, 150, 800, 3450), (1000, 150, 1650, 3450)],
                                   g=1800, y=3600))
    parcalar, notu, gruplar = gpt_gorsel.gorsel_parcalari(iki_uzun)
    kontrol("iki uzun fiş dört görsele çıktı, ikisi de kendi belgesinde",
            len(parcalar) == 4 and gruplar == [1, 1, 2, 2], (len(parcalar), gruplar, notu))
    kontrol("gruplar görsel sayısıyla aynı uzunlukta ve 1'den artıyor",
            len(gruplar) == len(parcalar) and sorted(set(gruplar)) == [1, 2], gruplar)

    # 8e) ÇİFT BELGE UYARISI. Uzun parça ikiye bölündüğünde model iki yarıyı
    #     İKİ BELGE sanabilir; üç kapının hiçbiri bunu göremez (hepsi TEK
    #     belgenin içini sınıyor, uydurulmuş ikinci belge kendi içinde tutarlı
    #     olup kod alabilir — §5c'de uydurulan işletmeler kapılardan geçmişti).
    iki_belge = {"fis_sayisi": 2, "fisler": [
        {**MIGROS, "saglayici": "A MARKET", "toplam_tutar": 100.0, "kdv_tutari": 9.09,
         "kdv_orani": 10, "karma_kdv": False, "kdv_kirilimi": [], "kalemler": []},
        {**MIGROS, "saglayici": "A MARKET", "toplam_tutar": 60.0, "kdv_tutari": 5.45,
         "kdv_orani": 10, "karma_kdv": False, "kdv_kirilimi": [], "kalemler": []}]}
    uy = masraf.hepsini_isle(iki_belge, "P", beklenen_belge=1)["_ozet"]["uyarilar"]
    kontrol("kesilen belge sayısından fazla belge dönerse uyarı var",
            any("iki yarısı" in u for u in uy), uy)
    uy = masraf.hepsini_isle(iki_belge, "P", beklenen_belge=2)["_ozet"]["uyarilar"]
    kontrol("sayı tutuyorsa uyarı yok", not any("iki yarısı" in u for u in uy), uy)
    uy = masraf.hepsini_isle(iki_belge, "P")["_ozet"]["uyarilar"]
    kontrol("kesim yapılmadıysa (beklenen_belge=None) hiç sorulmuyor",
            not any("iki yarısı" in u for u in uy), uy)

    # 9) UÇTAN UCA (fis_oku.oku, sahte sağlayıcı). Çok fişli fotoğraf TEK
    #    istekte parça sayısı kadar görsel olarak gidiyor; tek fişli
    #    fotoğrafın isteği bölmeden öncekiyle birebir aynı.
    import fis_oku
    asil_istek, asil_sor = gpt_gorsel.istek_gonder, gpt_gorsel.sor
    try:
        gpt_gorsel.istek_gonder, cagrilar = sahte_saglayici()
        gidenler = []

        def casus(*a, **k):
            gidenler.append((list(k.get("gorseller") or []), k.get("gorseller_hazir")))
            return asil_sor(*a, **k)
        gpt_gorsel.sor = casus

        _, ek = fis_oku.oku(dort, api_anahtari="k", ayrinti=True)
        kontrol("çok fişli fotoğraf tek istekte dört görsel olarak gitti (fis_oku)",
                len(cagrilar) == 1 and cagrilar[0].get("_gorsel_sayisi") == 4,
                [c.get("_gorsel_sayisi") for c in cagrilar])
        kontrol("fis_oku parçaları hazır olarak veriyor (yeniden işlenmiyor)",
                gidenler[-1][1] is True, gidenler[-1][1])
        kontrol("parçalar arayüz için ek paketinde",
                len(ek["parcalar"]) == 4 and "4 parça" in ek["bolme"], ek["bolme"])
        kontrol("gruplar her görselin hangi belgeye ait olduğunu söylüyor",
                ek["gruplar"] == [1, 2, 3, 4], ek["gruplar"])

        _, ek = fis_oku.oku(tek, api_anahtari="k", ayrinti=True)
        kontrol("tek fişli fotoğrafın isteği bölmeden öncekiyle birebir aynı (fis_oku)",
                gidenler[-1][0] == [gpt_gorsel.gorseli_data_uri_yap(tek)])
        kontrol("tek fişte ek'teki parça listesi boş", ek["parcalar"] == [], ek["bolme"])

        gpt_gorsel.BELGE_BOLME = False
        try:
            fis_oku.oku(dort, api_anahtari="k", ayrinti=True)
            kontrol("BELGE_BOLME=False iken fis_oku tek görsel yolluyor",
                    cagrilar[-1].get("_gorsel_sayisi") == 1, cagrilar[-1].get("_gorsel_sayisi"))
        finally:
            gpt_gorsel.BELGE_BOLME = True
    finally:
        gpt_gorsel.istek_gonder, gpt_gorsel.sor = asil_istek, asil_sor

    # İstemdeki savunma: yanlış bir kesim çift kayıt yerine tek kayıt üretsin.
    istem = " ".join(gpt_gorsel._dosya_oku(fis_oku.SISTEM_ISTEMI).split())
    kontrol("istem parçaların tek fotoğraftan kesildiğini anlatıyor",
            "fotoğraftan kesilmiş parçalar" in istem)
    kontrol("istem bölünmüş belge ve fiş+slip için tek kayıt diyor",
            "iki parçaya bölünmüş" in istem and "POS slibi farklı parçalarda" in istem)

    # 10) Arayüz önizlemesi: tam boy parça tarayıcıya geri gitmiyor.
    kucuk = gpt_gorsel.kucuk_resim(dort)
    kontrol("küçük resim üretildi", bool(kucuk) and kucuk.startswith("data:image/jpeg"),
            str(kucuk)[:40])
    kontrol("küçük resmin uzun kenarı sınırda",
            bool(kucuk) and max(boyut(kucuk)) <= gpt_gorsel.KUCUK_RESIM_KENARI,
            kucuk and boyut(kucuk))
    kontrol("bozuk veride küçük resim None dönüyor, çökmüyor",
            gpt_gorsel.kucuk_resim("data:image/jpeg;base64,AAAA") is None)

    # 11) GERÇEK MODEL ÇIKTISI (bedava gerileme testi). Image (6)'nın bölünmüş
    #     hâlini gpt-4o böyle okudu: 4 fiş + POS slipleri, 6 kaydın 6'sı kodlu
    #     (doğrulama turu, 2026-09-11). Bu cevabın işlenişi değişmemeli.
    #     MACROCENTER'da modelin kendi kırılımı 856,19 / 481,87; Python
    #     kalemlerden 856,16 / 481,90 buluyor — fişte yazan bu. GÜRMEN tek
    #     oranlı olduğu için modelin (eksik) kalem listesi yok sayılıyor.
    def kalem(oran, *tutarlar):
        return [{"oran": oran, "tutar": t} for t in tutarlar]

    gercek = {"fis_sayisi": 4, "fisler": [
        {"saglayici": "KOTON MAG.TEKSTIL SAN VE TIC.A.S.", "tarih": "2026-08-25",
         "toplam_tutar": 757.99, "kdv_tutari": 69.51, "kdv_orani": None,
         "karma_kdv": True, "kategori": "personel_kiyafet", "kirilim_kaynagi": "tablo",
         "kdv_kirilimi": [
             {"oran": 10, "tutar": 749.99, "kdv_tutari": 68.18, "kategori": "personel_kiyafet"},
             {"oran": 20, "tutar": 8.0, "kdv_tutari": 1.33, "kategori": "personel_kiyafet"}],
         "kalemler": []},
        {"saglayici": "MIGROS TICARET A.S.", "tarih": "2026-08-26",
         "toplam_tutar": 1338.06, "kdv_tutari": 88.8, "kdv_orani": None,
         "karma_kdv": True, "kategori": "yemek_icecek", "kirilim_kaynagi": "kalemler",
         "kdv_kirilimi": [
             {"oran": 1, "tutar": 856.19, "kdv_tutari": None, "kategori": "yemek_icecek"},
             {"oran": 20, "tutar": 481.87, "kdv_tutari": None, "kategori": "temizlik_yikama"}],
         "kalemler": kalem(1, 285.0, 86.22, 169.97, 314.97) + kalem(20, 239.95, 239.95, 2.0)},
        {"saglayici": "ERGUNEY TURIZM SAN.TIC. LTD.STI.", "tarih": "2026-07-25",
         "toplam_tutar": 140.25, "kdv_tutari": 12.75, "kdv_orani": 10,
         "karma_kdv": False, "kategori": "yemek_icecek", "kirilim_kaynagi": "tablo",
         "kdv_kirilimi": [
             {"oran": 10, "tutar": 140.25, "kdv_tutari": 12.75, "kategori": "yemek_icecek"}],
         "kalemler": []},
        {"saglayici": "GURMEN GIYIM SANAYI VE TIC.A.S.", "tarih": "2026-07-02",
         "toplam_tutar": 14826.0, "kdv_tutari": 1347.82, "kdv_orani": 10,
         "karma_kdv": False, "kategori": "personel_kiyafet", "kirilim_kaynagi": "kalemler",
         "kdv_kirilimi": [
             {"oran": 10, "tutar": 14826.0, "kdv_tutari": 1347.82, "kategori": "personel_kiyafet"}],
         "kalemler": kalem(10, 1995.0, -598.5, 2995.0, -898.5, 10195.0, -4498.5)},
    ]}
    s = masraf.hepsini_isle(gercek, "P")
    g, oz = s["_gorunum"], s["_ozet"]
    kontrol("gerçek 4 fiş: 4 belge, 6 kayıt, 6'sı kodlu",
            (oz["fis_sayisi"], oz["kayit_sayisi"], oz["kod_atanan"]) == (4, 6, 6), oz)
    kontrol("gerçek 4 fiş: kimlikler (index.part) sıralı",
            [(r["index"], r["part"]) for r in g]
            == [(1, 1), (1, 2), (2, 1), (2, 2), (3, 1), (4, 1)],
            [(r["index"], r["part"]) for r in g])
    kontrol("gerçek 4 fiş: kodlar ve tutarlar (MACROCENTER Python toplamıyla)",
            [(r["expenseCode"], r["totalAmount"]) for r in g] == [
                ("P.001.0013.10", 749.99), ("P.001.0013.20", 8.0),
                ("P.001.0011.01", 856.16), ("P.005.0001.20", 481.9),
                ("P.001.0011.10", 140.25), ("P.001.0013.10", 14826.0)],
            [(r["expenseCode"], r["totalAmount"]) for r in g])
    belge_toplami = {}
    for r in g:
        belge_toplami[r["index"]] = round(belge_toplami.get(r["index"], 0) + r["totalAmount"], 2)
    kontrol("gerçek 4 fiş: her belgenin kayıtları belge toplamını tam bir kez veriyor",
            belge_toplami == {1: 757.99, 2: 1338.06, 3: 140.25, 4: 14826.0}, belge_toplami)


def test_arayuz():
    baslik("9) Arayüz sunucusu")
    import arayuz
    asil = gpt_gorsel.istek_gonder
    sunucu = None
    try:
        arayuz.API_ANAHTARI = "sk-test"
        gpt_gorsel.istek_gonder, cagrilar = sahte_saglayici(icerik="merhaba")

        sunucu = ThreadingHTTPServer(("127.0.0.1", 0), arayuz.Sunucu)
        threading.Thread(target=sunucu.serve_forever, daemon=True).start()
        kok = f"http://127.0.0.1:{sunucu.server_address[1]}"

        with urllib.request.urlopen(kok + "/", timeout=10) as c:
            sayfa = c.read()
        kontrol("ana sayfa geldi", b'id="birakma"' in sayfa and b'id="gonder"' in sayfa)
        # Arayüz sadeleşti: prompt, sistem mesajı, küçültme/JSON/fiş modu
        # kutucukları kaldırıldı. Hepsi sabit olduğu için geri sızmamalılar.
        for kalinti in (b'id="prompt"', b'id="kucult"', b'id="jsonModu"',
                        b'id="fisModu"', b'id="detay"'):
            kontrol(f"kaldırılan alan geri gelmemiş: {kalinti.decode()}",
                    kalinti not in sayfa)
        kontrol("sistem istemi kutusu sayfada", b'id="sistem"' in sayfa)

        kontrol("JSON görünümü düğmeleri sayfada",
                b'id="gorunumJson"' in sayfa and b'id="gorunumListe"' in sayfa)
        kontrol("JSON indirme düğmesi sayfada", b'id="indir"' in sayfa)
        kontrol("parça şeridi arayüzde çiziliyor", b"parca-serit" in sayfa)

        istek = urllib.request.Request(
            kok + "/api/sor",
            data=json.dumps({"prompt": "test", "gorseller": [], "json_modu": True}).encode(),
            headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(istek, timeout=10) as c:
            veri = json.loads(c.read())
        kontrol("cevap döndü", veri.get("metin") == "merhaba", veri)
        kontrol("json_modu sunucuya geçti",
                cagrilar[-1].get("response_format") == {"type": "json_object"})

        istek = urllib.request.Request(
            kok + "/api/sor",
            data=json.dumps({"prompt": "x", "gorseller": [r"C:\Windows\win.ini"]}).encode(),
            headers={"Content-Type": "application/json"})
        try:
            urllib.request.urlopen(istek, timeout=10)
            kontrol("yerel dosya yolu reddedildi", False)
        except urllib.error.HTTPError as h:
            kontrol("yerel dosya yolu reddedildi", h.code == 400, h.code)

        # --- fiş modu ucu ---
        # cagrilar'i da yeniliyoruz: eskisini tutarsak bu noktadan sonraki
        # çağrılar hiç kaydedilmez ve testler eski kayda bakar.
        gpt_gorsel.istek_gonder, cagrilar = sahte_saglayici(icerik=json.dumps(SAHTE_CEVAP))
        minik = ("data:image/jpeg;base64,/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDAAoHBwgHBgoICAgLCgoL"
                 "DhgQDg0NDh0VFhEYIx8lJCIfIiEmKzcvJik0KSEiMEExNDk7Pj4+JS5ESUM8SDc9Pjv/wAARCAAB"
                 "AAEDASIAAhEBAxEB/8QAFQABAQAAAAAAAAAAAAAAAAAAAAn/xAAUEAEAAAAAAAAAAAAAAAAAAAAA"
                 "/8QAFQEBAQAAAAAAAAAAAAAAAAAAAAX/xAAUEQEAAAAAAAAAAAAAAAAAAAAA/9oADAMBAAIRAxEA"
                 "PwCdABmX/9k=")
        istek = urllib.request.Request(
            kok + "/api/fis",
            data=json.dumps({"gorseller": [minik], "tip": "P"}).encode(),
            headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(istek, timeout=20) as c:
            veri = json.loads(c.read())
        kontrol("fiş modu sonuç döndü", "fis" in veri, veri)
        if "fis" in veri:
            ad = ayarlar.UST_DUZEY_ADLARI
            kontrol("iki fiş de işlendi", veri["fis"][ad["fis_sayisi"]] == 2, veri["fis"])
            kontrol("masraf kodu atandı", veri["fis"][ad["kod_atanan"]] == 2, veri["fis"])
            kontrol("kayıtlar expenseCode taşıyor",
                    all("expenseCode" in f for f in veri["fis"][ad["fisler"]]))
            # Arayüz sabit adlı özet ve görünüm paketlerini ayrıca almalı:
            # kullanıcı üst düzey adları değiştirdiğinde ekran bozulmasın diye.
            kontrol("özet sabit adlarla ayrıca geliyor",
                    veri.get("ozet", {}).get("fis_sayisi") == 2, veri.get("ozet"))
            kontrol("görünüm İngilizce sabit adlarla geliyor",
                    all(a in veri["gorunum"][0] for a in ("index", "supplier", "warnings")),
                    list(veri["gorunum"][0]))
            kontrol("bölünmeyen fotoğrafta parça önizlemesi gelmiyor",
                    veri.get("parcalar") == [], veri.get("parcalar"))

        # Bölünen fotoğrafın parçaları küçük resim olarak geliyor: kullanıcı
        # yanlış bir kesimi görsün. Tam boy geri gönderilmiyor.
        seritli = "data:image/jpeg;base64," + base64.b64encode(_bayt(_seritli_gorsel(
            [(60, 150, 300, 1450), (360, 150, 600, 1250),
             (660, 150, 900, 1050), (960, 150, 1140, 850)]))).decode()
        istek = urllib.request.Request(
            kok + "/api/fis", data=json.dumps({"gorseller": [seritli]}).encode(),
            headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(istek, timeout=30) as c:
            veri = json.loads(c.read())
        parca = veri.get("parcalar") or []
        kontrol("bölünen fotoğrafın dört parçası küçük resim olarak geldi",
                len(parca) == 4, len(parca))
        kontrol("küçük resimler gerçekten küçük (tam boy geri gönderilmiyor)",
                parca and all(len(p) < 100_000 for p in parca), [len(p) for p in parca])
        # Etiketler grup numarasından çiziliyor; küçük resim üretilemeyen parça
        # elenirken numarası da elenmezse kalan resimler yanlış belgeyi gösterir.
        kontrol("gruplar küçük resimlerle aynı uzunlukta geldi",
                len(veri.get("gruplar") or []) == len(parca),
                (len(veri.get("gruplar") or []), len(parca)))

        # /api/istem dosyadaki metni veriyor mu?
        with urllib.request.urlopen(kok + "/api/istem", timeout=10) as c:
            istem = json.loads(c.read())
        kontrol("/api/istem dosyadaki istemi döndürüyor",
                "BELGELERİ AYIRMA" in istem.get("sistem", ""), list(istem))

        def fis_iste(govde):
            istek = urllib.request.Request(
                kok + "/api/fis", data=json.dumps(govde).encode(),
                headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(istek, timeout=20) as c:
                c.read()
            return cagrilar[-1].get("_sistem") or ""

        # Kutuya yazılan istem gerçekten modele gidiyor mu?
        kontrol("özel sistem istemi modele iletildi",
                fis_iste({"gorseller": [minik], "sistem": "DENEME ISTEMI"}) == "DENEME ISTEMI")
        # Boş bırakılırsa dosyadaki kullanılmalı
        kontrol("boş bırakılınca dosyadaki istem kullanıldı",
                "BELGELERİ AYIRMA" in fis_iste({"gorseller": [minik], "sistem": ""}))
        # Hiç gönderilmezse (komut satırı gibi) yine dosyadaki
        kontrol("sistem alanı hiç yoksa dosyadaki istem kullanıldı",
                "BELGELERİ AYIRMA" in fis_iste({"gorseller": [minik]}))

        # Görsel detayı artık ayarlanabilir değil: tek kaynak GORSEL_DETAYI.
        # İstemci ne gönderirse göndersin o sabit değer gitmeli. Değerin
        # KENDİSİNİ sabitlemiyoruz; ayarı değiştirmek testi kırmasın.
        fis_iste({"gorseller": [minik]})
        kontrol("detay ayardaki sabit değerle gidiyor",
                cagrilar[-1].get("_detay") == gpt_gorsel.GORSEL_DETAYI,
                (cagrilar[-1].get("_detay"), gpt_gorsel.GORSEL_DETAYI))
        fis_iste({"gorseller": [minik], "detay": "low"})
        kontrol("istemci detay göndermeye çalışsa da yok sayılıyor",
                cagrilar[-1].get("_detay") == gpt_gorsel.GORSEL_DETAYI,
                cagrilar[-1].get("_detay"))
        kontrol("GORSEL_DETAYI geçerli bir değer (yazım hatası koruması)",
                gpt_gorsel.GORSEL_DETAYI in ("auto", "low", "high"),
                gpt_gorsel.GORSEL_DETAYI)

        istek = urllib.request.Request(
            kok + "/api/fis", data=json.dumps({"gorseller": []}).encode(),
            headers={"Content-Type": "application/json"})
        try:
            urllib.request.urlopen(istek, timeout=10)
            kontrol("fiş modu görselsiz reddedildi", False)
        except urllib.error.HTTPError as h:
            kontrol("fiş modu görselsiz reddedildi", h.code == 400, h.code)
    finally:
        gpt_gorsel.istek_gonder = asil
        if sunucu:
            sunucu.shutdown()
            sunucu.server_close()


def test_servis():
    baslik("9b) Servis ucu (servis.py — arayüzsüz)")
    import servis
    asil = gpt_gorsel.istek_gonder
    sunucu = None
    try:
        servis.API_ANAHTARI = "sk-test"
        gpt_gorsel.istek_gonder, cagrilar = sahte_saglayici()

        sunucu = ThreadingHTTPServer(("127.0.0.1", 0), servis.Sunucu)
        threading.Thread(target=sunucu.serve_forever, daemon=True).start()
        kok = f"http://127.0.0.1:{sunucu.server_address[1]}"

        def iste(govde, yol="/fis"):
            """(HTTP kodu, cevap, başlıklar); hata kodunda da patlamaz."""
            istek_ = urllib.request.Request(
                kok + yol, data=json.dumps(govde).encode(),
                headers={"Content-Type": "application/json"})
            try:
                with urllib.request.urlopen(istek_, timeout=20) as c:
                    return c.status, json.loads(c.read()), dict(c.headers)
            except urllib.error.HTTPError as h:
                return h.code, json.loads(h.read() or b"{}"), dict(h.headers)

        jpeg = base64.b64encode(b"\xff\xd8\xff" + b"x" * 40).decode()

        # Hatalar GERÇEK durum kodu döndürmeli: çağıran sistem yeniden deneme
        # kararını koda göre veriyor (4xx düzeltilmeden gönderilmemeli).
        for ad, govde, bek_kod, bek_hata in (
                ("image yok", {"expenseType": "p"}, 400, "IMAGE_YOK"),
                ("image boşluk", {"image": "  ", "expenseType": "p"}, 400, "IMAGE_YOK"),
                ("expenseType yok", {"image": jpeg}, 400, "EXPENSETYPE_GECERSIZ"),
                ("expenseType geçersiz", {"image": jpeg, "expenseType": "z"},
                 400, "EXPENSETYPE_GECERSIZ"),
                ("base64 bozuk", {"image": "!!!", "expenseType": "p"}, 400, "IMAGE_BOZUK"),
                ("görsel değil", {"image": base64.b64encode(b"duz metin" * 4).decode(),
                                  "expenseType": "p"}, 415, "IMAGE_TANINMADI"),
                # BMP'yi TANIYORUZ ama OpenAI kabul etmiyor. Tanımasaydık biçim
                # kontrolünden geçip 502 MODEL_HATASI'na dönerdi ve çağıran onu
                # "tekrar denenebilir" sanıp boşuna yeniden denerdi.
                ("BMP", {"image": base64.b64encode(b"BM" + b"x" * 60).decode(),
                         "expenseType": "p"}, 415, "IMAGE_TANINMADI"),
                ("HEIC", {"image": base64.b64encode(
                    b"\x00\x00\x00\x18ftypheic" + b"x" * 40).decode(),
                    "expenseType": "y"}, 415, "IMAGE_TANINMADI")):
            kod_, cevap_, _ = iste(govde)
            kontrol(f"servis hatası doğru: {ad}",
                    kod_ == bek_kod and (cevap_.get("error") or {}).get("code") == bek_hata,
                    (kod_, cevap_))

        for bicim, imza in (("HEIC", b"\x00\x00\x00\x18ftypheic" + b"x" * 40),
                            ("BMP", b"BM" + b"x" * 60)):
            _, cevap_, _ = iste({"image": base64.b64encode(imza).decode(),
                                 "expenseType": "p"})
            kontrol(f"{bicim} mesajı biçimi adıyla söylüyor ve ne yapılacağını yazıyor",
                    bicim in (cevap_.get("error") or {}).get("message", "")
                    and "JPEG" in (cevap_.get("error") or {}).get("message", ""), cevap_)

        kontrol("expenseType yazımları kabul ediliyor (p/P/personel/y/Y/yonetici/YÖNETİCİ)",
                all(servis.masraf_tipi(t) in ("P", "Y")
                    for t in ("p", "P", "personel", "y", "Y", "yonetici", "YÖNETİCİ")))
        kontrol("tanınmayan expenseType None", servis.masraf_tipi("z") is None)

        # Başarılı çağrı: cevapta YALNIZCA muhasebe alanları olmalı.
        gercek = base64.b64encode(_bayt(_metinli_gorsel(420, 560, (60, 60, 360, 500)))).decode()
        kod_, cevap_, _ = iste({"image": gercek, "expenseType": "p"})
        kontrol("geçerli istek 200 döndü", kod_ == 200, (kod_, cevap_))
        kontrol("cevap yalnızca muhasebe alanlarını taşıyor",
                set(cevap_) == set(ayarlar.UST_DUZEY_ADLARI.values()), sorted(cevap_))
        for sizinti in ("gorunum", "ozet", "parcalar", "gruplar", "kullanim", "model"):
            kontrol(f"arayüz alanı servis cevabına sızmıyor: {sizinti}", sizinti not in cevap_)
        kontrol("data: önekli base64 de kabul ediliyor",
                iste({"image": "data:image/jpeg;base64," + gercek,
                      "expenseType": "y"})[0] == 200)

        # ARAYÜZ UÇLARI SERVİSTE YOK: üretimde HTML/istem uçları açılmamalı.
        for yol in ("/", "/api/fis", "/api/sor", "/api/istem"):
            kod_, cevap_, _ = iste({"image": gercek, "expenseType": "p"}, yol)
            kontrol(f"arayüz yolu serviste kapalı: {yol}",
                    kod_ == 404 and (cevap_.get("error") or {}).get("code") == "YOL_YOK",
                    (yol, kod_))

        # Eşzamanlılık sınırı: kuyrukta bekletmeden 503 + Retry-After.
        for _ in range(servis.ESZAMANLI):
            servis._kapi.acquire()
        try:
            kod_, cevap_, basliklar = iste({"image": jpeg, "expenseType": "p"})
            kontrol("sınır dolunca 503 MESGUL dönüyor",
                    kod_ == 503 and (cevap_.get("error") or {}).get("code") == "MESGUL",
                    (kod_, cevap_))
            kontrol("503 yanıtında Retry-After başlığı var",
                    basliklar.get("Retry-After") == str(servis.BEKLE),
                    basliklar.get("Retry-After"))
        finally:
            for _ in range(servis.ESZAMANLI):
                servis._kapi.release()
        kontrol("sınır boşalınca istek yine kabul ediliyor (kapı sızdırmıyor)",
                iste({"image": "!!!", "expenseType": "p"})[0] == 400)

        # Sağlık ucu ücretsiz: OpenAI'a istek gitmemeli.
        once = len(cagrilar)
        with urllib.request.urlopen(kok + "/saglik", timeout=10) as c:
            saglik = json.loads(c.read())
        kontrol("sağlık ucu ok döndü ve katalog satırlarını sayıyor",
                saglik.get("status") == "ok" and saglik.get("catalogRows", 0) > 0, saglik)
        kontrol("sağlık ucu API'ye istek atmıyor", len(cagrilar) == once,
                (once, len(cagrilar)))

        # Port paylaşılmıyor: eski bir örnek ayakta kalırsa istekler ikiye
        # bölünür ve hangi sürümün cevapladığı belirsizleşir.
        try:
            ikinci = servis.TekPortSunucu(("127.0.0.1", sunucu.server_address[1]),
                                          servis.Sunucu)
            ikinci.server_close()
            kontrol("meşgul port ikinci kez açılamıyor", False, "açıldı")
        except OSError:
            kontrol("meşgul port ikinci kez açılamıyor", True)
    finally:
        gpt_gorsel.istek_gonder = asil
        if sunucu:
            sunucu.shutdown()
            sunucu.server_close()


def test_erisim():
    baslik("10) Ağ erişimi")

    import arayuz
    sunucu = None
    try:
        arayuz.API_ANAHTARI = "sk-test"
        sunucu = ThreadingHTTPServer(("127.0.0.1", 0), arayuz.Sunucu)
        threading.Thread(target=sunucu.serve_forever, daemon=True).start()
        kok = f"http://127.0.0.1:{sunucu.server_address[1]}"

        def iste(yol_="/"):
            r = urllib.request.Request(kok + yol_)
            try:
                with urllib.request.urlopen(r, timeout=10) as c:
                    return c.status
            except urllib.error.HTTPError as h:
                return h.code

        # Kimlik doğrulama KALDIRILDI (kullanıcı kararı). Test bunu açıkça
        # kilitliyor: geri gelirse ya da yanlışlıkla 401 dönülürse görünsün.
        kontrol("kimlik doğrulama yok: GET / serbest", iste() == 200, iste())
        kontrol("istem ucu da serbest", iste("/api/istem") == 200, iste("/api/istem"))
        kontrol("401 dönen bir yol kalmadı",
                not hasattr(arayuz, "PAROLA"), "PAROLA sabiti hâlâ var")

    finally:
        if sunucu:
            sunucu.shutdown()
            sunucu.server_close()


# --------------------------------------------------- karma KDV fikstürleri ---

# Migros (08_migros_market.jpg): altta oran bazlı döküm TABLOSU var.
# %1 -> 2,19 / 220,85 · %18 -> 40,91 / 268,19 · TOPKDV 43,10 · TOPLAM 489,04
MIGROS = {
    "sira": 1, "konum": "ortada", "saglayici": "MIGROS TICARET A.S.",
    "tarih": "28-02-2023", "toplam_tutar": 489.04, "kdv_tutari": 43.10,
    "kdv_orani": None, "karma_kdv": True, "kategori": "yemek_icecek",
    "guven": "yuksek", "kirilim_kaynagi": "tablo",
    "kdv_kirilimi": [
        {"oran": 1,  "tutar": 220.85, "kdv_tutari": 2.19,  "kategori": "yemek_icecek"},
        {"oran": 18, "tutar": 268.19, "kdv_tutari": 40.91, "kategori": "magaza_malzeme"},
    ],
}

# ŞOK (05_sok_market.png): döküm tablosu YOK, kalem yanında oran var,
# arada indirim satırları (eksi). TOPKDV 46,60 · TOPLAM 427,42
#
# Ürün ADI bilerek yok: istem artık kalemde yalnızca oran ve tutar istiyor,
# çünkü kod adı hiç okumuyordu ve bir market fişinin çıktısının ~%37'siydi.
# Yorumdaki adlar hangi satırın ne olduğunu göstermek için duruyor.
SOK_KALEMLER = [
    {"oran": 1, "tutar": 13.50},                              # OZMO FUN
    {"oran": 1, "tutar": 27.90},                              # NAMET DANA
    {"oran": 1, "tutar": 13.50},                              # OZMO FUN
    {"oran": 1, "tutar": 102.27, "kategori": "yemek_icecek"},  # PILIC BAGET
    {"oran": 20, "tutar": 259.00, "kategori": "temizlik_yikama"},  # FINISH
    {"oran": 20, "tutar": -149.00},                           # indirim
    {"oran": 20, "tutar": 259.00},                            # FINISH
    {"oran": 20, "tutar": -149.00},                           # indirim
    {"oran": 20, "tutar": 104.50},                            # ARKO
    {"oran": 20, "tutar": -54.50},                            # indirim
    {"oran": 20, "tutar": 0.25},                              # poşet
]
SOK = {
    "sira": 1, "konum": "ortada", "saglayici": "SOK MARKETLER TIC.A.S.",
    "tarih": "01/02/2024", "toplam_tutar": 427.42, "kdv_tutari": 46.60,
    "kdv_orani": None, "karma_kdv": True, "kategori": "yemek_icecek",
    "guven": "yuksek", "kirilim_kaynagi": "kalemler", "kalemler": SOK_KALEMLER,
}


def _kayitlar(fis, tip=None):
    """Tek belgeyi işleyip sonucu döndürür."""
    return masraf.hepsini_isle({"fis_sayisi": 1, "fisler": [dict(fis)]}, tip)


def test_fis_aciklamasi():
    baslik("4b) Fişin kendi özeti (receiptDescription)")

    # Alan MODELDEN geliyor, yani eksik/bozuk/yanlış tipte gelebilir. Asıl
    # iddia: doldurulamazsa kayıt yine de üretiliyor, kod ve tutar etkilenmiyor.
    kontrol("no + özet birleşiyor",
            masraf._fis_aciklamasi({"fis_no": "0013", "gider_ozeti": "market alışverişi"})
            == "Fiş no 0013 · market alışverişi")
    kontrol("yalnızca no varsa yalnızca no yazılıyor",
            masraf._fis_aciklamasi({"fis_no": 13}) == "Fiş no 13")
    kontrol("yalnızca özet varsa yalnızca özet yazılıyor",
            masraf._fis_aciklamasi({"gider_ozeti": "eczane, ilaç"}) == "eczane, ilaç")
    kontrol("ikisi de yoksa None (boş metin değil)",
            masraf._fis_aciklamasi({}) is None)
    # Modelin döndürebileceği bozuk değerler tek tek: hiçbiri istisna atmamalı.
    for bozuk in ({"fis_no": None, "gider_ozeti": None}, {"fis_no": "  ", "gider_ozeti": " "},
                  {"fis_no": True, "gider_ozeti": 123}, {"fis_no": ["a"], "gider_ozeti": {"x": 1}},
                  {"fis_no": "null", "gider_ozeti": ""}):
        try:
            sonuc = masraf._fis_aciklamasi(bozuk)
        except Exception as hata:
            kontrol(f"bozuk değer çökertmiyor: {bozuk}", False, hata)
        else:
            kontrol(f"bozuk değerden None döndü: {list(bozuk.values())}", sonuc is None, sonuc)
    uzun = masraf._fis_aciklamasi({"fis_no": "x" * 99, "gider_ozeti": "y" * 500})
    kontrol("çok uzun değerler kırpılıyor", len(uzun) < 220, len(uzun))

    # Uçtan uca: alan çıktıda ve kayıt sağlam.
    dolu = _kayitlar({**MIGROS, "fis_no": "0013",
                      "gider_ozeti": "market alışverişi, gıda ve temizlik"})
    g = dolu["_gorunum"]
    kontrol("alan çıktıya giriyor",
            g[0]["receiptDescription"] == "Fiş no 0013 · market alışverişi, gıda ve temizlik",
            g[0]["receiptDescription"])
    kontrol("bölünmüş belgenin HER parçasında aynı özet var",
            len(g) > 1 and len({k["receiptDescription"] for k in g}) == 1,
            [k["receiptDescription"] for k in g])

    # ASIL İDDİA: alan hiç gelmezse uygulama çökmüyor ve kayıt eksilmiyor.
    bos = _kayitlar(MIGROS)                       # fis_no / gider_ozeti YOK
    kontrol("alan yokken kayıt sayısı değişmiyor",
            len(bos["_gorunum"]) == len(g), (len(bos["_gorunum"]), len(g)))
    kontrol("alan yokken null geliyor, kod yine atanıyor",
            bos["_gorunum"][0]["receiptDescription"] is None
            and bos["_gorunum"][0]["expenseCode"] == g[0]["expenseCode"],
            (bos["_gorunum"][0]["receiptDescription"], bos["_gorunum"][0]["expenseCode"]))
    # Bozuk belge yer tutucusu da bu alanı taşımalı (cikti_olustur patlamasın).
    bozuk_cevap = masraf.hepsini_isle({"fis_sayisi": 1, "fisler": [None]})
    kontrol("bozuk belge yer tutucusunda da alan var (çıktı üretimi patlamıyor)",
            "receiptDescription" in bozuk_cevap["_gorunum"][0],
            list(bozuk_cevap["_gorunum"][0]))


def test_karma_bolme():
    baslik("5) Karma KDV'li belgeyi oranlara bölme")

    # --- Migros: tablo yolu ---
    s = _kayitlar(MIGROS)
    k = s["_gorunum"]
    kontrol("Migros 2 kayda bölündü", len(k) == 2, len(k))
    kontrol("belge sayısı 1 kaldı, kayıt sayısı 2",
            (s["_ozet"]["fis_sayisi"], s["_ozet"]["kayit_sayisi"]) == (1, 2), s["_ozet"])
    kontrol("kardeşler aynı belge numarasını taşıyor",
            [x["index"] for x in k] == [1, 1], [x["index"] for x in k])
    kontrol("parça numaraları 1 ve 2", [x["part"] for x in k] == [1, 2])
    kontrol("%1 parçası doğru kodu aldı", k[0]["expenseCode"] == "P.001.0011.01",
            k[0]["expenseCode"])
    kontrol("%18 parçası kod alamadı (katalogda %18 yok)",
            k[1]["expenseCode"] == ayarlar.KOD_YOK_ISARETI, k[1]["expenseCode"])
    kontrol("toplam tutar belge toplamına eşit",
            round(sum(x["totalAmount"] for x in k), 2) == 489.04,
            round(sum(x["totalAmount"] for x in k), 2))

    # --- ŞOK: kalem yolu, indirimler dahil ---
    s = _kayitlar(SOK)
    k = s["_gorunum"]
    kontrol("ŞOK 2 kayda bölündü", len(k) == 2, len(k))
    kontrol("indirimler düşüldü: %1=157.17, %20=270.25",
            [x["totalAmount"] for x in k] == [157.17, 270.25],
            [x["totalAmount"] for x in k])
    kontrol("tutarlar toplamı 427.42",
            round(sum(x["totalAmount"] for x in k), 2) == 427.42)
    kontrol("KDV türetildi ve TOPKDV tutturuldu",
            round(sum(x["vatAmount"] for x in k), 2) == 46.60,
            round(sum(x["vatAmount"] for x in k), 2))
    kontrol("her parça kendi kategorisini aldı",
            [x["category"] for x in k] == ["yemek_icecek", "temizlik_yikama"],
            [x["category"] for x in k])
    kontrol("ŞOK'ta iki parça da kod aldı", s["_ozet"]["kod_atanan"] == 2)

    # --- Sütunlar ters okunmuşsa düzeltiliyor mu? ---
    # KOTON fişinin tablosu "KDV Oranı | KDV Dahil Tutar | KDV" sırasında;
    # istemdeki örnek ise tersi. Model sütunları karıştırırsa KDV tutardan
    # büyük çıkar — bunu yakalayıp yer değiştiriyoruz.
    ters = {**MIGROS, "toplam_tutar": 757.99, "kdv_tutari": 69.51,
            "kdv_kirilimi": [
                {"oran": 10, "tutar": 68.18, "kdv_tutari": 749.99, "kategori": "personel_kiyafet"},
                {"oran": 20, "tutar": 1.33,  "kdv_tutari": 8.00,   "kategori": "magaza_malzeme"}]}
    k = _kayitlar(ters)["_gorunum"]
    kontrol("ters sütunlar düzeltilip bölme yapıldı", len(k) == 2, len(k))
    kontrol("tutarlar doğru yere oturdu",
            [x["totalAmount"] for x in k] == [749.99, 8.00],
            [x["totalAmount"] for x in k])
    kontrol("düzeltme uyarı olarak yazılıyor",
            any("ters okunmuş" in u for u in k[0]["warnings"]), k[0]["warnings"])

    # --- Kapı 1: indirim satırları atlanırsa ---
    eksik = {**SOK, "kalemler": [x for x in SOK_KALEMLER if x["tutar"] > 0]}
    s = _kayitlar(eksik)
    kontrol("indirim atlanınca bölme iptal (Kapı 1)", len(s["_gorunum"]) == 1,
            len(s["_gorunum"]))
    kontrol("iptal edilince kod atanmaz",
            s["_gorunum"][0]["expenseCode"] == ayarlar.KOD_YOK_ISARETI)
    kontrol("iptal edilince belge toplamı korunur, çift sayılmaz",
            s["_gorunum"][0]["totalAmount"] == 427.42, s["_gorunum"][0]["totalAmount"])
    kontrol("uyarıda her iki sayı geçiyor",
            any("779.92" in u and "427.42" in u for u in s["_gorunum"][0]["warnings"]),
            s["_gorunum"][0]["warnings"])

    # --- Bölme çökerse BELGE cezalandırılmamalı (gerileme testi) ---
    # Tek oranlı, aritmetiği tutan bir belge, model kötü bir kırılım verdi diye
    # eskiden aldığı kodu kaybetmemeli. Gerçek vaka: %10'luk 14.826,00 TL'lik
    # e-arşiv fişi, model indirimleri düşmeden kırılım verince kodsuz kalıyordu.
    earsiv = {"sira": 1, "saglayici": "GÜRMEN GİYİM", "tarih": "02/07/2026",
              "toplam_tutar": 14826.00, "kdv_tutari": 1347.82, "kdv_orani": 10,
              "karma_kdv": False, "kategori": "personel_kiyafet", "guven": "yuksek"}
    bozuk_kirilim = [
        {"oran": 10, "tutar": 19180.00, "kdv_tutari": 1743.64, "kategori": "personel_kiyafet"},
        {"oran": 20, "tutar": 2000.00,  "kdv_tutari": 333.33,  "kategori": "magaza_malzeme"}]
    k = _kayitlar({**earsiv, "kdv_kirilimi": bozuk_kirilim})["_gorunum"]
    kontrol("bölme çökse de tek oranlı belge kodunu korur",
            len(k) == 1 and k[0]["expenseCode"] == "P.001.0013.10",
            (len(k), k[0]["expenseCode"]))
    kontrol("kodu korunan belgenin güveni düşürülür", k[0]["confidence"] == "dusuk",
            k[0]["confidence"])
    kontrol("çelişki uyarı olarak görünüyor", k[0]["warnings"], k[0]["warnings"])
    # Gerçekten karma olan belge yine korunuyor: kod verilmiyor.
    gercek_karma = _kayitlar({**earsiv, "karma_kdv": True, "kdv_orani": None,
                              "kdv_kirilimi": bozuk_kirilim})["_gorunum"]
    kontrol("gerçekten karma belge bölme çökünce yine kodsuz",
            gercek_karma[0]["expenseCode"] == ayarlar.KOD_YOK_ISARETI,
            gercek_karma[0]["expenseCode"])

    # --- Kapı 2: tutarlar tutuyor ama oran dağılımı yanlış ---
    yanlis = {**MIGROS, "kdv_kirilimi": [
        {"oran": 1, "tutar": 220.85, "kdv_tutari": 2.19, "kategori": "yemek_icecek"},
        {"oran": 1, "tutar": 268.19, "kdv_tutari": 2.65, "kategori": "yemek_icecek"}]}
    kontrol("KDV toplamı tutmayınca bölme iptal (Kapı 2)",
            len(_kayitlar(yanlis)["_gorunum"]) == 1)

    # --- Kendi içinde tutarlı kırılım, yanlış TOPKDV yüzünden ölmemeli ---
    # Gerçek vaka (KOTON): kırılım %10->749,99/68,18 ve %20->8,00/1,33 ile
    # kusursuzdu (Σ=757,99 ✓, Σ KDV=69,51 ✓) ama model belge TOPKDV'sini 68,18
    # okumuştu. Kapı 2 bu yüzden mükemmel bir kırılımı iptal ediyordu.
    koton = {**MIGROS, "toplam_tutar": 757.99, "kdv_tutari": 68.18,
             "kdv_kirilimi": [
                 {"oran": 10, "tutar": 749.99, "kdv_tutari": 68.18, "kategori": "personel_kiyafet"},
                 {"oran": 20, "tutar": 8.00,   "kdv_tutari": 1.33,  "kategori": "magaza_malzeme"}]}
    k = _kayitlar(koton)["_gorunum"]
    kontrol("tutarlı kırılım yanlış TOPKDV'ye rağmen korunuyor", len(k) == 2, len(k))
    kontrol("iki parça da kod aldı",
            all(x["expenseCode"] != ayarlar.KOD_YOK_ISARETI for x in k),
            [x["expenseCode"] for x in k])
    kontrol("TOPKDV şüphesi uyarı olarak yazılıyor",
            any("TOPKDV" in u for u in k[0]["warnings"]), k[0]["warnings"])

    # Ama parçalar kendi içinde tutarsızsa Kapı 2 yine öldürmeli.
    tutarsiz = {**koton, "kdv_kirilimi": [
        {"oran": 10, "tutar": 749.99, "kdv_tutari": 30.00, "kategori": "personel_kiyafet"},
        {"oran": 20, "tutar": 8.00,   "kdv_tutari": 5.00,  "kategori": "magaza_malzeme"}]}
    kontrol("kendi içinde tutarsız kırılımda Kapı 2 hâlâ öldürüyor",
            len(_kayitlar(tutarsiz)["_gorunum"]) == 1)

    # Kapı 2 çökünce mesajdaki sayılar KDV sayıları olmalı, belge toplamı değil.
    # (Eskiden her iki kapıda da belge toplamı yazılıyordu; Kapı 2 çökmesinde
    #  "757.99 olmalıyken 757.99 çıktı" gibi anlamsız bir mesaj üretiyordu.)
    aciklama = _kayitlar(tutarsiz)["_gorunum"][0]["expenseDescription"]
    kontrol("Kapı 2 mesajı KDV sayılarını gösteriyor",
            "68.18" in aciklama and "35.0" in aciklama and "757.99" not in aciklama,
            aciklama)

    # --- Kapı 3: bir parçanın KDV'si oranıyla uyumsuz -> BÜTÜN bölme iptal ---
    # Eskiden bölme korunuyor, yalnızca bozuk parça "Uyarı" alıyordu; gerçek
    # veride kodlu kardeş iki kez yanlış çıktı (bkz. KARARLAR §5e). Belge
    # TOPKDV'si parçaların toplamıyla uyumlu (35.00+44.70) ki Kapı 2 geçsin;
    # ama %1 parçasının KDV'si oranına göre 2.19 olmalıyken 35.00.
    tek_bozuk = {**MIGROS, "kdv_tutari": 79.70, "kdv_kirilimi": [
        {"oran": 1,  "tutar": 220.85, "kdv_tutari": 35.00, "kategori": "yemek_icecek"},
        {"oran": 20, "tutar": 268.19, "kdv_tutari": 44.70, "kategori": "temizlik_yikama"}]}
    k = _kayitlar(tek_bozuk)["_gorunum"]
    kontrol("tek parça bozuksa bütün bölme iptal (Kapı 3)", len(k) == 1, len(k))
    kontrol("iptal edilen belge kod almıyor, sebebi açıklamada",
            k[0]["expenseCode"] == ayarlar.KOD_YOK_ISARETI
            and "%1 parçasının KDV" in k[0]["expenseDescription"],
            (k[0]["expenseCode"], k[0]["expenseDescription"]))

    # Gerçek model cevabı (Image (9) ve (13), gpt-4o): ÇAĞRI'nın dört sütunlu
    # tablosundan KDV HARİÇ sütunu (549,32) almış, %20'yi geriye hesaplamış
    # (7,49). Kapı 1 ve 2 geçiyordu; %1 kaydı 549,32 ile UYARISIZ kodlanıyordu.
    # Doğrusu: %1 -> 554,81 · %20 -> 2,00.
    cagri = {"saglayici": "ÇAĞRI MAĞAZACILIK A.Ş.", "tarih": "2026-08-06",
             "toplam_tutar": 556.81, "kdv_tutari": 5.82, "kdv_orani": None,
             "karma_kdv": True, "kategori": "yemek_icecek", "kirilim_kaynagi": "tablo",
             "kdv_kirilimi": [
                 {"oran": 1, "tutar": 549.32, "kdv_tutari": 5.49, "kategori": "yemek_icecek"},
                 {"oran": 20, "tutar": 7.49, "kdv_tutari": 0.33, "kategori": "temizlik_yikama"}],
             "kalemler": []}
    k = _kayitlar(cagri)["_gorunum"]
    kontrol("ÇAĞRI (gerçek): geriye hesaplanan dilim kardeşine kod aldırmıyor",
            len(k) == 1 and k[0]["expenseCode"] == ayarlar.KOD_YOK_ISARETI,
            [(x["totalAmount"], x["expenseCode"]) for x in k])
    kontrol("ÇAĞRI (gerçek): yanlış tutar hiçbir kayıtta kodlanmadı",
            not any(x["expenseCode"] != ayarlar.KOD_YOK_ISARETI and x["totalAmount"] == 549.32
                    for x in k))
    kontrol("ÇAĞRI (gerçek): açıklama bozuk parçayı söylüyor",
            "%20 parçasının KDV" in k[0]["expenseDescription"], k[0]["expenseDescription"])

    # --- Fallback asimetrisi: parçada diger_giderler DENENMEZ ---
    yakit = {**MIGROS, "kdv_tutari": 64.78, "kdv_kirilimi": [
        {"oran": 10, "tutar": 220.85, "kdv_tutari": 20.08, "kategori": "yakit"},
        {"oran": 20, "tutar": 268.19, "kdv_tutari": 44.70, "kategori": "yakit"}]}
    k = _kayitlar(yakit)["_gorunum"]
    kontrol("bölünmüş parça fallback'e düşmez, Uyarı alır",
            k[0]["expenseCode"] == ayarlar.KOD_YOK_ISARETI
            and k[0]["category"] == "yakit", (k[0]["expenseCode"], k[0]["category"]))
    tekil = masraf.fis_isle({"kategori": "yakit", "kdv_orani": 10, "toplam_tutar": 100.0,
                             "kdv_tutari": 9.09}, alanlar=masraf.GORUNUM_ALANLARI)
    kontrol("bölünmemiş belge fallback'i hâlâ deniyor",
            tekil["category"] == ayarlar.FALLBACK_KATEGORI, tekil["category"])

    # --- Altın eşitlik: tek oranlı fiş bölme öncesiyle birebir aynı ---
    duz = {"sira": 1, "saglayici": "ISPARK", "tarih": "2026-02-21",
           "toplam_tutar": 90.0, "kdv_tutari": 15.0, "kdv_orani": 20,
           "karma_kdv": False, "kategori": "otopark", "guven": "yuksek"}
    kirilimli = {**duz, "kdv_kirilimi": [
        {"oran": 20, "tutar": 90.0, "kdv_tutari": 15.0, "kategori": "otopark"}]}
    a = _kayitlar(duz)["_gorunum"][0]
    b = _kayitlar(kirilimli)["_gorunum"][0]
    kontrol("altın eşitlik: tek oranlı fiş kırılımlı/kırılımsız aynı", a == b,
            [x for x in a if a[x] != b.get(x)])
    kontrol("tek oranlı fiş tek kayıt üretiyor", len(_kayitlar(duz)["_gorunum"]) == 1)

    # --- Çift sayma bekçisi ---
    s = _kayitlar(MIGROS)
    kontrol("bir belgenin kayıtları belge toplamına TAM BİR KEZ eşit",
            round(sum(x["totalAmount"] for x in s["_gorunum"]), 2)
            == MIGROS["toplam_tutar"])

    # --- Kenar durumlar ---
    tekrar = {**MIGROS, "kdv_kirilimi": [
        {"oran": 1, "tutar": 100.0, "kdv_tutari": 0.99, "kategori": "yemek_icecek"},
        {"oran": 1, "tutar": 120.85, "kdv_tutari": 1.20, "kategori": "yemek_icecek"},
        {"oran": 18, "tutar": 268.19, "kdv_tutari": 40.91, "kategori": "magaza_malzeme"}]}
    kontrol("aynı oran iki kez yazılmışsa birleşir",
            len(_kayitlar(tekrar)["_gorunum"]) == 2,
            len(_kayitlar(tekrar)["_gorunum"]))

    eksi = {**MIGROS, "kdv_kirilimi": [
        {"oran": 1, "tutar": -220.85, "kdv_tutari": 2.19, "kategori": "yemek_icecek"},
        {"oran": 20, "tutar": 709.89, "kdv_tutari": 40.91, "kategori": "magaza_malzeme"}]}
    kontrol("eksi parça bölmeyi iptal eder", len(_kayitlar(eksi)["_gorunum"]) == 1)

    metinsel = {**MIGROS, "kdv_kirilimi": [
        {"oran": "%1",  "tutar": "220,85", "kdv_tutari": "2,19", "kategori": "yemek_icecek"},
        {"oran": "%18", "tutar": "268,19", "kdv_tutari": "40,91", "kategori": "magaza_malzeme"}]}
    k = _kayitlar(metinsel)["_gorunum"]
    kontrol("metin gelen oran/tutar normalize edilir",
            len(k) == 2 and k[0]["vatRate"] == 1 and k[0]["totalAmount"] == 220.85,
            [(x["vatRate"], x["totalAmount"]) for x in k])

    # --- sira modelden İSTENMİYOR, sunucu numaralıyor ---
    # Model yine de gönderirse (istemi dinlemezse) numarası YOK SAYILMALI.
    s = masraf.hepsini_isle({"fis_sayisi": 2, "fisler": [
        {**duz, "sira": 7}, {**duz, "sira": 7}]})
    kontrol("belge numaraları yeniden verildi",
            [x["index"] for x in s["_gorunum"]] == [1, 2],
            [x["index"] for x in s["_gorunum"]])
    kontrol("modelin gönderdiği sira sessizce yok sayılıyor",
            not s["_ozet"]["uyarilar"], s["_ozet"]["uyarilar"])
    kontrol("sira gelmese de numaralama çalışıyor",
            [x["index"] for x in masraf.hepsini_isle({"fis_sayisi": 2, "fisler": [
                dict(duz), dict(duz)]})["_gorunum"]] == [1, 2])

    # --- Kapatma anahtarı ---
    ayarlar.KARMA_KDV_BOLME = False
    try:
        kontrol("KARMA_KDV_BOLME=False eski davranışa döner",
                len(_kayitlar(MIGROS)["_gorunum"]) == 1)
    finally:
        ayarlar.KARMA_KDV_BOLME = True


def test_dayaniklilik():
    """Modelin kusurlu çıktısına karşı gerileme testleri.

    Buradaki dördü de gerçek bulgu: hepsi kodu okurken tespit edildi, sonra
    çalıştırılarak doğrulandı. Her biri düzeltildikten sonra bu testler kaldı.
    """
    baslik("12) Kusurlu model çıktısına dayanıklılık")

    duz = {"sira": 1, "saglayici": "A", "tarih": "2026-01-01", "kategori": "yemek_icecek",
           "guven": "yuksek", "karma_kdv": False, "toplam_tutar": 245.50,
           "kdv_tutari": 22.32, "kdv_orani": 10}

    # --- 1) Tek bozuk kayıt fotoğrafın TAMAMINI düşürmemeli ------------------
    # Önce: TypeError/AttributeError hepsini_isle'den dışarı çıkıyor, arayüzde
    # tek satır "Fiş işlenemedi" görünüyor ve doğru okunmuş fişler de gidiyordu.
    for ad, bozuk in [("tutar metin", {**duz, "toplam_tutar": "300,00"}),
                      ("kayıt null", None),
                      ("kayıt sözlük değil", "fis")]:
        try:
            s = masraf.hepsini_isle({"fis_sayisi": 2, "fisler": [dict(duz), bozuk]}, "P")
        except Exception as hata:
            kontrol(f"bozuk kayıt ({ad}) fotoğrafı düşürmüyor", False,
                    f"{type(hata).__name__}: {hata}")
            continue
        g = s["_gorunum"]
        kontrol(f"bozuk kayıt ({ad}) fotoğrafı düşürmüyor", len(g) == 2, len(g))
        kontrol(f"bozuk kayıt ({ad}) sağlam kardeşini bozmuyor",
                g[0]["expenseCode"] == "P.001.0011.10", g[0]["expenseCode"])

    s = masraf.hepsini_isle({"fis_sayisi": 2, "fisler": [dict(duz), None]}, "P")
    g = s["_gorunum"]
    kontrol("işlenemeyen belge yerine 'Uyarı' kaydı konuyor",
            g[1]["expenseCode"] == ayarlar.KOD_YOK_ISARETI, g[1]["expenseCode"])
    kontrol("işlenemeyen belge kodlu sayılmıyor", s["_ozet"]["kod_atanan"] == 1,
            s["_ozet"]["kod_atanan"])
    kontrol("işlenemeyen belge üst düzeyde uyarı bırakıyor",
            any("işlenemedi" in u for u in s["_ozet"]["uyarilar"]), s["_ozet"]["uyarilar"])
    kontrol("yer tutucu kayıt bütün çıktı alanlarını taşıyor",
            set(masraf.cikti_olustur(masraf._bozuk_kayit(1, None, "P", "x"),
                                     masraf.GORUNUM_ALANLARI))
            == {d for d, _ in masraf.GORUNUM_ALANLARI})

    # Belge düzeyindeki sayılar da artık normalize ediliyor (parçalarınki zaten
    # ediliyordu; asimetri buydu).
    metinsel = {"sira": 1, "saglayici": "M", "tarih": "2026-01-01",
                "kategori": "yemek_icecek", "guven": "yuksek", "karma_kdv": "true",
                "toplam_tutar": "427,42", "kdv_tutari": "46,60",
                "kdv_kirilimi": [{"oran": "%1", "tutar": "157,17"},
                                 {"oran": 20, "tutar": "270,25"}]}
    k = _kayitlar(metinsel)["_gorunum"]
    kontrol("belge tutarı metin gelse de bölme çalışıyor",
            [x["totalAmount"] for x in k] == [157.17, 270.25],
            [x["totalAmount"] for x in k])
    kontrol("karma_kdv metin 'false' True sayılmıyor",
            masraf._bool_normalize("false") is False)

    # --- 2) Kapı 2 toleransı: GERÇEK VERİYLE geri alındı --------------------
    # Tolerans bir kez 0,50'ye gevşetilmişti (yuvarlama payı gerekçesiyle).
    # 9 gerçek fotoğrafla yapılan turda MACROCENTER fişinde model OLMAYAN bir
    # %8 dilimi uydurdu; Σ tutar 1.338,06'yı tutturduğu için Kapı 1 geçti,
    # türetilen KDV 88,98 iken TOPKDV 88,80'di (0,18 TL sapma) ve gevşek
    # tolerans bunu KABUL EDİP üç yanlış masraf kodu üretti.
    # Aşağıdaki fikstür modelin O gerçek cevabıdır; bir daha geçmemeli.
    macro = {"saglayici": "MACROCENTER", "tarih": "2026-08-26",
             "kategori": "yemek_icecek", "karma_kdv": True,
             "toplam_tutar": 1338.06, "kdv_tutari": 88.80,
             "kirilim_kaynagi": "tablo",
             "kdv_kirilimi": [{"oran": 1,  "tutar": 285.00, "kategori": "yemek_icecek"},
                              {"oran": 8,  "tutar": 965.00, "kategori": "yemek_icecek"},
                              {"oran": 20, "tutar": 88.06,  "kategori": "temizlik_yikama"}]}
    k = _kayitlar(macro)["_gorunum"]
    kontrol("uydurulmuş %8 dilimi bölmeyi geçemiyor", len(k) == 1,
            [(x["expenseCode"], x["totalAmount"]) for x in k])
    kontrol("reddedilen bölme tek 'Uyarı' kaydı dönüyor",
            k[0]["expenseCode"] == ayarlar.KOD_YOK_ISARETI, k[0]["expenseCode"])
    kontrol("türetilmiş KDV toleransı gevşek değil",
            ayarlar.BOLME_KDV_TURETILMIS_TOLERANS_TL <= ayarlar.BOLME_KDV_TOLERANS_TL,
            ayarlar.BOLME_KDV_TURETILMIS_TOLERANS_TL)

    # Kapı 2'nin istisnası (KDV belgeden OKUNMUŞ ve her satır kendi oranıyla
    # tutarlı) hâlâ çalışmalı — KOTON vakası buna dayanıyor.
    okunmus = {"saglayici": "S", "tarih": "2026-01-01", "kategori": "yemek_icecek",
               "karma_kdv": True, "toplam_tutar": 427.42, "kdv_tutari": 46.72,
               "kdv_kirilimi": [{"oran": 1, "tutar": 157.17, "kdv_tutari": 1.56},
                                {"oran": 20, "tutar": 270.25, "kdv_tutari": 45.04}]}
    kontrol("KDV belgeden okunmuşsa Kapı 2 istisnası hâlâ çalışıyor",
            len(_kayitlar(okunmus)["_gorunum"]) == 2)

    # Kalemler yanlış orana yazılırsa Σ tutar tutar ama Σ KDV çok sapar.
    yanlis_oran = {**okunmus, "kdv_tutari": 46.60,
                   "kdv_kirilimi": [{"oran": 20, "tutar": 157.17},
                                    {"oran": 1, "tutar": 270.25}]}
    kontrol("yanlış orana yazılan kalemler yakalanıyor",
            len(_kayitlar(yanlis_oran)["_gorunum"]) == 1)

    # --- 3) 0,00 TL'lik kırılım satırı kayıt üretmemeli ---------------------
    # E-arşivlerdeki "%0 -> 0,00" satırı gerçek bir masraf kodu alıp
    # recordCount/codedCount'u şişiriyordu.
    sifirli = {"sira": 1, "saglayici": "E", "tarih": "2026-01-01",
               "kategori": "yemek_icecek", "guven": "yuksek", "karma_kdv": True,
               "toplam_tutar": 100.0, "kdv_tutari": 16.67,
               "kdv_kirilimi": [{"oran": 20, "tutar": 100.0, "kdv_tutari": 16.67},
                                {"oran": 0, "tutar": 0.0, "kdv_tutari": 0.0}]}
    s = _kayitlar(sifirli)
    k = s["_gorunum"]
    kontrol("0,00 TL'lik satır kayıt üretmiyor", len(k) == 1, len(k))
    kontrol("kalan parça kodunu koruyor", k[0]["expenseCode"] == "P.001.0011.20",
            k[0]["expenseCode"])
    kontrol("0,00 TL'lik satır codedCount'u şişirmiyor",
            s["_ozet"]["kod_atanan"] == 1, s["_ozet"]["kod_atanan"])
    kontrol("atlanan satır sessiz geçmiyor",
            any("0,00" in u for u in k[0]["warnings"]), k[0]["warnings"])
    kontrol("parça sayısı yazılan kayıtlara göre",
            k[0]["partCount"] == 1, k[0]["partCount"])

    # --- 4) Sütun takası tekrar eden oranda da uygulanmalı ------------------
    # Takas yalnızca ilk satıra uygulanınca, ters okunmuş ikinci satır olduğu
    # gibi toplanıyor ve sağlam bir bölmeyi Kapı 1'de düşürüyordu.
    # İkinci %20 satırı ters (10,00 / 60,00 -> 60,00 / 10,00). Takas olmazsa
    # %20 grubu 250,00 TL toplanır, Σ = 290,40 çıkar ve Kapı 1 çöker.
    ters = {"sira": 1, "saglayici": "K", "tarih": "2026-01-01",
            "kategori": "magaza_malzeme", "guven": "yuksek", "karma_kdv": True,
            "toplam_tutar": 340.40, "kdv_tutari": 50.40,
            "kdv_kirilimi": [{"oran": 20, "tutar": 240.0, "kdv_tutari": 40.0},
                             {"oran": 20, "tutar": 10.0,  "kdv_tutari": 60.0},
                             {"oran": 1,  "tutar": 40.40, "kdv_tutari": 0.40,
                              "kategori": "yemek_icecek"}]}
    parcalar, _u, _k = masraf.kirilim_al(dict(ters))
    yirmi = [p for p in parcalar if p["oran"] == 20][0]
    kontrol("tekrar eden oranın ters satırı da düzeltiliyor",
            (yirmi["toplam"], yirmi["kdv"]) == (300.0, 50.0),
            (yirmi["toplam"], yirmi["kdv"]))
    k = _kayitlar(ters)["_gorunum"]
    kontrol("düzeltme sayesinde Kapı 1 geçiliyor", len(k) == 2,
            [(x["totalAmount"], x["expenseCode"]) for x in k])
    kontrol("düzeltilen parçalar kodlarını alıyor",
            all(x["expenseCode"] != ayarlar.KOD_YOK_ISARETI for x in k),
            [x["expenseCode"] for x in k])
    kontrol("_sutun_duzelt sağlam satıra dokunmuyor",
            masraf._sutun_duzelt(20, 240.0, 40.0) == (240.0, 40.0, None))
    kontrol("_sutun_duzelt eksik değerde takas yapmıyor",
            masraf._sutun_duzelt(20, 240.0, None) == (240.0, None, None))

    # --- 5) Cevap tavanda kesilirse sebebi anlaşılmalı ---------------------
    # ÖLÇÜLDÜ: gerçek bir fotoğrafta model tekrara girip 16.384 token üretti.
    # Kullanıcı ekranda yalnızca "JSON ayrıştırılamadı: Unterminated string..."
    # görüyordu; kesilmenin sebebi hiçbir yerde yazmıyordu.
    import fis_oku
    _asil = gpt_gorsel.istek_gonder
    try:
        gpt_gorsel.istek_gonder, _ = sahte_saglayici(
            icerik='{"fis_sayisi": 5, "fisler": [{"saglayici": "KOT',
            bitis="length")
        try:
            fis_oku.oku("https://ornek/foto.jpg", api_anahtari="k")
            kontrol("tavanda kesilen cevap anlaşılır hata veriyor", False, "hata gelmedi")
        except ValueError as hata:
            kontrol("tavanda kesilen cevap anlaşılır hata veriyor",
                    "kesildi" in str(hata) and "token" in str(hata), hata)
    finally:
        gpt_gorsel.istek_gonder = _asil

    # --- 5) Model istemi dinlemezse yine de çalışmalı ----------------------
    # İstemden 'ad' alanını kaldırdık (kod hiç okumuyordu, bir market fişinin
    # çıktısının ~%37'siydi). Model eski alışkanlıkla yine yazarsa çıktı
    # DEĞİŞMEMELİ — yoksa istem değişikliği sessiz bir gerileme olurdu.
    from test_fis import SOK as _SOK, SOK_KALEMLER as _KAL   # noqa: F401  (kendi modülü)
    adli = {**_SOK, "kalemler": [{**k, "ad": "ÜRÜN ADI ÖRNEĞİ"} for k in _KAL]}
    kontrol("kalemde beklenmeyen 'ad' alanı çıktıyı bozmuyor",
            _kayitlar(adli)["_gorunum"] == _kayitlar(_SOK)["_gorunum"])

    # Tek oranlı belgede kalem listesi zaten atılıyordu; istem artık modelden
    # onu hiç istemiyor. İkisinin de aynı sonucu vermesi kuralın kayıpsız
    # olduğunun kanıtı.
    tek = {"sira": 1, "saglayici": "G", "tarih": "2026-07-02",
           "kategori": "personel_kiyafet", "guven": "yuksek", "karma_kdv": False,
           "toplam_tutar": 14826.00, "kdv_tutari": 1347.82, "kdv_orani": 10,
           "kirilim_kaynagi": "kalemler",
           "kdv_kirilimi": [{"oran": 10, "tutar": 14826.00, "kdv_tutari": 1347.82,
                             "kategori": "personel_kiyafet", "gerekce": "Kıyafet"}]}
    kalemli = {**tek, "kalemler": [{"oran": 10, "tutar": 1995.00},
                                   {"oran": 10, "tutar": -598.50},
                                   {"oran": 10, "tutar": 13429.50}]}
    kontrol("tek oranlıda kalem listesi sonucu değiştirmiyor (kural kayıpsız)",
            _kayitlar(kalemli)["_gorunum"] == _kayitlar({**tek, "kalemler": []})["_gorunum"],
            _kayitlar(kalemli)["_gorunum"])
    kontrol("tek oranlı belge kodunu alıyor",
            _kayitlar({**tek, "kalemler": []})["_gorunum"][0]["expenseCode"]
            == "P.001.0013.10")


def test_istemler():
    baslik("11) İstem dosyaları")
    sistem = (KLASOR / "fis_sistem_istemi.txt").read_text(encoding="utf-8")
    kullanici = (KLASOR / "fis_kullanici_istemi.txt").read_text(encoding="utf-8")
    kontrol("sistem istemi çok-fiş anlatıyor", "BELGELERİ AYIRMA" in sistem)
    kontrol("POS slibi kuralı var", "slip" in sistem.lower())
    kontrol("istemde fişin üst/alt yarısı kuralı var (uzun parça bölmesinin savunması)",
            "ÜST YARISI" in sistem and "TOPLAM satırı bulunmaz" in sistem)
    # §5h'de ölçülen istem düzeltmeleri. Her biri gerçek bir model hatasına
    # karşılık geliyor; sessizce silinmesinler diye burada kilitli.
    kontrol("istemde DÖRT sütunlu KDV tablosu tarif ediliyor (ÇAĞRI 549,32 hatası)",
            "DÖRT sütun" in sistem and "KDV HARİÇ" in sistem and "554,81" in sistem)
    kontrol("istemde geriye hesaplama yasağı var (uydurulmuş dilim)",
            "ASLA çıkarma yoluyla dilim üretme" in sistem)
    kontrol("istemde tekrar eden özdeş kalem kuralı var (MACROCENTER 239,95)",
            "İKİ KEZ geçebilir" in sistem and "İKİSİNİ DE yaz" in sistem)
    kontrol("istemde birim fiyat satırı biçimleri sayılıyor (AXİS 3Adt X)",
            "3Adt X" in sistem and "TL/KG" in sistem)
    kontrol("istemde ürün adındaki oran ifadesi uyarısı var (AXİS %1 40g)",
            "%1 40g" in sistem)
    kontrol("istemde ARA TOPLAM'ın kalem olmadığı yazıyor",
            "ARA TOPLAM" in sistem)
    kontrol("istem fiş numarasını istiyor (okunamıyorsa null)",
            "fis_no" in sistem and "UYDURMA" in sistem)
    kontrol("istem gider özetini istiyor (en fazla 8 kelime)",
            "gider_ozeti" in sistem and "8 kelime" in sistem)
    kontrol("iki alan da HER İKİ örnek JSON'da gösteriliyor",
            sistem.count('"fis_no"') >= 2 and sistem.count('"gider_ozeti"') >= 2,
            (sistem.count('"fis_no"'), sistem.count('"gider_ozeti"')))
    kontrol("tutarlılık kontrolü kuralı var", "TUTARLILIK" in sistem)
    kontrol("çıktı fis_sayisi/fisler yapısında", '"fis_sayisi"' in sistem and '"fisler"' in sistem)
    eksik = [k for k in ayarlar.KATEGORI_GRUPLARI if f"- {k}:" not in kullanici]
    kontrol("bütün kategoriler istemde var", not eksik, eksik)
    kontrol("istemde masraf kodu istenmiyor (kod Excel'den gelir)",
            "expenseCode" not in sistem and "expenseCode" not in kullanici)

    # Karma KDV bölme sözleşmesi isteme gerçekten yazılmış mı?
    for anahtar in ("kdv_kirilimi", "kalemler", "kirilim_kaynagi",
                    "döküm tablosu", "İNDİRİM"):
        kontrol(f"istemde geçiyor: {anahtar}", anahtar in sistem)
    kontrol("istemde indirimin eksi yazılacağı anlatılmış",
            "-149" in sistem or "EKSİ yaz" in sistem)

    # Çıkış tokenlarını kısan iki kural: bunlar istemden düşerse süre sessizce
    # geri uzar, o yüzden testle tutuyoruz.
    kontrol("istemde tek oranlıda kalemler'in boş bırakılacağı yazıyor",
            "TEK BİR KDV ORANI VARSA" in sistem and "BOŞ BIRAK" in sistem)
    kontrol("istem kalemde ürün adı istemiyor",
            '"ad"' not in sistem and "ADINI yazma" in sistem)

    import json
    sema = json.loads((KLASOR / "fis_sema.json").read_text(encoding="utf-8"))
    fis_alanlari = sema["properties"]["fisler"]["items"]["properties"]
    kontrol("şema kırılım alanlarını taşıyor",
            all(a in fis_alanlari for a in ("kdv_kirilimi", "kalemler", "kirilim_kaynagi")),
            list(fis_alanlari))
    sema_kat = fis_alanlari["kdv_kirilimi"]["items"]["properties"]["kategori"]["enum"]
    kontrol("şemadaki kırılım kategorileri ayarlarla birebir",
            sema_kat == list(ayarlar.KATEGORI_GRUPLARI),
            set(sema_kat) ^ set(ayarlar.KATEGORI_GRUPLARI))


# -------------------------------------------------------------- gerçek fiş ---

def gercek_fis_testi(gorseller, model):
    import fis_oku
    gpt_gorsel.env_dosyasini_yukle()
    yollar = gorseller or [str(KLASOR / g) for g in GORSELLER]
    if not yollar:
        sys.exit("Test edilecek görsel yok. --gorsel <yol> verin ya da "
                 "test_fis.py içindeki GORSELLER listesine ekleyin.")

    for yol in yollar:
        print(f"\n===== {yol} =====")
        try:
            sonuc, ek = fis_oku.oku(yol, model=model, ayrinti=True)
        except Exception as hata:
            print(f"  HATA: {hata}")
            continue
        fis_oku._ozet_yaz(ek)


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--gorsel", nargs="*", metavar="YOL",
                        help="ÜCRETLİ: gerçek fişlerle test (her görsel bir API çağrısı)")
    parser.add_argument("--model", default=gpt_gorsel.VARSAYILAN_MODEL)
    arg = parser.parse_args()

    gpt_gorsel.konsolu_utf8_yap()

    if arg.gorsel is not None:
        gercek_fis_testi(arg.gorsel, arg.model)
        return

    for test in (test_metin, test_katalog, test_masraf, test_cikti_bicimi,
                 test_fis_aciklamasi, test_karma_bolme, test_dayaniklilik,
                 test_istek, test_exif,
                 test_kirpma, test_bolme, test_arayuz, test_servis, test_erisim,
                 test_istemler):
        try:
            test()
        except Exception as hata:
            # Bir test çökerse SONRAKİLER kaybolmasın. Ölçüldü: tek bir
            # yakalanmamış istisna bütün paketi sessizleştiriyor, sonuç satırı
            # hiç basılmıyor ve geriye kalan 150+ kontrol hiç çalışmıyordu.
            # (Araçta düzelttiğimiz "tek bozuk kayıt hepsini düşürüyor"
            #  hatasının test tarafındaki eşi.)
            kontrol(f"{test.__name__} çökmeden tamamlandı", False,
                    f"{type(hata).__name__}: {hata}")

    print(f"\n{'=' * 50}")
    print(f"GEÇTİ: {GECTI}   KALDI: {KALDI}")
    sys.exit(1 if KALDI else 0)


if __name__ == "__main__":
    main()
