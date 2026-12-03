#!/usr/bin/env python3
"""اكتشاف مجالات بلا سقف: كل تصنيف في ويكيبيديا = مجال، ونمشي في شجرة التصنيفات (BFS) من جذر تختاره.
ويكيبيديا فيها ملايين التصنيفات، فعدد المجالات يكبر بقدر ما تسمح مدة التشغيل لا بقدر رقم ثابت في الكود.

    python crawl_cats.py --root en:Main_topic_classifications --max-depth 3 --workers 8
    python crawl_cats.py --root en:Medicine --root ar:طب --max-depth 6 --max-domains 0   # 0 = بلا سقف
يضيف إلى index.jsonl (نفس ملف crawl_all.py)، ويُستأنف تلقائيًا: cat_done.txt (منجز) + cat_frontier.json (الطابور).
السرعة القصوى يحدّدها WIKI_INTERVAL (طلبات/ثانية لكل الزواحف معًا) وليس عدد العمال؛ لا ترفعها فوق حدّ ويكيبيديا المعقول.
"""
import argparse, json, os, re, sys, threading, time
from concurrent.futures import ThreadPoolExecutor
from common import wiki_category, wiki_subcats

HERE = os.path.dirname(os.path.abspath(__file__))
OUT, DONE, FRONT = (os.path.join(HERE, n) for n in ("index.jsonl", "cat_done.txt", "cat_frontier.json"))

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", action="append", default=[], help="لغة:تصنيف، مثل en:Medicine (يتكرر)")
    ap.add_argument("--max-depth", type=int, default=3)
    ap.add_argument("--max-domains", type=int, default=0, help="0 = بلا سقف")
    ap.add_argument("--pages-per-cat", type=int, default=2, help="عدد دفعات الصفحات (20 صفحة لكل دفعة) لكل تصنيف")
    ap.add_argument("--workers", type=int, default=8)
    a = ap.parse_args()
    roots = [tuple(r.split(":", 1)) for r in (a.root or ["en:Main_topic_classifications"])]
    done = set(open(DONE, encoding="utf-8").read().split("\n")) if os.path.exists(DONE) else set()
    seen_urls = set()
    if os.path.exists(OUT):
        for line in open(OUT, encoding="utf-8"):
            try: seen_urls.add(json.loads(line)["u"])
            except Exception: pass
    frontier = [tuple(x) for x in json.load(open(FRONT))] if os.path.exists(FRONT) else [(l, c.replace(" ", "_")) for l, c in roots]
    depth_of, lock, fout, fdone = {}, threading.Lock(), open(OUT, "a", encoding="utf-8"), open(DONE, "a", encoding="utf-8")
    st = {"dom": 0, "docs": 0, "fail": 0}; t0 = time.time()

    def work(item):
        lang, cat = item
        key = f"{lang}|{cat}"
        if key in done: return []
        try:
            docs, cont = [], None
            for _ in range(a.pages_per_cat):
                d, cont = wiki_category(lang, cat, cont); docs += d
                if not cont: break
            subs = wiki_subcats(lang, cat)
        except Exception as e:
            with lock: st["fail"] += 1
            print(f"  [فشل] {key}: {e}", file=sys.stderr); return []
        label = cat.replace("_", " ")
        with lock:
            for r in docs:
                if r["url"] in seen_urls: continue
                seen_urls.add(r["url"]); st["docs"] += 1
                fout.write(json.dumps({"d": "cat:" + key, "l": label, "t": r["title"], "x": r["text"], "u": r["url"], "c": r["cred"],
                                       "p": r["pop"], "s": "wikipedia-category", "g": lang}, ensure_ascii=False) + "\n")
            fdone.write(key + "\n"); fout.flush(); fdone.flush(); done.add(key); st["dom"] += 1
            if st["dom"] % 50 == 0: print(f"  {st['dom']} مجالًا | {st['docs']} وثيقة | فشل {st['fail']} | {int(time.time()-t0)} ث")
        return [(lang, s.replace(" ", "_")) for s in subs]

    depth = 0
    try:
        while frontier and depth <= a.max_depth:
            if a.max_domains and st["dom"] >= a.max_domains: break
            if a.max_domains: frontier = frontier[:max(0, a.max_domains - st["dom"])]
            print(f"العمق {depth}: {len(frontier)} تصنيفًا")
            with ThreadPoolExecutor(a.workers) as ex: results = list(ex.map(work, frontier))
            nxt, seen_next = [], set()
            for subs in results:
                for it in subs:
                    k = f"{it[0]}|{it[1]}"
                    if k not in done and k not in seen_next: seen_next.add(k); nxt.append(it)
            frontier, depth = nxt, depth + 1
            json.dump(frontier, open(FRONT, "w", encoding="utf-8"), ensure_ascii=False)
    except KeyboardInterrupt:
        print("\nأُوقف يدويًا؛ التقدم محفوظ.")
    print(f"انتهى: {st['dom']} مجالًا، {st['docs']} وثيقة جديدة، {st['fail']} فشل. الطابور المتبقي: {len(frontier)}")

if __name__ == "__main__":
    main()
