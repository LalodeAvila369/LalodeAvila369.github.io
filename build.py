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
    # awards wall: same data as the GitHub profile (cv["honors"]); international first, then by year
    hs = sorted(cv.get("honors", []), key=lambda h: (h["level"] != "International", h["year"] is None, h["year"] or 0))
    rank_cls = {"1st": "r1", "2nd": "r2", "3rd": "r3", "*": "rs"}
    tiles = "".join(
        f'<li class="mt" style="--i:{i}"><div class="mt-l"><span class="medal {rank_cls[h["rank"]]}" aria-label="{html.escape(h["rank"] if h["rank"] != "*" else "Distinction")}">'
        f'{"&#9733;" if h["rank"] == "*" else html.escape(h["rank"])}</span>'
        f'<span class="lvl">{html.escape(h["level"])}</span><span class="yr">{h["year"] or "UAZ"}</span></div>'
        f'<div class="mt-r"><strong>{html.escape(h["title"])}</strong><span>{html.escape(h["event"])}</span></div></li>'
        for i, h in enumerate(hs))
    if hs:
        yrs = [h["year"] for h in hs if h["year"]]
        tiles += (f'<li class="mt sum" style="--i:{len(hs)}"><strong>{len(hs)}</strong>'
                  f'<span>awards and distinctions</span><span class="yr">{min(yrs)} to {max(yrs)}</span></li>')
    medals = f'<ul class="medals">{tiles}</ul>' if hs else ""

    def linked(text, url):
        return f'<a href="{html.escape(url)}" rel="noopener">{html.escape(text)}</a>' if url else html.escape(text)

    # recent highlights carousel (cv["news"], newest first). Only a 3-month window is shown: this month and the two
    # before it. app.js applies the same window in the browser, so old items disappear even without a rebuild.
    # The section disappears when nothing is left.
    def news_card(i, n):
        links = "".join(f'<a href="{html.escape(l["url"])}"' + ("" if l["url"].startswith("#") else ' rel="noopener"')
                        + f'>{html.escape(l["label"])}</a>' for l in n.get("links", []))
        return (f'<li class="nc" id="news-{i}" data-date="{n["date"]}" aria-roledescription="slide" aria-label="{i + 1} of {{total}}">'
                f'<div class="nc-top"><span class="ndate">{fmt_date(n["date"])}</span><span class="ntag">{html.escape(n["tag"])}</span></div>'
                f'<h3>{html.escape(n["title"])}</h3><p>{html.escape(n["text"])}</p>'
                + (f'<div class="nlinks">{links}</div>' if links else "") + "</li>")
    import datetime
    today = datetime.date.today()
    in_window = lambda ym: (today.year - int(ym[:4])) * 12 + today.month - int(ym[5:7]) <= 2
    news_list = sorted((n for n in cv.get("news", []) if in_window(n["date"])), key=lambda n: n["date"], reverse=True)
    news_items = "".join(news_card(i, n) for i, n in enumerate(news_list)).replace("{total}", str(len(news_list)))
    news = (f'<section class="news" aria-roledescription="carousel" aria-label="Recent">'
            f'<div class="news-head"><h2>Recent</h2><div class="news-nav">'
            f'<button type="button" class="nbtn" data-dir="-1" aria-label="Previous">&#8249;</button>'
            f'<button type="button" class="nbtn" data-dir="1" aria-label="Next">&#8250;</button></div></div>'
            f'<ul class="news-track" id="newsTrack" tabindex="0">{news_items}</ul>'
            f'<div class="news-dots" role="tablist">'
            + "".join(f'<button type="button" class="ndot" aria-label="Go to {i + 1}" data-i="{i}"></button>' for i in range(len(news_list)))
            + "</div></section>") if news_items else ""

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
        f'<li><strong>{html.escape(t["en"])}</strong><br><span class="note" lang="es">Original title (Spanish): {html.escape(t["title"])}</span><br>'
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
            f'<a href="cv/{k}.pdf" download class="dlsec" style="--i:{n}" aria-label="Download resume: {html.escape(lab)}">'
            f'<path d="M0 {CY} L{x0:.1f} {y0:.1f} A{FR} {FR} 0 0 1 {x1:.1f} {y1:.1f} Z" fill="url(#dlg)"/>'
            f'<text x="{tx:.1f}" y="{ty:.1f}" text-anchor="middle" dominant-baseline="middle">{tsp}</text></a>')
    dl_menu = ('<div class="dlmenu" id="dlmenu"><button class="btn dl" type="button" aria-expanded="false" aria-haspopup="true" '
               'aria-controls="dlmenu-opts">Download resume (PDF)</button>'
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
<body class="mode-short">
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

  {news}

  <section class="band" aria-label="Research interests">
    <h2>Research interests</h2>
    <ul class="chips">{interests}</ul>
  </section>

  <section id="experience">
    <div class="exp-head">
      <h2>Experience</h2>
      <div class="modebar">
        <div class="seg" role="group" aria-label="Level of detail">
          <button type="button" data-mode="short" aria-pressed="true">Resume (short)</button>
          <button type="button" data-mode="full" aria-pressed="false">Full CV (detailed)</button>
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
    {medals}
    <details class="award-notes"{"" if medals else " open"}><summary>Award details</summary><ul class="plain">{awards}</ul></details>
  </section>

  <section id="thesis">
    <h2>Thesis committees</h2>
    <p class="muted">Thesis committee member.</p>
    <ul class="plain">{theses}</ul>
  </section>

  <section id="contact" class="band">
    <h2>Contact</h2>
    <p>Open to research and engineering roles in medical imaging and healthcare AI, including remote positions. <a href="mailto:{p['email']}">{p['email']}</a> &middot; <a href="card/">Digital contact card</a></p>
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
        f'  <url><loc>{site}/</loc></url>\n  <url><loc>{site}/card/</loc></url>\n</urlset>\n', encoding="utf8")
    (DOCS / "robots.txt").write_text(f"User-agent: *\nAllow: /\n\nSitemap: {site}/sitemap.xml\n", encoding="utf8")
    (DOCS / "data.json").write_text(json.dumps({"repos": repos}, ensure_ascii=False), encoding="utf8")


# ───────────────────────── digital contact card (docs/card/) ─────────────────────────
CARD_HTML = r"""<!doctype html>
<html lang="en">
<head>
<script>try{var q=(location.search.match(/theme=(light|dark)/)||[])[1];var t=q||localStorage.getItem("theme");if(t!=="light"&&t!=="dark")t=matchMedia("(prefers-color-scheme: light)").matches?"light":"dark";document.documentElement.setAttribute("data-theme",t)}catch(e){}</script>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>%%NAME%% | Contact card</title>
<meta name="description" content="%%TAGLINE%%">
<link rel="canonical" href="%%SITE%%/card/">
<link rel="icon" href="../favicon.svg" type="image/svg+xml">
<meta name="theme-color" content="#0d1312">
<meta property="og:type" content="profile">
<meta property="og:title" content="%%NAME%%: %%TITLE%%">
<meta property="og:description" content="%%TAGLINE%%">
<meta property="og:url" content="%%SITE%%/card/">
<meta property="og:image" content="%%SITE%%/img/og.png">
<meta name="twitter:card" content="summary_large_image">
<style>
:root{--bg:#0d1312;--bg2:#13221f;--card:#15201e;--card2:#1b2a27;--ink:#eef2ee;--muted:#a3b3ad;--line:#2a3a37;--accent:#5cc9bb;--accent-ink:#0b1514;--warm:#e8a33d;
  --serif:Georgia,"Times New Roman",serif;--sans:-apple-system,"Segoe UI",Roboto,Helvetica,Arial,sans-serif}
:root[data-theme="light"]{--bg:#f4f2ec;--bg2:#e3efeb;--card:#ffffff;--card2:#f3f7f5;--ink:#1c2321;--muted:#56625e;--line:#dcdcd2;--accent:#0f6b63;--accent-ink:#ffffff;--warm:#b8741f}
*{box-sizing:border-box}
html,body{margin:0;min-height:100%}
body{background:radial-gradient(120% 70% at 50% -10%,var(--bg2),var(--bg) 60%);color:var(--ink);font:16px/1.5 var(--sans);-webkit-font-smoothing:antialiased;
  display:flex;flex-direction:column;align-items:center;padding:max(18px,env(safe-area-inset-top)) 16px max(28px,env(safe-area-inset-bottom));overflow-x:hidden}
.blob{position:fixed;width:60vmax;height:60vmax;border-radius:50%;filter:blur(70px);opacity:.22;z-index:-1;animation:float 18s ease-in-out infinite alternate}
.b1{background:var(--accent);top:-25vmax;left:-20vmax}.b2{background:var(--warm);bottom:-30vmax;right:-25vmax;animation-delay:-9s;opacity:.14}
@keyframes float{to{transform:translate(6vmax,4vmax) scale(1.1)}}
.top{width:min(100%,380px);display:flex;justify-content:space-between;align-items:center;margin-bottom:14px;font-size:.85rem;color:var(--muted)}
.top a{color:var(--muted);text-decoration:none}
.scene{width:min(100%,360px);aspect-ratio:9/13.2;perspective:1300px;animation:enter 1s cubic-bezier(.2,.9,.25,1) both}
@keyframes enter{from{opacity:0;transform:translateY(40px) rotateX(18deg) scale(.94)}}
.card{position:relative;width:100%;height:100%;transform-style:preserve-3d;transition:transform .9s cubic-bezier(.2,.8,.2,1);cursor:pointer;
  transform:rotateX(var(--rx,0deg)) rotateY(calc(var(--ry,0deg) + var(--flip,0deg)))}
.card.flipped{--flip:180deg}
.face{position:absolute;inset:0;border-radius:26px;backface-visibility:hidden;-webkit-backface-visibility:hidden;overflow:hidden;
  background:linear-gradient(160deg,var(--card2),var(--card));border:1px solid var(--line);box-shadow:0 30px 60px -28px rgba(0,0,0,.65),0 0 0 1px rgba(255,255,255,.03) inset;
  display:flex;flex-direction:column;align-items:center;text-align:center;padding:26px 24px 20px}
.back{transform:rotateY(180deg);justify-content:center;gap:14px}
.shine{position:absolute;inset:0;border-radius:inherit;pointer-events:none;mix-blend-mode:overlay;
  background:radial-gradient(circle at var(--mx,50%) var(--my,30%),rgba(255,255,255,.45),transparent 45%)}
.net{position:absolute;inset:0;width:100%;height:100%;opacity:.5;pointer-events:none}
.net line{stroke:var(--accent);stroke-opacity:.3;stroke-width:1.2;vector-effect:non-scaling-stroke}
.net circle{fill:var(--accent);animation:pulse 3.5s ease-in-out infinite}
.net .sig{stroke:var(--warm);stroke-width:2.5;vector-effect:non-scaling-stroke;stroke-opacity:1;stroke-dasharray:6 194;animation:sig 4s linear infinite}
@keyframes pulse{50%{opacity:.25}}@keyframes sig{from{stroke-dashoffset:6}to{stroke-dashoffset:-200}}
.kicker{position:relative;font-size:.68rem;font-weight:700;letter-spacing:.2em;color:var(--accent);text-transform:uppercase}
.ph{position:relative;margin:18px 0 14px;width:132px;height:132px}
.ph img{width:100%;height:100%;border-radius:50%;object-fit:cover;border:3px solid var(--accent);position:relative;z-index:1}
.ph:before{content:"";position:absolute;inset:-11px;border-radius:50%;border:2px dashed var(--accent);opacity:.55;animation:spin 30s linear infinite}
.ph:after{content:"";position:absolute;inset:-30px;border-radius:50%;background:radial-gradient(var(--accent),transparent 65%);opacity:.28;z-index:0}
@keyframes spin{to{transform:rotate(360deg)}}
h1{position:relative;font:700 1.85rem/1.08 var(--serif);margin:0;letter-spacing:-.01em}
.role{position:relative;margin:8px 0 0;font-size:.92rem;color:var(--muted)}
.stmt{position:relative;margin:14px 0 0;font:italic 1rem/1.4 var(--serif);color:var(--warm);max-width:17em}
.chips{position:relative;display:flex;flex-wrap:wrap;justify-content:center;gap:6px;margin-top:auto;padding-top:14px}
.chips span{font-size:.72rem;font-weight:600;padding:4px 10px;border-radius:999px;border:1px solid var(--line);background:color-mix(in srgb,var(--card) 70%,transparent)}
.hint{position:relative;margin-top:12px;font-size:.72rem;color:var(--muted);display:flex;align-items:center;gap:6px}
.qr{position:relative;width:76%;aspect-ratio:1;background:#fff;border-radius:20px;padding:14px;box-shadow:0 12px 30px -16px rgba(0,0,0,.6)}
.qr img{width:100%;height:100%;display:block}
.back h2{position:relative;margin:0;font:700 1.25rem/1.2 var(--serif)}
.back p{position:relative;margin:0;font-size:.85rem;color:var(--muted)}
.url{position:relative;font-weight:700;color:var(--accent);font-size:.95rem;letter-spacing:.02em}
.actions{width:min(100%,360px);margin-top:20px;display:grid;gap:10px;animation:enter 1s .15s cubic-bezier(.2,.9,.25,1) both}
.btn{display:flex;align-items:center;justify-content:center;gap:9px;min-height:50px;padding:0 14px;border-radius:15px;font:600 .95rem var(--sans);text-decoration:none;
  color:var(--ink);background:var(--card);border:1px solid var(--line);cursor:pointer;transition:transform .15s,border-color .2s,background .2s}
.btn:active{transform:scale(.97)}.btn:hover{border-color:var(--accent)}
.btn svg{width:19px;height:19px;flex:none}
.primary{background:var(--accent);color:var(--accent-ink);border-color:var(--accent);font-size:1.02rem;min-height:56px;box-shadow:0 14px 30px -14px var(--accent)}
.grid{display:grid;grid-template-columns:1fr 1fr;gap:10px}
.cv{display:flex;flex-wrap:wrap;align-items:center;justify-content:center;gap:6px 14px;margin-top:4px;font-size:.85rem;color:var(--muted)}
.cv a{color:var(--accent);font-weight:600;text-decoration:none}
.toast{position:fixed;left:50%;bottom:28px;transform:translate(-50%,30px);opacity:0;background:var(--ink);color:var(--bg);padding:10px 16px;border-radius:12px;font-size:.88rem;transition:.3s}
.toast.on{opacity:1;transform:translate(-50%,0)}
a:focus-visible,button:focus-visible,.card:focus-visible{outline:2px solid var(--accent);outline-offset:3px}
@media (prefers-reduced-motion:reduce){*{animation:none!important;transition:none!important}}
</style>
</head>
<body>
<div class="blob b1"></div><div class="blob b2"></div>
<div class="top"><a href="../">&larr; edeavilalab.com</a><span>Contact card</span></div>

<div class="scene">
  <div class="card" id="card" tabindex="0" role="button" aria-label="Contact card. Tap to flip and show the QR code.">
    <div class="face front">
      %%NET%%
      <div class="kicker">%%TITLE%% · Ph.D. candidate</div>
      <div class="ph"><img src="../%%PHOTO%%" alt="%%PHOTO_ALT%%"></div>
      <h1>%%NAME_HTML%%</h1>
      <p class="role">%%TAGLINE%%</p>
      <p class="stmt">%%STATEMENT%%</p>
      <div class="chips">%%CHIPS%%</div>
      <div class="hint"><svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M21 12a9 9 0 1 1-3-6.7L21 8M21 3v5h-5"/></svg>Tap the card to show the QR</div>
      <div class="shine"></div>
    </div>
    <div class="face back">
      %%NET%%
      <div class="qr"><img src="qr.svg" alt="QR code that opens %%SITE%%/card/"></div>
      <h2>%%NAME%%</h2>
      <p>Scan to open this card on your phone</p>
      <div class="url">%%HOST%%/card</div>
      <div class="shine"></div>
    </div>
  </div>
</div>

<div class="actions">
  <a class="btn primary" href="%%VCF%%" download><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M19 8v6M22 11h-6"/></svg>Save contact</a>
  <div class="grid">
    <a class="btn" href="mailto:%%EMAIL%%"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="2" y="4" width="20" height="16" rx="3"/><path d="m3 6 9 7 9-7"/></svg>Email</a>
    <a class="btn" href="%%LINKEDIN%%" rel="noopener"><svg viewBox="0 0 24 24" fill="currentColor"><path d="M4 3a2 2 0 1 1 0 4 2 2 0 0 1 0-4zM2.5 9h3v12h-3zM9 9h2.9v1.7c.5-.9 1.7-2 3.6-2 3.8 0 4.5 2.4 4.5 5.6V21h-3v-5.9c0-1.4 0-3.2-2-3.2s-2.3 1.5-2.3 3.1V21H9z"/></svg>LinkedIn</a>
    <a class="btn" href="%%GITHUB%%" rel="noopener"><svg viewBox="0 0 24 24" fill="currentColor"><path d="M12 2a10 10 0 0 0-3.2 19.5c.5.1.7-.2.7-.5v-1.7c-2.8.6-3.4-1.3-3.4-1.3-.5-1.2-1.1-1.5-1.1-1.5-.9-.6.1-.6.1-.6 1 .1 1.5 1 1.5 1 .9 1.5 2.4 1.1 2.9.8.1-.6.4-1.1.6-1.3-2.2-.3-4.6-1.1-4.6-5a3.9 3.9 0 0 1 1-2.7 3.6 3.6 0 0 1 .1-2.7s.8-.3 2.8 1a9.5 9.5 0 0 1 5 0c1.9-1.3 2.8-1 2.8-1 .5 1.4.2 2.4.1 2.7a3.9 3.9 0 0 1 1 2.7c0 3.9-2.3 4.7-4.6 5 .4.3.7.9.7 1.9V21c0 .3.2.6.7.5A10 10 0 0 0 12 2z"/></svg>GitHub</a>
    <a class="btn" href="%%SCHOLAR%%" rel="noopener"><svg viewBox="0 0 24 24" fill="currentColor"><path d="M12 3 1 9l11 6 9-4.9V17h2V9zM5 13.2V17c0 1.7 3.1 3 7 3s7-1.3 7-3v-3.8l-7 3.8z"/></svg>Scholar</a>
    <a class="btn" href="../" ><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"/><path d="M2 12h20M12 2a15 15 0 0 1 0 20M12 2a15 15 0 0 0 0 20"/></svg>Website</a>
    <button class="btn" type="button" id="share"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="18" cy="5" r="3"/><circle cx="6" cy="12" r="3"/><circle cx="18" cy="19" r="3"/><path d="m8.6 13.5 6.8 4M15.4 6.5l-6.8 4"/></svg>Share</button>
  </div>
  <div class="cv">Resume: %%CVS%%</div>
</div>
<div class="toast" id="toast">Link copied</div>

<script>
(function(){
  var card=document.getElementById("card"),reduce=matchMedia("(prefers-reduced-motion: reduce)").matches;
  if(location.hash==="#qr")card.classList.add("flipped");
  function flip(){card.classList.toggle("flipped");askMotion()}
  card.addEventListener("click",flip);
  card.addEventListener("keydown",function(e){if(e.key==="Enter"||e.key===" "){e.preventDefault();flip()}});
  function tilt(x,y){ // x,y in -1..1
    card.style.setProperty("--ry",(x*12).toFixed(2)+"deg");card.style.setProperty("--rx",(-y*10).toFixed(2)+"deg");
    card.querySelectorAll(".shine").forEach(function(s){s.style.setProperty("--mx",(50+x*40)+"%");s.style.setProperty("--my",(35+y*40)+"%")});
  }
  if(!reduce){
    card.addEventListener("pointermove",function(e){if(e.pointerType!=="mouse")return;var r=card.getBoundingClientRect();tilt((e.clientX-r.left)/r.width*2-1,(e.clientY-r.top)/r.height*2-1)});
    card.addEventListener("pointerleave",function(){tilt(0,0)});
    var t0=null;
    function onOri(e){if(e.gamma==null)return;if(t0===null)t0=e.beta;var x=Math.max(-1,Math.min(1,e.gamma/30)),y=Math.max(-1,Math.min(1,(e.beta-t0)/30));tilt(x,y)}
    var asked=false;
    window.askMotion=function(){
      if(asked)return;asked=true;
      if(window.DeviceOrientationEvent&&typeof DeviceOrientationEvent.requestPermission==="function"){
        DeviceOrientationEvent.requestPermission().then(function(s){if(s==="granted")addEventListener("deviceorientation",onOri)}).catch(function(){});
      }
    };
    if(window.DeviceOrientationEvent&&typeof DeviceOrientationEvent.requestPermission!=="function")addEventListener("deviceorientation",onOri);
  }
  function askMotion(){if(window.askMotion)window.askMotion()}
  var toast=document.getElementById("toast");
  document.getElementById("share").addEventListener("click",function(){
    var data={title:"%%NAME_JS%%",text:"%%TITLE_JS%%",url:"%%SITE%%/card/"};
    if(navigator.share){navigator.share(data).catch(function(){})}
    else if(navigator.clipboard){navigator.clipboard.writeText(data.url).then(function(){toast.classList.add("on");setTimeout(function(){toast.classList.remove("on")},1800)})}
  });
})();
</script>
</body>
</html>
"""


def card_net_svg(seed=7):
    """Small animated node network for the card faces (same visual language as the profile banner)."""
    import random
    rnd = random.Random(seed)
    pts = [(rnd.uniform(3, 97), rnd.uniform(3, 97)) for _ in range(60)]
    pts = [(x, y) for x, y in pts if not (14 < x < 86 and 8 < y < 92)]
    lines, sig = "", ""
    for i, a in enumerate(pts):
        near = sorted(((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2, j) for j, b in enumerate(pts) if j != i)[:2]
        for d2, j in near:
            if d2 > 900:
                continue
            b = pts[j]
            lines += f'<line x1="{a[0]:.1f}" y1="{a[1]:.1f}" x2="{b[0]:.1f}" y2="{b[1]:.1f}"/>'
            if (i + j) % 3 == 0:
                sig += (f'<line class="sig" pathLength="200" x1="{a[0]:.1f}" y1="{a[1]:.1f}" x2="{b[0]:.1f}" y2="{b[1]:.1f}" '
                        f'style="animation-delay:-{rnd.uniform(0, 4):.1f}s"/>')
    dots = "".join(f'<circle cx="{x:.1f}" cy="{y:.1f}" r=".7" style="animation-delay:-{rnd.uniform(0, 3):.1f}s"/>' for x, y in pts)
    return f'<svg class="net" viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">{lines}{sig}{dots}</svg>'


def vcard(cv):
    """vCard 3.0 (CRLF, folded lines). Contact is by e-mail only: no phone number, by design."""
    p = cv["profile"]
    first, last = "Eduardo", p["name"].replace("Eduardo ", "", 1)
    lines = ["BEGIN:VCARD", "VERSION:3.0", f"N:{last};{first};;;", f"FN:{p['name']}", f"TITLE:{p['title']}",
             f"EMAIL;TYPE=INTERNET,PREF:{p['email']}", f"URL:{p['site']}",
             f"item1.URL:{p['links']['linkedin']}", "item1.X-ABLabel:LinkedIn",
             f"item2.URL:{p['links']['github']}", "item2.X-ABLabel:GitHub",
             f"item3.URL:{p['links']['scholar']}", "item3.X-ABLabel:Google Scholar",
             "NOTE:" + (p["tagline"] + " " + p.get("statement", "")).replace(",", "\\,").replace(";", "\\;")]
    try:
        import base64
        import io
        from PIL import Image
        im = Image.open(DOCS / p["photo"]).convert("RGB").crop((130, 0, 690, 560)).resize((300, 300))
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=82)
        lines.append("PHOTO;ENCODING=b;TYPE=JPEG:" + base64.b64encode(buf.getvalue()).decode())
    except ImportError:
        return None  # keep the committed file (it has the photo)
    lines.append("END:VCARD")
    out = []
    for ln in lines:
        while len(ln.encode("utf8")) > 75:
            out.append(ln[:74])
            ln = " " + ln[74:]
        out.append(ln)
    return "\r\n".join(out) + "\r\n"


def qr_assets(url, folder):
    """QR as SVG (shown on the card back) and a 1200 px PNG for printing. Needs the `qrcode` package; skipped otherwise."""
    try:
        import qrcode
    except ImportError:
        return False
    q = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, border=4)
    q.add_data(url)
    q.make(fit=True)
    m = q.get_matrix()
    n = len(m)
    d = "".join(f"M{x},{y}h1v1h-1z" for y, row in enumerate(m) for x, v in enumerate(row) if v)
    (folder / "qr.svg").write_text(
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {n} {n}" shape-rendering="crispEdges">'
        f'<rect width="{n}" height="{n}" fill="#fff"/><path d="{d}" fill="#0d1312"/></svg>\n', encoding="utf8")
    try:
        img = q.make_image(fill_color="#0d1312", back_color="white")
        img = img.resize((1200, 1200)) if hasattr(img, "resize") else img
        img.save(folder / "qr.png")
    except Exception:
        pass
    return True


def render_card(cv):
    p = cv["profile"]
    site = p["site"].rstrip("/")
    folder = DOCS / "card"
    folder.mkdir(parents=True, exist_ok=True)
    vcf_name = "eduardo-de-avila-armenta.vcf"
    v = vcard(cv)
    if v:
        (folder / vcf_name).write_bytes(v.encode("utf8"))
    qr_assets(site + "/card/", folder)
    name_parts = p["name"].split(" ")
    name_html = html.escape(" ".join(name_parts[:2])) + "<br>" + html.escape(" ".join(name_parts[2:]))
    chips = "".join(f"<span>{html.escape(c)}</span>" for c in ("Medical imaging", "Multi-agent AI", "Research to production"))
    cvs = " &middot; ".join(f'<a href="../cv/{k}.pdf">{html.escape(lbl)}</a>'
                            for k, lbl in (("imaging", "Imaging"), ("genai", "GenAI & agents"), ("datasci", "Data science")))
    js = lambda s: s.replace("\\", "\\\\").replace('"', '\\"')
    rep = {
        "%%NAME_HTML%%": name_html, "%%NAME_JS%%": js(p["name"]), "%%TITLE_JS%%": js(p["title"]),
        "%%NAME%%": html.escape(p["name"]), "%%TITLE%%": html.escape(p["title"]), "%%TAGLINE%%": html.escape(p["tagline"]),
        "%%STATEMENT%%": html.escape(p.get("statement", "")), "%%SITE%%": site, "%%HOST%%": site.split("//")[-1],
        "%%PHOTO%%": p["photo"], "%%PHOTO_ALT%%": html.escape(p.get("photo_alt", "")), "%%EMAIL%%": p["email"],
        "%%LINKEDIN%%": p["links"]["linkedin"], "%%GITHUB%%": p["links"]["github"], "%%SCHOLAR%%": p["links"]["scholar"],
        "%%VCF%%": vcf_name, "%%CHIPS%%": chips, "%%CVS%%": cvs, "%%NET%%": card_net_svg(),
    }
    page = CARD_HTML
    for k, val in rep.items():
        page = page.replace(k, val)
    assert "%%" not in page
    (folder / "index.html").write_text(page, encoding="utf8")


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
    render_card(cv)
    print("site written to", DOCS / "index.html")


if __name__ == "__main__":
    main()
