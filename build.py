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
        only = b.get("profile_only")
        if only is not None and profile_key not in only:
            continue
        score = sum(len(tags) - tags.index(t) for t in b.get("tags", []) if t in tags)
        specific = 1 if only is not None else 0
        scored.append((-score, -specific, i, b))
    scored.sort(key=lambda x: x[:3])
    chosen = scored[:limit]
    chosen.sort(key=lambda x: x[2])  # keep original reading order
    return [c[3]["text"] for c in chosen]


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
        exp_html.append(f"""
        <article class="job">
          <div class="job-head">
            <h3>{html.escape(e['role'])}</h3>
            <span class="dates">{fmt_date(e['start'])} &ndash; {fmt_date(e['end'])}</span>
          </div>
          <p class="org">{html.escape(e['org'])} <span class="loc">&middot; {html.escape(e['location'])}</span></p>
          <ul>{lis}</ul>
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
        pub_html.append(f'<h3 class="year">{y}</h3><ul class="pubs">{"".join(items)}</ul>')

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
    cv_buttons = "".join(
        f'<a class="btn ghost" href="cv/{k}.pdf">CV &middot; {html.escape(cv["profiles"][k]["label"])}</a>' for k in pdfs)

    page = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(p['name'])}</title>
<meta name="description" content="{html.escape(p['tagline'])}">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600&family=Source+Serif+4:opsz,wght@8..60,500;8..60,600&display=swap" rel="stylesheet">
<link rel="stylesheet" href="style.css">
</head>
<body>
<header class="nav"><div class="wrap nav-in">
  <a class="brand" href="#top">{html.escape(p['short_name'])}</a>
  <nav><a href="#experience">Experience</a><a href="#publications">Publications</a><a href="#projects">Projects</a><a href="#education">Education</a><a href="#contact">Contact</a></nav>
</div></header>

<main id="top" class="wrap">
  <section class="hero">
    <p class="kicker">{html.escape(p['title'])} &middot; Ph.D. candidate</p>
    <h1>{html.escape(p['name'])}</h1>
    <p class="lead">{html.escape(p['tagline'])}</p>
    <div class="actions">
      <a class="btn" href="{p['links']['scholar']}" rel="noopener">Google Scholar</a>
      <a class="btn ghost" href="{p['links']['github']}" rel="noopener">GitHub</a>
      <a class="btn ghost" href="{p['links']['linkedin']}" rel="noopener">LinkedIn</a>
      <a class="btn ghost" href="mailto:{p['email']}">Email</a>
    </div>
    <div class="actions cvs">{cv_buttons}</div>
  </section>

  <section class="band" aria-label="Research interests">
    <h2>Research interests</h2>
    <ul class="chips">{interests}</ul>
  </section>

  <section id="experience">
    <h2>Experience</h2>
    <div class="timeline">{''.join(exp_html)}</div>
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

  <section id="contact" class="band">
    <h2>Contact</h2>
    <p>Open to research and engineering roles in medical imaging and healthcare AI, including remote positions. <a href="mailto:{p['email']}">{p['email']}</a></p>
  </section>
</main>

<footer class="wrap foot"><span>&copy; <span id="yr"></span> {html.escape(p['name'])}</span><span class="muted">Built from <code>data/cv.json</code></span></footer>
<script src="app.js"></script>
</body>
</html>
"""
    (DOCS / "index.html").write_text(page, encoding="utf8")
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
        print(f"{key}: {pages} page(s)")
        shutil.copy(pdf, DOCS / "cv" / f"{key}.pdf")
        pdfs[key] = DOCS / "cv" / f"{key}.pdf"
    render_site(cv, pdfs)
    print("site written to", DOCS / "index.html")


if __name__ == "__main__":
    main()
