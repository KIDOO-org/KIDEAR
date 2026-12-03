"""وحدة مشتركة: ترتيب (موثوقية + شهرة + صلة) وزاحف ويكيبيديا ومعالجة النص."""
import json, math, os, re, threading, time, unicodedata, urllib.error, urllib.parse, urllib.request

UA = "OmniSearch/2.0 (personal research crawler)"
WIKI_API = os.environ.get("WIKI_API", "https://{lang}.wikipedia.org/w/api.php")
WIKI_INTERVAL = float(os.environ.get("WIKI_INTERVAL", "0.15"))   # ثواني بين طلبات ويكيبيديا (كلها معًا)
# أوزان الترتيب النهائي: الصلة بالاستعلام، الموثوقية، الشهرة (عدّلها بمتغيرات البيئة)
W_REL, W_CRED, W_POP = (float(os.environ.get(k, v)) for k, v in (("W_REL", "0.5"), ("W_CRED", "0.3"), ("W_POP", "0.2")))

# ---------- موثوقية المصدر: أولويات تقديرية قابلة للتعديل (لا حكم نهائي على أي موقع) ----------
CRED = {"who.int": .97, "nih.gov": .97, "cdc.gov": .96, "nature.com": .95, "science.org": .95, "thelancet.com": .95,
        "nejm.org": .95, "nasa.gov": .95, "un.org": .93, "worldbank.org": .92, "imf.org": .92, "europa.eu": .92,
        "mayoclinic.org": .92, "britannica.com": .9, "reuters.com": .9, "apnews.com": .9, "python.org": .9,
        "mozilla.org": .88, "khanacademy.org": .88, "wikipedia.org": .85, "bbc.com": .85, "bbc.co.uk": .85,
        "nytimes.com": .85, "arxiv.org": .8, "aljazeera.com": .8, "france24.com": .8, "theguardian.com": .8,
        "stackoverflow.com": .75, "github.com": .7, "coursera.org": .7, "wikihow.com": .55, "youtube.com": .5,
        "doi.org": .85, "archive.org": .7, "medium.com": .45, "quora.com": .4, "reddit.com": .4, "facebook.com": .3, "tiktok.com": .25}

def cred_for(url):
    host = urllib.parse.urlparse(url).netloc.lower().split(":")[0]
    host = host[4:] if host.startswith("www.") else host
    parts = host.split(".")
    for i in range(len(parts) - 1):
        s = ".".join(parts[i:])
        if s in CRED: return CRED[s]
    if re.search(r"\.(gov|edu|mil|int)(\.[a-z]{2})?$", host) or re.search(r"\.ac\.[a-z]{2}$", host): return .9
    return .55 if host.endswith(".org") else .4

def pop_from_views(v):          # مشاهدات 60 يومًا -> 0..1 (مليون مشاهدة = 1)
    return min(1.0, math.log10(1 + max(v, 0)) / 6)

def web_pop(ranks, n_lists=1):  # شهرة نتيجة ويب: أفضل ترتيب لها + كم قائمة/محرّك أجمعت عليها
    return round(0.6 * max(0.0, 1 - 0.08 * (min(ranks) - 1)) + 0.4 * min(1.0, len(ranks) / 3), 3)

def final_score(rel, cred, pop): return W_REL * rel + W_CRED * cred + W_POP * pop

# ---------- معالجة النص (عربي + لاتيني) ----------
_AR = re.compile(r"[\u064B-\u0652\u0640]")
_PRE = ("وال", "بال", "كال", "فال", "ال", "لل", "و", "ب", "ك", "ل")
def norm(t):
    t = _AR.sub("", unicodedata.normalize("NFKC", t.lower()))
    return re.sub("[إأآ]", "ا", t).replace("ى", "ي").replace("ة", "ه")
def stem(w):
    if re.match(r"[a-z]", w):
        for s in ("ing", "es", "s"):
            if w.endswith(s) and len(w) > len(s) + 2: return w[:-len(s)]
        return w
    for p in _PRE:
        if w.startswith(p) and len(w) > len(p) + 2: return w[len(p):]
    return w
def tokenize(t): return [stem(w) for w in re.findall(r"\w+", norm(t))]

# ---------- زاحف ويكيبيديا (مع تحديد المعدل وإعادة المحاولة) ----------
_lock, _last = threading.Lock(), [0.0]
def _throttle():
    with _lock:
        wait = WIKI_INTERVAL - (time.time() - _last[0])
        if wait > 0: time.sleep(wait)
        _last[0] = time.time()

def _get_json(url, tries=4):
    for n in range(tries):
        _throttle()
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Encoding": "identity"})
            with urllib.request.urlopen(req, timeout=20) as r: return json.loads(r.read().decode("utf-8", "replace"))
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503, 504) and n < tries - 1:
                time.sleep(float(e.headers.get("Retry-After", 2 ** (n + 1)))); continue
            raise
        except (urllib.error.URLError, TimeoutError):
            if n < tries - 1: time.sleep(2 ** n); continue
            raise

def wiki_search(lang, q, offset=0, limit=10):
    """نتائج ويكيبيديا بروابطها + مقتطف + مشاهدات 60 يومًا (للشهرة)."""
    params = {"action": "query", "generator": "search", "gsrsearch": q, "gsrlimit": limit, "gsroffset": offset,
              "prop": "extracts|info|pageviews", "exintro": 1, "explaintext": 1, "exlimit": "max", "exchars": 1200,
              "inprop": "url", "format": "json", "utf8": 1}
    return _pages_to_docs(_get_json(WIKI_API.format(lang=lang) + "?" + urllib.parse.urlencode(params)), lang)

def _pages_to_docs(data, lang):
    out = []
    for p in sorted(data.get("query", {}).get("pages", {}).values(), key=lambda p: p.get("index", 0)):
        text = re.sub(r"\s+", " ", p.get("extract", "")).strip()
        if len(text) < 40: continue
        views = sum(v or 0 for v in (p.get("pageviews") or {}).values())
        url = p.get("fullurl") or f"https://{lang}.wikipedia.org/wiki/" + urllib.parse.quote(p["title"].replace(" ", "_"))
        out.append({"title": p["title"], "text": text, "url": url, "source": f"ويكيبيديا ({lang})", "lang": lang,
                    "views": views, "pop": round(pop_from_views(views), 3), "cred": cred_for(url)})
    return out

def wiki_category(lang, cat, cont=None, limit=20):
    """صفحات تصنيف واحد (دفعة)؛ يعيد (وثائق، رمز المتابعة أو None). كل تصنيف = مجال."""
    params = {"action": "query", "generator": "categorymembers", "gcmtitle": "Category:" + cat, "gcmtype": "page",
              "gcmlimit": limit, "prop": "extracts|info|pageviews", "exintro": 1, "explaintext": 1, "exlimit": "max",
              "exchars": 1200, "inprop": "url", "format": "json", "utf8": 1, **(cont or {})}
    data = _get_json(WIKI_API.format(lang=lang) + "?" + urllib.parse.urlencode(params))
    return _pages_to_docs(data, lang), data.get("continue")

def wiki_subcats(lang, cat):
    params = {"action": "query", "list": "categorymembers", "cmtitle": "Category:" + cat, "cmtype": "subcat",
              "cmlimit": 500, "format": "json", "utf8": 1}
    data = _get_json(WIKI_API.format(lang=lang) + "?" + urllib.parse.urlencode(params))
    return [m["title"].split(":", 1)[1] for m in data.get("query", {}).get("categorymembers", [])]

# ---------- أرشيف الإنترنت (archive.org): واجهة بحث متقدم عامة، والتنزيلات = شهرة ----------
def archive_search(q, rows=10):
    params = [("q", q), ("fl[]", "identifier"), ("fl[]", "title"), ("fl[]", "description"), ("fl[]", "downloads"),
              ("rows", rows), ("page", 1), ("output", "json")]
    req = urllib.request.Request("https://archive.org/advancedsearch.php?" + urllib.parse.urlencode(params), headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=15) as r: docs = json.loads(r.read().decode("utf-8", "replace"))["response"]["docs"]
    out = []
    for d in docs:
        desc = d.get("description") or ""
        desc = " ".join(desc) if isinstance(desc, list) else str(desc)
        text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", desc)).strip()[:600] or str(d.get("title", ""))
        url = "https://archive.org/details/" + urllib.parse.quote(str(d["identifier"]))
        out.append({"title": str(d.get("title") or d["identifier"])[:200], "text": text, "url": url, "source": "Internet Archive",
                    "pop": round(pop_from_views(int(d.get("downloads") or 0)), 3), "cred": cred_for(url)})
    return out

# ---------- التحقق من حقيقة الرابط ----------
_vcache = {}
def verify_url(url, timeout=6):
    """True = موجود ومفعّل، False = ميت (404/410 أو DOI غير مسجّل)، None = تعذّر الجزم (مهلة/حجب)."""
    if url in _vcache: return _vcache[url]
    res = None
    try:
        m = re.match(r"https?://(?:dx\.)?doi\.org/(10\..+)$", url)
        if m:   # DOI: نسأل سجلّ Handle مباشرة بدل الاتصال بموقع الناشر (الذي يحجب الروبوتات غالبًا)
            req = urllib.request.Request("https://doi.org/api/handles/" + urllib.parse.quote(m.group(1), safe="/"), headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=timeout) as r: res = json.loads(r.read()).get("responseCode") == 1
        else:
            req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=timeout): res = True
    except urllib.error.HTTPError as e:
        res = False if e.code in (404, 410) else True       # 403/405/429 = الصفحة موجودة لكنها ترفض الروبوت
    except Exception:
        res = None
    _vcache[url] = res
    return res
