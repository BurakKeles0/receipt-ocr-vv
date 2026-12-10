"""Multi-receipt validation (metamorphic): several SCU receipts in one photo.

PAID: every composite photo is one API call.

    python validate_multi.py                         # build composites (once) and read them
    python validate_multi.py --model qwen/qwen3-vl-235b-a22b-instruct

Composites are built from data/scu_receipts: each receipt goes through the system's own
EXIF fix and background crop, is scaled to a common height and laid side by side on a
plain table colour. They are easier than a real desk photo (no overlap, no clutter);
the report must say so.

Checks per composite:
  count_ok    the system reports as many documents as were pasted
  found       a returned document whose total matches the receipt's label (to the cent)
  outcome     CORRECT / FLAGGED / WRONG per receipt, same rules as validate_scu.py, or MISSED
  extra       returned documents that match no pasted receipt
Metamorphic relation: a receipt's outcome inside a composite should equal its outcome when
read alone (results/validation_<model>/summary.json from validate_scu.py).
"""

import argparse
import io
import json
from pathlib import Path

import validate_scu as v     # sets the base URL, records the provider
from PIL import Image

import fis_oku
import gpt_gorsel

MULTI = Path(__file__).resolve().parent / "data" / "scu_multi"
COMPOSITES = {
    "m01": ["1000", "1507"], "m02": ["1011", "1525"], "m03": ["1504", "1534"],
    "m04": ["1020", "1564"], "m05": ["1012", "1519", "1526"], "m06": ["1023", "1625", "1642"],
    "m07": ["1505", "1511", "1520", "1720"], "m08": ["1645", "1784", "1528", "1699"],
}
HEIGHT, GAP, MARGIN, TABLE = 1800, 140, 100, (96, 84, 72)    # dark wooden desk


def receipt_image(rid):
    data = (v.DATA / "images" / f"{rid}.jpg").read_bytes()
    data, mime = gpt_gorsel.exif_duzelt_bayt(data, "image/jpeg")
    data, mime, _ = gpt_gorsel.arka_plani_kirp(data, mime)
    im = Image.open(io.BytesIO(data)).convert("RGB")
    return im.resize((round(im.width * HEIGHT / im.height), HEIGHT), Image.LANCZOS)


def build(mid, ids):
    path = MULTI / f"{mid}.jpg"
    if not path.exists():
        ims = [receipt_image(r) for r in ids]
        canvas = Image.new("RGB", (2 * MARGIN + sum(i.width for i in ims) + GAP * (len(ims) - 1),
                                   2 * MARGIN + HEIGHT), TABLE)
        x = MARGIN
        for im in ims:
            canvas.paste(im, (x, MARGIN))
            x += im.width + GAP
        canvas.save(path, quality=92)
    return path


def evaluate(out, ids, truths):
    docs = {}
    for r in out["receipts"]:
        docs.setdefault(r["index"], []).append(r)
    free = dict(docs)
    per = {}
    for rid in ids:
        t = truths[rid]
        hit = next((k for k, recs in free.items() if v.close(recs[0]["docTotal"], t["total"], v.AMOUNT_TOL)), None)
        if hit is None:
            per[rid] = {"outcome": "MISSED"}
            continue
        recs = free.pop(hit)
        j = v.judge({"receiptCount": 1, "receipts": recs}, t)
        per[rid] = {k: j[k] for k in ("outcome", "vat_ok", "date_ok", "coded", "records", "wrong_codes")}
    extra = [{"index": k, "docTotal": recs[0]["docTotal"], "supplier": recs[0]["supplier"]}
             for k, recs in free.items()]
    return per, extra


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", default="openai/gpt-4o")
    arg = ap.parse_args()

    gpt_gorsel.konsolu_utf8_yap()
    gpt_gorsel.env_dosyasini_yukle()
    key = gpt_gorsel.api_anahtarini_al()
    MULTI.mkdir(parents=True, exist_ok=True)
    (MULTI / "composites.json").write_text(json.dumps(COMPOSITES, indent=2), encoding="utf-8")
    truths = {r: v.truth(json.loads((v.DATA / "labels" / f"{r}.json").read_text(encoding="utf-8")))
              for ids in COMPOSITES.values() for r in ids}
    single_file = v.out_dir_for("validation", arg.model) / "summary.json"
    single = ({r["id"]: r["outcome"] for r in json.loads(single_file.read_text(encoding="utf-8"))["rows"]}
              if single_file.exists() else {})
    out_dir = v.out_dir_for("multi", arg.model)
    out_dir.mkdir(parents=True, exist_ok=True)
    print(f"model {arg.model} via {gpt_gorsel.API_TABANI} | {len(COMPOSITES)} composites -> {out_dir}\n")

    rows = []
    for mid, ids in COMPOSITES.items():
        path = build(mid, ids)
        row = {"id": mid, "receipts": ids}
        try:
            out, ek = fis_oku.oku(str(path), api_anahtari=key, model=arg.model, alanlar=v.FIELDS, ayrinti=True)
            per, extra = evaluate(out, ids, truths)
            row |= {"returned_docs": out["receiptCount"], "count_ok": out["receiptCount"] == len(ids),
                    "per_receipt": per, "extra_docs": extra, "split": ek["bolme"],
                    "seconds": ek["saniye"], "in_tok": ek["kullanim"]["giris"] or 0,
                    "out_tok": ek["kullanim"]["cikis"] or 0, "provider": v.LAST_PROVIDER["name"]}
            raw = {"output": out, "truth": {r: truths[r] for r in ids}, "split": ek["bolme"],
                   "provider": v.LAST_PROVIDER["name"]}
        except Exception as e:
            row |= {"error": f"{type(e).__name__}: {e}"}
            raw = {"error": row["error"]}
        (out_dir / f"{mid}.json").write_text(json.dumps(raw, ensure_ascii=False, indent=2), encoding="utf-8")
        rows.append(row)
        if "error" in row:
            print(f"{mid} ERROR {row['error']}")
            continue
        cells = " ".join(f"{r}:{p['outcome'][:4]}" + ("" if single.get(r) in (None, p["outcome"]) else f"(alone {single[r][:4]})")
                         for r, p in row["per_receipt"].items())
        print(f"{mid} pasted={len(ids)} returned={row['returned_docs']} extra={len(extra)} | {cells} | "
              f"{row['split']} | {row['seconds']}s {row['provider']}")

    ok = [r for r in rows if "error" not in r]
    per = [(rid, p) for r in ok for rid, p in r["per_receipt"].items()]
    pin, pout = v.price(arg.model)
    tin, tout = sum(r["in_tok"] for r in ok), sum(r["out_tok"] for r in ok)
    same = [rid for rid, p in per if single.get(rid) == p["outcome"]]
    summary = {
        "model": arg.model, "composites": len(rows), "errors": len(rows) - len(ok),
        "count_ok": f"{sum(r['count_ok'] for r in ok)}/{len(ok)}",
        "receipts_found": f"{sum(p['outcome'] != 'MISSED' for _, p in per)}/{len(per)}",
        "outcomes": {k: sum(p["outcome"] == k for _, p in per) for k in ("CORRECT", "FLAGGED", "WRONG", "MISSED")},
        "wrong_codes": sum(p.get("wrong_codes", 0) for _, p in per),
        "extra_docs": sum(len(r["extra_docs"]) for r in ok),
        "same_outcome_as_alone": f"{len(same)}/{len(per)}" if single else "no single-receipt run found",
        "changed_vs_alone": {rid: f"{single[rid]} -> {p['outcome']}" for rid, p in per
                             if rid in single and single[rid] != p["outcome"]},
        "mean_seconds": round(sum(r["seconds"] for r in ok) / len(ok), 2) if ok else None,
        "tokens": {"in": tin, "out": tout}, "est_cost_usd": round((tin * pin + tout * pout) / 1e6, 4),
        "providers": {pr: sum(r["provider"] == pr for r in ok) for pr in {r["provider"] for r in ok}},
    }
    (out_dir / "summary.json").write_text(json.dumps({"summary": summary, "rows": rows},
                                                     ensure_ascii=False, indent=2), encoding="utf-8")
    print("\n" + json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
