#!/usr/bin/env python3
"""Bir fotoğraftaki BÜTÜN fişleri okuyup masraf kayıtlarına çevirir.

Zincir:
    görsel -> EXIF düzeltme -> kırpma -> belge belge bölme
           -> model (parçalar tek istekte) -> JSON -> KDV tutarlılık kontrolü
           -> Excel'den masraf kodu -> kayıtlar

Kullanım:
    python fis_oku.py masa.jpg
    python fis_oku.py masa.jpg --tip Y --model gpt-4o
    python fis_oku.py masa.jpg -o sonuc.json
    python fis_oku.py masa.jpg --ham          # modelin ham cevabı, kod ataması yok

Masraf kodunu MODEL ÜRETMİYOR: model sadece kategoriyi sabit bir listeden
seçiyor, kod Excel'den (data/Masraf Listesi.xlsx) aranıyor.
"""

import argparse
import json
import sys
import time
from pathlib import Path

import ayarlar
import gpt_gorsel
import masraf

KLASOR = Path(__file__).resolve().parent
SISTEM_ISTEMI = KLASOR / "fis_sistem_istemi.txt"
KULLANICI_ISTEMI = KLASOR / "fis_kullanici_istemi.txt"


def _json_ayikla(ham):
    """Modelin metnini JSON'a çevirir.

    Model şemayı zorlamayan bir sunucudaysa metnin başına/sonuna açıklama
    eklemiş olabilir; ilk { ile son } arasını alıyoruz.
    """
    metin = (ham or "").strip()
    if not metin.startswith("{"):
        bas, son = metin.find("{"), metin.rfind("}")
        if bas == -1 or son == -1:
            raise ValueError(f"Yanıtta JSON yok: {metin[:200]}")
        metin = metin[bas:son + 1]
    try:
        return json.loads(metin)
    except json.JSONDecodeError as hata:
        raise ValueError(f"JSON ayrıştırılamadı: {hata}. Yanıt: {metin[:200]}")


def oku(gorsel, api_anahtari=None, model=None, tip=None,
        alanlar=None, ayrinti=False, sistem=None):
    """Bir görseldeki tüm fişleri okuyup masraf kayıtları döndürür.

    Dönen sözlükte SADECE fiş verisi vardır: fis_sayisi, kod_atanan, uyarilar,
    fisler. Model adı, süre, token sayısı gibi çalıştırma bilgileri çıktıyı
    kirletmesin diye ayrı pakette duruyor.

    gorsel: dosya yolu, http(s) linki ya da hazır data URI.
    alanlar: çıktı alanları; verilmezse ayarlar.MASRAF_CIKTI_ALANLARI.
    sistem: sistem istemi; verilmezse fis_sistem_istemi.txt okunur.
        Arayüzdeki kutu buradan geçiyor: dosyaya dokunmadan deneme yapmak
        için. Kalıcı değişiklik dosyanın kendisinde yapılmalı.
    ayrinti: True ise (cikti, ek) döner. ek şunları taşır:
        gorunum  ekran çizimi için sabit adlı kayıtlar — kullanıcı çıktı
                 alanlarını değiştirdiğinde arayüz ve özet bozulmasın diye
        ozet     {"fis_sayisi", "kod_atanan", "uyarilar"} sabit adlarla
        model    isteği karşılayan modelin adı
        saniye   geçen süre
        kullanim {"giris": ..., "cikis": ...} token sayıları
        bolme    bölme notu ("4 parçaya bölündü", "tek belge", ...)
        parcalar bölündüyse parçaların data URI'leri, bölünmediyse boş liste
        gruplar  her görselin hangi belgeye ait olduğu (uzun parça ikiye
                 bölündüyse iki görsel aynı numarayı taşır)
    """
    api_anahtari = api_anahtari or gpt_gorsel.api_anahtarini_al()
    model = model or gpt_gorsel.VARSAYILAN_MODEL

    baslangic = time.perf_counter()
    # Fotoğraf belge belge bölünüyor (gpt_gorsel.BELGE_BOLME) ve parçalar TEK
    # istekte ayrı görseller olarak gidiyor. ÖLÇÜLDÜ: aynı 4 fişin 3
    # fotoğrafında bütün kareyle 12 belgenin 4'ü, parçalarla 11'i doğru
    # okundu (bkz. KARARLAR §5d). Tek fişli fotoğrafta tek parça çıkıyor ve
    # istek bölmeden öncekiyle birebir aynı.
    parcalar, bolme_notu, gruplar = gpt_gorsel.gorsel_parcalari(gorsel)
    cevap = gpt_gorsel.sor(
        api_anahtari=api_anahtari,
        model=model,
        prompt=gpt_gorsel._dosya_oku(KULLANICI_ISTEMI),
        gorseller=parcalar,
        gorseller_hazir=True,
        sistem=sistem if sistem else gpt_gorsel._dosya_oku(SISTEM_ISTEMI),
        json_modu=True,
    )
    secim = (cevap.get("choices") or [{}])[0]
    kullanim = cevap.get("usage") or {}

    # Cevap token tavanında kesildiyse JSON zaten yarımdır. Bunu ayrıca
    # yakalıyoruz çünkü _json_ayikla'nın mesajı ("Unterminated string...")
    # sebebi gizliyor. ÖLÇÜLDÜ: gerçek bir fotoğrafta model tekrara girip
    # 16.384 token üretti; kullanıcı ekranda yalnızca ayrıştırma hatası
    # gördü. Tavanı gpt_gorsel.VARSAYILAN_MAX_TOKEN koyuyor.
    if secim.get("finish_reason") == "length":
        raise ValueError(
            f"Model cevabı {kullanim.get('completion_tokens', '?')} token'da "
            f"kesildi (çıkış tavanı). Fotoğrafta çok fazla belge olabilir ya da "
            f"model tekrara girmiş olabilir; fotoğrafı bölüp tekrar deneyin.")

    ham = secim.get("message", {}).get("content") or ""
    okunan = _json_ayikla(ham)

    # Uzun bir parça ikiye bölündüyse modelin iki yarıyı iki BELGE sanması
    # riski var ve bunu yakalayan aritmetik kapı yok. Yalnızca gerçekten kesim
    # yapıldıysa soruluyor: az bölünen fotoğrafta (bir parçada iki fiş) belge
    # sayısının parça sayısını aşması normaldir, boşuna uyarı çıkmasın.
    kesildi = len(gruplar) > len(set(gruplar))
    sonuc = masraf.hepsini_isle(okunan, tip, alanlar,
                                beklenen_belge=len(set(gruplar)) if kesildi else None)
    ek = {
        "gorunum": sonuc.pop("_gorunum"),     # çıktıya sızmasın
        "ozet": sonuc.pop("_ozet"),           # sabit adlı sayaçlar
        "model": cevap.get("model", model),
        "saniye": round(time.perf_counter() - baslangic, 2),
        "kullanim": {"giris": kullanim.get("prompt_tokens"),
                     "cikis": kullanim.get("completion_tokens")},
        "bolme": bolme_notu,
        # Arayüz bölmeyi kullanıcıya göstermek için bunlardan küçük resim
        # çiziyor: yanlış bir kesimi yakalayacak aritmetik bir kapı yok, göz var.
        "parcalar": parcalar if len(parcalar) > 1 else [],
        "gruplar": gruplar if len(parcalar) > 1 else [],
    }
    return (sonuc, ek) if ayrinti else sonuc


def _ozet_yaz(ek):
    """Sonucu insan okunur biçimde yazar.

    Tamamen ek paketinden okuyor (sabit adlar): kullanıcı çıktı alanlarını ya da
    üst düzey anahtarları değiştirdiğinde bu özet bozulmasın diye.
    """
    ozet, gorunum = ek["ozet"], ek["gorunum"]
    # Belge ve kayıt sayısı artık farklı olabilir: karma KDV'li bir belge
    # oranlarına bölünüp birden fazla kayıt üretiyor.
    print(f"\n{ozet['fis_sayisi']} belge · {ozet['kayit_sayisi']} kayıt · "
          f"{ozet['kod_atanan']} kayda masraf kodu atandı.")
    for uyari in ozet["uyarilar"]:
        print(f"  ! {uyari}")
    print()
    for f in gorunum:
        kod = f["expenseCode"]
        isaret = "  " if kod != ayarlar.KOD_YOK_ISARETI else " !"
        no = (f"{f['index']}.{f['part']}" if (f["partCount"] or 1) > 1
              else f"{f['index']}.")
        print(f"{isaret}{no} {f['supplier'] or '(unvan okunamadı)'}"
              f"   güven={f['confidence']}")
        print(f"     {kod}  {f['expenseDescription']}")
        print(f"     tarih={f['date']}  toplam={f['totalAmount']}  "
              f"kdv={f['vatAmount']}  oran={f['vatRate']}")
        for uyari in f["warnings"]:
            print(f"     - {uyari}")
        print()


def main():
    gpt_gorsel.konsolu_utf8_yap()
    gpt_gorsel.env_dosyasini_yukle()

    parser = argparse.ArgumentParser(
        description="Bir fotoğraftaki tüm fişleri okuyup masraf kodlarına bağlar.")
    parser.add_argument("gorsel", help="Fotoğraf yolu veya http(s) linki")
    parser.add_argument("-m", "--model", default=gpt_gorsel.VARSAYILAN_MODEL,
                        help=f"Model adı (varsayılan: {gpt_gorsel.VARSAYILAN_MODEL})")
    parser.add_argument("--tip", default=ayarlar.VARSAYILAN_TIP, choices=["P", "Y"],
                        help=f"Masraf tipi: P personel, Y yönetici "
                             f"(varsayılan: {ayarlar.VARSAYILAN_TIP})")
    parser.add_argument("-o", "--cikti", metavar="DOSYA", help="Sonucu JSON olarak bu dosyaya yaz")
    parser.add_argument("--ham", action="store_true",
                        help="Sonucu ham JSON olarak ekrana bas (özet yerine)")
    arg = parser.parse_args()

    print(f"[{arg.model}] okunuyor...", file=sys.stderr)
    try:
        sonuc, ek = oku(arg.gorsel, model=arg.model, tip=arg.tip, ayrinti=True)
    except gpt_gorsel.ApiHatasi as hata:
        sys.exit(f"API HATASI ({hata.kod}): {hata.mesaj}")
    except (ValueError, FileNotFoundError) as hata:
        sys.exit(f"HATA: {hata}")

    if arg.ham:
        print(json.dumps(sonuc, ensure_ascii=False, indent=2))
    else:
        _ozet_yaz(ek)
        k = ek["kullanim"]
        print(f"--- {ek['model']} · {ek['saniye']} sn · "
              f"girdi {k['giris']} / çıktı {k['cikis']} token ---", file=sys.stderr)

    if arg.cikti:
        Path(arg.cikti).write_text(json.dumps(sonuc, ensure_ascii=False, indent=2),
                                   encoding="utf-8")
        print(f"Yazıldı: {arg.cikti}", file=sys.stderr)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit("\nİptal edildi.")
