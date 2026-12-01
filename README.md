# Personal site + CV from data

Everything comes from one file: `data/cv.json`.

```
data/cv.json   -> docs/index.html        (your website)
               -> docs/cv/*.pdf          (3 tailored one-page resumes: imaging, genai, datasci)
scripts/update.py (weekly) -> pending_publications.json, repos.json, arxiv_titles.json
```

## First-time setup (about 10 minutes)

1. Use the **public** repository `https://github.com/LalodeAvila369/LalodeAvila369.github.io` (site: `https://edeavilalab.com`; the old `https://lalodeavila369.github.io` address redirects to it). The domain is set in `docs/CNAME`; its DNS lives at GoDaddy (see "Custom domain" below).
2. Push the contents of this folder to its `main` branch (keep the `.github` folder).
3. In the repository: **Settings > Pages > Build and deployment > Source: GitHub Actions**.
4. Open the **Actions** tab, choose "Build and deploy site", click **Run workflow**. In a few minutes the site is live, with the PDFs.
5. Optional: in **Settings > Secrets and variables > Actions > Variables** add `CONTACT_EMAIL` so the OpenAlex API can identify you. It is not stored in the repo.

## Custom domain (edeavilalab.com, bought at GoDaddy)

DNS records at GoDaddy (DNS > Manage records):

| Type | Name | Value |
|---|---|---|
| A | @ | 185.199.108.153 |
| A | @ | 185.199.109.153 |
| A | @ | 185.199.110.153 |
| A | @ | 185.199.111.153 |
| CNAME | www | lalodeavila369.github.io |

Delete GoDaddy's default "parked" `A` record and any forwarding for `@` first. Then in the repo: **Settings > Pages > Custom domain**, enter `edeavilalab.com`, and tick **Enforce HTTPS** once it appears.

## How updates work

- **You edit `data/cv.json`** (a new job, a new paper, a new skill) and push. The site and the PDFs rebuild automatically.
- **Every Monday** the "Weekly refresh" workflow looks for new works on OpenAlex and arXiv and refreshes your public repos. It opens a **pull request**; it never edits your CV by itself. Copy what is really yours from `data/pending_publications.json` into `cv.json`, merge, and the site updates.
- **Repositories** on the page are read live from GitHub in the visitor's browser (the weekly snapshot is only a fallback).
- **Google Scholar** has no API. Its link is on the page; OpenAlex and arXiv cover new papers.

## Run it on your computer

```
python3 build.py            # needs pdflatex and pdfinfo for the PDFs
python3 build.py --no-pdf   # site only
python3 scripts/update.py   # refresh data (needs internet)
```

## Things to check once

- **Dates that differ between sources:** Adamson Lab ends Dec 2024 here (LinkedIn says Aug 2024); PhD starts Jan 2025 (LinkedIn education says Feb 2025); B.Eng. ends Dec 2021 (LinkedIn says Aug 2022). Fix whichever is wrong, in `cv.json` and on LinkedIn.
- **arXiv titles:** the two 2026 arXiv entries have descriptive placeholder titles. The weekly refresh replaces them with the real titles; you can also type them in `cv.json`.
- **Privacy:** the only contact on the website and in the PDF resumes is your Gmail address. No phone number is stored in the repo.
- Only public information goes on the site: nothing from Freight Technologies that is not already in your papers or CV, and no patient data.

## Adding a resume profile

Add a block under `profiles` in `cv.json` (headline, summary, `bullet_tags`, `max_bullets`, `skill_groups`). Each bullet in `experience` has `tags`; the builder picks the best-matching bullets for each profile and keeps the PDF to one page (check the page count printed by `build.py`).
