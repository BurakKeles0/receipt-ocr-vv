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


def sahte_saglayici(hatalar=(), icerik=None):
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
        cagrilar.append(kayit)
        if kalan:
            kod, mesaj = kalan.pop(0)
            raise gpt_gorsel.ApiHatasi(kod, mesaj)
        return {
            "model": (govde or {}).get("model"),
            "choices": [{"message": {"content":
                icerik if icerik is not None else json.dumps(SAHTE_CEVAP)}}],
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
            == {"receiptCount", "codedCount", "warnings", "receipts"},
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
    beklenen = ["index", "position", "supplier", "expenseCode", "expenseDescription",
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
                sorted(ek) == ["gorunum", "kullanim", "model", "ozet", "saniye"], sorted(ek))
        kontrol("token bilgisi ek'te duruyor", ek["kullanim"]["giris"] == 800, ek["kullanim"])
        kontrol("ayrinti verilmezse tek sözlük döner",
                isinstance(fis_oku.oku("https://ornek.com/x.jpg", api_anahtari="k"), dict))
    finally:
        gpt_gorsel.istek_gonder = asil


def test_istek():
    baslik("5) İstek kurulumu, JSON modu, uyarlama döngüsü")
    asil = gpt_gorsel.istek_gonder
    try:
        gpt_gorsel.istek_gonder, cagrilar = sahte_saglayici()
        gpt_gorsel.sor("k", "gpt-4o", "oku", [], json_modu=True)
        kontrol("JSON modu gönderildi",
                cagrilar[0].get("response_format") == {"type": "json_object"})
        kontrol("temperature=0 varsayılan", cagrilar[0].get("temperature") == 0,
                cagrilar[0].get("temperature"))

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
    baslik("6) EXIF dönüşü düzeltmesi")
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


def test_arayuz():
    baslik("7) Arayüz sunucusu")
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
        # İstemci ne gönderirse göndersin sabit değer gitmeli.
        fis_iste({"gorseller": [minik]})
        kontrol("detay sabit auto gidiyor",
                cagrilar[-1].get("_detay") == gpt_gorsel.GORSEL_DETAYI == "auto",
                cagrilar[-1].get("_detay"))
        fis_iste({"gorseller": [minik], "detay": "low"})
        kontrol("istemci low dese bile yok sayılıyor",
                cagrilar[-1].get("_detay") == "auto", cagrilar[-1].get("_detay"))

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


def test_erisim():
    baslik("8) Ağ erişimi ve parola koruması")
    import arayuz
    asil_parola = arayuz.PAROLA
    sunucu = None
    try:
        arayuz.API_ANAHTARI = "sk-test"
        sunucu = ThreadingHTTPServer(("127.0.0.1", 0), arayuz.Sunucu)
        threading.Thread(target=sunucu.serve_forever, daemon=True).start()
        kok = f"http://127.0.0.1:{sunucu.server_address[1]}"

        def iste(parola=None, yol_="/"):
            istek = urllib.request.Request(kok + yol_)
            if parola is not None:
                cerez = base64.b64encode(f":{parola}".encode()).decode()
                istek.add_header("Authorization", "Basic " + cerez)
            try:
                with urllib.request.urlopen(istek, timeout=10) as c:
                    return c.status, dict(c.headers)
            except urllib.error.HTTPError as h:
                return h.code, dict(h.headers)

        arayuz.PAROLA = ""
        kontrol("parola tanımsızken erişim serbest", iste()[0] == 200, iste()[0])

        arayuz.PAROLA = "gizli123"
        kod, basliklar = iste()
        kontrol("parola varken parolasız istek 401", kod == 401, kod)
        kontrol("tarayıcıya parola sorduruluyor",
                "Basic" in basliklar.get("WWW-Authenticate", ""),
                basliklar.get("WWW-Authenticate"))
        kontrol("yanlış parola reddedildi", iste("yanlis")[0] == 401)
        kontrol("doğru parola kabul edildi", iste("gizli123")[0] == 200)

        # API uçları da korunmalı: sayfayı atlayıp doğrudan istek atılabilir.
        istek = urllib.request.Request(kok + "/api/fis", data=b'{"gorseller":[]}',
                                       headers={"Content-Type": "application/json"})
        try:
            urllib.request.urlopen(istek, timeout=10)
            kontrol("parolasız POST reddedildi", False, "geçti")
        except urllib.error.HTTPError as h:
            kontrol("parolasız POST reddedildi", h.code == 401, h.code)

        ip = arayuz.lan_adresi()
        kontrol("ağ adresi bulunabiliyor", ip is None or ip.count(".") == 3, ip)
    finally:
        arayuz.PAROLA = asil_parola
        if sunucu:
            sunucu.shutdown()
            sunucu.server_close()


def test_istemler():
    baslik("9) İstem dosyaları")
    sistem = (KLASOR / "fis_sistem_istemi.txt").read_text(encoding="utf-8")
    kullanici = (KLASOR / "fis_kullanici_istemi.txt").read_text(encoding="utf-8")
    kontrol("sistem istemi çok-fiş anlatıyor", "BELGELERİ AYIRMA" in sistem)
    kontrol("POS slibi kuralı var", "slip" in sistem.lower())
    kontrol("tutarlılık kontrolü kuralı var", "TUTARLILIK" in sistem)
    kontrol("çıktı fis_sayisi/fisler yapısında", '"fis_sayisi"' in sistem and '"fisler"' in sistem)
    eksik = [k for k in ayarlar.KATEGORI_GRUPLARI if f"- {k}:" not in kullanici]
    kontrol("bütün kategoriler istemde var", not eksik, eksik)
    kontrol("istemde masraf kodu istenmiyor (kod Excel'den gelir)",
            "expenseCode" not in sistem and "expenseCode" not in kullanici)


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

    test_metin()
    test_katalog()
    test_masraf()
    test_cikti_bicimi()
    test_istek()
    test_exif()
    test_arayuz()
    test_erisim()
    test_istemler()

    print(f"\n{'=' * 50}")
    print(f"GEÇTİ: {GECTI}   KALDI: {KALDI}")
    sys.exit(1 if KALDI else 0)


if __name__ == "__main__":
    main()
