# Doğrulama veri seti (SCU-CENG alt kümesi)

Kaynak: [SCU-CENG Turkish Receipt Dataset](https://github.com/SCU-CENG/Receipt-Dataset) — MIT lisansı, metni `LICENSE` dosyasında.
`images/` orijinal fotoğraflar, `labels/` veri setinin kendi etiketleri (değiştirilmedi), `manifest.csv` özet.

Seçim kuralı (1.068 fişten 25'i):
1. Tarih ≥ 2023-07-10 (7346 sayılı Karar sonrası; %8 ve %18 yok).
2. Bütün kalemlerin KDV oranı {0, 1, 10, 20} içinde.
3. Etiket kendi içinde tutarlı: Σ kalem tutarı = toplam (±0,05 TL), kalemlerden türetilen KDV ≈ toplam KDV (±max(0,10 TL, %2)). 30 fiş bu yüzden elendi.
4. Gider kalemlerine yayıldı: otopark 2, yakıt 3, sağlık 3, market 7 (5'i karma KDV), yemek 4, kırtasiye 2, giyim 2, diğer 2.

`expense_group` firma/kalem adından anahtar kelimeyle atandı; veri setinin kendi etiketi değildir.
