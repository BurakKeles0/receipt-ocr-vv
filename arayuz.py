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

import json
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

    # ---------------- GET ----------------

    def do_GET(self):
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
                detay=istek.get("detay") or "auto",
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
            # "hangi fiş hangi fotoğraftaydı" bilgisini kaybettirir.
            self._json({"hata": "Fiş modunda tek seferde bir fotoğraf işlenir."}, 400)
            return

        import fis_oku
        try:
            sonuc, ek = fis_oku.oku(
                gorseller[0], api_anahtari=API_ANAHTARI, model=model,
                tip=istek.get("tip"), detay=istek.get("detay") or "auto",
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
        self._json({"fis": sonuc, "gorunum": ek["gorunum"], "ozet": ek["ozet"],
                    "model": ek["model"],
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


def sunucuyu_baslat():
    """İlk boş portu bulup sunucuyu döndürür."""
    son_hata = None
    for port in range(ILK_PORT, ILK_PORT + 20):
        try:
            return TekPortSunucu(("127.0.0.1", port), Sunucu)
        except OSError as hata:
            son_hata = hata
    sys.exit(f"HATA: boş port bulunamadı ({ILK_PORT}-{ILK_PORT + 19}): {son_hata}")


def main():
    global API_ANAHTARI
    cekirdek.konsolu_utf8_yap()
    cekirdek.env_dosyasini_yukle()
    API_ANAHTARI = cekirdek.api_anahtarini_al()   # anahtar yoksa burada anlaşılır hata verir

    if not HTML_YOLU.is_file():
        sys.exit(f"HATA: arayuz.html bulunamadı: {HTML_YOLU}")

    sunucu = sunucuyu_baslat()
    adres = f"http://127.0.0.1:{sunucu.server_address[1]}/"
    print(f"Arayüz hazır:  {adres}")
    print(f"Varsayılan model: {cekirdek.VARSAYILAN_MODEL}")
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
