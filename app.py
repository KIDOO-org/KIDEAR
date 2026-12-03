#!/usr/bin/env python3
"""OmniSearch كبرنامج مستقل (OmniSearch.exe على ويندوز).

    OmniSearch.exe                      يشغّل المحرّك ويفتح المتصفح على واجهته
    OmniSearch.exe crawl-all [خيارات]   10,000 مهمة زحف (مثل crawl_all.py)
    OmniSearch.exe crawl-cats [خيارات]  اكتشاف مجالات بلا سقف من تصنيفات ويكيبيديا
    OmniSearch.exe general-index FILE   استيراد The General Index
البيانات (index.jsonl وغيره) تُحفظ بجانب الـ exe.
"""
import os, socket, sys, threading, time, webbrowser

def free_port(preferred=8000):
    for p in (preferred, 0):
        s = socket.socket()
        try:
            s.bind(("127.0.0.1", p)); port = s.getsockname()[1]; s.close(); return port
        except OSError: s.close()
    raise RuntimeError("no free port")

def run_app():
    import server                                   # يحمّل الفهرس المحلي ويجهّز المصادر
    port = free_port(int(os.environ.get("PORT", 8000)))
    httpd = server.HTTPServer(("127.0.0.1", port), server.H)   # محلي فقط: لا يُفتح لشبكتك
    url = f"http://localhost:{port}"
    print(f"OmniSearch يعمل على {url}\nأغلق هذه النافذة (أو Ctrl+C) لإيقافه.")
    threading.Thread(target=lambda: (time.sleep(0.8), webbrowser.open(url)), daemon=True).start()
    try: httpd.serve_forever()
    except KeyboardInterrupt: pass

def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd in ("crawl-all", "crawl-cats", "general-index"):
        sys.argv = [cmd] + sys.argv[2:]
        if cmd == "crawl-all": import crawl_all as m
        elif cmd == "crawl-cats": import crawl_cats as m
        else: import generalindex as m
        m.main()
    else:
        run_app()

if __name__ == "__main__":
    main()
