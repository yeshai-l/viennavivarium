# Vienna Vivarium in English: guide for Claude Code (Ship Studio)

This repo is the **source** for https://viennavivarium.com, an English-language orientation platform for the corpus of the Biologische Versuchsanstalt (the Vienna "Vivarium"): 175 papers (1904–1930), full English translations with figures, the German originals, and per-paper assessments. Original author: Eran Horowitz (repo forked from `eran11234/viennavivarium`). Client: QED Science. Launch: **Wed Dec 16, 2026, 9:00 Israel time**.

The site is **generated**. Python scripts turn the source data into static HTML in `vivarium_site/`. Never edit `vivarium_site/` by hand: it is rebuilt on every build and is not committed.

---

## 1. Content integrity: the most important rule

This is scientific and historical content. **Do not modify, reword, shorten, summarise, translate, "fix" or re-format any existing content.** That covers typos, OCR oddities, British spellings, odd punctuation and garbled tables too. They are part of the record or are someone else's call.

Protected (never edit without explicit written approval from the user, quoting the exact change):
- `translations_full/` (translation Markdown + `figures/`)
- `articles/` (German source PDFs)
- `legacy_data/` (assessments, citations, tour, methodology, authors… all `.json`/`.csv`), **except** URL/contact lines in `legacy_data/bundle_readme_*.txt`
- `BVA Corpus Analysis.xlsx`
- Any existing on-page prose inside `gen_site.py` (intros, About text, disclaimers, How-to-cite, method notes)

You **may** change, in `gen_site.py`:
- CSS, layout, responsive behaviour, HTML structure, JS behaviour
- Config constants (URLs, form endpoint, contact email) and links
- **New** copy, only when it is supplied verbatim by the user/client (e.g. the QED lines from the approved mockup). Never invent or paraphrase copy. If wording is missing, leave a clearly marked `[TODO: client wording]` and tell the user.

If a requested change would alter existing text, **stop and ask**. When in doubt, ask.

The **content guard** (`tools/content_guard.py`) runs in CI on every push and fails the build (no deploy) if:
- any protected source file changes, is added or is removed (SHA-256 manifest `tools/content_guard/sources.sha256`), or
- the visible text of any built page, or the data the JS pages render from, changes (`tools/content_guard/pages.sha256`, hashed from a light build).

On failure CI prints the text changes since the previous push. A change in existing prose is a bug unless the user approved it.

Run it locally before every commit that touches `gen_site.py` or `build_site.py`:
```bash
python3 tools/content_guard.py check              # ~45 s: clean light build, then compare
python3 tools/content_guard.py diff-ref origin/staging   # what text changed vs a branch or commit
```
**Approving a change** (only with the user's written approval, quoting the change): run `python3 tools/content_guard.py approve` and commit the two manifests **in the same commit** as the change, saying in the message who approved what. Changes that alter no text (CSS, layout, JS behaviour) pass without approval. Never run `approve` just to make a failing check pass.

---

## 2. How the build works

| Step | Script | Output |
|---|---|---|
| 1 | `build_site.py` | Cleans and joins data → `vivarium_site/data/*.json` |
| 2 | `make_pdfs.py` | English PDF per translation (pandoc + WeasyPrint) → `vivarium_site/pdf/` (~4 min, optional locally) |
| 3 | `gen_site.py` | All HTML/CSS/JS, copies figures and PDFs, writes `downloads/` datasets |
| 4 | `make_bundles.py` | Two zips in `dist/` for the GitHub Release (CI only) |

`gen_site.py` holds **all templates, CSS and JS**. Key places:
- Config block near the top (~lines 150–195): `SITE_URL`, `REPO_URL`, `FORM_ENDPOINT`, `CONTACT_EMAIL`, `REL_TAG`, `REL_BASE`, `REPO_ZIP`, `DL_TARGETS`. `REPO_BLOB` is further down. `make_pdfs.py` and `make_bundles.py` each have their own copy of the site URL. Keep them in sync.
- Big downloads link to `dl/<file>.zip` on our own domain. `gen_site.py` writes `vivarium_site/_redirects`, which forwards them to the targets in `DL_TARGETS` (currently the GitHub Release `latest` and the repo archive). To move the files, change `DL_TARGETS` only.
- Header/nav template (~line 240): the QED button lives here.
- Redirect pages are generated from `legacy_data/redirects.json`.

Search for a string with grep rather than trusting line numbers. They drift.

### Local preview
```bash
pip install openpyxl pillow weasyprint==70.0     # weasyprint only for make_pdfs.py
python3 tools/content_guard.py check             # also downloads the pinned pandoc and makes a light build
python3 -m http.server -d vivarium_site 8000
```
Then open http://localhost:8000. **pandoc is pinned to 3.7.0.2** (CI and the guard). Other versions render the translations differently (math, roman-numeral dates, quotes), so a `brew install pandoc` build is not what production shows. To build by hand with the pinned one: `PATH=~/.cache/vivarium-pandoc/3.7.0.2:$PATH python3 build_site.py && python3 gen_site.py`. To change the version, change it in both `tools/content_guard.py` and `.github/workflows/deploy.yml`; that changes rendering, so the guard will fail and the diff needs the user's approval. The light build copies only 7 German PDFs; `FULL_PDFS=1 python3 gen_site.py` copies all 175. English PDF buttons appear only for PDFs that `make_pdfs.py` built.

---

## 3. Deploy flow

```
branch push ─► GitHub Actions ─► build ─► content guard ─► wrangler pages deploy ─► Cloudflare Pages
```
- `main` → production, https://viennavivarium.com
- any other branch → preview URL `https://<branch>.viennavivarium.pages.dev`. `staging` is the client review branch.
- `main` also rebuilds the download zips and replaces the assets on the GitHub Release `latest`. Public links go through `/dl/...` redirects (the `_redirects` file), so the files can move without changing links on the site.
- Cloudflare Pages serves pages without `.html` (`/catalog.html` redirects to `/catalog`). The site's own links keep `.html` and work.
- `main` is protected (GitHub ruleset "Protect main (production)", Dec 7): changes only through a pull request, after the `build` check (which includes the content guard) has passed; no force-push, no deletion. A collaborator's pull request needs Yeshai's approval; Yeshai (repo admin) may merge his own pull requests without a review, but also only as a pull request. To publish: `gh pr create --base main --head staging`, wait for `build`, then merge with a merge commit (`gh pr merge --merge`).
- Collaborators (Eran Horowitz as editor, when added) work on their own branches (`eran/<topic>`) and open pull requests into `staging`; they don't push to `staging` or `main` directly. A pull request that changes protected content fails the guard until the change is approved (section 1): the reviewer reads the guard's text diff, and only then are the manifests approved and committed on that branch.
- **Link check** of a deployed copy: `python3 tools/link_check.py [URL] [--internal-only]` (default URL is staging). Internal links, `#anchors`, `/dl/` redirects, external links (DOIs at doi.org only), and whether viennavivarium.com links serve this site yet. Exits 1 only on internal problems. Full run ~12 min, `--internal-only` ~45 s. Not in CI. Run it after deploys that change links, and in launch week.

Hosting: Cloudflare Pages free tier. Limits are 20,000 files and 25 MiB per file; we're at ~2,000 files with a 16.5 MB max. A new file larger than 25 MiB will fail the deploy, so it belongs in the Release instead.

---

## 4. Secrets and security (public repo)

- The repo is **public**. Never commit tokens, `.env`, API keys, or anything private.
- Secrets live only in GitHub Actions secrets: `CLOUDFLARE_API_TOKEN` (Pages Edit scope only) and `CLOUDFLARE_ACCOUNT_ID`.
- The Mixpanel project token and Formspree endpoint are client-side by nature, so they're fine in code.
- Don't commit `vivarium_site/`, `dist/`, zips, or drafts. `.gitignore` is a whitelist, so new top-level files must be added to it deliberately.

---

## 5. QED placement and tracking

QED moved out of being a header brand link and into contextual placements (approved mockup, Dec 1):
1. **Header button** labelled "Review a paper with QED" (next to "Get involved"), Yeshai's wording, Dec 7. The mockup said "Review a recent paper ↗"; it was "Review a paper ↗" Dec 2–7.
2. **Discover page**: a QED card beside the intro, plus one line inside each "Open question" box.
3. **Paper pages**: one line at the end of "Where this paper stands today".
4. **Home**: one line under the stats row.
5. **About**: a "QED Science" section: the company description supplied by Yeshai (Dec 7, linking qedscience.com), then the "review a recent paper" line. The mockup's relationship sentence and its placeholder were removed (Dec 7).

Every link to QED carries one tag (changed Dec 7 from a full UTM set, Yeshai's decision):
```
?utm_campaign=BVA2026
```
Build every QED link with `qed_link(placement, text)` in `gen_site.py` (pass `url=` for a different QED address). The placement goes in a `data-qed` attribute for the click tracker, not in the URL. `<placement>` is one of: `header`, `discover_card`, `open_question`, `paper_page`, `home_stats`, `about`.

Mixpanel runs **cookieless**: `persistence` disabled, no cookies, `ip: false`. It sends one `qed_link_click` event with `placement` and `page` when a QED link is clicked. Don't add identifying properties, and don't switch to cookie-based tracking without a consent banner. That's a client decision.

---

## 6. Mobile QA checklist

The CSS has breakpoints at 1260 (header switches to two rows, nav on its own scrolling line), 860, 760, 680 and 600 px. The header container is 1240 px wide, the page body 1080 px. The one-row header needs ~1,215 px (Dec 7, after the longer QED label); if you add nav items or lengthen a header label, re-check it at 1261 px and with a 17 px (Windows) scrollbar. Check each page type at **375, 390, 768 and 1024 px**: Home, Tour, Catalog, Translations, Discover, Authors, Analytics, Downloads, About, Get involved, one paper page, one dossier, the German reader (single and side-by-side).

Watch for:
- Nav: 9 items + 2 buttons. It needs a menu toggle on phones.
- Catalog table: 8 columns × 175 rows. Use horizontal scroll in a box, or a stacked card view.
- Side-by-side reader: stack on narrow screens.
- Wide OCR tables and plates on paper pages: put them in scroll boxes, never shrink the text.
- Touch targets at least 44 px, no horizontal page scroll, readable 16 px body.

Fixes are **CSS/structure only**. Never cut or hide content to make it fit.

---

## 7. Other things to know

- Forms: "Get involved" posts to Formspree via JS (`FORM_ENDPOINT`). The destination inbox is a client decision.
- Privacy notice (`privacy.html`, `PRIVACY_HTML` in `gen_site.py`): generated Dec 7 at the team's request (Eran Horowitz as data controller, no fixed retention period); the team may edit it later. Keep it true: update it when the form, its recipient, the contact email, tracking or hosting change.
- Rights: hosting the German PDFs and translations is subject to the client's rights confirmation. Don't add or remove PDFs.
- See `DEPLOYMENT_PLAN.md` for the full plan, timeline and open questions.
