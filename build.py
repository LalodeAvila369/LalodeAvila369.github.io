#!/usr/bin/env python3
"""Build the personal site and the tailored LaTeX resumes from data/cv.json.

Outputs
  docs/index.html          the website (served by GitHub Pages from /docs)
  docs/data.json           small snapshot used by the page (repos fallback)
  docs/cv/<profile>.pdf    one resume per profile (needs pdflatex; skipped if missing)
  build/<profile>.tex      LaTeX sources

Usage
  python3 build.py                 # site + resumes
  python3 build.py --no-pdf        # site only (what the GitHub Pages workflow can use)
"""
import html
import json
import math
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).parent
DATA = ROOT / "data"
DOCS = ROOT / "docs"
BUILD = ROOT / "build"

MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
DEFAULT_ORDER = {
    "imaging": ["phd", "freight", "adamson", "mife", "adjunct"],
    "genai": ["freight", "phd", "adjunct", "samsung"],
    "datasci": ["freight", "phd", "adjunct", "samsung"],
}
OWN_NAME = "E de Avila-Armenta"


# ───────────────────────── helpers ─────────────────────────
def load_json(path, default=None):
    try:
        return json.loads(Path(path).read_text(encoding="utf8"))
    except FileNotFoundError:
        return default


def fmt_date(ym):
    if not ym:
        return "Present"
    y, m = ym.split("-")
    return f"{MONTHS[int(m) - 1]} {y}"


def span(start, end):
    return f"{fmt_date(start)} -- {fmt_date(end)}"


LINK_RE = re.compile(r"\[([^\]]+)\]\((https?://[^)]+)\)")


def tex_escape(s):
    rep = {"\\": r"\textbackslash{}", "&": r"\&", "%": r"\%", "$": r"\$", "#": r"\#",
           "_": r"\_", "{": r"\{", "}": r"\}", "~": r"\textasciitilde{}", "^": r"\^{}"}
    return "".join(rep.get(c, c) for c in s)


def tex_rich(text):
    """Escape text; turn [label](url) into \\href."""
    out, last = [], 0
    for m in LINK_RE.finditer(text):
        out.append(tex_escape(text[last:m.start()]))
        out.append(r"\href{%s}{\underline{%s}}" % (m.group(2), tex_escape(m.group(1))))
        last = m.end()
    out.append(tex_escape(text[last:]))
    return "".join(out)


def html_rich(text):
    out, last = [], 0
    for m in LINK_RE.finditer(text):
        out.append(html.escape(text[last:m.start()]))
        out.append(f'<a href="{html.escape(m.group(2))}" rel="noopener">{html.escape(m.group(1))}</a>')
        last = m.end()
    out.append(html.escape(text[last:]))
    return "".join(out)


def select_bullets(entry, profile_key, profile):
    limit = profile["max_bullets"].get(entry["id"], 0)
    if limit <= 0:
        return []
    tags = profile["bullet_tags"]
    scored = []
    for i, b in enumerate(entry["bullets"]):
        if b.get("site_only"):
            continue
        only = b.get("profile_only")
        if only is not None and profile_key not in only:
            continue
        score = sum(len(tags) - tags.index(t) for t in b.get("tags", []) if t in tags)
        specific = 1 if only is not None else 0
        scored.append((-score, -specific, i, b))
    scored.sort(key=lambda x: x[:3])
    chosen = scored[:limit]
    chosen.sort(key=lambda x: x[2])  # keep original reading order
    return [c[3].get("pdf_text", c[3]["text"]) for c in chosen]


# ───────────────────────── LaTeX resume ─────────────────────────
PREAMBLE = r"""\documentclass[letterpaper,10pt]{article}
\usepackage[T1]{fontenc}
\usepackage[utf8]{inputenc}
\usepackage{lmodern}
\usepackage{latexsym}
\usepackage[empty]{fullpage}
\usepackage{titlesec}
\usepackage[usenames,dvipsnames]{color}
\usepackage{enumitem}
\usepackage[hidelinks]{hyperref}
\usepackage{fancyhdr}
\usepackage[english]{babel}
\usepackage{tabularx}
\input{glyphtounicode}
\pagestyle{fancy}
\fancyhf{}
\fancyfoot{}
\renewcommand{\headrulewidth}{0pt}
\renewcommand{\footrulewidth}{0pt}
\addtolength{\oddsidemargin}{-0.6in}
\addtolength{\evensidemargin}{-0.5in}
\addtolength{\textwidth}{1.19in}
\addtolength{\topmargin}{-.7in}
\addtolength{\textheight}{1.4in}
\urlstyle{same}
\raggedbottom
\raggedright
\setlength{\tabcolsep}{0in}
\titleformat{\section}{\vspace{-4pt}\scshape\raggedright\large\bfseries}{}{0em}{}[\color{black}\titlerule \vspace{-5pt}]
\pdfgentounicode=1
\newcommand{\resumeItem}[1]{\item\small{{#1 \vspace{-2pt}}}}
\newcommand{\resumeSubheading}[4]{\vspace{-2pt}\item
    \begin{tabular*}{1.0\textwidth}[t]{l@{\extracolsep{\fill}}r}
      \textbf{#1} & \textbf{\small #2} \\
      \textit{\small#3} & \textit{\small #4} \\
    \end{tabular*}\vspace{-7pt}}
\newcommand{\resumeSubHeadingListStart}{\begin{itemize}[leftmargin=0.0in, label={}]}
\newcommand{\resumeSubHeadingListEnd}{\end{itemize}}
\newcommand{\resumeItemListStart}{\begin{itemize}[leftmargin=0.15in]}
\newcommand{\resumeItemListEnd}{\end{itemize}\vspace{-1pt}}
"""


def build_tex(cv, key):
    p = cv["profile"]
    prof = cv["profiles"][key]
    links = p["links"]
    order = prof.get("order") or DEFAULT_ORDER[key]
    by_id = {e["id"]: e for e in cv["experience"]}

    L = [PREAMBLE, r"\begin{document}", r"\begin{center}",
         r"    {\Huge \scshape %s} \\ \vspace{3pt}" % p["name_latex"],
         r"    {\large \textbf{%s}} \\ \vspace{3pt}" % tex_escape(prof["headline"]).replace(" |", r" \,|\,"),
         r"    \small",
         r"    \href{mailto:%s}{\underline{%s}} ~|~" % (p["email"], p["email"]),
         r"    \href{%s}{\underline{%s}} ~|~" % (p["site"], p["site"].split("//")[-1]),
         r"    \href{%s}{\underline{LinkedIn}} ~|~" % links["linkedin"],
         r"    \href{%s}{\underline{GitHub}} ~|~" % links["github"],
         r"    \href{%s}{\underline{Google Scholar}} ~|~" % links["scholar"],
         r"    %s" % tex_escape(prof["location_line"]),
         r"    \vspace{-8pt}", r"\end{center}"]

    L += [r"\section{Summary}", r"\small", tex_rich(prof["summary"]), r"\vspace{-6pt}"]

    L += [r"\section{Experience}", r"\resumeSubHeadingListStart"]
    for eid in order:
        if eid == "teaching":
            t = cv["teaching_merged"]
            L.append(r"  \resumeSubheading{%s}{%s}{%s}{%s}" % (
                tex_escape(t["org"]), span(t["start"], t["end"]), tex_escape(t["role"]), tex_escape(t["location"])))
            L += [r"  \resumeItemListStart", r"    \resumeItem{%s}" % tex_rich(t["bullet"]), r"  \resumeItemListEnd"]
            continue
        e = by_id[eid]
        bullets = select_bullets(e, key, prof)
        if not bullets:
            continue
        L.append(r"  \resumeSubheading{%s}{%s}{%s}{%s}" % (
            tex_escape(e["org"]), span(e["start"], e["end"]), tex_rich(e["role"]), tex_escape(e["location"])))
        L.append(r"  \resumeItemListStart")
        for b in bullets:
            L.append(r"    \resumeItem{%s}" % tex_rich(b))
        L.append(r"  \resumeItemListEnd")
    L.append(r"\resumeSubHeadingListEnd")

    L += [r"\section{Education}", r"\resumeSubHeadingListStart"]
    for ed in cv["education"]:
        L.append(r"  \resumeSubheading{%s}{%s}{%s}{%s}" % (
            tex_escape(ed["school"]), span(ed["start"], ed["end"]), tex_escape(ed["degree"]), tex_escape(ed["location"])))
    L.append(r"\resumeSubHeadingListEnd")

    if prof.get("show_courses"):
        cs = "; ".join(f"{tex_escape(c['title'])} ({tex_escape(c['org'].split(' (')[0])}, {fmt_date(c['date'])})"
                       for c in cv["courses"][:2])
        L += [r"\section{Courses \& Certificates}", r"\small", cs, r"\vspace{-6pt}"]

    L += [r"\section{Technical Skills}", r"\resumeSubHeadingListStart"]
    for g in prof["skill_groups"]:
        s = cv["skills"][g]
        L.append(r"  \resumeItem{\textbf{%s:} %s}" % (tex_escape(s["label"]), tex_escape(s["items"])))
    L.append(r"  \resumeItem{\textbf{Languages (spoken):} %s}" % tex_escape(p["languages"]))
    L += [r"\resumeSubHeadingListEnd", r"\end{document}", ""]
    return "\n".join(L)


def compile_pdf(tex_path):
    for _ in range(2):
        r = subprocess.run(["pdflatex", "-interaction=nonstopmode", "-halt-on-error", tex_path.name],
                           cwd=tex_path.parent, capture_output=True, text=True)
        if r.returncode != 0:
            print(r.stdout[-1500:])
            raise SystemExit(f"pdflatex failed for {tex_path.name}")
    pdf = tex_path.with_suffix(".pdf")
    pages = subprocess.run(["pdfinfo", str(pdf)], capture_output=True, text=True).stdout
    m = re.search(r"Pages:\s+(\d+)", pages)
    return pdf, int(m.group(1)) if m else None


# ───────────────────────── HTML site ─────────────────────────
def pub_link(pub):
    if pub.get("doi"):
        return "https://doi.org/" + pub["doi"]
    if pub.get("arxiv"):
        return "https://arxiv.org/abs/" + pub["arxiv"]
    return ""


SCENE_SVGS = """
<svg class="sc sc-truck" viewBox="0 0 32 32" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">
  <g class="road"><path d="M2 10h5M0 14h6M3 18h4" opacity=".55"/></g>
  <path d="M9 9h12v11H9zM21 13h4l3 3.5V20h-7z"/>
  <circle cx="13" cy="21.5" r="2.4" fill="var(--bg)"/><circle cx="24" cy="21.5" r="2.4" fill="var(--bg)"/>
  <path class="spoke" d="M13 19.6v3.8" stroke-width="1.2"/><path class="spoke" d="M24 19.6v3.8" stroke-width="1.2"/>
</svg>
<svg class="sc sc-brain" viewBox="0 0 32 32" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">
  <path d="M16 6.5c-2.6-1.7-6.300-.3-6.600 2.800-2.200.5-3.400 3-2.300 5 .1.200.2.300.3.500-1.300 1.500-.8 4 1 4.900.4 2.300 2.800 3.400 4.800 2.700.7.400 1.900.7 2.800.4"/>
  <path d="M16 6.500c2.600-1.700 6.300-.3 6.600 2.800 2.200.5 3.400 3 2.300 5-.1.200-.2.300-.3.500 1.300 1.500.8 4-1 4.900-.4 2.300-2.800 3.400-4.800 2.700-.7.400-1.900.7-2.800.4"/>
  <path d="M16 6.500v19.500" opacity=".5"/>
  <path class="scan" d="M6 8h20" stroke-width="1.8"/>
</svg>
<svg class="sc sc-board" viewBox="0 0 32 32" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">
  <rect x="5" y="7" width="22" height="15" rx="2"/><path d="M2.500 25.500h27"/>
  <path class="ln l1" d="M9 12h8"/><path class="ln l2" d="M12 15.500h9"/><path class="ln l3" d="M9 19h6"/>
  <path class="cursor" d="M18.500 18h1.800" stroke-width="2"/>
</svg>
<svg class="sc sc-car" viewBox="0 0 32 32" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">
  <path class="wave w1" d="M11.5 9.5a6.5 6.5 0 0 1 9 0"/><path class="wave w2" d="M9 6.5a10.5 10.5 0 0 1 14 0"/>
  <path d="M7 22v-5l2.5-5.5h13L25 17v5z"/><circle cx="11.5" cy="23" r="2.2" fill="var(--bg)"/><circle cx="20.5" cy="23" r="2.2" fill="var(--bg)"/>
</svg>
<svg class="sc sc-medical" viewBox="0 0 32 32" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">
  <path d="M16 27C7 20 4 15.5 4 11.5A6 6 0 0 1 16 9a6 6 0 0 1 12 2.5C28 15.5 25 20 16 27z"/>
  <path class="ecg" pathLength="100" d="M7 16h4l2-4 3 7 2.5-6 1.5 3h5"/>
</svg>
<svg class="sc sc-ultrasound" viewBox="0 0 32 32" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">
  <rect x="11" y="3" width="10" height="5" rx="2"/><path d="M16 8L5 26a22 22 0 0 0 22 0z" opacity=".8"/>
  <path class="uw u1" d="M10.5 17.5q5.5 4 11 0"/><path class="uw u2" d="M8.5 21.5q7.5 5 15 0"/>
</svg>
<svg class="sc sc-formula" viewBox="0 0 32 32" fill="currentColor" stroke="none" font-family="'Source Serif 4',Georgia,serif" text-anchor="middle">
  <text class="f f1" x="16" y="23" font-size="20">&#931;</text>
  <text class="f f2" x="16" y="24" font-size="22">&#8747;</text>
  <text class="f f3" x="16" y="22" font-size="15">&#963;&#178;</text>
</svg>"""


def render_site(cv, pdfs):
    p = cv["profile"]
    arxiv_titles = load_json(DATA / "arxiv_titles.json", {})
    repos = load_json(DATA / "repos.json", [])

    # experience
    exp_html = []
    for e in cv["experience"]:
        # the site shows the full story: generic bullets, plus every PhD bullet (imaging focus)
        show = [b for b in e["bullets"] if b.get("profile_only") is None or e["id"] == "phd"]
        lis = "".join(f"<li>{html_rich(b['text'])}</li>" for b in show)
        slis = "".join(f"<li>{html_rich(t)}</li>" for t in e.get("short", [])) or lis
        sk_groups = "".join(
            f'<h4>{html.escape(g["group"])}</h4><ul class="chips">' + "".join(f"<li>{html.escape(i)}</li>" for i in g["items"]) + "</ul>"
            for g in e.get("skillset", []))
        dlg_id = f'sk-{e["id"]}'
        btn = (f'<button class="sk-btn" type="button" aria-haspopup="dialog" aria-controls="{dlg_id}">Skills</button>'
               f'<dialog class="skdlg" id="{dlg_id}" aria-label="Skills: {html.escape(e["org"])}"><div class="skin">'
               f'<div class="skhead"><div><h3>{html.escape(e["role"])}</h3><p class="org">{html.escape(e["org"])}</p></div>'
               f'<button class="skx" type="button" aria-label="Close">&times;</button></div>{sk_groups}</div></dialog>') if sk_groups else ""
        exp_html.append(f"""
        <article class="job" data-scene="{e.get('scene', 'brain')}">
          <div class="job-head">
            <h3>{html.escape(e['role'])}</h3>
            <span class="jr"><span class="dates">{fmt_date(e['start'])} &ndash; {fmt_date(e['end'])}</span>{btn}</span>
          </div>
          <p class="org">{html.escape(e['org'])} <span class="loc">&middot; {html.escape(e['location'])}</span></p>
          <ul class="full">{lis}</ul>
          <ul class="short">{slis}</ul>
        </article>""")

    # publications
    pubs = sorted(cv["publications"], key=lambda x: -x["year"])
    years = sorted({x["year"] for x in pubs}, reverse=True)
    pub_html = []
    for y in years:
        items = []
        for x in [q for q in pubs if q["year"] == y]:
            title = x["title"]
            if x.get("arxiv") and x["arxiv"] in arxiv_titles:
                title = arxiv_titles[x["arxiv"]]
            authors = html.escape(x["authors"]).replace(html.escape(OWN_NAME), f"<strong>{html.escape(OWN_NAME)}</strong>")
            link = pub_link(x)
            t = f'<a href="{link}" rel="noopener">{html.escape(title)}</a>' if link else html.escape(title)
            topics = " ".join(x.get("topics", []))
            items.append(f'<li data-topics="{topics}"><span class="pt">{t}</span>'
                         f'<span class="pa">{authors}</span><span class="pv">{html.escape(x["venue"])}</span></li>')
        pub_html.append(
            f'<div class="ygroup" data-year="{y}"><div class="yhead"><span class="y">{y}</span>'
            f'<span class="yc">{len(items)} publication{"s" if len(items) != 1 else ""}</span></div>'
            f'<ul class="pubs">{"".join(items)}</ul></div>')

    edu = "".join(
        f'<li><strong>{html.escape(e["degree"])}</strong><br><span class="org">{html.escape(e["school"])}</span>'
        f'<span class="dates">{fmt_date(e["start"])} &ndash; {fmt_date(e["end"])}</span></li>' for e in cv["education"])
    awards = "".join(
        f'<li><strong>{html.escape(a["title"])}</strong> <span class="org">{html.escape(a["org"])}</span>'
        + (f'<br><span class="note">{html.escape(a["note"])}</span>' if a["note"] else "") + "</li>" for a in cv["awards"])
    def linked(text, url):
        return f'<a href="{html.escape(url)}" rel="noopener">{html.escape(text)}</a>' if url else html.escape(text)

    courses = "".join(
        f'<li>{linked(c["title"], c.get("url", ""))} <span class="org">{html.escape(c["org"])} &middot; {fmt_date(c["date"])}</span></li>'
        for c in cv["courses"])
    interests = "".join(f"<li>{html.escape(i)}</li>" for i in p["research_interests"])
    projects = "".join(
        f'<article class="card"><h3>{linked(x["title"], x["url"])}</h3><p>{html.escape(x["text"])}</p></article>'
        for x in cv["projects"])
    def os_card(x):
        if x.get("image"):
            fit = " contain" if x.get("image_fit") == "contain" else ""
            media = (f'<div class="thumb{fit}"><img src="{html.escape(x["image"])}" alt="{html.escape(x.get("image_alt", ""))}" '
                     f'loading="lazy"></div>')
        else:
            media = f'<div class="thumb art" aria-hidden="true"><span>{html.escape(x.get("visual", x["title"]))}</span></div>'
        links = "".join(f'<a class="pill" href="{html.escape(l["url"])}" rel="noopener">{html.escape(l["label"])}</a>' for l in x["links"])
        return (f'<article class="card media">{media}<div class="body">'
                f'<p class="tagline"><span class="tag">{html.escape(x.get("tag", ""))}</span>{html.escape(x["org"])}</p>'
                f'<h3>{html.escape(x["title"])}</h3><p>{html.escape(x["text"])}</p>'
                f'<div class="links">{links}</div></div></article>')
    open_source = "".join(os_card(x) for x in cv.get("open_source", []))
    photo = (f'<figure class="portrait"><img src="{html.escape(p["photo"])}" alt="{html.escape(p.get("photo_alt", ""))}" '
             f'width="800" height="692"></figure>') if p.get("photo") else ""
    def split_items(text):
        out, cur, depth = [], "", 0
        for ch in text:
            depth += (ch == "(") - (ch == ")")
            if ch in ",;" and depth == 0:
                out.append(cur.strip()); cur = ""
            else:
                cur += ch
        out.append(cur.strip())
        return [o for o in out if o]
    branches = []
    for n, g in enumerate(("agents", "dl", "ml", "eval", "imaging", "backend")):
        its = split_items(cv["skills"][g]["items"])
        leaves = "".join(f'<li style="--i:{k}">{html.escape(i)}</li>' for k, i in enumerate(its))
        side = "l" if n < 3 else "r"
        branches.append(
            f'<div class="m-branch {side}" style="--r:{n % 3 + 1}"><button type="button" class="m-node" aria-expanded="false">'
            f'{html.escape(cv["skills"][g]["label"])}<span class="m-n">{len(its)}</span></button>'
            f'<ul class="m-leaves">{leaves}</ul></div>')
    skill_cards = ('<div class="mind" id="mind"><svg class="m-lines" aria-hidden="true"></svg>'
                   '<div class="m-core"><span>Skills</span></div>' + "".join(branches) + '</div>'
                   '<p class="muted m-hint">Click a branch to open it.</p>')
    theses = "".join(
        f'<li><strong>{html.escape(t["title"])}</strong><br><span class="note">{html.escape(t["en"])}</span><br>'
        f'<span class="org">{html.escape(t["org"])} &middot; {fmt_date(t["date"])}</span></li>'
        for t in cv.get("thesis_committees", []))
    keys = [k for k in ("imaging", "genai", "datasci") if k in pdfs or k in cv["profiles"]]
    FR, CY, SPAN = 205, 110, 40            # fan radius, centre y (centre x = 0), degrees per option
    start = -SPAN * len(keys) / 2
    sectors = []
    for n, k in enumerate(keys):
        lab = cv["profiles"][k]["label"]
        a0 = math.radians(start + n * SPAN + 1.2)
        a1 = math.radians(start + (n + 1) * SPAN - 1.2)
        am = (a0 + a1) / 2
        pt = lambda ang, rad=FR: (rad * math.cos(ang), CY + rad * math.sin(ang))
        (x0, y0), (x1, y1) = pt(a0), pt(a1)
        if " / " in lab:
            parts = lab.split(" / ", 1); parts[0] += " /"
        else:
            w = lab.split(); h = (len(w) + 1) // 2; parts = [" ".join(w[:h]), " ".join(w[h:])]
        tx, ty = pt(am, FR * 0.62)
        tsp = "".join(f'<tspan x="{tx:.1f}" dy="{"-0.5em" if i == 0 else "1.2em"}">{html.escape(t)}</tspan>' for i, t in enumerate(parts) if t)
        sectors.append(
            f'<a href="cv/{k}.pdf" download class="dlsec" style="--i:{n}" aria-label="Download CV: {html.escape(lab)}">'
            f'<path d="M0 {CY} L{x0:.1f} {y0:.1f} A{FR} {FR} 0 0 1 {x1:.1f} {y1:.1f} Z" fill="url(#dlg)"/>'
            f'<text x="{tx:.1f}" y="{ty:.1f}" text-anchor="middle" dominant-baseline="middle">{tsp}</text></a>')
    dl_menu = ('<div class="dlmenu" id="dlmenu"><button class="btn dl" type="button" aria-expanded="false" aria-haspopup="true" '
               'aria-controls="dlmenu-opts">Download CV</button>'
               f'<svg id="dlmenu-opts" class="dlfan" viewBox="0 0 {FR + 6} {2 * CY}" role="menu" aria-label="Choose a CV">'
               f'<defs><radialGradient id="dlg" gradientUnits="userSpaceOnUse" cx="0" cy="{CY}" r="{FR}">'
               '<stop offset="0" stop-color="var(--accent)" stop-opacity="0"/><stop offset=".2" stop-color="var(--accent)" stop-opacity=".05"/>'
               '<stop offset=".6" stop-color="var(--accent)" stop-opacity=".78"/><stop offset="1" stop-color="var(--accent)" stop-opacity="1"/>'
               '</radialGradient></defs>' + "".join(sectors) + '</svg></div>')
    cv_buttons = "".join(
        f'<a class="btn ghost" href="cv/{k}.pdf">CV &middot; {html.escape(cv["profiles"][k]["label"])}</a>' for k in pdfs)

    site = p["site"].rstrip("/")
    ldjson = json.dumps({
        "@context": "https://schema.org", "@type": "Person", "name": p["name"], "jobTitle": p["title"],
        "url": site + "/", "image": site + "/" + p["photo"], "description": p["tagline"],
        "sameAs": [p["links"]["linkedin"], p["links"]["github"], p["links"]["scholar"]],
    }, ensure_ascii=False).replace("</", "<\\/")
    page = f"""<!doctype html>
<html lang="en">
<head>
<script>document.documentElement.classList.add("js");try{{var t=localStorage.getItem("theme");if(t!=="light"&&t!=="dark")t=matchMedia("(prefers-color-scheme: dark)").matches?"dark":"light";document.documentElement.setAttribute("data-theme",t)}}catch(e){{}}</script>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(p['name'])}</title>
<meta name="description" content="{html.escape(p['tagline'])}">
<link rel="canonical" href="{site}/">
<link rel="icon" href="favicon.svg" type="image/svg+xml">
<meta name="theme-color" content="#111615">
<meta property="og:type" content="website">
<meta property="og:site_name" content="{html.escape(p['name'])}">
<meta property="og:title" content="{html.escape(p['name'])}: {html.escape(p['title'])}">
<meta property="og:description" content="{html.escape(p['tagline'])}">
<meta property="og:url" content="{site}/">
<meta property="og:image" content="{site}/img/og.png">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{html.escape(p['name'])}: {html.escape(p['title'])}">
<meta name="twitter:description" content="{html.escape(p['tagline'])}">
<meta name="twitter:image" content="{site}/img/og.png">
<script type="application/ld+json">{ldjson}</script>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600&family=Source+Serif+4:opsz,wght@8..60,500;8..60,600&display=swap" rel="stylesheet">
<link rel="stylesheet" href="style.css">
</head>
<body>
<header class="nav"><div class="wrap nav-in">
  <a class="brand" href="#top">{html.escape(p['short_name'])}</a>
  <nav id="mainnav"><a href="#experience">Experience</a><a href="#publications">Publications</a><a href="#projects">Projects</a><a href="#education">Education</a><a href="#contact">Contact</a></nav>
  <button type="button" class="tt" id="themetoggle" aria-label="Switch to dark theme" title="Switch theme"><svg viewBox="0 0 24 24" aria-hidden="true"><mask id="tmask"><rect width="24" height="24" fill="#fff"/><circle class="cut" cx="12" cy="12" r="7" fill="#000"/></mask><circle class="core" cx="12" cy="12" r="5" fill="currentColor" mask="url(#tmask)"/><g class="rays" stroke="currentColor" stroke-width="2" stroke-linecap="round" fill="none"><path d="M12 1.8v2.6M12 19.6v2.6M1.8 12h2.6M19.6 12h2.6M4.8 4.8l1.8 1.8M17.4 17.4l1.8 1.8M4.8 19.2l1.8-1.8M17.4 6.6l1.8-1.8"/></g></svg></button>
  <button type="button" class="burger" id="burger" aria-label="Open menu" aria-expanded="false" aria-controls="mainnav"><span></span><span></span><span></span></button>
</div></header>

<main id="top" class="wrap">
  <section class="hero">
    <div class="hero-text">
      <p class="kicker">{html.escape(p['title'])} &middot; Ph.D. candidate</p>
      <h1>{html.escape(p['name'])}</h1>
      <p class="lead">{html.escape(p['tagline'])}</p>
      <p class="statement">{html.escape(p.get('statement', ''))}</p>
      <div class="actions">
        <a class="btn" href="{p['links']['scholar']}" rel="noopener">Google Scholar</a>
        <a class="btn ghost" href="{p['links']['github']}" rel="noopener">GitHub</a>
        <a class="btn ghost" href="{p['links']['linkedin']}" rel="noopener">LinkedIn</a>
        <a class="btn ghost" href="mailto:{p['email']}">Email</a>
      </div>
    </div>
    {photo}
  </section>

  <section class="band" aria-label="Research interests">
    <h2>Research interests</h2>
    <ul class="chips">{interests}</ul>
  </section>

  <section id="experience">
    <div class="exp-head">
      <h2>Experience</h2>
      <div class="modebar">
        <div class="seg" role="group" aria-label="Level of detail">
          <button type="button" data-mode="full" aria-pressed="true">Full description</button>
          <button type="button" data-mode="short" aria-pressed="false">Short version</button>
        </div>
        {dl_menu}
      </div>
    </div>
    <div class="timeline" id="timeline"><span class="track" aria-hidden="true"></span><div class="badge" data-scene="truck" aria-hidden="true">{SCENE_SVGS}</div>{''.join(exp_html)}</div>
  </section>

  <section id="skills">
    <h2>Skills &amp; technologies</h2>
    {skill_cards}
  </section>

  <section id="publications">
    <h2>Publications</h2>
    <div class="filters" role="group" aria-label="Filter publications">
      <button class="chip on" data-f="all">All</button>
      <button class="chip" data-f="imaging">Medical imaging</button>
      <button class="chip" data-f="agents">Agents</button>
      <button class="chip" data-f="ml">Machine learning</button>
    </div>
    {''.join(pub_html)}
    <p class="muted">The full, up-to-date list is on <a href="{p['links']['scholar']}" rel="noopener">Google Scholar</a>.</p>
  </section>

  <section id="projects">
    <h2>Selected work</h2>
    <div class="cards">{projects}</div>
    <h3 class="sub">Open-source research code</h3>
    <div class="cards feature">{open_source}</div>
    <h3 class="sub">Recent repositories</h3>
    <div id="repos" class="cards" data-user="{p['github_user']}"><p class="muted">Loading from GitHub&hellip;</p></div>
  </section>

  <section id="education" class="two">
    <div><h2>Education</h2><ul class="plain">{edu}</ul></div>
    <div><h2>Courses</h2><ul class="plain small">{courses}</ul></div>
  </section>

  <section id="awards">
    <h2>Awards</h2>
    <ul class="plain">{awards}</ul>
  </section>

  <section id="thesis">
    <h2>Thesis committees</h2>
    <p class="muted">Thesis committee member (sinodal).</p>
    <ul class="plain">{theses}</ul>
  </section>

  <section id="contact" class="band">
    <h2>Contact</h2>
    <p>Open to research and engineering roles in medical imaging and healthcare AI, including remote positions. <a href="mailto:{p['email']}">{p['email']}</a></p>
  </section>
</main>

<footer class="wrap foot"><span>&copy; <span id="yr"></span> {html.escape(p['name'])}</span></footer>
<script src="app.js"></script>
</body>
</html>
"""
    (DOCS / "index.html").write_text(page, encoding="utf8")
    (DOCS / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        f'  <url><loc>{site}/</loc></url>\n</urlset>\n', encoding="utf8")
    (DOCS / "robots.txt").write_text(f"User-agent: *\nAllow: /\n\nSitemap: {site}/sitemap.xml\n", encoding="utf8")
    (DOCS / "data.json").write_text(json.dumps({"repos": repos}, ensure_ascii=False), encoding="utf8")


def main():
    no_pdf = "--no-pdf" in sys.argv
    cv = load_json(DATA / "cv.json")
    BUILD.mkdir(exist_ok=True)
    (DOCS / "cv").mkdir(parents=True, exist_ok=True)
    pdfs = {}
    for key in cv["profiles"]:
        tex = BUILD / f"{key}.tex"
        tex.write_text(build_tex(cv, key), encoding="utf8")
        if no_pdf or not shutil.which("pdflatex"):
            existing = DOCS / "cv" / f"{key}.pdf"
            if existing.exists():
                pdfs[key] = existing
            continue
        pdf, pages = compile_pdf(tex)
        print(f"{key}: {pages} page(s)" + ("" if pages == 1 else "   <-- WARNING: must be exactly 1 page, trim bullets or skills"))
        shutil.copy(pdf, DOCS / "cv" / f"{key}.pdf")
        pdfs[key] = DOCS / "cv" / f"{key}.pdf"
    render_site(cv, pdfs)
    print("site written to", DOCS / "index.html")


if __name__ == "__main__":
    main()
