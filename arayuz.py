#!/usr/bin/env python3
"""
gpt_gorsel.py için tarayıcıda çalışan küçük arayüz.

Çalıştır:
    python arayuz.py

Tarayıcı kendiliğinden açılır. Görseli sürükle-bırak (veya Ctrl+V ile yapıştır),
prompt'u yaz, Gönder'e bas. Kapatmak için bu pencerede Ctrl+C.

Sunucu yalnızca 127.0.0.1'e bağlanır, dışarıya açık değildir.
API isteğini gpt_gorsel.py yapar; anahtar tarayıcıya hiç gitmez.
"""

import argparse
import base64
import hmac
import json
import os
import socket
import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import gpt_gorsel as cekirdek

KLASOR = Path(__file__).resolve().parent
HTML_YOLU = KLASOR / "arayuz.html"
ILK_PORT = 8765
AZAMI_GOVDE = 40 * 1024 * 1024      # 40 MB — birkaç yüksek çözünürlüklü görsele yeter

API_ANAHTARI = ""                   # main() içinde doldurulur
PAROLA = ""                         # boşsa kimlik doğrulama kapalı

# --- Servis ucu (POST /fis) -------------------------------------------------
# Arayüzün /api/fis ucu tarayıcı için: hataları 200 ile döndürür, cevapta
# küçük resimler taşır. Çağıran SİSTEMLER için ayrı bir uç var; sözleşmesi
# SERVIS.md'de. İkisi aynı boru hattını kullanıyor, yalnızca kabuk farklı.
SERVIS_AZAMI_GORSEL = 15 * 1024 * 1024   # çözülmüş görselin üst sınırı
SERVIS_ESZAMANLI = 8                     # aynı anda işlenen istek sayısı
SERVIS_BEKLE = 5                         # 503 döndüğünde Retry-After (saniye)
_servis_kapisi = threading.Semaphore(SERVIS_ESZAMANLI)

# Görsel biçimi imzadan tanınıyor: Pillow isteğe bağlı olduğu için ona
# güvenemiyoruz. TANIDIĞIMIZ biçim, DESTEKLEDİĞİMİZ biçimden geniş: BMP ve
# HEIC'i bilerek tanıyoruz ki çağırana "bunu JPEG'e çevir" diyebilelim.
# Tanımasaydık BMP biçim kontrolünden geçer, OpenAI reddeder ve çağıran
# 502 MODEL_HATASI alırdı — belgede "tekrar denenebilir" yazan kod. İstemci
# asla başarılı olmayacak bir isteği tekrar tekrar denerdi.
_IMZALAR = ((b"\xff\xd8\xff", "jpeg"), (b"\x89PNG\r\n\x1a\n", "png"),
            (b"BM", "bmp"), (b"GIF87a", "gif"), (b"GIF89a", "gif"))

# OpenAI'ın kabul ettikleri. Hareketli GIF'te yalnızca ilk kare okunur.
DESTEKLENEN_GORSEL = ("jpeg", "png", "webp", "gif")


def _gorsel_turu(bayt):
    """Bayt imzasından biçimi döndürür; tanınmazsa None.

    Desteklenmeyen ama TANINAN biçimler de dönüyor ("bmp", "heic") ki
    çağırana ne yapacağı söylenebilsin. Bkz. DESTEKLENEN_GORSEL.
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


class Sunucu(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    # ---------------- yardımcılar ----------------

    _ek_baslik = ()                 # tek istek için ek başlıklar (ör. Retry-After)

    def _gonder(self, kod, govde: bytes, tur="application/json; charset=utf-8"):
        self.send_response(kod)
        for ad, deger in self._ek_baslik:
            self.send_header(ad, deger)
        self._ek_baslik = ()
        self.send_header("Content-Type", tur)
        self.send_header("Content-Length", str(len(govde)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(govde)

    def _json(self, veri, kod=200):
        self._gonder(kod, json.dumps(veri, ensure_ascii=False).encode("utf-8"))

    def log_message(self, bicim, *arg):
        pass  # varsayılan istek logları gürültü yapmasın

    def _yetkili(self):
        """PAROLA tanımlıysa HTTP Basic ile doğrular.

        Sunucu senin API anahtarınla istek atıyor: ağa açıldığında parolasız
        bırakmak, aynı ağdaki herkesin senin kontörünü harcayabilmesi demek.
        Basic auth düz HTTP üzerinde şifreleme sağlamaz (parola base64'tür,
        gizli değildir) — ama kazara erişimi ve meraklı gözleri keser.
        """
        if not PAROLA:
            return True
        baslik = self.headers.get("Authorization", "")
        if baslik.startswith("Basic "):
            try:
                cozulmus = base64.b64decode(baslik[6:]).decode("utf-8", "replace")
                _, _, verilen = cozulmus.partition(":")
                if hmac.compare_digest(verilen, PAROLA):
                    return True
            except Exception:
                pass
        # İstek gövdesini OKUYUP ATIYORUZ. Okumadan cevap verirsek keep-alive
        # bağlantısında okunmamış bayt kalıyor ve Windows bağlantıyı resetliyor:
        # istemci temiz bir 401 yerine "connection aborted" görüyor, yani
        # tarayıcı parola sormuyor. (Testte yakalandı.)
        try:
            uzunluk = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            uzunluk = 0
        while uzunluk > 0:
            parca = self.rfile.read(min(uzunluk, 65536))
            if not parca:
                break
            uzunluk -= len(parca)

        self.send_response(401)
        self.send_header("WWW-Authenticate", 'Basic realm="Fis Okuyucu"')
        self.send_header("Content-Length", "0")
        self.end_headers()
        return False

    # ---------------- GET ----------------

    def do_GET(self):
        if not self._yetkili():
            return
        if self.path in ("/", "/index.html"):
            try:
                self._gonder(200, HTML_YOLU.read_bytes(), "text/html; charset=utf-8")
            except FileNotFoundError:
                self._gonder(500, b"arayuz.html bulunamadi", "text/plain; charset=utf-8")
            return

        if self.path == "/saglik":
            # Ücretsiz: OpenAI'a istek gitmez. Yük dengeleyici ve izleme için.
            # Katalog okunamıyorsa servis iş göremez, 503 dönüyor.
            try:
                import katalog
                kat = katalog.yukle()
                self._json({"status": "ok",
                            "catalogRows": len(kat.satirlar),
                            "catalogIssues": len(kat.sorunlar),
                            "model": cekirdek.VARSAYILAN_MODEL,
                            "concurrencyLimit": SERVIS_ESZAMANLI})
            except Exception as hata:
                self._json({"status": "error", "message": f"Katalog okunamadı: {hata}"}, 503)
            return

        if self.path == "/api/istem":
            # Arayüzdeki kutuyu dosyadaki metinle dolduruyoruz ki kullanıcı
            # neyin gönderildiğini görsün ve üstünde oynayabilsin.
            try:
                import fis_oku
                self._json({"sistem": cekirdek._dosya_oku(fis_oku.SISTEM_ISTEMI)})
            except SystemExit:
                self._json({"sistem": "", "hata": "fis_sistem_istemi.txt okunamadı"})
            return

        if self.path == "/api/modeller":
            try:
                cevap = cekirdek.istek_gonder("/models", API_ANAHTARI, zaman_asimi=20)
                isimler = sorted(m["id"] for m in cevap.get("data", []))
            except Exception:
                isimler = []   # liste alınamazsa arayüz yine de çalışsın
            self._json({"modeller": isimler, "varsayilan": cekirdek.VARSAYILAN_MODEL})
            return

        self._gonder(404, b"yok", "text/plain; charset=utf-8")

    # ---------------- POST ----------------

    def do_POST(self):
        if not self._yetkili():
            return
        if self.path not in ("/api/sor", "/api/fis", "/fis"):
            self._gonder(404, b"yok", "text/plain; charset=utf-8")
            return

        servis = self.path == "/fis"
        try:
            uzunluk = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            uzunluk = 0
        if uzunluk <= 0 or uzunluk > AZAMI_GOVDE:
            if servis:
                self._servis_hata(413, "IMAGE_BUYUK",
                                  "İstek gövdesi çok büyük (en fazla 40 MB).")
            else:
                self._json({"hata": "İstek boyutu geçersiz veya çok büyük (en fazla 40 MB)."}, 413)
            return

        try:
            istek = json.loads(self.rfile.read(uzunluk).decode("utf-8"))
        except Exception as hata:
            if servis:
                self._servis_hata(400, "GOVDE_BOZUK", f"JSON okunamadı: {hata}")
            else:
                self._json({"hata": f"İstek okunamadı: {hata}"}, 400)
            return

        if servis:
            self._servis_fis(istek)
            return

        fis_modu = self.path == "/api/fis"
        prompt = (istek.get("prompt") or "").strip()
        if not prompt and not fis_modu:
            self._json({"hata": "Prompt boş olamaz."}, 400)
            return

        gorseller = istek.get("gorseller") or []
        # Sunucu diskten dosya okumaz; sadece tarayıcının gönderdiği veri kabul edilir.
        if any(not str(g).startswith(("data:", "http://", "https://")) for g in gorseller):
            self._json({"hata": "Geçersiz görsel verisi."}, 400)
            return

        model = (istek.get("model") or "").strip() or cekirdek.VARSAYILAN_MODEL

        if fis_modu:
            self._fis_modu(gorseller, model, istek)
            return
        try:
            cevap = cekirdek.sor(
                api_anahtari=API_ANAHTARI,
                model=model,
                prompt=prompt,
                gorseller=gorseller,
                sistem=(istek.get("sistem") or "").strip() or None,
                json_modu=bool(istek.get("json_modu")),
            )
        except cekirdek.ApiHatasi as hata:
            self._json({"hata": f"({hata.kod}) {hata.mesaj}"})
            return
        except Exception as hata:
            self._json({"hata": f"Beklenmeyen hata: {hata}"})
            return

        metin = (cevap.get("choices") or [{}])[0].get("message", {}).get("content") or ""
        self._json({"metin": metin, "kullanim": cevap.get("usage"), "model": cevap.get("model", model)})

    # ------------- servis ucu (çağıran sistemler için) -------------

    def _servis_hata(self, kod_http, kod, mesaj, bekle=None):
        """Servis hatası: gerçek HTTP kodu + makine okunur `code`.

        Arayüz ucu hataları 200 ile döndürüyor (tarayıcı metni gösteriyor);
        çağıran bir SİSTEM için bu yanlış — durum koduna göre yeniden deneme
        kararı verilebilmeli. Sözleşme SERVIS.md'de.
        """
        if bekle:
            self._ek_baslik = [("Retry-After", str(bekle))]
        self._json({"error": {"code": kod, "message": mesaj}}, kod_http)

    def _servis_fis(self, istek):
        """POST /fis — base64 görsel + expenseType, muhasebe JSON'u döner.

        Arayüzün /api/fis ucuyla AYNI boru hattını kullanıyor (fis_oku.oku);
        farkı kabuk: ham base64 kabul ediyor, gerçek durum kodları döndürüyor
        ve cevapta arayüze özel alan (küçük resim, görünüm paketi) taşımıyor.
        """
        ham = istek.get("image")
        if not isinstance(ham, str) or not ham.strip():
            self._servis_hata(400, "IMAGE_YOK", "image alanı zorunlu.")
            return

        # Türkçe harfler normalleştiriliyor: "YÖNETİCİ".lower() Python'da
        # "yöneti̇ci" veriyor (İ -> i + birleşik nokta), düz eşleşme kaçıyor.
        # Çağıran .NET/Java istemcisi pekâlâ "Yönetici" gönderebilir.
        tip_ham = str(istek.get("expenseType") or "").strip().casefold()
        for a, b in (("ö", "o"), ("ü", "u"), ("ı", "i"), ("i̇", "i"),
                     ("ş", "s"), ("ğ", "g"), ("ç", "c")):
            tip_ham = tip_ham.replace(a, b)
        tip = {"p": "P", "personel": "P", "y": "Y", "yonetici": "Y"}.get(tip_ham)
        if tip is None:
            self._servis_hata(400, "EXPENSETYPE_GECERSIZ",
                              'expenseType "p" (personel) ya da "y" (yönetici) olmalı.')
            return

        # data: öneki varsa temizleniyor — çağıran taraf ikisini de gönderebilsin.
        govde = ham.split(",", 1)[1] if ham.startswith("data:") and "," in ham else ham
        try:
            bayt = base64.b64decode(govde, validate=True)
        except Exception:
            self._servis_hata(400, "IMAGE_BOZUK", "base64 çözülemedi.")
            return
        if not bayt:
            self._servis_hata(400, "IMAGE_BOS", "base64 çözüldü ama içerik boş.")
            return
        if len(bayt) > SERVIS_AZAMI_GORSEL:
            self._servis_hata(413, "IMAGE_BUYUK",
                              f"Görsel {len(bayt) // 1024 // 1024} MB; en fazla "
                              f"{SERVIS_AZAMI_GORSEL // 1024 // 1024} MB.")
            return
        tur = _gorsel_turu(bayt)
        if tur not in DESTEKLENEN_GORSEL:
            self._servis_hata(
                415, "IMAGE_TANINMADI",
                f"{tur.upper()} desteklenmiyor, JPEG'e çevirin." if tur else
                "İçerik tanınan bir görsel değil (JPEG/PNG/WEBP/GIF).")
            return

        # Eşzamanlılık sınırı: aşılırsa kuyrukta bekletmiyoruz, hemen 503.
        # Bekleyen istek OpenAI tarafında da sıra beklerdi; çağıran tarafın
        # geri çekilmesi daha iyi.
        if not _servis_kapisi.acquire(blocking=False):
            self._servis_hata(503, "MESGUL",
                              f"Eşzamanlı istek sınırı ({SERVIS_ESZAMANLI}) doldu.",
                              bekle=SERVIS_BEKLE)
            return
        try:
            import fis_oku
            uri = cekirdek._data_uri(bayt, f"image/{tur}")
            sonuc = fis_oku.oku(uri, api_anahtari=API_ANAHTARI, tip=tip)
        except cekirdek.ApiHatasi as hata:
            self._servis_hata(502, "MODEL_HATASI", f"({hata.kod}) {hata.mesaj}")
            return
        except FileNotFoundError as hata:
            self._servis_hata(503, "KATALOG_YOK", f"Masraf kataloğu okunamadı: {hata}")
            return
        except Exception as hata:
            self._servis_hata(500, "BEKLENMEYEN_HATA", str(hata))
            return
        finally:
            _servis_kapisi.release()
        self._json(sonuc)

    def _fis_modu(self, gorseller, model, istek):
        """Fiş modu: hazır istemlerle oku, KDV'yi denetle, Excel'den kod ata."""
        if not gorseller:
            self._json({"hata": "Fiş modu için en az bir görsel gerekli."}, 400)
            return
        if len(gorseller) > 1:
            # Her fotoğraf ayrı bir belge kümesi; tek istekte birleştirmek
            # "hangi fiş hangi fotoğraftaydı" bilgisini kaybettirir. (Bir
            # fotoğrafı fiş fiş bölmek bundan farklı: parçalar aynı
            # fotoğraftan geliyor, o bilgi kaybolmuyor — bkz. BELGE_BOLME.)
            self._json({"hata": "Fiş modunda tek seferde bir fotoğraf işlenir."}, 400)
            return

        import fis_oku
        try:
            sonuc, ek = fis_oku.oku(
                gorseller[0], api_anahtari=API_ANAHTARI, model=model,
                tip=istek.get("tip"),
                sistem=(istek.get("sistem") or "").strip() or None,
                ayrinti=True)
        except cekirdek.ApiHatasi as hata:
            self._json({"hata": f"({hata.kod}) {hata.mesaj}"})
            return
        except FileNotFoundError as hata:
            self._json({"hata": f"Masraf kataloğu bulunamadı: {hata}"})
            return
        except Exception as hata:
            self._json({"hata": f"Fiş işlenemedi: {hata}"})
            return

        # Çalıştırma bilgileri fiş JSON'unun DIŞINDA duruyor; arayüz bunları
        # token satırında gösteriyor, indirilen JSON'a karışmıyorlar.
        # Fotoğraf bölündüyse parçaların küçük resimleri de gidiyor: kullanıcı
        # "dört fiş, dört parça" diye bakışta doğrulasın. Yanlış bir kesimi
        # yakalayacak aritmetik bir kapı yok; bu, sessiz hatayı görünür yapıyor.
        # Küçük resim üretilemeyen parça eleniyor; grup numarası ONUNLA BİRLİKTE
        # elenmeli, yoksa kalan resimler yanlış belgeyle etiketlenir.
        kucukler = [(g, k) for g, k in ((g, cekirdek.kucuk_resim(p))
                                        for g, p in zip(ek["gruplar"], ek["parcalar"])) if k]
        parcalar = [k for _, k in kucukler]
        self._json({"fis": sonuc, "gorunum": ek["gorunum"], "ozet": ek["ozet"],
                    "model": ek["model"], "parcalar": parcalar,
                    "gruplar": [g for g, _ in kucukler],
                    "kullanim": {"prompt_tokens": ek["kullanim"]["giris"],
                                 "completion_tokens": ek["kullanim"]["cikis"]}})


class TekPortSunucu(ThreadingHTTPServer):
    """Portu paylaşmayan sunucu.

    ThreadingHTTPServer varsayılan olarak allow_reuse_address=1 ile geliyor.
    Windows'ta bu, port ZATEN DİNLENİYORKEN ikinci bir bağlanmaya izin veriyor:
    eski bir örnek ayakta kalmışsa iki sunucu aynı portta dinler ve istekler
    ikisi arasında rastgele dağılır. Ölçüldü: kod güncellendikten sonra eski
    örnek cevap verdiği için yeni uç 404 döndü. Kapatınca port gerçekten
    doluysa hata alıyoruz ve bir sonraki porta geçiyoruz.
    """
    allow_reuse_address = False


def lan_adresi():
    """Bu makinenin ağdaki IP'si; bulunamazsa None."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))      # paket gönderilmiyor, sadece yerel IP seçtiriyoruz
        return s.getsockname()[0]
    except OSError:
        return None
    finally:
        s.close()


def sunucuyu_baslat(baglanma="127.0.0.1", ilk_port=ILK_PORT):
    """İlk boş portu bulup sunucuyu döndürür."""
    son_hata = None
    for port in range(ilk_port, ilk_port + 20):
        try:
            return TekPortSunucu((baglanma, port), Sunucu)
        except OSError as hata:
            son_hata = hata
    sys.exit(f"HATA: boş port bulunamadı ({ilk_port}-{ilk_port + 19}): {son_hata}")


def main():
    global API_ANAHTARI, PAROLA
    cekirdek.konsolu_utf8_yap()
    cekirdek.env_dosyasini_yukle()

    parser = argparse.ArgumentParser(description="Fiş okuyucu arayüzü.")
    parser.add_argument("--ag", action="store_true",
                        help="Aynı ağdaki diğer cihazlara aç (varsayılan: sadece bu makine)")
    parser.add_argument("--port", type=int, default=ILK_PORT,
                        help=f"Başlangıç portu (varsayılan: {ILK_PORT})")
    parser.add_argument("--parola", default=os.environ.get("FIS_OKUMA_PAROLA", ""),
                        help="Tarayıcıda sorulacak parola (FIS_OKUMA_PAROLA ile de verilebilir)")
    arg = parser.parse_args()

    API_ANAHTARI = cekirdek.api_anahtarini_al()   # anahtar yoksa burada anlaşılır hata verir
    PAROLA = arg.parola

    if not HTML_YOLU.is_file():
        sys.exit(f"HATA: arayuz.html bulunamadı: {HTML_YOLU}")

    baglanma = "0.0.0.0" if arg.ag else "127.0.0.1"
    sunucu = sunucuyu_baslat(baglanma, arg.port)
    port = sunucu.server_address[1]
    adres = f"http://127.0.0.1:{port}/"

    print(f"Arayüz hazır:  {adres}")
    if arg.ag:
        ip = lan_adresi()
        if ip:
            print(f"Ağdan erişim:  http://{ip}:{port}/")
        print()
        if PAROLA:
            print("Parola koruması AÇIK. Tarayıcı kullanıcı adı da sorarsa boş bırakılabilir.")
        else:
            # Sunucu senin anahtarınla istek atıyor: parolasız açmak, ağdaki
            # herkesin senin kontörünü harcayabilmesi demek.
            print("!! UYARI: parola YOK. Bu ağdaki herkes sayfayı açıp senin OpenAI")
            print("!! anahtarınla istek atabilir ve okunan fişleri görebilir.")
            print("!! Parola vermek için:  python arayuz.py --ag --parola gizli-bir-sey")
        print("!! Windows Güvenlik Duvarı engelliyorsa portu açman gerekir.")
    print(f"\nVarsayılan model: {cekirdek.VARSAYILAN_MODEL}")
    print("Kapatmak için Ctrl+C\n")

    threading.Timer(0.5, lambda: webbrowser.open(adres)).start()
    try:
        sunucu.serve_forever()
    except KeyboardInterrupt:
        print("\nKapatılıyor…")
    finally:
        sunucu.server_close()


if __name__ == "__main__":
    main()
