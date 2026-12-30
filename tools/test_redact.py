#!/usr/bin/env python3
"""Offline test for tools/redact.py: python3 tools/test_redact.py"""
import os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import redact

tmp = tempfile.mkdtemp()
redact.ENV, redact.ROOT = os.path.join(tmp, "secrets.env"), tmp
path = os.path.join(tmp, "settings.cfg")
original = ('wifi.key=hunter22\ncheevos_password = correct horse\ncheevos_token = ""\nvideo_driver = gl\n'
            '<setting id="services.webserverpassword">kodipass</setting>\n')
open(path, "w").write(original)
redact.redact([path])
text = open(path).read()
for secret in ("hunter22", "correct horse", "kodipass"):
    assert secret not in text, secret + " leaked"
assert "video_driver = gl" in text and 'cheevos_token = ""' in text
redact.check()
redact.fill(tmp)
assert open(path).read() == original, "fill does not restore the original"
print("ALL TESTS PASSED")
