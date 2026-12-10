"""Validation run: read the SCU-CENG receipts with the real model and compare with ground truth.

PAID: every receipt is one API call.

    python validate_scu.py                          # all receipts in data/scu_receipts
    python validate_scu.py --ids 1000 1528          # a subset
    python validate_scu.py --model qwen/qwen3-vl-235b-a22b-instruct

Uses OpenRouter by default. OPENAI_BASE_URL is set here, before gpt_gorsel is imported,
because a value in .env would be ignored (finding F-04). The key comes from .env.

Per receipt the outcome is one of:
  CORRECT  every record got a code, and rates/amounts match the label breakdown
  FLAGGED  the system refused to code (at least one "Uyarı" record) and coded nothing wrong
  WRONG    at least one record got a code whose rate or amount disagrees with the label
  ERROR    the call or the processing failed
"""

import argparse
import csv
import json
import os
import re
import sys
from collections import defaultdict
from pathlib import Path

os.environ.setdefault("OPENAI_BASE_URL", "https://openrouter.ai/api/v1")

import ayarlar      # noqa: E402
import fis_oku      # noqa: E402
import gpt_gorsel   # noqa: E402

# OpenRouter names the provider that served each call in the response ("provider").
# fis_oku does not pass it on, so record it here without touching the system under test.
LAST_PROVIDER = {"name": None}
_sor = gpt_gorsel.sor


def _sor_recording(*a, **kw):
    reply = _sor(*a, **kw)
    LAST_PROVIDER["name"] = reply.get("provider")
    return reply


gpt_gorsel.sor = _sor_recording


def price(model):
    return PRICES.get(model.split(":")[0], (0, 0))      # ":nitro" etc. route, same list price


def out_dir_for(prefix, model):
    return Path(__file__).resolve().parent / "results" / f"{prefix}_{re.sub(r'[^A-Za-z0-9._-]', '_', model)}"

DATA = Path(__file__).resolve().parent / "data" / "scu_receipts"
# OpenRouter list prices per 1M tokens, read on 2026-12-10 (cached-input discount ignored).
PRICES = {"openai/gpt-4o": (2.50, 10.00), "qwen/qwen2.5-vl-72b-instruct": (0.80, 1.00),
          "qwen/qwen3-vl-235b-a22b-instruct": (0.21, 1.90),
          "qwen/qwen3-vl-30b-a3b-instruct": (0.15, 0.60)}
FIELDS = [("index", "sira"), ("part", "parca"), ("docTotal", "belge_toplam"),
          ("docVat", "belge_kdv"), ("date", "tarih"), ("total", "toplam"), ("vat", "kdv"),
          ("rate", "oran"), ("code", "kod"), ("category", "kategori"),
          ("description", "aciklama"), ("supplier", "saglayici")]
AMOUNT_TOL = 0.01      # money read from the receipt must match to the cent
PART_TOL = 0.05        # same tolerance the system uses for split parts (Gate 1)


def num(s):
    return float(str(s).replace(",", ".")) if str(s).strip() else None


def truth(label):
    d, m, y = label["date"].split("-")
    per_rate = defaultdict(float)
    for item in label["item_list"]:
        per_rate[int(item["tax_rate"])] += num(item["amount"])
    return {"total": num(label["total_amount"]), "vat": num(label["total_tax"]),
            "date": f"{y}-{m}-{d}", "per_rate": {r: round(a, 2) for r, a in per_rate.items()}}


def close(a, b, tol):
    return a is not None and b is not None and abs(a - b) <= tol + 1e-9


def judge(out, t):
    recs = out["receipts"]
    first = recs[0] if recs else {}
    coded = [r for r in recs if r["code"] != ayarlar.KOD_YOK_ISARETI]
    wrong = [r for r in coded
             if r["rate"] not in t["per_rate"] or not close(r["total"], t["per_rate"][r["rate"]], PART_TOL)]
    all_coded = bool(recs) and len(coded) == len(recs)
    breakdown_ok = all_coded and not wrong and {r["rate"] for r in recs} == set(t["per_rate"])
    outcome = "CORRECT" if breakdown_ok else ("WRONG" if wrong else "FLAGGED")
    return {
        "outcome": outcome,
        "count_ok": out["receiptCount"] == 1,
        "total_ok": close(first.get("docTotal"), t["total"], AMOUNT_TOL),
        "vat_ok": close(first.get("docVat"), t["vat"], AMOUNT_TOL),
        "date_ok": first.get("date") == t["date"],
        "records": len(recs), "coded": len(coded), "wrong_codes": len(wrong),
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", default="openai/gpt-4o")
    ap.add_argument("--ids", nargs="*")
    arg = ap.parse_args()

    gpt_gorsel.konsolu_utf8_yap()
    gpt_gorsel.env_dosyasini_yukle()
    key = gpt_gorsel.api_anahtarini_al()
    ids = arg.ids or sorted(p.stem for p in (DATA / "labels").glob("*.json"))
    manifest = {r["id"]: r for r in csv.DictReader(open(DATA / "manifest.csv", encoding="utf-8"))}
    out_dir = out_dir_for("validation", arg.model)
    out_dir.mkdir(parents=True, exist_ok=True)
    print(f"model {arg.model} via {gpt_gorsel.API_TABANI} | {len(ids)} receipts -> {out_dir}\n")

    rows = []
    for rid in ids:
        t = truth(json.loads((DATA / "labels" / f"{rid}.json").read_text(encoding="utf-8")))
        row = {"id": rid, "group": manifest[rid]["expense_group"], "label_rates": manifest[rid]["vat_rates"]}
        try:
            out, ek = fis_oku.oku(str(DATA / "images" / f"{rid}.jpg"), api_anahtari=key,
                                  model=arg.model, alanlar=FIELDS, ayrinti=True)
            row |= judge(out, t) | {"seconds": ek["saniye"], "in_tok": ek["kullanim"]["giris"] or 0,
                                    "out_tok": ek["kullanim"]["cikis"] or 0, "provider": LAST_PROVIDER["name"]}
            raw = {"output": out, "truth": t, "split": ek["bolme"], "served_by": ek["model"],
                   "provider": LAST_PROVIDER["name"]}
        except Exception as e:                       # keep going; one failure must not end the run
            row |= {"outcome": "ERROR", "error": f"{type(e).__name__}: {e}"}
            raw = {"error": row["error"], "truth": t}
        (out_dir / f"{rid}.json").write_text(json.dumps(raw, ensure_ascii=False, indent=2), encoding="utf-8")
        rows.append(row)
        print(f"{rid} {row['group']:<10} {row['label_rates']:<8} {row['outcome']:<8} "
              + (row.get("error", "") or
                 f"total={'Y' if row['total_ok'] else 'N'} vat={'Y' if row['vat_ok'] else 'N'} "
                 f"date={'Y' if row['date_ok'] else 'N'} count={'Y' if row['count_ok'] else 'N'} "
                 f"coded={row['coded']}/{row['records']} {row['seconds']}s {row['provider']}"))

    ok = [r for r in rows if r["outcome"] != "ERROR"]
    n = len(ok)
    pin, pout = price(arg.model)
    summary = {
        "model": arg.model, "receipts": len(rows), "errors": len(rows) - n,
        "outcomes": {k: sum(r["outcome"] == k for r in rows) for k in ("CORRECT", "FLAGGED", "WRONG", "ERROR")},
        "field_accuracy": {f: f"{sum(r[f] for r in ok)}/{n}" for f in ("count_ok", "total_ok", "vat_ok", "date_ok")},
        "records_coded": f"{sum(r['coded'] for r in ok)}/{sum(r['records'] for r in ok)}",
        "wrong_codes": sum(r["wrong_codes"] for r in ok),
        "mean_seconds": round(sum(r["seconds"] for r in ok) / n, 2) if n else None,
        "tokens": {"in": sum(r["in_tok"] for r in ok), "out": sum(r["out_tok"] for r in ok)},
        "providers": {pr: sum(r.get("provider") == pr for r in ok) for pr in {r.get("provider") for r in ok}},
    }
    summary["est_cost_usd"] = round((summary["tokens"]["in"] * pin + summary["tokens"]["out"] * pout) / 1e6, 4)
    (out_dir / "summary.json").write_text(json.dumps({"summary": summary, "rows": rows},
                                                     ensure_ascii=False, indent=2), encoding="utf-8")
    print("\n" + json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
