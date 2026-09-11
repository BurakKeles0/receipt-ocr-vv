#!/usr/bin/env python3
"""
OpenAI (ChatGPT) API üzerinden görsel + prompt gönderen basit istemci.

Harici kütüphane gerektirmez, sadece Python standart kütüphanesini kullanır.

Kullanım:
    python gpt_gorsel.py fis.jpg "Bu fişteki toplam tutar nedir?"
    python gpt_gorsel.py -m gpt-4o -i fis1.jpg -i fis2.jpg "İki fişi karşılaştır"
    python gpt_gorsel.py --modelleri-listele
    python gpt_gorsel.py                      # etkileşimli mod (eksikleri sorar)

    # Bir fotoğraftaki TÜM fişleri JSON olarak okumak:
    python gpt_gorsel.py masa.jpg -S fis_sistem_istemi.txt -P fis_kullanici_istemi.txt --json

API anahtarı:
    OPENAI_API_KEY ortam değişkeni, ya da bu dosyanın yanındaki .env dosyasında
    OPENAI_API_KEY=sk-... satırı.
"""

import argparse
import base64
import io
import json
import mimetypes
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

API_TABANI = os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1")
VARSAYILAN_MODEL = os.environ.get("OPENAI_MODEL", "gpt-4o")
DESTEKLENEN_UZANTILAR = {".png", ".jpg", ".jpeg", ".webp", ".gif"}

# Telefon fotograflarindaki EXIF donusunu uygula (bkz. exif_duzelt_bayt).
EXIF_DUZELT = True

# Fis okumak yaraticilik istemez: ayni gorsel ayni sonucu vermeli. Sohbet
# uclari varsayilan olarak temperature=1 (rastgele) calisiyor ve bu OCR
# projesinde OLCULDU: ayni otopark fisi arka arkaya iki kez okutuldugunda
# bir seferinde %20, bir seferinde "karma KDV" cikti. 0 = en olasi cevap.
# (Bazi modeller yalnizca 1 kabul ediyor; _govde_uyarla bunu 400 hatasindan
# anlayip parametreyi dusuruyor.)
VARSAYILAN_SICAKLIK = 0

# Uretilecek azami token. Bu bir TAVAN, hedef degil.
#
# Neden var (OLCULDU, gercek fotografta): model tekrara girip
#     "338.06": 1, "338.06": 1, "338.06": 1, ...
# satirini kendi cikis tavanina dayanana kadar uretti -> 16.384 token.
# Tek cagri $0,17 tuttu, yani o turdaki 8 fotografin TOPLAMINDAN pahali;
# ustelik cevap JSON olarak ayristirilamadigi icin fotografin tamami kayboldu.
# Ustte bir sinir olmadan bu her istekte tekrarlanabilir.
#
# 4000 comert: 9 gercek fotografta olculen en yuksek cikis 927 token'di,
# yani normal bir cevabin ~4 kati. Amac dogru cevaplari kesmek degil,
# kacak uretimi durdurmak.
#
# None -> bu varsayilan kullanilir.  0 -> sinir yok (--max-token 0).
VARSAYILAN_MAX_TOKEN = 4000

# OpenAI'nin "detail" parametresi. Ayarlanabilir yapılmadı, çünkü üç değerden
# ikisi ya nötr ya zararlı (ÖLÇÜLDÜ):
#   auto -> büyük görsellerde zaten high gibi davranıyor (aynı fotoğrafta
#           auto ve high ikisi de 784 token)
#   high -> auto'ya göre kazanç yok
#   low  -> görsel tek 512x512 küçük resme iniyor; token düşer ama fişteki
#           tutar/KDV satırları okunamaz hale gelir. Yanlış vergi verisi
#           üretmektense token ödemeyi tercih ediyoruz.
GORSEL_DETAYI = "auto"

# --- Arka planı kırpma ------------------------------------------------------
# Fotoğrafın boş masa kısmını atıp fişi kadraja doldurur. ÇÖZÜNÜRLÜĞE DOKUNMAZ.
#
# Neden çok işe yarıyor (ÖLÇÜLDÜ): OpenAI görseli 2048'e sığdırıp KISA KENARI
# 768 piksele indiriyor. 3024x4032'lik bir fotoğrafta fiş karenin dörtte biri
# kadarsa, o 768 pikselin ancak ~200'ü fişe düşüyor. Kırpınca aynı bütçenin
# tamamı fişe ayrılıyor — token maliyeti DEĞİŞMİYOR, çözünürlük üçe katlanıyor.
#     GÜRMEN fişi, 3'er deneme:  tam fotoğraf 0/3 doğru, sıkı kırpma 3/3 doğru.
#     (Tam fotoğrafta TOPKDV 11.347,82 okunuyordu, gerçeği 1.347,82.)
#
# Parlaklıkla ayırmak işe yaramıyor: fiş beyaz, masa da beyaz. Onun yerine
# METİN DOKUSU aranıyor — basılı yazı çok kenar üretir, düz masa üretmez.
ARKA_PLAN_KIRP = True
KIRPMA_TESPIT_KENARI = 900      # tespit bu boyuta küçültülmüş kopyada yapılır
KIRPMA_PAY_ORANI = 0.02         # bulunan bölgenin etrafında bırakılan pay
# Güvenlik sınırları: aşırı küçük tespit fişi kesebilir, aşırı büyük tespitte
# kırpmanın kazancı yok. İki uçta da dokunmadan geçiyoruz.
KIRPMA_MIN_KAPSAM = 0.05
KIRPMA_MAX_KAPSAM = 0.92


class ApiHatasi(Exception):
    def __init__(self, kod, mesaj):
        super().__init__(mesaj)
        self.kod = kod
        self.mesaj = mesaj


# ---------------------------------------------------------------------------
# Yardımcılar
# ---------------------------------------------------------------------------

def konsolu_utf8_yap():
    """Windows konsolunda Türkçe karakterlerin bozulmaması için."""
    for akis in (sys.stdout, sys.stderr):
        try:
            akis.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


def env_dosyasini_yukle():
    """Script'in yanındaki .env dosyasındaki değişkenleri ortama alır."""
    env_yolu = Path(__file__).resolve().parent / ".env"
    if not env_yolu.is_file():
        return
    for satir in env_yolu.read_text(encoding="utf-8-sig").splitlines():
        satir = satir.strip()
        if not satir or satir.startswith("#") or "=" not in satir:
            continue
        anahtar, _, deger = satir.partition("=")
        anahtar = anahtar.strip()
        deger = deger.strip().strip('"').strip("'")
        if anahtar and anahtar not in os.environ:
            os.environ[anahtar] = deger


def api_anahtarini_al():
    anahtar = os.environ.get("OPENAI_API_KEY", "").strip()
    if not anahtar:
        sys.exit(
            "HATA: API anahtarı bulunamadı.\n"
            "  PowerShell'de:  $env:OPENAI_API_KEY = 'sk-...'\n"
            "  ya da bu dosyanın yanına .env oluşturup içine: OPENAI_API_KEY=sk-..."
        )
    return anahtar


def _dosya_oku(yol):
    """İstem dosyasını okur (fis_sistem_istemi.txt gibi)."""
    dosya = Path(yol).expanduser()
    if not dosya.is_file():
        sys.exit(f"HATA: dosya bulunamadı: {dosya}")
    return dosya.read_text(encoding="utf-8-sig").strip()


_exif_uyarisi_verildi = False


def exif_duzelt_bayt(bayt, mime):
    """EXIF orientation etiketini gerçekten uygular. (yeni_bayt, yeni_mime) döner.

    Neden gerekli (ÖLÇÜLDÜ): telefon fotoğrafı dosyada yan yatıyor ve
    "orientation=6" etiketiyle "bunu çevir" diyor. API bu etiketi UYGULAMIYOR,
    modele yan yatmış pikseller gidiyor. Aynı fotoğrafın etiketli ve etiketsiz
    hâli gönderildiğinde aynı fişler farklı okundu: biri düzelirken diğeri
    bozuldu. Yani sonuç, fotoğrafın nasıl çekildiğine göre değişiyordu.

    Pillow yoksa görsel olduğu gibi gider; sessiz kalmamak için bir kez uyarır.
    """
    global _exif_uyarisi_verildi
    if not EXIF_DUZELT:
        return bayt, mime
    try:
        from PIL import Image, ImageOps
    except ImportError:
        if not _exif_uyarisi_verildi:
            print("[uyarı] Pillow kurulu değil, EXIF dönüşü düzeltilemiyor. "
                  "Yan çekilmiş telefon fotoğrafları yanlış okunabilir "
                  "(pip install pillow).", file=sys.stderr)
            _exif_uyarisi_verildi = True
        return bayt, mime

    try:
        im = Image.open(io.BytesIO(bayt))
        yon = im.getexif().get(274)
        if not yon or yon == 1:
            return bayt, mime            # düzeltilecek bir şey yok, yeniden kodlama
        duzgun = ImageOps.exif_transpose(im)
        tampon = io.BytesIO()
        duzgun.convert("RGB").save(tampon, "JPEG", quality=95)
        return tampon.getvalue(), "image/jpeg"
    except Exception as hata:
        print(f"[uyarı] EXIF düzeltilemedi, görsel olduğu gibi gönderiliyor: {hata}",
              file=sys.stderr)
        return bayt, mime


def _otsu_esigi(histogram):
    """Otsu yöntemiyle iki sınıfı en iyi ayıran eşiği bulur.

    Sabit bir eşik yerine bunu kullanıyoruz: kenar yoğunluğu fotoğrafın
    aydınlatmasına ve odağına göre değişiyor, sabit eşik bir fotoğrafta her şeyi
    metin sanıyor, ötekinde hiçbir şeyi bulamıyor.
    """
    toplam = sum(histogram)
    if not toplam:
        return 0
    genel = sum(i * h for i, h in enumerate(histogram))
    arka_agirlik = arka_toplam = 0.0
    en_iyi_varyans, en_iyi_esik = -1.0, 0
    for esik in range(256):
        arka_agirlik += histogram[esik]
        if arka_agirlik == 0:
            continue
        on_agirlik = toplam - arka_agirlik
        if on_agirlik == 0:
            break
        arka_toplam += esik * histogram[esik]
        arka_ort = arka_toplam / arka_agirlik
        on_ort = (genel - arka_toplam) / on_agirlik
        varyans = arka_agirlik * on_agirlik * (arka_ort - on_ort) ** 2
        if varyans > en_iyi_varyans:
            en_iyi_varyans, en_iyi_esik = varyans, esik
    return en_iyi_esik


def _metin_kutusu(im):
    """Metin içeren bölgenin sınırlarını döndürür: (x0, y0, x1, y1) veya None.

    Tespit küçültülmüş bir kopyada yapılıp sonuç orijinal ölçeğe geri çarpılıyor;
    kırpma her zaman TAM ÇÖZÜNÜRLÜKLÜ görselden yapılıyor.
    """
    from PIL import Image, ImageChops, ImageFilter

    oran = min(KIRPMA_TESPIT_KENARI / max(im.size), 1.0)
    kucuk = (im.resize((max(1, int(im.width * oran)), max(1, int(im.height * oran))),
                       Image.BILINEAR) if oran < 1 else im).convert("L")

    # Morfolojik gradyan: her pikselin komşularındaki en açık ve en koyu değerin
    # farkı. Basılı yazının kenarlarında yüksek, düz masada sıfıra yakın.
    kenar = ImageChops.difference(kucuk.filter(ImageFilter.MaxFilter(3)),
                                  kucuk.filter(ImageFilter.MinFilter(3)))
    esik = _otsu_esigi(kenar.histogram())
    ikili = kenar.point(lambda v: 255 if v > esik else 0)

    # Sütun/satır profilleri. resize(..., BOX) her sütunun ortalamasını veriyor;
    # piksel piksel dolaşmaktan çok daha hızlı ve numpy gerektirmiyor.
    g, y = ikili.size
    sutunlar = list(ikili.resize((g, 1), Image.BOX).getdata())
    satirlar = list(ikili.resize((1, y), Image.BOX).getdata())

    def aralik(profil):
        if not profil:
            return None
        sinir = max(profil) * 0.15      # gürültü lekelerini ele
        dolu = [i for i, v in enumerate(profil) if v >= sinir]
        return (dolu[0], dolu[-1]) if dolu else None

    x = aralik(sutunlar)
    yy = aralik(satirlar)
    if not x or not yy:
        return None
    return (int(x[0] / oran), int(yy[0] / oran),
            int(x[1] / oran), int(yy[1] / oran))


def arka_plani_kirp(bayt, mime):
    """Fotoğraftaki boş alanı atar. (yeni_bayt, yeni_mime, bilgi) döner.

    Çözünürlüğe DOKUNMAZ; sadece metin bulunmayan kenarları keser.
    """
    if not ARKA_PLAN_KIRP:
        return bayt, mime, "kırpma kapalı"
    try:
        from PIL import Image
    except ImportError:
        return bayt, mime, "Pillow yok, kırpılmadı"

    try:
        im = Image.open(io.BytesIO(bayt))
        im.load()
        kutu = _metin_kutusu(im)
        if kutu is None:
            return bayt, mime, "metin bölgesi bulunamadı, kırpılmadı"

        x0, y0, x1, y1 = kutu
        pay = int(KIRPMA_PAY_ORANI * max(im.size))
        x0, y0 = max(0, x0 - pay), max(0, y0 - pay)
        x1, y1 = min(im.width, x1 + pay), min(im.height, y1 + pay)
        if x1 <= x0 or y1 <= y0:
            return bayt, mime, "geçersiz kırpma alanı, kırpılmadı"

        kapsam = ((x1 - x0) * (y1 - y0)) / (im.width * im.height)
        if kapsam < KIRPMA_MIN_KAPSAM:
            return bayt, mime, f"tespit çok küçük (%{100*kapsam:.0f}), kırpılmadı"
        if kapsam > KIRPMA_MAX_KAPSAM:
            return bayt, mime, f"kırpacak boş alan yok (%{100*kapsam:.0f}), kırpılmadı"

        tampon = io.BytesIO()
        im.crop((x0, y0, x1, y1)).convert("RGB").save(tampon, "JPEG", quality=95)
        return (tampon.getvalue(), "image/jpeg",
                f"kırpıldı: {im.width}x{im.height} -> {x1-x0}x{y1-y0} (%{100*kapsam:.0f})")
    except Exception as hata:
        return bayt, mime, f"kırpılamadı ({hata}), görsel olduğu gibi gönderildi"


def gorseli_data_uri_yap(yol):
    """Görseli base64 data URI'ye çevirir; http(s) linki ise dokunmaz.

    Hazır data URI'ler (tarayıcıdan gelenler) çözülüp EXIF açısından yeniden
    kontrol edilir, sonra tekrar kodlanır.
    """
    if yol.startswith(("http://", "https://")):
        return yol

    if yol.startswith("data:"):
        try:
            bas, _, govde = yol.partition(",")
            mime = bas[5:].split(";")[0] or "image/jpeg"
            bayt = base64.b64decode(govde)
        except Exception:
            return yol                   # çözülemiyorsa olduğu gibi gitsin
    else:
        dosya = Path(yol).expanduser()
        if not dosya.is_file():
            sys.exit(f"HATA: görsel bulunamadı: {dosya}")
        if dosya.suffix.lower() not in DESTEKLENEN_UZANTILAR:
            sys.exit(
                f"HATA: desteklenmeyen uzantı '{dosya.suffix}'. "
                f"Desteklenenler: {', '.join(sorted(DESTEKLENEN_UZANTILAR))}"
            )
        mime = mimetypes.guess_type(dosya.name)[0] or "image/jpeg"
        bayt = dosya.read_bytes()

    # Önce EXIF (görsel düz dursun), sonra kırpma (tespit düz görselde çalışsın).
    bayt, mime = exif_duzelt_bayt(bayt, mime)
    bayt, mime, kirpma_notu = arka_plani_kirp(bayt, mime)
    if kirpma_notu and not kirpma_notu.startswith("kırpma kapalı"):
        print(f"[kırpma] {kirpma_notu}", file=sys.stderr)
    return f"data:{mime};base64," + base64.b64encode(bayt).decode("ascii")


def istek_gonder(yol, api_anahtari, govde=None, zaman_asimi=180):
    """OpenAI API'ye istek atar; gövde None ise GET, değilse POST."""
    veri = json.dumps(govde).encode("utf-8") if govde is not None else None
    istek = urllib.request.Request(
        f"{API_TABANI}{yol}",
        data=veri,
        method="GET" if veri is None else "POST",
        headers={
            "Authorization": f"Bearer {api_anahtari}",
            "Content-Type": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(istek, timeout=zaman_asimi) as cevap:
            return json.loads(cevap.read().decode("utf-8"))
    except urllib.error.HTTPError as hata:
        ham = hata.read().decode("utf-8", errors="replace")
        try:
            mesaj = json.loads(ham)["error"]["message"]
        except Exception:
            mesaj = ham
        raise ApiHatasi(hata.code, mesaj) from None
    except urllib.error.URLError as hata:
        sys.exit(f"HATA: bağlantı kurulamadı: {hata.reason}")


# ---------------------------------------------------------------------------
# API çağrıları
# ---------------------------------------------------------------------------

def modelleri_listele(api_anahtari):
    cevap = istek_gonder("/models", api_anahtari)
    isimler = sorted(m["id"] for m in cevap.get("data", []))
    print(f"Anahtarın eriştiği {len(isimler)} model:\n")
    for isim in isimler:
        print(" ", isim)


def _govde_uyarla(govde, hata_mesaji):
    """400 hatasının mesajına bakıp isteği o modele uyarlar; uyarlama yoksa None.

    Farklı modeller aynı uca ufak farklarla bakıyor: yeni nesil modeller
    'max_tokens' yerine 'max_completion_tokens' istiyor, bazıları JSON modunu
    ya da özel sıcaklığı kabul etmiyor. Model adı değiştiğinde kod takılıp
    kalmasın diye tek seferlik uyarlıyoruz.
    """
    m = hata_mesaji.lower()
    if "max_completion_tokens" in m and "max_tokens" in govde:
        govde["max_completion_tokens"] = govde.pop("max_tokens")
        return "max_tokens -> max_completion_tokens"
    if "response_format" in m and "response_format" in govde:
        # JSON modu desteklenmiyor; istem zaten "sadece JSON döndür" diyor.
        govde.pop("response_format")
        return "JSON modu kaldırıldı (model desteklemiyor)"
    if "temperature" in m and "temperature" in govde:
        govde.pop("temperature")
        return "temperature kaldırıldı"
    return None


def sor(api_anahtari, model, prompt, gorseller, sistem=None,
        max_token=None, sicaklik=VARSAYILAN_SICAKLIK, json_modu=False):
    icerik = [{"type": "text", "text": prompt}]
    for gorsel in gorseller:
        icerik.append({
            "type": "image_url",
            "image_url": {"url": gorseli_data_uri_yap(gorsel), "detail": GORSEL_DETAYI},
        })

    mesajlar = []
    if sistem:
        mesajlar.append({"role": "system", "content": sistem})
    mesajlar.append({"role": "user", "content": icerik})

    govde = {"model": model, "messages": mesajlar}
    if sicaklik is not None:
        govde["temperature"] = sicaklik
    # None = varsayılan tavan, 0 = sınır yok. Tavanı bilerek her zaman
    # koyuyoruz: sınırsız bırakınca kaçak üretim modelin çıkış tavanına kadar
    # gidiyor (bkz. VARSAYILAN_MAX_TOKEN).
    tavan = VARSAYILAN_MAX_TOKEN if max_token is None else max_token
    if tavan:
        govde["max_tokens"] = tavan
    if json_modu:
        govde["response_format"] = {"type": "json_object"}

    for _ in range(4):   # her uyarlama bir deneme harcar
        try:
            return istek_gonder("/chat/completions", api_anahtari, govde)
        except ApiHatasi as hata:
            uyarlama = _govde_uyarla(govde, hata.mesaj)
            if uyarlama is None:
                raise
            print(f"[uyarlama] {model}: {uyarlama}", file=sys.stderr)
    raise ApiHatasi(400, f"{model}: istek uyarlamalara rağmen kabul edilmedi.")


# ---------------------------------------------------------------------------
# Giriş noktası
# ---------------------------------------------------------------------------

def argumanlari_oku():
    parser = argparse.ArgumentParser(
        description="OpenAI API'ye görsel + prompt gönderir.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Örnek:\n"
            '  python gpt_gorsel.py fis.jpg "Toplam tutar ve tarih nedir?"\n'
            '  python gpt_gorsel.py -m gpt-4o -i a.png -i b.png "Farkları yaz"\n'
        ),
    )
    parser.add_argument("gorsel", nargs="?", help="Görsel dosya yolu veya http(s) linki")
    parser.add_argument("prompt", nargs="?", help="Modele sorulacak metin")
    parser.add_argument("-i", "--gorsel-ekle", action="append", default=[], metavar="YOL",
                        help="Ek görsel (birden fazla kez kullanılabilir)")
    parser.add_argument("-m", "--model", default=VARSAYILAN_MODEL,
                        help=f"Model adı (varsayılan: {VARSAYILAN_MODEL})")
    parser.add_argument("-s", "--sistem", help="Sistem mesajı / rol tanımı")
    parser.add_argument("-S", "--sistem-dosya", metavar="DOSYA",
                        help="Sistem mesajını bu dosyadan oku (örn. fis_sistem_istemi.txt)")
    parser.add_argument("-P", "--prompt-dosya", metavar="DOSYA",
                        help="Prompt'u bu dosyadan oku (örn. fis_kullanici_istemi.txt)")
    parser.add_argument("-j", "--json", action="store_true",
                        help="Modeli geçerli JSON döndürmeye zorla")
    parser.add_argument("-t", "--sicaklik", type=float, default=VARSAYILAN_SICAKLIK,
                        help=f"temperature değeri (varsayılan: {VARSAYILAN_SICAKLIK})")
    parser.add_argument("--max-token", type=int, help="Üretilecek maksimum token")
    parser.add_argument("-o", "--cikti", metavar="DOSYA", help="Cevabı bu dosyaya yaz")
    parser.add_argument("--ham", action="store_true", help="API'nin ham JSON cevabını bas")
    parser.add_argument("--modelleri-listele", action="store_true",
                        help="Anahtarın eriştiği modelleri listeler ve çıkar")
    return parser.parse_args()


def main():
    konsolu_utf8_yap()
    env_dosyasini_yukle()
    arg = argumanlari_oku()
    api_anahtari = api_anahtarini_al()

    if arg.modelleri_listele:
        modelleri_listele(api_anahtari)
        return

    gorseller = ([arg.gorsel] if arg.gorsel else []) + arg.gorsel_ekle
    prompt = arg.prompt
    sistem = arg.sistem

    if arg.prompt_dosya:
        prompt = _dosya_oku(arg.prompt_dosya)
    if arg.sistem_dosya:
        sistem = _dosya_oku(arg.sistem_dosya)

    # Etkileşimli mod: eksik bilgileri sor.
    if not gorseller:
        girdi = input("Görsel yolu (boş bırakırsan sadece metin gönderilir): ").strip().strip('"')
        if girdi:
            gorseller = [girdi]
    if not prompt:
        prompt = input("Prompt: ").strip()
    if not prompt:
        sys.exit("HATA: prompt boş olamaz.")

    print(f"\n[{arg.model}] istek gönderiliyor... ({len(gorseller)} görsel)\n", file=sys.stderr)

    try:
        cevap = sor(
            api_anahtari=api_anahtari,
            model=arg.model,
            prompt=prompt,
            gorseller=gorseller,
            sistem=sistem,
            max_token=arg.max_token,
            sicaklik=arg.sicaklik,
            json_modu=arg.json,
        )
    except ApiHatasi as hata:
        sys.exit(f"API HATASI ({hata.kod}): {hata.mesaj}")

    if arg.ham:
        print(json.dumps(cevap, ensure_ascii=False, indent=2))
        return

    metin = (cevap.get("choices") or [{}])[0].get("message", {}).get("content") or ""
    print(metin)

    kullanim = cevap.get("usage") or {}
    if kullanim:
        print(
            f"\n--- token: girdi {kullanim.get('prompt_tokens', '?')}, "
            f"çıktı {kullanim.get('completion_tokens', '?')}, "
            f"toplam {kullanim.get('total_tokens', '?')} ---",
            file=sys.stderr,
        )

    if arg.cikti:
        Path(arg.cikti).write_text(metin, encoding="utf-8")
        print(f"Cevap yazıldı: {arg.cikti}", file=sys.stderr)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit("\nİptal edildi.")
