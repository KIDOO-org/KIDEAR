#!/usr/bin/env python3
"""خادم OmniSearch: بحث حي في الويب بروابط حقيقية + فهم متعدد اللغات واللهجات.

التشغيل (Python 3 فقط، بلا مكتبات):
    python server.py                 # ثم افتح http://localhost:8000
مصادر الويب الكامل (اختر واحدًا أو أكثر عبر متغيرات البيئة):
    SEARXNG_URL=https://instance-سيركس.example   # محرّك ميتا مفتوح المصدر، يجمع Google/Bing/DDG وغيرها
    BRAVE_KEY=...                                # مفتاح Brave Search API (فهرس ويب مستقل)
ترجمة اختيارية للاستعلام بين اللغات:
    LIBRETRANSLATE_URL=http://localhost:5000
بدون أي منها يعمل البحث في ويكيبيديا بعدة لغات فقط.
"""
import json, os, re, sys, unicodedata, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, HTTPServer

UA = "OmniSearch/1.0 (personal project)"
SEARXNG = os.environ.get("SEARXNG_URL", "").rstrip("/")
BRAVE = os.environ.get("BRAVE_KEY", "")
LIBRE = os.environ.get("LIBRETRANSLATE_URL", "").rstrip("/")
WIKI_LANGS = os.environ.get("OMNI_LANGS", "ar,en,fr").split(",")   # لغات إضافية دائمة
HERE = os.path.dirname(os.path.abspath(__file__))

# ---------- 1) اكتشاف اللغة ----------
SCRIPTS = [("ar", r"[\u0600-\u06FF]"), ("ru", r"[\u0400-\u04FF]"), ("zh", r"[\u4E00-\u9FFF]"),
           ("ja", r"[\u3040-\u30FF]"), ("ko", r"[\uAC00-\uD7AF]"), ("he", r"[\u0590-\u05FF]"),
           ("hi", r"[\u0900-\u097F]"), ("th", r"[\u0E00-\u0E7F]"), ("el", r"[\u0370-\u03FF]"),
           ("fa", r"[\u067E\u0686\u0698\u06AF]")]
LATIN_HINTS = {"fr": "le la les des une est pour dans que qui avec comment pourquoi quel",
               "es": "el los las una por para como que cual donde porque",
               "de": "der die das und ist nicht wie warum ein eine für mit",
               "it": "il lo gli una per come che dove perché sono",
               "pt": "o os as uma para como que onde porque não são",
               "tr": "ve bir bu için nasıl nedir ne neden ile değil",
               "en": "the is are what how why and for with of to in"}

def detect_lang(q):
    for code, rx in SCRIPTS:
        if re.search(rx, q):
            # الفارسية تشارك العربية الحروف؛ نكتفي بالحروف المميزة لها
            return "fa" if code == "fa" else code
    words = set(re.findall(r"[a-zçéèàùâêîôûäöüßñığş]+", q.lower()))
    if re.search(r"[a-z][23579][a-z]|[23579][a-z]{2}|[a-z]{2}[23579]\b", q.lower()) and not re.search(r"[A-Z]{3,}", q):
        return "arabizi"
    best = max(LATIN_HINTS, key=lambda l: len(words & set(LATIN_HINTS[l].split())))
    return best if words & set(LATIN_HINTS[best].split()) else "en"

# ---------- 2) عربيزي -> عربي (تقريبي) ----------
DIGRAPHS = [("kh", "خ"), ("gh", "غ"), ("ch", "ش"), ("sh", "ش"), ("th", "ث"), ("dh", "ذ"), ("ou", "و"), ("ee", "ي"), ("aa", "ا")]
CHARS = {"2": "ء", "3": "ع", "5": "خ", "7": "ح", "9": "ق", "a": "ا", "b": "ب", "t": "ت", "j": "ج", "d": "د", "r": "ر",
         "z": "ز", "s": "س", "f": "ف", "k": "ك", "l": "ل", "m": "م", "n": "ن", "h": "ه", "w": "و", "y": "ي", "g": "ڨ",
         "p": "ب", "v": "ف", "o": "و", "c": "ك", "u": "و", "i": "ي", "q": "ق", "x": "كس", "e": ""}

def arabizi_to_arabic(s):
    s = s.lower()
    for a, b in DIGRAPHS: s = s.replace(a, b)
    return "".join(CHARS.get(c, c) for c in s)

# ---------- 3) توحيد اللهجات العربية إلى الفصحى (قاموس قابل للتوسيع) ----------
DIALECT = {  # تونسي/مصري/شامي/خليجي/مغاربي
    "برشا": "كثير", "شنوة": "ماذا", "شنو": "ماذا", "ايش": "ماذا", "إيش": "ماذا", "ايه": "ماذا", "شو": "ماذا",
    "علاش": "لماذا", "ليش": "لماذا", "ليه": "لماذا", "علاه": "لماذا",
    "توا": "الان", "توة": "الان", "دلوقتي": "الان", "هلق": "الان", "هسه": "الان",
    "باهي": "جيد", "كويس": "جيد", "منيح": "جيد", "زين": "جيد",
    "فين": "اين", "وين": "اين", "كيفاش": "كيف", "ازاي": "كيف", "شلون": "كيف", "كيفاه": "كيف",
    "قداش": "كم", "بكام": "كم", "بكم": "كم", "شحال": "كم", "نحب": "اريد", "عايز": "اريد", "بدي": "اريد", "ابغى": "اريد",
    "مش": "ليس", "موش": "ليس", "ماكش": "ليس", "هاذي": "هذه", "هاذا": "هذا", "دي": "هذه", "دا": "هذا",
    "خدمة": "عمل", "كرهبة": "سيارة", "ماكلة": "طعام", "دواء": "دواء", "سيدة": "سيدة",
}
def dialect_to_msa(q):
    toks = re.findall(r"\w+|\W+", q)
    return "".join(DIALECT.get(re.sub("[\u064B-\u0652]", "", t), t) for t in toks)

def libre_translate(q, src, tgt):
    if not LIBRE: return None
    try:
        body = json.dumps({"q": q, "source": src if src != "arabizi" else "ar", "target": tgt}).encode()
        req = urllib.request.Request(LIBRE + "/translate", body, {"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=8) as r:
            return json.loads(r.read()).get("translatedText")
    except Exception:
        return None

def understand(q):
    """يرجع (اللغة، قائمة صيغ الاستعلام). كل صيغة تُرسل للمصادر."""
    lang = detect_lang(q)
    variants = [q]
    if lang == "arabizi":
        ar = arabizi_to_arabic(q); variants += [ar, dialect_to_msa(ar)]
    elif lang == "ar":
        msa = dialect_to_msa(q)
        if msa != q: variants.append(msa)
    for tgt in ("en", "ar"):                      # ترجمة اختيارية عبر LibreTranslate
        if lang != tgt:
            t = libre_translate(q, "ar" if lang == "arabizi" else lang, tgt)
            if t and t not in variants: variants.append(t)
    seen, out = set(), []
    for v in variants:
        if v.strip() and v not in seen: seen.add(v); out.append(v)
    return lang, out

# ---------- 4) مصادر الويب ----------
def get_json(url, headers=None):
    req = urllib.request.Request(url, headers={"User-Agent": UA, **(headers or {})})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read().decode("utf-8", "replace"))

strip = lambda s: re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", s or "")).strip()

def src_wiki(q, lang):
    api = f"https://{lang}.wikipedia.org/w/api.php?" + urllib.parse.urlencode(
        {"action": "query", "list": "search", "srsearch": q, "srlimit": 8, "format": "json", "utf8": 1})
    return [{"title": h["title"], "text": strip(h["snippet"]), "source": f"ويكيبيديا ({lang})",
             "url": f"https://{lang}.wikipedia.org/wiki/" + urllib.parse.quote(h["title"].replace(" ", "_"))}
            for h in get_json(api)["query"]["search"]]

def src_searxng(q, lang):
    u = f"{SEARXNG}/search?" + urllib.parse.urlencode({"q": q, "format": "json", "language": "auto"})
    return [{"title": r.get("title", ""), "text": strip(r.get("content")), "url": r["url"], "source": "SearXNG"}
            for r in get_json(u).get("results", [])[:10]]

def src_brave(q, lang):
    u = "https://api.search.brave.com/res/v1/web/search?" + urllib.parse.urlencode({"q": q, "count": 10})
    d = get_json(u, {"X-Subscription-Token": BRAVE, "Accept": "application/json"})
    return [{"title": strip(r.get("title")), "text": strip(r.get("description")), "url": r["url"], "source": "Brave"}
            for r in d.get("web", {}).get("results", [])]

def canon(url):
    p = urllib.parse.urlparse(url)
    qs = [(k, v) for k, v in urllib.parse.parse_qsl(p.query) if not k.startswith("utm_")]
    return urllib.parse.urlunparse((p.scheme, p.netloc.lower().removeprefix("www."), p.path.rstrip("/"), "", urllib.parse.urlencode(qs), ""))

def search(q, k=15):
    lang, variants = understand(q)
    wl = [lang] if re.fullmatch(r"[a-z]{2}", lang) else []
    wl = list(dict.fromkeys(wl + WIKI_LANGS))
    jobs = []
    for v in variants:
        for wlang in wl: jobs.append((src_wiki, v, wlang))
        if SEARXNG: jobs.append((src_searxng, v, lang))
        if BRAVE: jobs.append((src_brave, v, lang))
    def run(job):
        fn, v, l = job
        try: return fn(v, l)
        except Exception as e:
            print(f"[{fn.__name__}] {e}", file=sys.stderr); return []
    with ThreadPoolExecutor(8) as ex: lists = list(ex.map(run, jobs))
    fused, meta = {}, {}
    for lst in lists:                           # Reciprocal Rank Fusion
        for rank, r in enumerate(lst, 1):
            key = canon(r["url"])
            fused[key] = fused.get(key, 0) + 1 / (60 + rank)
            meta.setdefault(key, r)
    ranked = sorted(fused, key=fused.get, reverse=True)[:k]
    return {"query": q, "lang": lang, "variants": variants,
            "sources": sorted({m["source"].split(" (")[0] for m in meta.values()}) or ["لا مصدر متاح"],
            "results": [meta[x] for x in ranked]}

# ---------- 5) الخادم ----------
class H(BaseHTTPRequestHandler):
    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        if u.path == "/api/search":
            q = urllib.parse.parse_qs(u.query).get("q", [""])[0].strip()
            body, ctype = json.dumps(search(q) if q else {"results": []}, ensure_ascii=False).encode(), "application/json"
        elif u.path == "/index.json":     # ناتج crawler.py إن وُجد بجانب الخادم
            try: body, ctype = open(os.path.join(HERE, "index.json"), "rb").read(), "application/json"
            except OSError: body, ctype = b"{}", "application/json"
        else:
            try: body, ctype = open(os.path.join(HERE, "omnisearch.html"), "rb").read(), "text/html"
            except OSError: body, ctype = b"omnisearch.html not found next to server.py", "text/plain"
        self.send_response(200); self.send_header("Content-Type", ctype + "; charset=utf-8"); self.end_headers()
        self.wfile.write(body)
    def log_message(self, *a): pass

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8000))
    print(f"http://localhost:{port}  | SearXNG: {bool(SEARXNG)} | Brave: {bool(BRAVE)} | ترجمة: {bool(LIBRE)}")
    HTTPServer(("", port), H).serve_forever()
