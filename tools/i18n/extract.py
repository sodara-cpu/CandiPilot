"""Extrait les textes français affichés par l'application (app.js, index.html, messages du serveur).
Chaque fragment de texte entre balises devient une clé ; les ${…} deviennent {} (traduits récursivement à l'affichage).
Usage : python3 tools/i18n/extract.py > /tmp/keys.json"""
import json, re, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
FR = re.compile(r"[A-Za-zÀ-ÿ]{2,}")


def literals(src):
    """Renvoie (squelette, enfants) pour chaque chaîne ou gabarit JS, en gérant l'imbrication ${ `…` }."""
    out, i, n = [], 0, len(src)

    def read_template(i):        # src[i] == '`'
        i += 1; skel = []
        while i < n:
            c = src[i]
            if c == "\\": skel.append(src[i:i+2]); i += 2; continue
            if c == "`": return "".join(skel), i + 1
            if c == "$" and src[i+1:i+2] == "{":
                i = read_expr(i + 2); skel.append("{}"); continue
            skel.append(c); i += 1
        return "".join(skel), i

    def read_quoted(i, q):
        j = i + 1; buf = []
        while j < n and src[j] != q:
            if src[j] == "\\": buf.append(src[j+1]); j += 2; continue
            if src[j] == "\n": return None, j
            buf.append(src[j]); j += 1
        return "".join(buf), j + 1

    def read_expr(i):            # jusqu'à la } fermante, en collectant les chaînes imbriquées
        depth = 1
        while i < n and depth:
            c = src[i]
            if c == "`":
                s, i = read_template(i); out.append(s); continue
            if c in "\"'":
                s, j = read_quoted(i, c)
                if s is not None: out.append(s); i = j; continue
            if c == "/" and src[i+1:i+2] == "/":
                i = src.find("\n", i); continue
            if c == "{": depth += 1
            elif c == "}": depth -= 1
            i += 1
        return i

    while i < n:
        c = src[i]
        if c == "/" and src[i+1:i+2] == "/": i = src.find("\n", i); i = n if i < 0 else i; continue
        if c == "/" and src[i+1:i+2] == "*": i = src.find("*/", i) + 2; continue
        if c == "`": s, i = read_template(i); out.append(s); continue
        if c in "\"'":
            s, j = read_quoted(i, c)
            if s is not None: out.append(s); i = j; continue
        i += 1
    return out


TAG = re.compile(r"<[^<>]*>")
ATTR = re.compile(r'\b(?:aria-label|placeholder|title|alt|data-label)="([^"]*)"')


def fragments(s):
    found = [a for a in ATTR.findall(s)]
    for seg in TAG.split(s):
        found.append(seg)
    return found


def clean(t):
    t = re.sub(r"\s+", " ", t.replace("&nbsp;", " ")).strip()
    t = t.replace("&amp;", "&").replace("&#39;", "'").replace("&quot;", '"')
    return t


def keep(t):
    if not FR.search(t.replace("{}", "")): return False
    if re.fullmatch(r"[A-ZÀ-Ý][a-zà-ÿ'-]{2,}", t): return True      # libellé d'un seul mot : « Envoi », « Lieux »
    if re.fullmatch(r"[\w.#\[\]=:*>~+-]+(\s[\w.#\[\]=:*>~+-]+)*", t) and not re.search(r"[À-ÿ]", t) and " " not in t: return False
    if re.match(r"^(https?:|/api/|#/|[a-z_]+$|[a-z-]+$|[.#]?[a-z][\w-]*(\s|$))", t) and not re.search(r"[À-ÿ' ]", t): return False
    if any(x in t for x in ("=>", "querySelector", "function", "addEventListener", "{}.", ".value", "${")): return False
    return True


keys = set()
js = (ROOT / "web/assets/app.js").read_text()
for lit in literals(js):
    for f in fragments(lit):
        t = clean(f)
        if keep(t): keys.add(t)
html = (ROOT / "web/index.html").read_text()
html = re.sub(r"<(script|style|svg)[\s\S]*?</\1>", " ", html)
for f in fragments(html):
    t = clean(f)
    if keep(t): keys.add(t)
# Messages du serveur (erreurs affichées telles quelles, journal visible dans l'historique)
for py in (ROOT / "backend/candipilot").rglob("*.py"):
    src = py.read_text()
    for m in re.finditer(r'HTTPException\(\d+,\s*(f?)"((?:[^"\\]|\\.)*)"', src):
        t = re.sub(r"\{[^}]*\}", "{}", m.group(2)) if m.group(1) else m.group(2)
        keys.add(clean(t))
json.dump(sorted(keys), sys.stdout, ensure_ascii=False, indent=0)
print(len(keys), file=sys.stderr)
