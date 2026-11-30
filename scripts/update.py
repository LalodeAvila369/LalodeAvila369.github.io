#!/usr/bin/env python3
"""Weekly refresh. Standard library only.

Writes (never edits cv.json, so nothing unreviewed reaches your CV):
  data/repos.json                 public GitHub repos snapshot (site fallback)
  data/arxiv_titles.json          real titles for arXiv ids already in cv.json
  data/pending_publications.json  works found on OpenAlex / arXiv that are not in cv.json yet

Review pending_publications.json in the pull request, copy what is really yours into
data/cv.json, and delete the rest.

Optional: set CONTACT_EMAIL in the environment (or a GitHub Actions variable) to be
identified politely to the OpenAlex API. It is never stored in this repository.
"""
import json
import os
import re
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"
_contact = os.environ.get("CONTACT_EMAIL", "").strip()
UA = {"User-Agent": "cv-site-updater" + (f" (mailto:{_contact})" if _contact else "")}


def get(url, accept=None):
    req = urllib.request.Request(url, headers={**UA, **({"Accept": accept} if accept else {})})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read()


def jget(url):
    return json.loads(get(url, "application/json"))


def norm(s):
    return re.sub(r"[^a-z0-9]+", " ", (s or "").lower()).strip()


def known_keys(cv):
    dois, arx, titles = set(), set(), set()
    for p in cv["publications"]:
        if p.get("doi"):
            dois.add(p["doi"].lower())
        if p.get("arxiv"):
            arx.add(p["arxiv"])
        titles.add(norm(p["title"]))
    return dois, arx, titles


def refresh_repos(cfg):
    out = []
    url = f"https://api.github.com/users/{cfg['github_user']}/repos?per_page=100&sort=pushed"
    for r in jget(url):
        out.append({k: r.get(k) for k in ("name", "html_url", "description", "language", "pushed_at", "fork", "archived")})
    (DATA / "repos.json").write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf8")
    print(f"repos: {len(out)}")


def arxiv_entries(query=None, ids=None):
    base = "http://export.arxiv.org/api/query?"
    if ids:
        url = base + urllib.parse.urlencode({"id_list": ",".join(ids), "max_results": len(ids)})
    else:
        url = base + urllib.parse.urlencode({"search_query": f'au:"{query}"', "max_results": 50,
                                             "sortBy": "submittedDate", "sortOrder": "descending"})
    ns = {"a": "http://www.w3.org/2005/Atom"}
    root = ET.fromstring(get(url))
    for e in root.findall("a:entry", ns):
        aid = e.find("a:id", ns).text.rsplit("/abs/", 1)[-1]
        aid = re.sub(r"v\d+$", "", aid)
        title = " ".join(e.find("a:title", ns).text.split())
        authors = [a.find("a:name", ns).text for a in e.findall("a:author", ns)]
        year = int(e.find("a:published", ns).text[:4])
        yield {"arxiv": aid, "title": title, "authors": ", ".join(authors), "year": year}


def openalex_works(cfg):
    base = "https://api.openalex.org"
    aid = cfg.get("openalex_author_id")
    if not aid and cfg.get("orcid"):
        aid = jget(f"{base}/authors/orcid:{cfg['orcid']}")["id"]
    if not aid:
        for q in cfg["author_name_queries"]:
            res = jget(f"{base}/authors?search={urllib.parse.quote(q)}&per-page=3")["results"]
            if res:
                aid = res[0]["id"]
                print("OpenAlex author guess (pin it with openalex_author_id or orcid in config.json):", aid, res[0]["display_name"])
                break
    if not aid:
        return
    short = aid.rsplit("/", 1)[-1]
    page = jget(f"{base}/works?filter=author.id:{short}&per-page=100&sort=publication_date:desc")
    for w in page["results"]:
        doi = (w.get("doi") or "").replace("https://doi.org/", "")
        names = [a["author"]["display_name"] for a in w.get("authorships", [])]
        yield {"doi": doi, "title": w.get("title") or "", "authors": ", ".join(names[:8]) + (", et al." if len(names) > 8 else ""),
               "year": w.get("publication_year"), "venue": ((w.get("primary_location") or {}).get("source") or {}).get("display_name") or ""}


def main():
    cfg = json.loads((DATA / "config.json").read_text(encoding="utf8"))
    cv = json.loads((DATA / "cv.json").read_text(encoding="utf8"))
    dois, arx, titles = known_keys(cv)
    pending = []

    try:
        refresh_repos(cfg)
    except Exception as e:  # keep going: one source failing should not stop the rest
        print("repos failed:", e)

    try:
        ids = sorted(arx)
        if ids:
            (DATA / "arxiv_titles.json").write_text(
                json.dumps({e["arxiv"]: e["title"] for e in arxiv_entries(ids=ids)}, indent=1, ensure_ascii=False), encoding="utf8")
        time.sleep(3)  # be polite to the arXiv API
        for e in arxiv_entries(query=cfg["arxiv_author_query"]):
            if e["arxiv"] not in arx and norm(e["title"]) not in titles:
                pending.append({**e, "venue": "arXiv preprint", "source": "arxiv"})
    except Exception as e:
        print("arxiv failed:", e)

    try:
        for w in openalex_works(cfg):
            if (w["doi"] and w["doi"].lower() in dois) or norm(w["title"]) in titles:
                continue
            pending.append({**w, "source": "openalex"})
    except Exception as e:
        print("openalex failed:", e)

    seen, uniq = set(), []
    for p in pending:
        k = norm(p["title"])
        if k and k not in seen:
            seen.add(k)
            uniq.append(p)
    (DATA / "pending_publications.json").write_text(json.dumps(uniq, indent=1, ensure_ascii=False), encoding="utf8")
    print(f"pending publications to review: {len(uniq)}")


if __name__ == "__main__":
    main()
