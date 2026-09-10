"""Masraf kodu kataloğunu (Excel) okur ve aranabilir hale getirir.

Neden openpyxl/pandas yok: venv'de hiçbir xlsx motoru kurulu değil ve kurumsal
makinede `pip install` her zaman mümkün olmayabiliyor. .xlsx aslında içi XML dolu
bir ZIP olduğu için standart kütüphaneyle (zipfile + ElementTree) okuyoruz.
Tablo 151 satır, ek bağımlılığa değmez.

Excel'deki bilinen bozukluklar burada tolere ediliyor (bkz. _kod_ayristir ve
ikinci geçiş), çünkü kodu string birleştirerek üretmek yerine sayfadaki gerçek
ExpenseCode değerini döndürüyoruz.
"""

import os
import re
import xml.etree.ElementTree as ET
import zipfile
from collections import namedtuple

import ayarlar as config
import metin

_NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"

KatalogSatiri = namedtuple("KatalogSatiri", "kod aciklama kdv_orani tip grup alt")
Katalog = namedtuple("Katalog", "satirlar indeks gruplar sorunlar kaynak")

# (yol, mtime, boyut) -> Katalog. Dosya değişince anahtar da değiştiği için
# önbellek kendiliğinden tazeleniyor.
#
# Sınır neden var: servis aylarca ayakta kalıyor ve muhasebe Excel'i her
# güncellediğinde buraya YENİ bir girdi ekleniyor, eskisi hiç silinmiyordu.
# Tek tek küçük olsalar da bu sınırsız büyüyen bir yapı; uzun ömürlü bir
# süreçte yavaş bir bellek sızıntısıdır. Pratikte 1-2 girdi kullanılıyor,
# 8 fazlasıyla yeterli.
_CACHE = {}
_CACHE_SINIRI = 8


def onbellegi_temizle():
    """Önbelleği boşaltır; dosya değişmemiş olsa bile yeniden okutmak için."""
    _CACHE.clear()


# ------------------------------------------------------------- xlsx okuma ---

def _sutun_indeksi(ref):
    """'B12' -> 1 (0 tabanlı sütun numarası)."""
    harfler = re.match(r"[A-Z]+", ref or "A")
    sayi = 0
    for ch in harfler.group(0) if harfler else "A":
        sayi = sayi * 26 + (ord(ch) - 64)
    return sayi - 1


def _hucre_degeri(hucre, paylasilan):
    """Hücre değerini metne çevirir. t='s' ise paylaşılan metin tablosuna indeks."""
    if hucre.get("t") == "s":
        v = hucre.find(f"{_NS}v")
        if v is not None and v.text is not None:
            return paylasilan[int(v.text)]
        return ""
    if hucre.get("t") == "inlineStr":
        satir_ici = hucre.find(f"{_NS}is")
        if satir_ici is not None:
            return "".join(t.text or "" for t in satir_ici.iter(f"{_NS}t"))
        return ""
    v = hucre.find(f"{_NS}v")
    return v.text if v is not None and v.text is not None else ""


def _xlsx_satirlari(path, sayfa="xl/worksheets/sheet1.xml"):
    """Sayfayı satır listesi olarak döndürür (her satır string listesi)."""
    with zipfile.ZipFile(path) as z:
        paylasilan = []
        if "xl/sharedStrings.xml" in z.namelist():
            kok = ET.fromstring(z.read("xl/sharedStrings.xml"))
            for si in kok.findall(f"{_NS}si"):
                paylasilan.append("".join(t.text or "" for t in si.iter(f"{_NS}t")))

        kok = ET.fromstring(z.read(sayfa))
        satirlar = []
        for row in kok.iter(f"{_NS}row"):
            hucreler = {}
            for c in row.findall(f"{_NS}c"):
                hucreler[_sutun_indeksi(c.get("r"))] = _hucre_degeri(c, paylasilan)
            if hucreler:
                # Hücreler seyrek olabilir (boş sütun hiç yazılmaz), boşlukları dolduruyoruz.
                satirlar.append([hucreler.get(i, "") for i in range(max(hucreler) + 1)])
    return satirlar


def _sutun_eslemesi(basliklar):
    """Başlık satırından sütun indekslerini bulur.

    Sayfadaki başlık 'ExpenceType' diye yanlış yazılmış (c ile), o yüzden isim
    eşleşmesi normalize edilmiş ve toleranslı yapılıyor.
    """
    esleme = {}
    for i, baslik in enumerate(basliklar):
        ad = metin.normalize(baslik).replace(" ", "")
        if ad.startswith("expensecode"):
            esleme["kod"] = i
        elif ad.startswith("expensedescription"):
            esleme["aciklama"] = i
        elif ad.startswith("vatrate"):
            esleme["oran"] = i
        elif ad in ("expencetype", "expensetype"):
            esleme["tip"] = i
    return esleme


# ------------------------------------------------------- kod / imza mantığı ---

def _kod_ayristir(kod):
    """'P.007.0005.20' -> ('P', '007', '0005'). Ayrıştıramazsa None.

    Grup 3, alt grup 4 haneye tamamlanıyor: sayfada 'P.001.012.10' yanlış yazılmış,
    sıfır doldurma onu doğru ailenin ('001','0012') içine düşürüyor.
    'Y.022.00020' (nokta eksik) ve '689.01.001.0002' (bambaşka şema) buradan
    None dönüp ikinci geçişe kalır.
    """
    parcalar = str(kod).strip().split(".")
    if len(parcalar) != 4:
        return None
    tip, grup, alt, _son = parcalar
    tip = tip.strip().upper()
    if tip not in ("P", "Y"):
        return None
    return tip, grup.strip().zfill(3), alt.strip().zfill(4)


def _aciklama_imzasi(aciklama):
    """'Vergi / Harç %20' -> 'vergi harc'.

    Sondaki yüzde eki ve 'kdv' kelimesi atılınca aynı kategorinin farklı oranlı
    satırları tek imzada buluşuyor. Kodu bozuk satırları (Y.022.00020) doğru
    gruba bağlamak için kullanılıyor.
    """
    ad = metin.normalize(aciklama)
    ad = re.sub(r"%\s*\d*", " ", ad)
    ad = re.sub(r"\bkdv\b", " ", ad)
    return re.sub(r"\s+", " ", ad).strip()


# ------------------------------------------------------------------ yükleme ---

def _katalog_yolu(path=None):
    """Verilen yol yoksa config'deki sırayla ilk var olan dosyayı seçer."""
    adaylar = [path] if path else list(config.KATALOG_YOLLARI)
    for aday in adaylar:
        if aday and os.path.isfile(aday):
            return aday
    aranan = "\n  ".join(str(a) for a in adaylar if a)
    raise FileNotFoundError(f"Masraf kataloğu bulunamadı. Aranan yerler:\n  {aranan}")


def yol(path=None):
    """Kullanılacak katalog dosyasının yolu. Bulunamazsa FileNotFoundError.

    Servis, dosyanın değişip değişmediğini yoklamak için yüklemeden önce yolu
    bilmek zorunda; bu yüzden çözümleme dışarıya açıldı.
    """
    return _katalog_yolu(path)


def yukle(path=None):
    """Kataloğu okur (dosya değişmediyse önbellekten)."""
    yol = _katalog_yolu(path)
    durum = os.stat(yol)
    anahtar = (os.path.abspath(yol), durum.st_mtime_ns, durum.st_size)
    if anahtar in _CACHE:
        return _CACHE[anahtar]

    ham = _xlsx_satirlari(yol)
    if not ham:
        raise ValueError(f"Katalog boş: {yol}")

    sutun = _sutun_eslemesi(ham[0])
    eksik = {"kod", "aciklama", "oran", "tip"} - set(sutun)
    if eksik:
        raise ValueError(f"Katalogda beklenen sütunlar yok: {sorted(eksik)} ({yol})")

    satirlar, indeks, gruplar, sorunlar = [], {}, {}, []
    imzalar = {}
    bekleyen = []

    def _al(satir, ad):
        i = sutun[ad]
        return satir[i].strip() if i < len(satir) else ""

    # 1. geçiş: kodu düzgün ayrışan satırlar indeksi ve imza tablosunu kurar.
    for no, satir in enumerate(ham[1:], start=2):
        kod, aciklama = _al(satir, "kod"), _al(satir, "aciklama")
        tip_ham, oran_ham = _al(satir, "tip"), _al(satir, "oran")
        if not kod:
            continue

        oran = metin.parse_amount(oran_ham)
        if oran is None:
            sorunlar.append(f"satır {no}: VatRate okunamadı ({kod!r} / {oran_ham!r})")
            continue
        oran = int(round(oran))

        ayrisan = _kod_ayristir(kod)
        if ayrisan is None:
            bekleyen.append((no, kod, aciklama, oran, tip_ham))
            continue

        tip, grup, alt = ayrisan
        kayit = KatalogSatiri(kod, aciklama, oran, tip, grup, alt)
        satirlar.append(kayit)
        indeks[(tip, grup, alt, oran)] = kayit
        gruplar.setdefault((tip, grup, alt), {})[oran] = kayit
        imzalar.setdefault((tip, _aciklama_imzasi(aciklama)), (grup, alt))

    # 2. geçiş: kodu bozuk satırları açıklama imzasından doğru gruba bağlıyoruz.
    for no, kod, aciklama, oran, tip_ham in bekleyen:
        tip = tip_ham.strip().upper()[:1]
        hedef = imzalar.get((tip, _aciklama_imzasi(aciklama)))
        if not hedef:
            sorunlar.append(f"satır {no}: kod çözümlenemedi, indekse alınmadı ({kod!r} / {aciklama!r})")
            satirlar.append(KatalogSatiri(kod, aciklama, oran, tip_ham, None, None))
            continue
        grup, alt = hedef
        kayit = KatalogSatiri(kod, aciklama, oran, tip, grup, alt)
        satirlar.append(kayit)
        indeks.setdefault((tip, grup, alt, oran), kayit)
        gruplar.setdefault((tip, grup, alt), {}).setdefault(oran, kayit)
        sorunlar.append(f"satır {no}: kod bozuk ({kod!r}), açıklamadan {grup}.{alt} olarak eşlendi")

    katalog = Katalog(satirlar, indeks, gruplar, sorunlar, yol)
    # En eski girdiden başlayarak at (dict ekleme sırasını koruyor).
    while len(_CACHE) >= _CACHE_SINIRI:
        _CACHE.pop(next(iter(_CACHE)))
    _CACHE[anahtar] = katalog
    return katalog


# ------------------------------------------------------------------- arama ---

def kod_bul(katalog, tip, grup, alt, kdv_orani):
    """Tam eşleşme; yoksa None."""
    return katalog.indeks.get((tip, grup, alt, kdv_orani))


def oranlar(katalog, tip, grup, alt):
    """Bu tip+kategori için katalogda bulunan KDV oranları."""
    return sorted(katalog.gruplar.get((tip, grup, alt), {}))
