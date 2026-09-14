#!/usr/bin/env python3
"""
Fiş okuma servisi — arayüzsüz, JSON giren JSON çıkan.

Çalıştır:
    python servis.py --host 0.0.0.0 --port 8001

İki uç var, ikisi de JSON döner:
    POST /fis      {"image": <base64>, "expenseType": "p"|"y"}  -> masraf kayıtları
    GET  /saglik   servisin ayakta olduğunu söyler, OpenAI'a istek gitmez

HTML, tarayıcı ve arayüz YOK: bu dosya sunucuya kurulan servistir. Tarayıcıda
denemek için ayrı bir araç var (arayuz.py), o üretime kurulmaz.

Sözleşme SERVIS.md'de, kurulum KURULUM.md'de.

KİMLİK DOĞRULAMA YOK (kullanıcı kararı): porta erişebilen herkes fiş okutabilir
ve sunucunun OpenAI anahtarıyla istek atabilir. Tek koruma güvenlik duvarı
kuralının KAYNAK IP ile kısıtlanmasıdır.
"""

import argparse
import base64
import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import gpt_gorsel as cekirdek

# 8001, 8000 DEĞİL: aynı şirkette OCR projesinin fiş servisi 8000'de
# çalışıyor (YRGCWEBSRV1) ve onun da ucu POST /fis. Aynı sunucuya
# kurulursa port çakışır; farklı sunucuda bile aynı portu kullanmak
# adresleri karıştırmayı kolaylaştırırdı.
VARSAYILAN_PORT = 8001
AZAMI_GOVDE = 40 * 1024 * 1024           # istek gövdesinin üst sınırı
AZAMI_GORSEL = 15 * 1024 * 1024          # çözülmüş görselin üst sınırı
ESZAMANLI = 8                            # aynı anda işlenen istek sayısı
BEKLE = 5                                # 503 döndüğünde Retry-After (saniye)

API_ANAHTARI = ""                        # main() içinde doldurulur
_kapi = threading.Semaphore(ESZAMANLI)

# Görsel biçimi bayt imzasından tanınıyor: Pillow isteğe bağlı olduğu için ona
# güvenemiyoruz. TANIDIĞIMIZ biçim, DESTEKLEDİĞİMİZ biçimden geniş: BMP ve
# HEIC'i bilerek tanıyoruz ki çağırana "bunu JPEG'e çevir" diyebilelim.
# Tanımasaydık BMP biçim kontrolünden geçer, OpenAI reddeder ve çağıran
# 502 MODEL_HATASI alırdı — sözleşmede "tekrar denenebilir" yazan kod. İstemci
# asla başarılı olmayacak bir isteği tekrar tekrar denerdi.
_IMZALAR = ((b"\xff\xd8\xff", "jpeg"), (b"\x89PNG\r\n\x1a\n", "png"),
            (b"BM", "bmp"), (b"GIF87a", "gif"), (b"GIF89a", "gif"))

# OpenAI'ın kabul ettikleri. Hareketli GIF'te yalnızca ilk kare okunur.
DESTEKLENEN = ("jpeg", "png", "webp", "gif")

# expenseType: Türkçe harfler normalleştiriliyor. "YÖNETİCİ".lower() Python'da
# "yöneti̇ci" veriyor (İ -> i + birleşik nokta) ve düz eşleşme kaçıyor;
# çağıran .NET/Java istemcisi pekâlâ "Yönetici" gönderebilir.
_TR = (("ö", "o"), ("ü", "u"), ("ı", "i"), ("i̇", "i"),
       ("ş", "s"), ("ğ", "g"), ("ç", "c"))
_TIPLER = {"p": "P", "personel": "P", "y": "Y", "yonetici": "Y"}


def gorsel_turu(bayt):
    """Bayt imzasından biçimi döndürür; tanınmazsa None.

    Desteklenmeyen ama TANINAN biçimler de dönüyor ("bmp", "heic") ki çağırana
    ne yapacağı söylenebilsin. Bkz. DESTEKLENEN.
    """
    for imza, ad in _IMZALAR:
        if bayt.startswith(imza):
            return ad
    if bayt[:4] == b"RIFF" and bayt[8:12] == b"WEBP":
        return "webp"
    if bayt[4:8] == b"ftyp" and bayt[8:12] in (b"heic", b"heix", b"hevc",
                                               b"mif1", b"msf1"):
        return "heic"
    return None


def masraf_tipi(deger):
    """expenseType'ı "P"/"Y"ye çevirir; tanınmazsa None."""
    ad = str(deger or "").strip().casefold()
    for a, b in _TR:
        ad = ad.replace(a, b)
    return _TIPLER.get(ad)


class Sunucu(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    _ek_baslik = ()                      # tek yanıt için ek başlık (Retry-After)

    def log_message(self, bicim, *arg):
        pass                             # varsayılan istek logları gürültü yapmasın

    # ---------------- yanıt yardımcıları ----------------

    def _json(self, veri, kod=200):
        govde = json.dumps(veri, ensure_ascii=False).encode("utf-8")
        self.send_response(kod)
        for ad, deger in self._ek_baslik:
            self.send_header(ad, deger)
        self._ek_baslik = ()
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(govde)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(govde)

    def _hata(self, kod_http, kod, mesaj, bekle=None, govde_okunmadi=False):
        """Gerçek HTTP kodu + makine okunur `code`.

        Çağıran sistem yeniden deneme kararını durum koduna göre veriyor:
        4xx düzeltmeden tekrar gönderilmemeli, 5xx geçici.

        govde_okunmadi=True: istek gövdesi soketten OKUNMADAN reddedildi
        (yanlış yol, çok büyük gövde). HTTP/1.1'de bağlantı yeniden
        kullanıldığı için okunmayan gövde bir sonraki isteğe karışır ve
        istemci bağlantıyı kopuk bulur — temiz 404 yerine ağ hatası görür.
        Bu durumda bağlantıyı biz kapatıyoruz.
        """
        if bekle:
            self._ek_baslik = [("Retry-After", str(bekle))]
        if govde_okunmadi:
            self.close_connection = True
            self._ek_baslik = list(self._ek_baslik) + [("Connection", "close")]
        self._json({"error": {"code": kod, "message": mesaj}}, kod_http)

    def _govdeyi_at(self):
        """İstek gövdesini okuyup atar.

        Gövde okunmadan yanıt verip soketi kapatmak Windows'ta RST üretiyor ve
        istemci temiz bir 404 yerine "bağlantı iptal edildi" görüyor (ölçüldü:
        WinError 10053). Yanlış yola istek atan bir çağıranın aldığı cevap,
        ağ hatası değil anlaşılır bir hata olmalı.
        """
        try:
            uzunluk = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            return
        kalan = min(max(uzunluk, 0), AZAMI_GOVDE)
        while kalan > 0:
            parca = self.rfile.read(min(kalan, 65536))
            if not parca:
                break
            kalan -= len(parca)

    # ---------------- uçlar ----------------

    def do_GET(self):
        if self.path != "/saglik":
            self._hata(404, "YOL_YOK", "Yalnızca POST /fis ve GET /saglik var.",
                       govde_okunmadi=True)
            return
        # Ücretsiz: OpenAI'a istek gitmez. Katalog okunamıyorsa servis iş
        # göremez, 503 dönüyor ki yük dengeleyici sunucuyu devre dışı bıraksın.
        try:
            import katalog
            kat = katalog.yukle()
            self._json({"status": "ok",
                        "catalogRows": len(kat.satirlar),
                        "catalogIssues": len(kat.sorunlar),
                        "model": cekirdek.VARSAYILAN_MODEL,
                        "concurrencyLimit": ESZAMANLI})
        except Exception as hata:
            self._json({"status": "error", "message": f"Katalog okunamadı: {hata}"}, 503)

    def do_POST(self):
        if self.path != "/fis":
            # Gövdeyi okuyup atıyoruz ki bağlantı temiz kalsın (bkz. _govdeyi_at).
            self._govdeyi_at()
            self._hata(404, "YOL_YOK", "Yalnızca POST /fis ve GET /saglik var.")
            return
        try:
            uzunluk = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            uzunluk = 0
        if uzunluk <= 0 or uzunluk > AZAMI_GOVDE:
            # Gövdeyi OKUMUYORUZ: 40 MB'ı reddetmek için okumak anlamsız.
            self._hata(413, "IMAGE_BUYUK",
                       f"İstek gövdesi geçersiz ya da çok büyük "
                       f"(en fazla {AZAMI_GOVDE // 1024 // 1024} MB).",
                       govde_okunmadi=True)
            return
        try:
            istek = json.loads(self.rfile.read(uzunluk).decode("utf-8"))
        except Exception as hata:
            self._hata(400, "GOVDE_BOZUK", f"JSON okunamadı: {hata}")
            return
        if not isinstance(istek, dict):
            self._hata(400, "GOVDE_BOZUK", "Gövde bir JSON nesnesi olmalı.")
            return
        self._fis(istek)

    def _fis(self, istek):
        ham = istek.get("image")
        if not isinstance(ham, str) or not ham.strip():
            self._hata(400, "IMAGE_YOK", "image alanı zorunlu.")
            return

        tip = masraf_tipi(istek.get("expenseType"))
        if tip is None:
            self._hata(400, "EXPENSETYPE_GECERSIZ",
                       'expenseType "p" (personel) ya da "y" (yönetici) olmalı.')
            return

        # data: öneki varsa temizleniyor — çağıran taraf ikisini de gönderebilsin.
        govde = ham.split(",", 1)[1] if ham.startswith("data:") and "," in ham else ham
        try:
            bayt = base64.b64decode(govde, validate=True)
        except Exception:
            self._hata(400, "IMAGE_BOZUK", "base64 çözülemedi.")
            return
        if not bayt:
            self._hata(400, "IMAGE_BOS", "base64 çözüldü ama içerik boş.")
            return
        if len(bayt) > AZAMI_GORSEL:
            self._hata(413, "IMAGE_BUYUK",
                       f"Görsel {len(bayt) // 1024 // 1024} MB; en fazla "
                       f"{AZAMI_GORSEL // 1024 // 1024} MB.")
            return
        tur = gorsel_turu(bayt)
        if tur not in DESTEKLENEN:
            self._hata(415, "IMAGE_TANINMADI",
                       f"{tur.upper()} desteklenmiyor, JPEG'e çevirin." if tur else
                       "İçerik tanınan bir görsel değil (JPEG/PNG/WEBP/GIF).")
            return

        # Eşzamanlılık sınırı: aşılırsa kuyrukta bekletmiyoruz, hemen 503.
        # Bekleyen istek OpenAI tarafında da sıra beklerdi; çağıran tarafın
        # geri çekilmesi daha iyi.
        if not _kapi.acquire(blocking=False):
            self._hata(503, "MESGUL",
                       f"Eşzamanlı istek sınırı ({ESZAMANLI}) doldu.", bekle=BEKLE)
            return
        try:
            import fis_oku
            sonuc = fis_oku.oku(cekirdek._data_uri(bayt, f"image/{tur}"),
                                api_anahtari=API_ANAHTARI, tip=tip)
        except cekirdek.ApiHatasi as hata:
            self._hata(502, "MODEL_HATASI", f"({hata.kod}) {hata.mesaj}")
            return
        except FileNotFoundError as hata:
            self._hata(503, "KATALOG_YOK", f"Masraf kataloğu okunamadı: {hata}")
            return
        except Exception as hata:
            self._hata(500, "BEKLENMEYEN_HATA", str(hata))
            return
        finally:
            _kapi.release()
        self._json(sonuc)


class TekPortSunucu(ThreadingHTTPServer):
    """Portu paylaşmayan sunucu.

    ThreadingHTTPServer varsayılan olarak allow_reuse_address=1 ile geliyor.
    Windows'ta bu, port ZATEN DİNLENİYORKEN ikinci bir bağlanmaya izin veriyor:
    eski bir örnek ayakta kalmışsa iki sunucu aynı portta dinler ve istekler
    ikisi arasında rastgele dağılır.
    """
    allow_reuse_address = False
    daemon_threads = True


def main():
    global API_ANAHTARI
    cekirdek.konsolu_utf8_yap()
    cekirdek.env_dosyasini_yukle()

    parser = argparse.ArgumentParser(description="Fiş okuma servisi (arayüzsüz).")
    parser.add_argument("--host", default="127.0.0.1",
                        help="Bağlanma adresi. Ağa açmak için 0.0.0.0 "
                             "(varsayılan: 127.0.0.1, yalnızca bu makine)")
    parser.add_argument("--port", type=int, default=VARSAYILAN_PORT,
                        help=f"Port (varsayılan: {VARSAYILAN_PORT})")
    arg = parser.parse_args()

    API_ANAHTARI = cekirdek.api_anahtarini_al()   # anahtar yoksa anlaşılır hata

    # Port meşgulse BAŞKA PORTA GEÇMİYORUZ. Çağıran sistem 8001'e
    # yapılandırılmışken servis sessizce 8002'ye kaysa entegrasyon kırılır ve
    # kimse fark etmez; meşgul port açık bir hatayla durmalı.
    try:
        sunucu = TekPortSunucu((arg.host, arg.port), Sunucu)
    except OSError as hata:
        sys.exit(f"HATA: {arg.host}:{arg.port} açılamadı: {hata}\n"
                 f"Port meşgulse boşaltın ya da --port ile başka bir port verin.")

    print(f"Fiş okuma servisi:  http://{arg.host}:{arg.port}/")
    print(f"  POST /fis         base64 görsel + expenseType -> masraf kayıtları")
    print(f"  GET  /saglik      durum (OpenAI'a istek gitmez)")
    print(f"\nModel: {cekirdek.VARSAYILAN_MODEL} · eşzamanlı sınır: {ESZAMANLI}")
    if arg.host != "127.0.0.1":
        # Sunucu kendi API anahtarıyla istek atıyor: kimlik doğrulama olmadığı
        # için porta erişebilen herkes kontörü harcayabilir.
        print("\n!! Kimlik doğrulama YOK: porta erişebilen herkes fiş okutabilir")
        print("!! ve senin OpenAI anahtarınla istek atabilir.")
        print("!! Güvenlik duvarı kuralını KAYNAK IP ile kısıtlayın. Bkz. KURULUM.md")
    print("\nKapatmak için Ctrl+C\n")

    try:
        sunucu.serve_forever()
    except KeyboardInterrupt:
        print("\nKapatılıyor...")
    finally:
        sunucu.shutdown()
        sunucu.server_close()


if __name__ == "__main__":
    main()
