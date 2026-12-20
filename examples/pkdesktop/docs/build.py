#!/usr/bin/env python3
"""Builds the guide sites from the sources in the folder docs/src.

Layout:
  docs/src/style.css                  the shared style (copied into every output folder)
  docs/src/<guide>/site.json          one guide's languages, output folders, page order and file names per language
  docs/src/<guide>/<lang>/<page>.html one page: first <!--meta title/nav/lead --> and after it the page's content (HTML)

Guides: extending (the extending guide: fi -> docs/opas, en -> docs/guide), step-by-step (building your own desktop environment:
en -> docs/step-by-step) and making (en -> docs/make-a-desktop).
The page template (sidebar, previous/next, <head>) is in this file, so it is changed in one place.
Do not edit the output folders' HTML files by hand: they are overwritten.

Usage:
  python3 docs/build.py           builds the sites
  python3 docs/build.py --check   writes nothing; fails if the outputs do not match the sources,
                                  the languages' pages do not match or an internal link is broken (suits CI)
"""
import html
import json
import os
import re
import runpy
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "src")
META = re.compile(r"\A<!--meta\n(.*?)\n-->\n", re.S)


def stage_file(guide_dir, n, name):
    """Path of FILE (under src/qonduit/studio) as of stage n: the latest stage <= n that contains it; None when there is none."""
    for k in range(n, 0, -1):
        p = os.path.join(guide_dir, "code", "stage%d" % k, "src", "qonduit", "studio", name)
        if os.path.exists(p):
            return p, k
    return None, 0


def diff_html(old_text, new_text):
    """A unified diff (without the file header lines) as colored HTML lines."""
    import difflib
    lines = list(difflib.unified_diff(old_text.splitlines(), new_text.splitlines(), lineterm="", n=2))[2:]
    out = []
    for ln in lines:
        e = html.escape(ln)
        if ln.startswith("@@"):
            out.append('<span class="hunk">%s</span>' % e)
        elif ln.startswith("+"):
            out.append('<span class="add">%s</span>' % e)
        elif ln.startswith("-"):
            out.append('<span class="del">%s</span>' % e)
        else:
            out.append(e)
    return "\n".join(out)


def expand(text, guide_dir):
    """Light markup for pages that declare `markup: fences` in their <!--meta--> header (the others are plain HTML):

      ```lang ... ```        a code block (escaped for you)
      `code`                 inline code (escaped for you)
      ::: tip|warn|rule|why  a note box (why = the reason behind a step); a line with only ::: ends it; the content is HTML
      {{include FILE LANG}}  a code block with the contents of docs/src/<guide>/code/FILE
      {{patch NAME}}         an edit from docs/src/<guide>/code/patches.py (PATCHES, QML_PATCHES or STAGE_PATCHES), shown as a find/replace or insert
      {{stage N FILE LANG}}  the whole file docs/src/<guide>/code/stageK/src/qonduit/studio/FILE as it is at stage N (K = the latest stage <= N that has it)
      {{diff N FILE LANG}}   what stage N changed in FILE compared with the version before it (a unified diff, + and - lines colored)
    """
    blocks = []

    def stash(code_html):
        blocks.append(code_html)
        return "\x00%d\x00" % (len(blocks) - 1)

    def pre(code, lang=""):
        return '<pre><code class="%s">%s</code></pre>' % (lang, html.escape(code.strip("\n")))

    text = re.sub(r"^```(\w*)\n(.*?)\n```[ ]*$", lambda m: stash(pre(m.group(2), m.group(1))), text, flags=re.S | re.M)
    text = re.sub(r"\{\{include (\S+) (\w+)\}\}",
                  lambda m: stash(pre(open(os.path.join(guide_dir, "code", m.group(1)), encoding="utf-8").read(), m.group(2))), text)

    def stage_html(m):
        n, name, lang = int(m.group(1)), m.group(2), m.group(3)
        path, k = stage_file(guide_dir, n, name)
        if path is None:
            raise SystemExit(f"{{{{stage {n} {name}}}}}: no such file in stages <= {n}")
        return stash(pre(open(path, encoding="utf-8").read(), lang))

    def diff_block(m):
        n, name = int(m.group(1)), m.group(2)
        new, k = stage_file(guide_dir, n, name)
        if new is None or k != n:
            raise SystemExit(f"{{{{diff {n} {name}}}}}: stage {n} has no file {name}")
        old, _ = stage_file(guide_dir, n - 1, name)
        if old is None:
            raise SystemExit(f"{{{{diff {n} {name}}}}}: there is no earlier version of {name} (use {{{{stage}}}} for a new file)")
        return stash('<pre><code class="diff">%s</code></pre>' % diff_html(open(old, encoding="utf-8").read(), open(new, encoding="utf-8").read()))

    text = re.sub(r"\{\{stage (\d+) (\S+) (\w+)\}\}", stage_html, text)
    text = re.sub(r"\{\{diff (\d+) (\S+) (\w+)\}\}", diff_block, text)

    def patch_html(m):
        name = m.group(1)
        mod = runpy.run_path(os.path.join(guide_dir, "code", "patches.py"))
        every = list(mod.get("PATCHES", [])) + list(mod.get("QML_PATCHES", []))
        for plist in mod.get("STAGE_PATCHES", {}).values():
            every += plist
        found = [p for p in every if p["name"] == name]
        if not found:
            raise SystemExit(f"{{{{patch {name}}}}}: no such patch in code/patches.py")
        p = found[0]
        lang = "qml" if p["file"].endswith(".qml") else "java"
        out = '<p class="file">File <code>%s</code></p>' % html.escape(p["file"])
        old, new = p["old"], p["new"]
        if new.endswith(old) and len(new) > len(old):
            out += '<p class="file">Insert this just before the line <code>%s</code>:</p>' % html.escape(old.strip().splitlines()[0].strip())
            out += stash(pre(new[:len(new) - len(old)], lang))
        elif new.startswith(old) and len(new) > len(old):
            out += '<p class="file">Insert this just after the lines <code>%s</code>:</p>' % html.escape(old.strip().splitlines()[-1].strip())
            out += stash(pre(new[len(old):], lang))
        else:
            out += '<p class="file">Find:</p>' + stash(pre(old, lang)) + '<p class="file">Replace with:</p>' + stash(pre(new, lang))
        return out

    text = re.sub(r"\{\{patch ([\w-]+)\}\}", patch_html, text)
    text = re.sub(r"`([^`\n]+)`", lambda m: "<code>%s</code>" % html.escape(m.group(1)), text)
    text = re.sub(r"^:::[ ]*(tip|warn|rule|why)[ ]*\n(.*?)\n:::[ ]*$",
                  lambda m: '<div class="%s">%s</div>' % ("why" if m.group(1) == "why" else "note " + m.group(1), m.group(2)), text, flags=re.S | re.M)
    return re.sub("\x00(\\d+)\x00", lambda m: blocks[int(m.group(1))], text)


def load_page(guide_dir, lang, key):
    path = os.path.join(guide_dir, lang, key + ".html")
    text = open(path, encoding="utf-8").read()
    m = META.match(text)
    if not m:
        raise SystemExit(f"{path}: the <!--meta ... --> header is missing")
    meta = {}
    for line in m.group(1).splitlines():
        k, _, v = line.partition(": ")
        meta[k.strip()] = v.strip()
    for k in ("title", "nav", "lead"):
        if not meta.get(k):
            raise SystemExit(f"{path}: the meta field '{k}' is missing")
    meta["body"] = text[m.end():].strip("\n")
    if meta.get("markup") == "fences":
        meta["body"] = expand(meta["body"], guide_dir)
    return meta


def render(cfg, lang, pages):
    """Returns {file name: content} for all pages of one language."""
    l = cfg["languages"][lang]
    files = l["files"]
    order = cfg["pages"]
    out = {}
    for i, key in enumerate(order):
        p = pages[key]
        items = "".join(
            '<a class="item%s" href="%s"><span>%s</span>%s</a>'
            % (" cur" if j == i else "", files[k], j if j else "·", html.escape(pages[k]["nav"]))
            for j, k in enumerate(order))
        prev = '<a href="%s">← %s</a>' % (files[order[i - 1]], html.escape(pages[order[i - 1]]["nav"])) if i > 0 else "<span></span>"
        nxt = '<a href="%s">%s →</a>' % (files[order[i + 1]], html.escape(pages[order[i + 1]]["nav"])) if i < len(order) - 1 else "<span></span>"
        out[files[key]] = f"""<!doctype html>
<html lang="{l['html_lang']}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(p['title'])} – {html.escape(l['brand'])}</title>
<link rel="stylesheet" href="style.css">
</head>
<body>
<div class="layout">
<nav class="side" id="side">
<button class="menu-btn" onclick="document.getElementById('side').classList.toggle('open')" aria-label="{html.escape(l['menu'])}">{html.escape(l['menu'])}</button>
<a class="brand" href="{files['index']}">{html.escape(l['brand'])}</a>
<div class="links">{items}</div>
</nav>
<main>
<h1>{p['title']}</h1>
<p class="lead">{p['lead']}</p>
{p['body']}
<div class="pager">{prev}{nxt}</div>
</main>
</div>
</body>
</html>
"""
    return out


def guides():
    """[(guide folder, site.json)] in alphabetical order."""
    found = []
    for name in sorted(os.listdir(SRC)):
        d = os.path.join(SRC, name)
        cfgfile = os.path.join(d, "site.json")
        if os.path.isdir(d) and os.path.exists(cfgfile):
            found.append((d, json.load(open(cfgfile, encoding="utf-8"))))
    return found


def validate_sources(guide_dir, cfg):
    problems = []
    for lang in cfg["languages"]:
        ldir = os.path.join(guide_dir, lang)
        have = set(os.listdir(ldir)) if os.path.isdir(ldir) else set()
        extra = have - {k + ".html" for k in cfg["pages"]}
        if extra:
            problems.append(f"{ldir}: pages that site.json does not list: {sorted(extra)}")
        missing = [k for k in cfg["pages"] if k + ".html" not in have]
        if missing:
            problems.append(f"{ldir}: missing pages: {missing}")
        files = cfg["languages"][lang]["files"]
        if set(files) != set(cfg["pages"]):
            problems.append(f"{guide_dir}/site.json: the files list of language {lang} does not match the pages list")
    return problems


def main():
    check = "--check" in sys.argv[1:]
    css = open(os.path.join(SRC, "style.css"), encoding="utf-8").read()
    all_guides = guides()
    problems = []
    for guide_dir, cfg in all_guides:
        problems += validate_sources(guide_dir, cfg)
    if problems:
        raise SystemExit("\n".join(problems))
    planned = {}   # absolute output path -> content
    copies = {}    # output path -> source file (images: docs/src/<guide>/img/*, copied as they are)
    for guide_dir, cfg in all_guides:
        for lang, l in cfg["languages"].items():
            pages = {k: load_page(guide_dir, lang, k) for k in cfg["pages"]}
            outdir = os.path.join(HERE, l["dir"])
            for fn, text in render(cfg, lang, pages).items():
                planned[os.path.join(outdir, fn)] = text
            planned[os.path.join(outdir, "style.css")] = css
            imgdir = os.path.join(guide_dir, "img")
            if os.path.isdir(imgdir):
                for f in sorted(os.listdir(imgdir)):
                    copies[os.path.join(outdir, "img", f)] = os.path.join(imgdir, f)
    for path, text in planned.items():   # links: the same folder or another guide (a relative path), all to files that are produced
        if not path.endswith(".html"):
            continue
        for href in re.findall(r'href="([^"]+)"', text):
            if href.startswith(("http:", "https:", "mailto:", "#")):
                continue
            target = os.path.normpath(os.path.join(os.path.dirname(path), href.split("#")[0]))
            if href.split("#")[0] and target not in planned and target not in copies:
                problems.append(f"{os.path.relpath(path, HERE)}: broken link {href}")
    for path, src in copies.items():
        data = open(src, "rb").read()
        if check:
            if not os.path.exists(path) or open(path, "rb").read() != data:
                problems.append(f"{os.path.relpath(path, HERE)}: does not match the source (run python3 docs/build.py)")
        else:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as f:
                f.write(data)
    for path, text in planned.items():
        if check:
            current = open(path, encoding="utf-8").read() if os.path.exists(path) else None
            if current != text:
                problems.append(f"{os.path.relpath(path, HERE)}: does not match the sources (run python3 docs/build.py)")
        else:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                f.write(text)
    if not check:
        for guide_dir, cfg in all_guides:
            for lang, l in cfg["languages"].items():
                print(f"{l['dir']}: {len(cfg['pages'])} pages")
    if problems:
        print("\n".join(problems), file=sys.stderr)
        return 1
    if check:
        print("OK: the sites match the sources")
    return 0


if __name__ == "__main__":
    sys.exit(main())
