#!/usr/bin/env python3
"""زاحفات OmniSearch (بدون أي مكتبة خارجية).

ثلاثة زاحفات:
  1) wiki : ويكيبيديا عبر واجهتها الرسمية (API)، لأي لغة ولأي استعلام.
  2) rss  : قراءة خلاصات RSS/Atom (أخبار، مجلات، مدونات).
  3) site : زحف عام على موقع (يحترم robots.txt، تأخير بين الطلبات، نفس النطاق فقط).

التشغيل:
  python crawler.py                       # كل المصادر في SOURCES
  python crawler.py --only medicine,law   # مجالات محددة
  python crawler.py --url https://example.com --domain code --depth 1 --max 30
ثم افتح omnisearch.html > المجالات والفهرسة > استيراد index.json
"""
import argparse, json, re, sys, time, urllib.parse, urllib.request, urllib.robotparser
import xml.etree.ElementTree as ET
from html.parser import HTMLParser

UA = "OmniSearchBot/1.0 (+personal research crawler)"
DELAY = 1.5          # ثواني بين الطلبات لنفس الخادم
TIMEOUT = 15
MAX_TEXT = 1200      # أقصى طول للنص المخزّن لكل وثيقة

# ---- المصادر: عدّلها كما تشاء. كل مجال له كلمات مفتاحية ومصادره ----
SOURCES = {
    "medicine": {"label": "الطب", "terms": "طبيب دواء مرض علاج symptoms treatment doctor",
        "wiki": [("ar", "أعراض مرض"), ("ar", "علاج السكري"), ("en", "symptoms of common diseases")]},
    "law": {"label": "القانون", "terms": "قانون محكمة عقد law court legal محامي",
        "wiki": [("ar", "قانون العمل"), ("ar", "حقوق الإنسان"), ("en", "contract law")]},
    "science": {"label": "العلوم", "terms": "بحث فيزياء كيمياء احياء paper physics biology",
        "wiki": [("ar", "فيزياء فلكية"), ("en", "molecular biology")],
        "rss": ["https://www.nasa.gov/feed/"]},
    "code": {"label": "البرمجة", "terms": "كود برمجة خطأ function bug error python api",
        "wiki": [("en", "python programming language"), ("ar", "لغة برمجة")],
        "rss": ["https://news.ycombinator.com/rss"]},
    "news": {"label": "الأخبار", "terms": "خبر اخبار عاجل news breaking today",
        "rss": ["https://feeds.bbci.co.uk/arabic/rss.xml", "https://feeds.bbci.co.uk/news/world/rss.xml"]},
    "history": {"label": "التاريخ", "terms": "تاريخ حضارة حرب history empire ancient",
        "wiki": [("ar", "تاريخ تونس"), ("ar", "الحضارة الإسلامية"), ("en", "ancient history")]},
    "food": {"label": "الطبخ", "terms": "وصفة طبخ اكلة recipe cook ingredients",
        "wiki": [("ar", "المطبخ التونسي"), ("en", "mediterranean cuisine")]},
    "finance": {"label": "المال", "terms": "مال استثمار بنك ضريبة finance bank tax invest",
        "wiki": [("ar", "اقتصاد"), ("en", "personal finance")]},
}

# ---------- شبكة: مؤدّب (robots + تأخير) ----------
_robots, _last = {}, {}

def allowed(url):
    p = urllib.parse.urlparse(url)
    base = f"{p.scheme}://{p.netloc}"
    if base not in _robots:
        rp = urllib.robotparser.RobotFileParser(base + "/robots.txt")
        try:
            rp.read()
        except Exception:
            rp = None          # لا robots.txt متاح: نسمح
        _robots[base] = rp
    rp = _robots[base]
    return True if rp is None else rp.can_fetch(UA, url)

def fetch(url, check_robots=True):
    if check_robots and not allowed(url):
        print("  [robots] ممنوع:", url, file=sys.stderr); return None
    host = urllib.parse.urlparse(url).netloc
    wait = DELAY - (time.time() - _last.get(host, 0))
    if wait > 0: time.sleep(wait)
    _last[host] = time.time()
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "ar,en;q=0.8"})
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            ctype = r.headers.get("Content-Type", "")
            if not re.search(r"text/|xml|json", ctype): return None
            raw = r.read(2_000_000)
            enc = re.search(r"charset=([\w-]+)", ctype)
            return raw.decode(enc.group(1) if enc else "utf-8", errors="replace")
    except Exception as e:
        print("  [خطأ]", url, e, file=sys.stderr); return None

# ---------- استخراج النص ----------
class Extract(HTMLParser):
    SKIP = {"script", "style", "nav", "footer", "header", "aside", "form", "noscript", "svg"}
    def __init__(self):
        super().__init__(); self.skip = 0; self.title = ""; self.in_title = False
        self.parts = []; self.links = []
    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP: self.skip += 1
        if tag == "title": self.in_title = True
        if tag == "a":
            for k, v in attrs:
                if k == "href" and v: self.links.append(v)
    def handle_endtag(self, tag):
        if tag in self.SKIP and self.skip: self.skip -= 1
        if tag == "title": self.in_title = False
    def handle_data(self, d):
        if self.in_title: self.title += d
        elif not self.skip and d.strip(): self.parts.append(d.strip())

def parse_html(html):
    p = Extract()
    try: p.feed(html)
    except Exception: pass
    text = re.sub(r"\s+", " ", " ".join(p.parts)).strip()
    return re.sub(r"\s+", " ", p.title).strip(), text, p.links

def doc(title, text, url):
    return {"title": title[:200], "text": re.sub(r"\s+", " ", text).strip()[:MAX_TEXT], "url": url}

# ---------- الزاحف 1: ويكيبيديا ----------
def crawl_wiki(lang, query, limit=8):
    api = f"https://{lang}.wikipedia.org/w/api.php"
    q = urllib.parse.urlencode({"action": "query", "generator": "search", "gsrsearch": query,
        "gsrlimit": limit, "prop": "extracts|info", "exintro": 1, "explaintext": 1,
        "inprop": "url", "format": "json", "redirects": 1})
    raw = fetch(f"{api}?{q}", check_robots=False)   # API رسمي
    if not raw: return []
    pages = json.loads(raw).get("query", {}).get("pages", {})
    return [doc(p["title"], p.get("extract", ""), p.get("fullurl", ""))
            for p in pages.values() if p.get("extract")]

# ---------- الزاحف 2: RSS / Atom ----------
def crawl_rss(url, limit=20):
    raw = fetch(url)
    if not raw: return []
    try: root = ET.fromstring(raw)
    except ET.ParseError: return []
    out = []
    for it in list(root.iter("item")) + list(root.iter("{http://www.w3.org/2005/Atom}entry")):
        def g(*names):
            for n in names:
                e = it.find(n)
                if e is not None and (e.text or e.get("href")): return e.text or e.get("href")
            return ""
        title = g("title", "{http://www.w3.org/2005/Atom}title")
        link = g("link", "{http://www.w3.org/2005/Atom}link")
        desc = g("description", "{http://www.w3.org/2005/Atom}summary", "{http://www.w3.org/2005/Atom}content")
        _, text, _ = parse_html(desc) if desc else ("", "", [])
        if title and link: out.append(doc(re.sub(r"<[^>]+>", "", title), text or title, link.strip()))
        if len(out) >= limit: break
    return out

# ---------- الزاحف 3: زحف عام على موقع ----------
def crawl_site(seed, depth=1, max_pages=30):
    host = urllib.parse.urlparse(seed).netloc
    seen, queue, out = set(), [(seed, 0)], []
    while queue and len(out) < max_pages:
        url, d = queue.pop(0)
        url = url.split("#")[0]
        if url in seen: continue
        seen.add(url)
        html = fetch(url)
        if not html: continue
        title, text, links = parse_html(html)
        if len(text) > 80: out.append(doc(title or url, text, url))
        if d < depth:
            for l in links:
                full = urllib.parse.urljoin(url, l)
                if urllib.parse.urlparse(full).netloc == host and full.startswith("http") \
                   and not re.search(r"\.(png|jpe?g|gif|pdf|zip|css|js|svg|mp4)(\?|$)", full):
                    queue.append((full, d + 1))
    return out

# ---------- التجميع ----------
def dedupe(docs):
    seen, out = set(), []
    for d in docs:
        k = d["url"] or d["title"]
        if k not in seen: seen.add(k); out.append(d)
    return out

def run_all(only=None):
    index = {}
    for name, cfg in SOURCES.items():
        if only and name not in only: continue
        print(f"== {cfg['label']} ({name})")
        docs = []
        for lang, q in cfg.get("wiki", []):
            r = crawl_wiki(lang, q); print(f"  wiki/{lang} '{q}': {len(r)}"); docs += r
        for u in cfg.get("rss", []):
            r = crawl_rss(u); print(f"  rss {u}: {len(r)}"); docs += r
        for u in cfg.get("sites", []):
            r = crawl_site(u); print(f"  site {u}: {len(r)}"); docs += r
        index[name] = {"label": cfg["label"], "terms": cfg["terms"], "docs": dedupe(docs)}
    return index

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", help="مجالات مفصولة بفواصل")
    ap.add_argument("--url", help="زحف موقع واحد")
    ap.add_argument("--domain", default="web", help="اسم المجال لنتائج --url")
    ap.add_argument("--label", help="اسم عرض المجال لـ --url")
    ap.add_argument("--depth", type=int, default=1)
    ap.add_argument("--max", type=int, default=30)
    ap.add_argument("--out", default="index.json")
    a = ap.parse_args()
    if a.url:
        docs = dedupe(crawl_site(a.url, a.depth, a.max))
        index = {a.domain: {"label": a.label or a.domain, "terms": a.label or a.domain, "docs": docs}}
    else:
        index = run_all(set(a.only.split(",")) if a.only else None)
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(index, f, ensure_ascii=False, indent=1)
    print(f"تم: {sum(len(v['docs']) for v in index.values())} وثيقة في {a.out}")
