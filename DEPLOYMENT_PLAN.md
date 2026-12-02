# Vienna Vivarium in English: takeover, hosting and deployment plan

## Status (Dec 2, 2026), read this first
| Step | State |
|---|---|
| 1. Ownership | Done. Repo `yeshai-l/viennavivarium` (public), Eran's history kept, baseline tag `baseline-eran-4c0646d`. |
| 2. Content guard | **Not built yet.** Interim check used: visible-text comparison of all 362 pages, staging vs production (only QED lines added). |
| 3. Addresses | Done on `staging`: SITE_URL → viennavivarium.com, repo links → ours, big downloads via `dl/*` + `_redirects`. Form: stays on Eran's Formspree (`xyeyjrpd`) until at least January, then revisit with QED (Eran, Dec 2). Public contact email still Eran's, not yet decided. |
| 4. Cloudflare | Done. Pages project `viennavivarium` on Yeshai's account; CI deploys `main` → viennavivarium.pages.dev (still Eran's unchanged site), other branches → `<branch>.viennavivarium.pages.dev`. |
| 5. Brief changes | QED placements done on `staging` (header "Review a paper ↗", Discover card + 47 open-question lines, line on all 175 dossiers, Home, About). Header layout fixed (1200px header, two rows below 1200px). Waiting on client: QED target URL, About relationship wording (placeholder blocks `main` deploys), Mixpanel token. Privacy notice: not started (needs client text). |
| 6. Mobile pass | **First round done on `staging`** (Dec 2). Phones (≤760px): header is brand + ☰ menu (61px, was 118px); the menu holds "Review a paper ↗" and "Get involved" first, then the nav, all ≥44px (QED button inside the menu was Yeshai's call). Touch tablets get 43px nav targets. Fixed sideways page scroll on paper pages (grid column, wide equation, long unbroken strings) and catalog/tour sticky bars hiding under the taller header. Checked in headless Chrome: no page-level horizontal scroll on 17 page types at 375/390/768/1024 and all 350 paper + dossier pages at 375/768. Side-by-side reader stacks correctly. Round two (Dec 2): 44px touch targets in page bodies on touch screens only (`pointer:coarse`, desktop layout unchanged): filters, chips, card links, catalog Read column, buttons; small single links (status badges, "Clear filters", breadcrumbs) get an invisible 44px hit area. Remaining under 44px are wrapped links inside prose (exempt) and one 43px toggle. Get involved form on a phone, tested against a mocked endpoint (nothing sent to the real inbox): validation, payload, success and failure states work; error messages now scroll into view and are announced (`role="alert"`), the thank-you box clears the sticky header, and inputs are 16px on touch screens so iPhones don't zoom. **Still open:** real-device check (iPhone: field zoom, menu), one real form submission (it lands in Eran's inbox, so give him a heads-up first). Optional: catalog card view on phones (it currently scrolls sideways in its box, ~186px per row). |
| 7–9. Staging review, DNS, launch | Not started. Decided Dec 2: keep working on `staging` (the build blocks `main` while the About placeholder is in, and every `main` push re-uploads the release zips); merge to `main` when the About wording arrives and for launch. Staging URL for the client: https://staging.viennavivarium.pages.dev |

Work on the `staging` branch; merge to `main` only for release.

## Context
QED Science's client project: launch the BVA archive site ("Vienna Vivarium in English") at viennavivarium.com. Public launch is **Wed Dec 16, 9:00 Israel time**, and the site must be **on staging by Dec 9** (brief §2, owner Noa). The site exists today at https://eran11234.github.io/viennavivarium/ (Eran Horowitz's public repo `eran11234/viennavivarium`). We take ownership of it, host it separately from the QED Webflow site, apply the brief's changes (QED moved out of the header into the placements in the reference mockup, UTM + tracking on QED links, QA of mobile, links, form and privacy), and continue the work in Ship Studio. **Scientific content must not be modified.**

## What the current site is (findings)
- **It's a generated static site**, not hand-written HTML. The source is Python: `build_site.py` cleans the data, `make_pdfs.py` typesets 175 English PDFs (pandoc + WeasyPrint), and `gen_site.py` (215 KB, holding all HTML/CSS/JS templates) writes `vivarium_site/`. GitHub Actions (`.github/workflows/deploy.yml`) builds on every push to `main`, deploys to GitHub Pages, and rebuilds the two download zips into a GitHub Release named `latest`.
- **Content sources** (protected): `translations_full/` (175 translation .md files + figures, 165 MB), `articles/` (175 German PDFs, 363 MB, largest 16.5 MB), `legacy_data/` (assessments, citations, tour, 41 MB), `BVA Corpus Analysis.xlsx`.
- **Built site**: about 650 MB and about 2,000 files (German PDFs 363 MB, English PDFs 80 MB with a 2.9 MB maximum, figures, 13 page types: Home, Tour, Catalog, Translations, Discover, Authors, Analytics, Downloads, About, Get involved, paper page ×175, dossier ×175, German reader).
- **Settings in one place**: `gen_site.py:152-179` holds `SITE_URL`, `FORM_ENDPOINT` (Formspree `xyeyjrpd`, Eran's), `CONTACT_EMAIL` (eran.witz@gmail.com), `REL_BASE`/`REPO_ZIP` (Eran's GitHub), and `REPO_BLOB` at line 547. `make_pdfs.py:41` has its own `SITE_URL`. `legacy_data/bundle_readme_*.txt` carry Eran's URL and email. Canonical/og URLs and every dataset link derive from `SITE_URL`.
- **QED today**: a single "QED ↗" button in the header on every page (`gen_site.py:243`), added Nov 25.
- **Mobile**: there is a viewport tag and the CSS has 5 breakpoints (600–1080 px), so it was built with some responsiveness but hasn't been QA'd. Risk areas: 9-item nav plus 2 buttons, the 8-column Catalog table (175 rows, built by JS), the side-by-side German reader, wide OCR tables on paper pages.
- **Form**: Get involved posts via JS to Formspree (Eran's account, so submissions go to Eran). The "Write to the project" link is `#`. **No privacy notice anywhere.**
- **Large downloads**: `viennavivarium-site.zip` (641 MB) and `viennavivarium-research-bundle.zip` (7 MB) are **GitHub Release assets on Eran's repo**. The "source repository" link is GitHub's auto-zip of his repo (~560 MB). Every other download (22 files, max 13.9 MB) is served from the site itself.
- **Reference mockup** (4 boards): header button relabelled "Review a recent paper ↗"; Discover page gets a QED card next to the intro plus one line in each of the 47 "Open question" boxes; every paper page gets one line at the end of "Where this paper stands today"; Home gets one line under the stats; About gets a "QED Science" disclosure with a **[DESCRIBE THE ACTUAL RELATIONSHIP]** placeholder.

## Recommended architecture
```
GitHub repo (ours, public)  ──push──►  GitHub Actions
   source only                         ├─ build_site → make_pdfs → gen_site → content guard
                                       ├─ wrangler pages deploy  ──► Cloudflare Pages (your account, free)
                                       │                              main → viennavivarium.com
                                       │                              other branches → <branch>.viennavivarium.pages.dev (staging)
                                       └─ make_bundles → GitHub Release "latest" (670 MB + 8 MB zips)
viennavivarium.com/dl/site.zip, /dl/research.zip  ──Cloudflare redirect rule──► release asset URLs
```
- **Keep the Python generator and don't rebuild in a framework or Base44.** That's the safest way to guarantee content isn't altered, and it's the only route that fits the Dec 9 deadline. Layout, CSS and QED changes go in `gen_site.py` templates only. (This answers the brief's "Base44 or rebuild in HTML" question: neither.)
- **Cloudflare Pages via direct upload from GitHub Actions**, not Cloudflare's own builder, because the build needs pandoc + WeasyPrint and takes ~6 min. It fits the free tier with room to spare: 20,000-file limit vs ~2,000, 25 MiB-per-file limit vs 16.5 MB max, unlimited bandwidth. **No paid hosting is needed.** Secrets `CLOUDFLARE_API_TOKEN` (Pages:Edit only) and `CLOUDFLARE_ACCOUNT_ID` are stored as GitHub Actions secrets.
- **Public repo on our GitHub** (an agency org rather than a personal account, so a later transfer is clean). Your question about this:
  - *Security*: no meaningful risk as long as secrets live only in Actions secrets (never in files). Everything in the repo is already public today, including its history, the Formspree endpoint and Eran's email. Ground rules (written into CLAUDE.md): no `.env`/tokens committed, fork PRs can't access secrets (GitHub default), and branch protection on `main`. One real side effect: our pre-launch QED changes are visible in the repo before Dec 16. That's minor, because the site itself is already public.
  - *Transfer to QED later*: yes. GitHub "Transfer ownership" moves the repo with its history, Actions, secrets (re-entered), and releases, and the old URLs redirect. Fronting the zips with `viennavivarium.com/dl/...` redirects means the public links never change, whoever owns the repo or wherever the files move (R2 later is a one-line rule change).
  - *Why not private*: release assets on a private repo can't be downloaded by the public, so the zips would have to go to R2, and the "source repository" download link would have to be dropped.
- **Large downloads → our repo's GitHub Releases** (follows your Q2 answer). This is free with unlimited bandwidth and a 2 GB per-file limit, and our CI keeps them in sync with our site. Fallback if the repo goes private: Cloudflare R2 bucket on your account (free tier 10 GB, zero egress; needs a card on file; upload via S3 API/rclone because `wrangler r2 object put` caps at 315 MB).
- **Tracking**: UTMs on every QED link + cookieless Mixpanel click events (`persistence` off, no cookies, `ip:false`), plus a short privacy notice. Notify the client of this choice and that full Mixpanel + consent banner can be switched on later.

## Steps
1. **Take ownership** (Dec 2–3): `git clone --mirror` Eran's repo → push to new public repo (history kept, ~740 MB). Tag `baseline-eran-<sha>`. Disable the GitHub Pages deploy job.
2. **Content baseline + guard** (Dec 3): build the unchanged site locally/CI, store (a) SHA-256 manifest of `translations_full/`, `articles/`, `legacy_data/`, the xlsx; (b) visible-text extract of every built page. Add `tools/content_guard.py` to CI: fail the build if a protected file's hash changes without the manifest being deliberately updated in the same commit, and print a text diff of pages vs baseline. Allowed diffs are only QED lines, URLs, privacy/footer.
3. **Repoint config** (Dec 3): `SITE_URL` → `https://viennavivarium.com/` in `gen_site.py` and `make_pdfs.py`; `REL_BASE`/`REPO_ZIP`/`REPO_BLOB`/clone line → our repo; download links → `/dl/...`; `FORM_ENDPOINT`/`CONTACT_EMAIL` → client-decided values; bundle README templates → URLs only (Eran's name stays as author unless told otherwise).
4. **Cloudflare** (Dec 3–4): create Pages project `viennavivarium`; replace `deploy` job with `wrangler pages deploy vivarium_site --branch=$GITHUB_REF_NAME`; keep release-bundle step. First deploy of the *unchanged* site to `*.pages.dev` = proof the pipeline works.
5. **Brief changes** in `gen_site.py` (Dec 4–8, can continue in Ship Studio): header button → "Review a recent paper ↗" with UTMs; Discover card + open-question line; paper-page line; Home stats line; About disclosure (client wording); privacy notice page + footer link; Mixpanel cookieless snippet firing on `a[href*="qedscience"]` clicks. All new copy comes verbatim from the mockup/client. Existing text is not touched.
6. **Mobile pass** in Ship Studio (Dec 5–8): QA every page type at 375/390/768/1024; CSS-only fixes (nav → menu, catalog table horizontal scroll/card view, reader stacking, wide tables in scroll boxes).
7. **Staging Dec 9**: `staging` branch → `staging.viennavivarium.pages.dev` (optionally `staging.viennavivarium.com` behind Cloudflare Access) to client.
8. **DNS** (by Dec 11, not launch day): add zone to Cloudflare (free), import and **verify all existing GoDaddy DNS records (especially MX/email, verification TXT)**, client changes nameservers at GoDaddy (registration stays there), attach `viennavivarium.com` + `www` redirect to the Pages project, add `/dl/*` redirect rules. Propagation can take up to 24–48 h.
9. **Launch Dec 15 QA → Dec 16**: full link check (internal + external + downloads), form test, mobile check, Lighthouse; merge `staging` → `main` before 9:00 Israel. Ask Eran to point the github.io site at the new domain (banner/meta-refresh) to avoid duplicate copies.

## Deliverables written after approval (in the project folder, then committed to the repo)
- `DEPLOYMENT_PLAN.md`: this plan, client-ready, with the open-questions list.
- `CLAUDE.md` (the Ship Studio / Claude Code guide): project purpose; **content-integrity rules** (never edit `translations_full/`, `articles/`, `legacy_data/`, xlsx, or any existing on-page text; no rewording, "fixing" typos, or summarising; new copy only verbatim from approved sources; ask first when unsure); where things live (config block lines, templates in `gen_site.py`, never edit `vivarium_site/`); local preview (`python3 build_site.py && python3 gen_site.py && python3 -m http.server -d vivarium_site 8000`, light build = 7 PDFs); deploy flow (branch → preview URL, `main` → production); content guard and how to read its diff; QED placement + UTM convention (`utm_source=viennavivarium&utm_medium=referral&utm_campaign=bva_launch&utm_content=<placement>`); mobile QA checklist and breakpoints; secrets policy; downloads/release mechanics.

## Open questions for the client (none block steps 1–4)
1. QED target URL for "Review a recent paper" (homepage or a specific app/review URL?) and the Mixpanel project token.
2. About disclosure: the actual QED–project relationship wording (mockup placeholder).
3. ~~Form: who receives "Get involved" submissions?~~ **Answered Dec 2 (Eran):** stays with Eran's Formspree until at least January; after that, agreed with QED. Still open: which public contact email replaces eran.witz@gmail.com (the "Prefer email?" link on Get involved), and the privacy notice must say submissions go to Eran / Formspree for now.
4. Privacy notice: client supplies or approves the text (we can draft, they sign off).
5. Eran: is he formally handing over, and will he redirect/retire the github.io copy after launch? Credit lines stay as they are?
6. Rights: the README itself flags confirming the right to host the German PDFs (e.g. Paul Weiss d. 1989, so 1923–30 papers likely still in copyright in the EU) and that no reuse licence is set. Client/Oded to confirm before launch on their domain.
7. Mockup's Discover board omits "Analytics" and "Downloads" from the nav, while the Home board keeps them. Is that intentional or just a mockup shortcut?
8. "How to cite" and dataset URLs will change from github.io to viennavivarium.com. We treat this as URL, not content. Confirm.
9. GoDaddy access to change nameservers, and whether the domain currently has email.
10. Soft-launch OK (domain live Dec 14–15), or holding page until 9:00 Dec 16?
11. Dossier QED line: kept on all 175 dossier pages as the mockup note says (decided Dec 2). "Following this question into current research?" reads oddly on the 128 dossiers with no open question. Optional: client supplies alternative wording for those.
12. The mockup's "paper page" line is placed on the dossier pages, where the assessment lives (translation reading pages don't carry it). Confirm.

## Verification
- CI: content guard passes (protected hashes unchanged; page-text diff shows only approved additions).
- Pipeline: push to a branch → preview URL builds; `main` → production; release zips refreshed and `/dl/*` redirects resolve (curl -I).
- Link check over the built site (internal + external + downloads); form submission reaches the agreed inbox; Mixpanel test event visible, no cookies set (DevTools → Application).
- Mobile: screenshots of each page type at 375/768 in the browser pane; Lighthouse mobile ≥ 90 accessibility/best-practices.
- DNS: `dig NS/MX viennavivarium.com` matches expectations before and after cutover.
