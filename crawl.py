#!/usr/bin/env python3
"""زاحف الـ 10,000 مهمة: 1000 مجال × 10 مهام (5 لغات × صفحتان من نتائج ويكيبيديا).
كل مهمة = "زاحف" مستقل (مجال + لغة + صفحة). تعمل بالتوازي، وتُستأنف تلقائيًا بعد أي انقطاع.

    python crawl_all.py --dry-run          # عدّ المهام فقط
    python crawl_all.py --limit 200        # تجربة صغيرة
    python crawl_all.py                    # التشغيل الكامل (يستغرق نحو ساعة أو أكثر بحسب الشبكة)
    python crawl_all.py --workers 8 --langs ar,en,fr,es,de --pages 2
المخرجات: index.jsonl (وثيقة في كل سطر) + crawl_done.txt (للاستئناف).
اضبط WIKI_INTERVAL لتخفيف الحمل على ويكيبيديا (الافتراضي 0.15 ثانية بين الطلبات).
"""
import argparse, json, os, sys, threading, time
from concurrent.futures import ThreadPoolExecutor, as_completed
from common import wiki_search
from domains import DOMAINS

HERE = os.path.dirname(os.path.abspath(__file__))
OUT, DONE = os.path.join(HERE, "index.jsonl"), os.path.join(HERE, "crawl_done.txt")

def tasks(langs, pages, only):
    for d in DOMAINS:
        if only and not any(d["key"].startswith(o) for o in only): continue
        for lang in langs:
            for p in range(pages):
                yield (f"{d['key']}|{lang}|{p}", d, lang, d["ar_q"] if lang == "ar" else d["en_q"], p * 10)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--langs", default="ar,en,fr,es,de")
    ap.add_argument("--pages", type=int, default=2)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--only", default="", help="بادئات مفاتيح مجالات مفصولة بفواصل، مثل medicine,law")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    all_tasks = list(tasks(a.langs.split(","), a.pages, [x for x in a.only.split(",") if x]))
    print(f"{len(DOMAINS)} مجال، {len(all_tasks)} مهمة زحف.")
    if a.dry_run: return
    done = set(open(DONE, encoding="utf-8").read().split("\n")) if os.path.exists(DONE) else set()
    seen = set()
    if os.path.exists(OUT):
        for line in open(OUT, encoding="utf-8"):
            try: seen.add(json.loads(line)["u"])
            except Exception: pass
    todo = [t for t in all_tasks if t[0] not in done]
    if a.limit: todo = todo[:a.limit]
    print(f"المتبقي: {len(todo)} (منجز سابقًا: {len(all_tasks) - len([t for t in all_tasks if t[0] not in done])}).")
    wlock, stats, t0 = threading.Lock(), {"docs": 0, "fail": 0, "n": 0}, time.time()
    fout, fdone = open(OUT, "a", encoding="utf-8"), open(DONE, "a", encoding="utf-8")

    def work(t):
        tid, d, lang, q, off = t
        try: res = wiki_search(lang, q, off)
        except Exception as e:
            with wlock: stats["fail"] += 1
            print(f"  [فشل] {tid}: {e}", file=sys.stderr); return
        with wlock:
            for r in res:
                if r["url"] in seen: continue
                seen.add(r["url"]); stats["docs"] += 1
                fout.write(json.dumps({"d": d["key"], "l": d["label"], "t": r["title"], "x": r["text"], "u": r["url"],
                                       "c": r["cred"], "p": r["pop"], "s": "wikipedia", "g": lang}, ensure_ascii=False) + "\n")
            fdone.write(tid + "\n"); fout.flush(); fdone.flush(); stats["n"] += 1
            if stats["n"] % 100 == 0:
                rate = stats["n"] / (time.time() - t0)
                print(f"  {stats['n']}/{len(todo)} مهمة | {stats['docs']} وثيقة جديدة | فشل {stats['fail']} | متبقٍ ~{int((len(todo)-stats['n'])/max(rate,1e-9)/60)} د")
    try:
        with ThreadPoolExecutor(a.workers) as ex:
            for f in as_completed([ex.submit(work, t) for t in todo]): pass
    except KeyboardInterrupt:
        print("\nأُوقف يدويًا؛ التقدم محفوظ ويمكن الاستئناف بنفس الأمر.")
    print(f"انتهى: {stats['n']} مهمة، {stats['docs']} وثيقة جديدة، {stats['fail']} فشل. الملف: {OUT}")

if __name__ == "__main__":
    main()
