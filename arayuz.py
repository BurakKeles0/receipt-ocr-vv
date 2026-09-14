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


class Sunucu(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    # ---------------- yardımcılar ----------------

    def _gonder(self, kod, govde: bytes, tur="application/json; charset=utf-8"):
        self.send_response(kod)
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
        if self.path not in ("/api/sor", "/api/fis"):
            self._gonder(404, b"yok", "text/plain; charset=utf-8")
            return

        try:
            uzunluk = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            uzunluk = 0
        if uzunluk <= 0 or uzunluk > AZAMI_GOVDE:
            self._json({"hata": "İstek boyutu geçersiz veya çok büyük (en fazla 40 MB)."}, 413)
            return

        try:
            istek = json.loads(self.rfile.read(uzunluk).decode("utf-8"))
        except Exception as hata:
            self._json({"hata": f"İstek okunamadı: {hata}"}, 400)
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
