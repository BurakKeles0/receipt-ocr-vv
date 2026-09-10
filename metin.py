"""Metin ve sayı yardımcıları.

Buradaki fonksiyonlar hiçbir masraf/fiş bilgisi bilmez; sadece "OCR'dan gelen
kirli Türkçe metni karşılaştırılabilir hale getirmek" ve "fişteki tutarı float'a
çevirmek" işini yapar.
"""

import datetime
import re
import unicodedata

# Türkçe harfleri ASCII karşılığına indiriyoruz. Sebep: PaddleOCR ş/s, ç/c, ı/i,
# İ/I gibi harfleri sürekli karıştırıyor. Karşılaştırmayı ASCII üzerinden yapınca
# bu hataların çoğu kendiliğinden kayboluyor ("İŞLETMESİ" ve "ISLETMESI" eşitlenir).
_TR_ASCII = str.maketrans({
    "İ": "i", "I": "i", "ı": "i",
    "Ş": "s", "ş": "s",
    "Ğ": "g", "ğ": "g",
    "Ü": "u", "ü": "u",
    "Ö": "o", "ö": "o",
    "Ç": "c", "ç": "c",
    "Â": "a", "â": "a",
    "Î": "i", "î": "i",
    "Û": "u", "û": "u",
})


def normalize(text):
    """Karşılaştırma için sadeleştirilmiş metin: küçük harf, ASCII, tek boşluk.

    Türkçe çeviri lower()'dan ÖNCE yapılıyor: Python'da "İ".lower() 'i' + ayrı bir
    birleşik nokta karakteri üretiyor, bu da sonradan temizlenmesi gereken bir
    artık bırakıyor. Yine de kalan aksanlar için NFKD ile ayrıştırıp atıyoruz.
    """
    if not text:
        return ""
    text = str(text).translate(_TR_ASCII).lower()
    text = unicodedata.normalize("NFKD", text)
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    # Yüzde işareti KDV oranı için anlamlı, o yüzden korunuyor.
    text = re.sub(r"[^a-z0-9%]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def tokens(text):
    """Normalize edilmiş metnin kelimeleri."""
    return normalize(text).split()


def _sayiya_cevir(sayi):
    """Türkçe yazımlı sayı metnini float'a çevirir.

    Aynı fişte hem virgül hem nokta ondalık ayırıcı görülebiliyor (belge_1'de
    KDV '16,67TL' ama toplam '100.0TL'), üstelik binlik ayracı da nokta
    ('1.147,50'). Kural:
      - hem '.' hem ',' varsa -> '.' binlik, ',' ondalık
      - sadece ',' varsa      -> ondalık
      - sadece '.' varsa      -> son grup 3 haneliyse binlik, değilse ondalık
                                 ('1.350' -> 1350 ama '100.0' -> 100.0)
    """
    if "." in sayi and "," in sayi:
        sayi = sayi.replace(".", "").replace(",", ".")
    elif "," in sayi:
        sayi = sayi.replace(",", ".")
    elif "." in sayi:
        parcalar = sayi.split(".")
        if (len(parcalar[0]) <= 3 and all(len(p) == 3 for p in parcalar[1:])):
            sayi = sayi.replace(".", "")                        # 1.350 / 1.234.567
        elif len(parcalar) > 2:
            # Son grup 3 haneli değilse o nokta ondalık ayracıdır: OCR virgülü
            # nokta okumuş demektir ("2.359.97" = 2359,97).
            sayi = "".join(parcalar[:-1]) + "." + parcalar[-1]
    try:
        return float(sayi)
    except ValueError:
        return None


def parse_amount(text):
    """Fişteki tutar metnini float'a çevirir; çeviremezse None.

    Metinde birden çok sayı olabiliyor: OCR tutarın soluna çöp bir jeton
    yapıştırdığında değer "B3RA *510,00" gibi geliyor ve baştaki ilk rakamı
    almak 3.0 sonucunu veriyor. Bu yüzden bütün adaylara bakıp seçiyoruz:
      1) ondalık/binlik ayracı olan adaylar tercih edilir (tutar öyle yazılır),
      2) o havuzdan en uzunu alınır (çöp jetonlar kısa olur),
      3) eşitlikte sondaki kazanır (tutar satırın sağ ucunda durur).
    """
    if text is None:
        return None
    if isinstance(text, (int, float)):
        return float(text)

    adaylar = [a for a in (m.rstrip(".,") for m in re.findall(r"\d[\d.,]*", str(text))) if a]
    if not adaylar:
        return None

    ayracli = [a for a in adaylar if "." in a or "," in a]
    havuz = ayracli or adaylar
    return _sayiya_cevir(max(havuz, key=lambda a: (len(a), havuz.index(a))))


# Ayraç fişten fişe değişiyor: '19-02-2026', '23/06/2026', '19.02.2026'.
# Etrafındaki çöpe takılmamak için search kullanıyoruz (belge_4'te değer
# ':23/06/2026' diye geliyor, başındaki iki nokta OCR artığı).
_TARIH_RE = re.compile(r"(\d{1,4})\s*[-./]\s*(\d{1,2})\s*[-./]\s*(\d{2,4})")
_SAAT_RE = re.compile(r"\b([01]?\d|2[0-3]):([0-5]\d)\b")


def parse_date(text):
    """Metindeki ilk tarihi datetime.date olarak döndürür; yoksa None.

    Türkiye'de gün-ay-yıl yazılıyor, ama ilk grup 4 haneliyse ISO (yıl-ay-gün)
    kabul ediyoruz. Ay 13 gibi OCR saçmalıkları datetime.date'in kendi
    doğrulamasına takılıp None dönüyor — sessizce yanlış tarih üretmiyoruz.
    """
    if text is None:
        return None
    if isinstance(text, datetime.date):
        return text

    eslesme = _TARIH_RE.search(str(text))
    if not eslesme:
        return None

    a, b, c = (int(x) for x in eslesme.groups())
    if len(eslesme.group(1)) == 4:
        yil, ay, gun = a, b, c
    else:
        gun, ay, yil = a, b, c
    if yil < 100:
        yil += 2000

    try:
        return datetime.date(yil, ay, gun)
    except ValueError:
        return None


def parse_time(text):
    """Metindeki ilk saati 'HH:MM' olarak döndürür; yoksa None."""
    if text is None:
        return None
    eslesme = _SAAT_RE.search(str(text))
    return f"{int(eslesme.group(1)):02d}:{eslesme.group(2)}" if eslesme else None
