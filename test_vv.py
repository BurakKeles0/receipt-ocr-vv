"""SEN4013 V&V test suite — offline, no OpenAI calls.

Run:  pytest test_vv.py -v          (coverage: coverage run --branch -m pytest test_vv.py)

test_fis.py stays untouched as the project's regression baseline. This file adds
test cases designed with named techniques so they can be traced in the report:

  EP   equivalence partitioning      BVA  boundary value analysis
  DT   decision table                F    documented finding (xfail, strict)

Requirements under test (derived from README/ayarlar.py and Turkish VAT law):
  R1  Amounts printed in Turkish formats are parsed to the right float; garbage -> None.
  R2  Dates (dd-mm-yyyy, dd/mm/yyyy, dd.mm.yyyy, ISO, 2-digit year) parse; impossible dates -> None.
  R3  Times HH:MM (00:00-23:59) parse; anything else -> None.
  R4  Single-rate receipts: VAT amount must match the rate within max(0.50 TL, 5 %) (inclusive),
      otherwise no expense code is assigned.
  R5  Only VAT rates valid after 2023-07-10 (0, 1, 10, 20; Presidential Decree 7346) get a code.
  R6  Unknown category / missing catalogue row -> fallback 'diger_giderler' with a warning.
  R7  Mixed-VAT split: no part may be negative; Gate 1 (sum of parts == document total,
      ±0.05 TL inclusive) and Gate 2 (sum of part VAT == document VAT, ±0.10 TL inclusive)
      must hold. A gate whose document value could not be read is skipped. Gate 2 is waived
      (with a warning) when Gate 1 held, there is more than one part and every part's read
      VAT matches its own rate.
      Observation: a skipped Gate 1 produces a warning, a skipped Gate 2 does not (TC-DT-02
      vs TC-DT-04) — reported, not asserted as a defect.
  R8  Service input validation: image type from magic bytes, expense type P/Y.
  R9  Settings documented for .env (OPENAI_BASE_URL, OPENAI_MODEL) take effect.
"""

import datetime
import json

import pytest

import ayarlar
import gpt_gorsel
import katalog
import masraf
import metin
import servis

D = datetime.date
WARN = ayarlar.KOD_YOK_ISARETI


@pytest.fixture(scope="module")
def kat():
    return katalog.yukle()


def receipt(kat, category, total, vat, rate, tip="P", **kw):
    fis = {"kategori": category, "toplam_tutar": total, "kdv_tutari": vat, "kdv_orani": rate}
    return masraf.fis_havuzu(fis, kat, tip, **kw)


def part(rate, total, vat, derived=False):
    return {"oran": rate, "toplam": total, "kdv": vat, "turetildi": derived}


# Real breakdowns quoted in ayarlar.py / KARARLAR.md
MIGROS = [part(1, 220.85, 2.19), part(20, 268.19, 40.91)]          # total 489.04, VAT 43.10
KOTON = [part(10, 749.99, 68.18), part(20, 8.00, 1.33)]            # total 757.99, VAT 69.51
DERIVED = [part(1, 100.00, 0.99, True), part(20, 50.00, 8.33, True)]  # total 150.00, VAT 9.32


# ---------------------------------------------------------------- R1 amounts
@pytest.mark.parametrize("text, expected", [
    pytest.param("1.147,50", 1147.50, id="TC-PA-01 EP thousands-dot+decimal-comma"),
    pytest.param("16,67", 16.67, id="TC-PA-02 EP decimal-comma-only"),
    pytest.param("1.350", 1350.0, id="TC-PA-03 EP dot-thousands (3-digit group)"),
    pytest.param("100.0", 100.0, id="TC-PA-04 EP dot-decimal (1-digit group)"),
    pytest.param("1.234.567", 1234567.0, id="TC-PA-05 EP multiple-thousand-groups"),
    pytest.param("2.359.97", 2359.97, id="TC-PA-06 EP OCR-comma-read-as-dot"),
    pytest.param("B3RA *510,00", 510.0, id="TC-PA-07 EP garbage-token-prefix"),
    pytest.param(42, 42.0, id="TC-PA-08 EP numeric-input"),
    pytest.param(None, None, id="TC-PA-09 EP None"),
    pytest.param("TOPLAM", None, id="TC-PA-10 EP no-digits"),
    pytest.param("1,2,3", None, id="TC-PA-11 EP unparseable-separators"),
])
def test_parse_amount(text, expected):
    assert metin.parse_amount(text) == expected


# ---------------------------------------------------------------- R2 dates
@pytest.mark.parametrize("text, expected", [
    pytest.param("19-02-2026", D(2026, 2, 19), id="TC-PD-01 EP dash"),
    pytest.param("23/06/2026", D(2026, 6, 23), id="TC-PD-02 EP slash"),
    pytest.param("19.02.2026", D(2026, 2, 19), id="TC-PD-03 EP dot"),
    pytest.param("2026-02-19", D(2026, 2, 19), id="TC-PD-04 EP ISO"),
    pytest.param("19-02-26", D(2026, 2, 19), id="TC-PD-05 EP 2-digit-year"),
    pytest.param(":23/06/2026", D(2026, 6, 23), id="TC-PD-06 EP OCR-prefix-noise"),
    pytest.param("31-01-2026", D(2026, 1, 31), id="TC-PD-07 BVA day=31 (max)"),
    pytest.param("32-01-2026", None, id="TC-PD-08 BVA day=32 (max+1)"),
    pytest.param("15-12-2026", D(2026, 12, 15), id="TC-PD-09 BVA month=12 (max)"),
    pytest.param("15-13-2026", None, id="TC-PD-10 BVA month=13 (max+1)"),
    pytest.param("15-00-2026", None, id="TC-PD-11 BVA month=0 (min-1)"),
    pytest.param("29-02-2024", D(2024, 2, 29), id="TC-PD-12 BVA leap-day leap-year"),
    pytest.param("29-02-2023", None, id="TC-PD-13 BVA leap-day non-leap-year"),
    pytest.param(D(2026, 1, 1), D(2026, 1, 1), id="TC-PD-14 EP date-object"),
    pytest.param("tarih yok", None, id="TC-PD-15 EP no-date"),
    pytest.param(None, None, id="TC-PD-16 EP None"),
])
def test_parse_date(text, expected):
    assert metin.parse_date(text) == expected


# ---------------------------------------------------------------- R3 times
@pytest.mark.parametrize("text, expected", [
    pytest.param("00:00", "00:00", id="TC-PT-01 BVA min"),
    pytest.param("23:59", "23:59", id="TC-PT-02 BVA max"),
    pytest.param("24:00", None, id="TC-PT-03 BVA hour=24 (max+1)"),
    pytest.param("12:60", None, id="TC-PT-04 BVA minute=60 (max+1)"),
    pytest.param("9:05", "09:05", id="TC-PT-05 EP single-digit-hour padded"),
    pytest.param("SAAT 14:35", "14:35", id="TC-PT-06 EP embedded-in-text"),
    pytest.param(None, None, id="TC-PT-07 EP None"),
])
def test_parse_time(text, expected):
    assert metin.parse_time(text) == expected


# ---------------------------------------------------------------- R4 VAT consistency
# expected VAT = total * rate / (100 + rate); tolerance = max(0.50, 0.05 * expected)
@pytest.mark.parametrize("category, total, rate, vat, accepted", [
    # expected 20.00 -> tolerance 1.00 (5 % rule dominates)
    pytest.param("otopark", 120, 20, 21.00, True, id="TC-VC-01 BVA +1.00 (upper bound)"),
    pytest.param("otopark", 120, 20, 21.01, False, id="TC-VC-02 BVA +1.01 (upper+1)"),
    pytest.param("otopark", 120, 20, 19.00, True, id="TC-VC-03 BVA -1.00 (lower bound)"),
    pytest.param("otopark", 120, 20, 18.99, False, id="TC-VC-04 BVA -1.01 (lower-1)"),
    # expected 1.00 -> tolerance 0.50 (TL floor dominates)
    pytest.param("yemek_icecek", 11, 10, 1.50, True, id="TC-VC-05 BVA +0.50 floor bound"),
    pytest.param("yemek_icecek", 11, 10, 1.51, False, id="TC-VC-06 BVA +0.51 floor+1"),
    pytest.param("yemek_icecek", 11, 10, 0.50, True, id="TC-VC-07 BVA -0.50 floor bound"),
    pytest.param("yemek_icecek", 11, 10, 0.49, False, id="TC-VC-08 BVA -0.51 floor-1"),
])
def test_vat_consistency_tolerance(kat, category, total, rate, vat, accepted):
    h = receipt(kat, category, total, vat, rate)
    if accepted:
        assert h["kod"] != WARN and h["oran"] == rate
    else:
        assert h["kod"] == WARN and h["oran"] is None
        assert any("KDV tutarı orana uymuyor" in u for u in h["uyarilar"])


# ---------------------------------------------------------------- R5 VAT rates
@pytest.mark.parametrize("rate, code", [
    pytest.param(0, "P.001.0014.00", id="TC-VR-01 EP valid 0%"),
    pytest.param(1, "P.001.0014.01", id="TC-VR-02 EP valid 1%"),
    pytest.param(10, "P.001.0014.10", id="TC-VR-03 EP valid 10%"),
    pytest.param(20, "P.001.0014.20", id="TC-VR-04 EP valid 20%"),
    pytest.param("%20", "P.001.0014.20", id="TC-VR-05 EP rate-as-text"),
])
def test_valid_rates_get_code(kat, rate, code):
    h = receipt(kat, "saglik", 100, None, rate)
    assert h["kod"] == code


@pytest.mark.parametrize("rate", [
    pytest.param(18, id="TC-VR-06 EP repealed 18%"),
    pytest.param(5, id="TC-VR-07 EP never-valid 5%"),
])
def test_invalid_rates_get_no_code(kat, rate):
    h = receipt(kat, "saglik", 100, None, rate)
    assert h["kod"] == WARN and h["oran"] is None
    assert "masraf listesinde yok" in h["aciklama"]


@pytest.mark.xfail(strict=True, reason=(
    "F-01: 8 % was repealed on 2023-07-10 (Decree 7346, 8 -> 10). ayarlar.KDV_ORANLARI, "
    "the Excel catalogue and the system prompt still accept 8, so a hallucinated 8 % slice "
    "gets a real expense code (seen in KARARLAR.md 5c, MACROCENTER). Kept as a finding."))
def test_F01_repealed_8_percent_rejected(kat):
    h = receipt(kat, "saglik", 100, None, 8)               # TC-VR-08 EP repealed 8%
    assert h["kod"] == WARN


# ---------------------------------------------------------------- R6 category fallback
def test_unknown_category_falls_back(kat):                  # TC-CF-01 EP
    h = receipt(kat, "uzay_gideri", 120, None, 20)
    assert h["kategori"] == "diger_giderler" and h["kod"] == "P.001.0016.20"
    assert any("listede yok" in u for u in h["uyarilar"])


def test_missing_catalogue_row_falls_back(kat):             # TC-CF-02 EP
    h = receipt(kat, "yakit", 110, None, 10)                # fuel has only 20 % in catalogue
    assert (h["kod"], h["kategori"], h["guven"]) == ("P.001.0016.10", "diger_giderler", "dusuk")
    assert any("diger_giderler' denendi" in u for u in h["uyarilar"])


def test_missing_catalogue_row_without_fallback(kat):       # TC-CF-03 EP (split parts)
    h = receipt(kat, "yakit", 110, None, 10, fallback=False)
    assert h["kod"] == WARN and h["kategori"] == "yakit"


# ---------------------------------------------------------------- R7 decision table
# Conditions: C1 a part is negative | C2 document total read | C3 Gate 1 holds |
#             C4 document VAT read  | C5 Gate 2 holds | C6a >1 part | C6b every part's read VAT fits its rate
# 'compared' = the (expected, got) pair the function returns; it identifies which check decided.
@pytest.mark.parametrize("parts, total, vat, ok, warn, compared", [
    pytest.param([part(1, 100.0, 0.99), part(20, -5.0, None)], 95.0, None, False, "eksi",
                 (95.0, 95.0), id="TC-DT-01 C1=Y -> reject"),
    pytest.param([part(0, 0.0, 0.0), part(20, 120.0, 20.0)], 120.0, 20.0, True, None,
                 (120.0, 120.0), id="TC-DT-02b C1 boundary: 0.00 part is not negative -> accept"),
    pytest.param(MIGROS, None, None, True, "okunamadı",
                 (None, 489.04), id="TC-DT-02 C2=N C4=N -> accept+warn"),
    pytest.param(MIGROS, None, 43.10, True, "okunamadı",
                 (None, 489.04), id="TC-DT-03b C2=N C5=Y -> accept+warn"),
    pytest.param(MIGROS, 490.04, 43.10, False, "Parçaların toplamı",
                 (490.04, 489.04), id="TC-DT-03 C3=N -> reject at Gate 1"),
    pytest.param(MIGROS, 489.04, None, True, None,
                 (489.04, 489.04), id="TC-DT-04 C3=Y C4=N -> accept (no warning)"),
    pytest.param(MIGROS, 489.04, 43.10, True, None,
                 (489.04, 489.04), id="TC-DT-05 C3=Y C5=Y -> accept"),
    pytest.param(KOTON, 757.99, 68.18, True, "TOPKDV yanlış okunmuş",
                 (757.99, 757.99), id="TC-DT-06 C5=N C6a=Y C6b=Y -> accept+warn (KOTON)"),
    # part VAT 67.00 vs expected 68.18: off by 1.18, inside max(0.50, 5 % = 3.41)
    pytest.param([part(10, 749.99, 67.00), part(20, 8.00, 1.33)], 757.99, 75.00, True,
                 "TOPKDV yanlış okunmuş", (757.99, 757.99),
                 id="TC-DT-06b C6b uses the 5 % rule, not the 0.50 TL floor -> accept+warn"),
    pytest.param([part(10, 749.99, 68.18)], 749.99, 60.00, False, "KDV toplamı",
                 (60.00, 68.18), id="TC-DT-07 C5=N C6a=N -> reject at Gate 2"),
    pytest.param([part(10, 749.99, 60.00), part(20, 8.00, 1.33)], 757.99, 69.51, False,
                 "KDV toplamı", (69.51, 61.33), id="TC-DT-08 C5=N C6b=N (read VAT off rate) -> reject"),
    pytest.param(DERIVED, 150.00, 9.82, False, "KDV toplamı",
                 (9.82, 9.32), id="TC-DT-08b C5=N C6b=N (derived VAT) -> reject"),
    pytest.param(KOTON, None, 60.00, False, "KDV toplamı",
                 (60.00, 69.51), id="TC-DT-09 C2=N C5=N -> reject (waiver needs Gate 1)"),
])
def test_split_decision_table(parts, total, vat, ok, warn, compared):
    gecerli, uyarilar, sebep, beklenen, gelen = masraf.kirilim_dogrula(parts, total, vat)
    assert gecerli is ok
    assert (sebep is None) is ok
    assert (beklenen, gelen) == compared
    if warn is None:
        assert uyarilar == []
    else:
        assert any(warn in u for u in uyarilar)


# ---------------------------------------------------------------- R7 boundaries
@pytest.mark.parametrize("total, ok", [
    pytest.param(489.08, True, id="TC-G1-01 BVA +0.04"),
    pytest.param(489.09, True, id="TC-G1-02 BVA +0.05 nominal (float diff 0.04999...)"),
    pytest.param(489.10, False, id="TC-G1-03 BVA +0.06"),
    pytest.param(489.00, True, id="TC-G1-04 BVA -0.04"),
    pytest.param(488.98, False, id="TC-G1-05 BVA -0.06"),
])
def test_gate1_total_tolerance(total, ok):
    assert masraf.kirilim_dogrula(MIGROS, total, None)[0] is ok


def test_gate1_exact_boundary():                             # TC-G1-10 BVA float diff == 0.05
    assert abs(0.11 - 0.16) == 0.05                          # precondition: truly on the bound
    assert masraf.kirilim_dogrula([part(1, 0.11, 0.0)], 0.16, None)[0] is True


@pytest.mark.parametrize("parts, total", [
    pytest.param(MIGROS, 488.99, id="TC-G1-06 BVA -0.05 Migros"),
    pytest.param(DERIVED, 150.05, id="TC-G1-07 BVA +0.05"),
    pytest.param(DERIVED, 149.95, id="TC-G1-08 BVA -0.05"),
    pytest.param([part(1, 10.00, 0.10)], 10.05, id="TC-G1-09 BVA +0.05 small"),
])
@pytest.mark.xfail(strict=True, reason=(
    "F-02: Gate 1 compares the unrounded float difference with '>' (masraf.kirilim_dogrula). "
    "150.05 - 150.00 == 0.0500000000000114 > 0.05, so a difference of exactly 0.05 TL is "
    "rejected for most amounts but accepted for 489.09 (TC-G1-02). Gate 2 rounds the "
    "difference first and does not have this problem. Kept as a finding."))
def test_F02_gate1_inclusive_boundary(parts, total):
    assert masraf.kirilim_dogrula(parts, total, None)[0] is True


# Derived-VAT parts are not self-consistent, so Gate 2 is decided by tolerance alone.
@pytest.mark.parametrize("vat, ok", [
    pytest.param(9.42, True, id="TC-G2-01 BVA +0.10 (bound)"),
    pytest.param(9.43, False, id="TC-G2-02 BVA +0.11"),
    pytest.param(9.22, True, id="TC-G2-03 BVA -0.10 (bound)"),
    pytest.param(9.21, False, id="TC-G2-04 BVA -0.11"),
])
def test_gate2_vat_tolerance(vat, ok):
    assert masraf.kirilim_dogrula(DERIVED, 150.00, vat)[0] is ok


# ---------------------------------------------------------------- normalisation of model output
@pytest.mark.parametrize("value, expected", [
    pytest.param("%18", 18, id="TC-NR-01 EP percent-text"),
    pytest.param(19.6, 20, id="TC-NR-02 EP float-rounded"),
    pytest.param(True, None, id="TC-NR-03 EP bool-is-not-a-rate"),
    pytest.param("abc", None, id="TC-NR-04 EP non-numeric"),
])
def test_rate_normalisation(value, expected):
    assert masraf._oran_normalize(value) == expected


@pytest.mark.parametrize("value, expected", [
    pytest.param("false", False, id="TC-NB-01 EP 'false' text"),
    pytest.param("Hayır", False, id="TC-NB-02 EP Turkish no"),
    pytest.param("true", True, id="TC-NB-03 EP 'true' text"),
    pytest.param(0, False, id="TC-NB-04 EP zero"),
    pytest.param(1, True, id="TC-NB-05 EP one"),
])
def test_flag_normalisation(value, expected):
    assert masraf._bool_normalize(value) is expected


# ---------------------------------------------------------------- R8 service input validation
@pytest.mark.parametrize("data, expected", [
    pytest.param(b"\xff\xd8\xff\xe0" + b"x" * 20, "jpeg", id="TC-IT-01 EP jpeg"),
    pytest.param(b"\x89PNG\r\n\x1a\n" + b"x" * 20, "png", id="TC-IT-02 EP png"),
    pytest.param(b"GIF89a" + b"x" * 20, "gif", id="TC-IT-03 EP gif"),
    pytest.param(b"RIFF\x00\x00\x00\x00WEBP" + b"x" * 20, "webp", id="TC-IT-04 EP webp"),
    pytest.param(b"BM" + b"x" * 20, "bmp", id="TC-IT-05 EP bmp (recognised, unsupported)"),
    pytest.param(b"\x00\x00\x00\x18ftypheic" + b"x" * 20, "heic", id="TC-IT-06 EP heic"),
    pytest.param(b"%PDF-1.7" + b"x" * 20, None, id="TC-IT-07 EP unknown"),
    pytest.param(b"", None, id="TC-IT-08 BVA empty"),
])
def test_image_type(data, expected):
    assert servis.gorsel_turu(data) == expected


@pytest.mark.parametrize("value, expected", [
    pytest.param("P", "P", id="TC-ET-01 EP code P"),
    pytest.param("personel", "P", id="TC-ET-02 EP word personel"),
    pytest.param(" y ", "Y", id="TC-ET-03 EP code y padded"),
    pytest.param("Yönetici", "Y", id="TC-ET-04 EP Turkish chars"),
    pytest.param("YÖNETİCİ", "Y", id="TC-ET-05 EP Turkish upper dotted-I"),
    pytest.param("X", None, id="TC-ET-06 EP unknown"),
    pytest.param(None, None, id="TC-ET-07 EP None"),
])
def test_expense_type(value, expected):
    assert servis.masraf_tipi(value) == expected


# ---------------------------------------------------------------- R9 configuration
@pytest.mark.xfail(strict=True, reason=(
    "F-04: gpt_gorsel reads OPENAI_BASE_URL into API_TABANI at import time, but main() of "
    "fis_oku/servis/arayuz loads .env only afterwards. A base URL (e.g. OpenRouter) written "
    "to .env, as README suggests, is silently ignored and requests go to api.openai.com. "
    "Workaround: set the variable in the shell before starting. Kept as a finding."))
def test_F04_env_base_url_takes_effect(monkeypatch):        # TC-CFG-01
    urls = []

    class Reply:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def read(self): return json.dumps({"data": []}).encode()

    def fake_urlopen(req, timeout=None):
        urls.append(req.full_url)
        return Reply()

    # What env_dosyasini_yukle() does with a .env line, after the module was imported:
    monkeypatch.setenv("OPENAI_BASE_URL", "https://openrouter.ai/api/v1")
    monkeypatch.setattr(gpt_gorsel.urllib.request, "urlopen", fake_urlopen)
    gpt_gorsel.istek_gonder("/models", "test-key")
    assert urls == ["https://openrouter.ai/api/v1/models"]
