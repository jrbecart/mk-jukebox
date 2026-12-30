#!/usr/bin/env python3
"""Secret handling for the backup.

  redact.py FILE...        replace secret values with __SECRET_<NAME>__ and
                           save the real values into ./secrets.env
  redact.py --check        fail if any value from secrets.env appears in the repo
  redact.py --fill DIR     put secrets.env values back into files under DIR
                           (used by restore.sh on a temporary staging copy)

secrets.env is NAME=value per line and is never `source`d (values may contain
shell characters) and never committed.
"""
import os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENV = os.path.join(ROOT, "secrets.env")
PLACEHOLDER = re.compile(r"__SECRET_([A-Z0-9_]+)__")
SECRET_KEY = re.compile(r"(^|[._])(key|pass|passwd|password|token|apikey|secret)$", re.I)
XML_SECRET = re.compile(r'(<setting id="([^"]*(?:password|passwd|apikey|token|secret))"[^>]*>)([^<]+)(</setting>)', re.I)
NOT_SECRET = {"true", "false", "0", "1", ""}
NAMES = {"services.webserverpassword": "KODI_WEB_PASSWORD"}


def load_env():
    env = {}
    if os.path.exists(ENV):
        for line in open(ENV, encoding="utf-8"):
            line = line.rstrip("\n")
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                env[k] = v
    return env


def save_env(env):
    with open(ENV, "w", encoding="utf-8") as f:
        f.write("# Real secret values for restore.sh. NOT in git -- keep a safe copy.\n")
        for k in sorted(env):
            f.write(f"{k}={env[k]}\n")
    os.chmod(ENV, 0o600)


def name_for(key):
    return NAMES.get(key, re.sub(r"[^A-Z0-9]", "_", key.upper()))


def redact(paths):
    env = load_env()
    for path in paths:
        if not os.path.exists(path):
            continue
        text = open(path, encoding="utf-8", errors="surrogateescape").read()
        found = []

        def xml_sub(m):
            name, value = name_for(m.group(2)), m.group(3)
            if PLACEHOLDER.fullmatch(value) or value.lower() in NOT_SECRET:
                return m.group(0)
            env[name] = value; found.append(name)
            return f"{m.group(1)}__SECRET_{name}__{m.group(4)}"

        text = XML_SECRET.sub(xml_sub, text)
        out = []
        for line in text.split("\n"):
            m = re.match(r"^(\s*)([A-Za-z0-9_.\-]+)(\s*=\s*)(.*)$", line)
            if m and SECRET_KEY.search(m.group(2)) and m.group(4).strip(' "').lower() not in NOT_SECRET and not PLACEHOLDER.fullmatch(m.group(4)):
                name = name_for(m.group(2))
                env[name] = m.group(4); found.append(name)
                line = f"{m.group(1)}{m.group(2)}{m.group(3)}__SECRET_{name}__"
            out.append(line)
        open(path, "w", encoding="utf-8", errors="surrogateescape").write("\n".join(out))
        print(f"   {path}: {', '.join(found) if found else 'no secrets'}")
    save_env(env)


def text_files(base):
    for d, dirs, files in os.walk(base):
        dirs[:] = [x for x in dirs if x != ".git"]
        for fn in files:
            p = os.path.join(d, fn)
            if os.path.abspath(p) == ENV:
                continue
            try:
                yield p, open(p, encoding="utf-8").read()
            except (UnicodeDecodeError, OSError):
                continue  # binary


def check():
    values = {k: v for k, v in load_env().items() if len(v) >= 4}
    leaks = [(p, k) for p, t in text_files(ROOT) for k, v in values.items() if v in t]
    for p, k in leaks:
        print(f"   !! {k} value found in {os.path.relpath(p, ROOT)}")
    if leaks:
        sys.exit(1)
    print(f"   ok ({len(values)} secret(s) checked, none leaked)")


def fill(base):
    env, missing = load_env(), set()
    for p, t in text_files(base):
        names = set(PLACEHOLDER.findall(t))
        if not names:
            continue
        missing |= {n for n in names if n not in env}
        new = PLACEHOLDER.sub(lambda m: env.get(m.group(1), m.group(0)), t)
        open(p, "w", encoding="utf-8").write(new)
    if missing:
        print("   missing in secrets.env: " + ", ".join(sorted(missing)))
        sys.exit(2)


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["--check"]:
        check()
    elif a[:1] == ["--fill"]:
        fill(a[1])
    else:
        redact(a)
