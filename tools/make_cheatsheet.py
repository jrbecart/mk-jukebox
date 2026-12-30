#!/usr/bin/env python3
"""Make a printable cheat sheet with QR codes for your own cabinet.

    pip install segno
    python3 tools/make_cheatsheet.py <cabinet-ip>     # writes docs/cheatsheet.html

Open the result in a browser and print it (A4)."""
import io, os, sys
import segno

if len(sys.argv) != 2:
    sys.exit(__doc__)
ip = sys.argv[1]
docs = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "docs")


def qr(url):
    out = io.BytesIO()
    segno.make(url, error="m").save(out, kind="svg", border=2, svgclass="qr", xmldecl=False, omitsize=True)
    return out.getvalue().decode()


page = open(os.path.join(docs, "cheatsheet.template.html"), encoding="utf-8").read()
page = (page.replace("{{QR_JUKEBOX}}", qr(f"http://{ip}:8081/"))
            .replace("{{QR_KODI}}", qr(f"http://{ip}:8080/")).replace("{{IP}}", ip))
target = os.path.join(docs, "cheatsheet.html")
open(target, "w", encoding="utf-8").write(page)
print("wrote", target)
