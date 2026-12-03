#!/usr/bin/env python3
"""مستورِد The General Index (Public Resource): مقالات علمية بروابط DOI حقيقية -> index.jsonl

المصدر: https://archive.org/details/GeneralIndex  (CC0). الجداول عبارة عن تفريغ PostgreSQL (COPY).
نزّل شريحة واحدة فقط من جدول البيانات الوصفية (~950 ميغابايت) من:
    https://archive.org/download/GeneralIndex/data/doc_metadata/doc_info_0.sql.tar.gz   (الأرقام 0..9 وa..f)
ثم:
    python generalindex.py doc_info_0.sql.tar.gz --limit 200000
    python generalindex.py doc_info_0.sql.tar.gz --match diabetes,insulin --limit 50000     # مجال محدد
    python generalindex.py doc_info_0.sql.tar.gz --match diabetes --keywords doc_keywords_0.sql.tar.gz
(الخيار --keywords يمسح جدول الكلمات المفتاحية كاملًا لإثراء النص: ضخم جدًا، قد يستغرق ساعات.)
يقبل أيضًا ملفات .gz أو نصًا عاديًا (مثل sample.head.300.txt للتجربة).
كل وثيقة تحصل على الرابط https://doi.org/<DOI> ويتحقق الخادم من وجوده عبر سجلّ Handle قبل عرضه.
"""
import argparse, gzip, heapq, html, io, json, os, re, sys, tarfile
from common import cred_for

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "index.jsonl")
DOI_RE = re.compile(r"^10\.\d{4,9}/[^\s?#&]+$")       # نستبعد الـ DOI المشوّه (فيه ? أو & أو مسافات)
NULLS = {"\\N", "N/A", "--", ""}

def streams(path):
    if path.endswith((".tar.gz", ".tgz")):
        with tarfile.open(path, "r|gz") as tf:        # بثّ تسلسلي: لا نفكّ الأرشيف على القرص
            for m in tf:
                if m.isfile(): yield io.TextIOWrapper(tf.extractfile(m), encoding="utf-8", errors="replace")
    elif path.endswith(".gz"): yield gzip.open(path, "rt", encoding="utf-8", errors="replace")
    else: yield open(path, encoding="utf-8", errors="replace")

def rows(path):
    """يقرأ كتل COPY ... FROM stdin ويعيد dict لكل صف، بأسماء الأعمدة من سطر COPY نفسه."""
    for f in streams(path):
        cols = None
        for line in f:
            if cols is None:
                if line.startswith("COPY "):
                    cols = [c.strip() for c in line[line.index("(") + 1:line.index(")")].split(",")]
                continue
            if line.startswith("\\."): cols = None; continue
            parts = line.rstrip("\n").split("\t")
            if len(parts) == len(cols): yield dict(zip(cols, parts))

def val(x):
    return None if x is None or x in NULLS else re.sub(r"\s+", " ", html.unescape(x)).strip() or None

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("info", help="ملف doc_info (.tar.gz أو .gz أو نص)")
    ap.add_argument("--limit", type=int, default=200000)
    ap.add_argument("--match", default="", help="كلمات (إنجليزية) مفصولة بفواصل؛ نُبقي العناوين التي تحوي إحداها")
    ap.add_argument("--keywords", default="", help="ملف doc_keywords لإثراء النص بأفضل الكلمات المفتاحية")
    ap.add_argument("--domain-label", default="الفهرس العام · أبحاث علمية")
    a = ap.parse_args()
    terms = [t.strip().lower() for t in a.match.split(",") if t.strip()]
    seen = set()
    if os.path.exists(OUT):
        for line in open(OUT, encoding="utf-8"):
            try: seen.add(json.loads(line)["u"])
            except Exception: pass
    picked, byk, scanned = [], {}, 0
    for r in rows(a.info):
        scanned += 1
        doi, title = val(r.get("doi")), val(r.get("title"))
        if not doi or not title or not DOI_RE.match(doi) or len(title) < 12: continue
        if terms and not any(t in title.lower() for t in terms): continue
        url = "https://doi.org/" + doi.lower()
        if url in seen: continue
        seen.add(url)
        authors = (val(r.get("author")) or val(r.get("authors")) or "")
        au = "; ".join(authors.split("; ")[:4]) + (" وآخرون" if authors.count(";") >= 4 else "")
        year = (val(r.get("pub_date")) or val(r.get("doc_pub_date")) or "")[:4]
        d = {"d": "general-index", "l": a.domain_label, "t": title[:250], "x": "", "u": url,
             "c": cred_for(url), "p": 0.3, "s": "general-index", "g": "en", "_au": au, "_yr": year if year.isdigit() else ""}
        byk[r["dkey"]] = len(picked); picked.append(d)
        if len(picked) >= a.limit: break
    print(f"مُسح {scanned} صفًا، اختير {len(picked)} مقالًا.")
    if a.keywords and picked:
        best = {}
        for r in rows(a.keywords):
            i = byk.get(r.get("dkey"))
            if i is None: continue
            try: sc = float(r.get("keyword_score", "9"))
            except ValueError: continue
            h = best.setdefault(i, []); heapq.heappush(h, (-sc, r.get("keywords_lc") or r.get("keywords") or ""))
            if len(h) > 8: heapq.heappop(h)          # نُبقي أقل 8 درجات (الأهم في YAKE)
        for i, h in best.items(): picked[i]["_kw"] = [k for _, k in sorted(h, reverse=True)]
    with open(OUT, "a", encoding="utf-8") as f:
        for d in picked:
            parts = [p for p in (d.pop("_au", ""), d.pop("_yr", ""), ", ".join(d.pop("_kw", [])), "DOI: " + d["u"][16:]) if p]
            d["x"] = " · ".join(parts)
            f.write(json.dumps(d, ensure_ascii=False) + "\n")
    print(f"أُضيفت {len(picked)} وثيقة إلى {OUT}")

if __name__ == "__main__":
    main()
