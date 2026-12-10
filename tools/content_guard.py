#!/usr/bin/env python3
"""Content guard: proves the scientific content has not changed by accident.

Two checks, each against a manifest committed next to this file:

  sources.sha256  SHA-256 of every protected source file: translations_full/, articles/,
                  legacy_data/ and "BVA Corpus Analysis.xlsx". Any edit, addition or
                  removal fails the check.
  pages.sha256    SHA-256 of the visible text of every built page, plus the data files
                  the JavaScript pages render from (data/) and the public datasets
                  (downloads/). Catches changes to on-page prose in gen_site.py and to
                  how the build renders the protected sources.

Pages are hashed from a LIGHT build (no FULL_PDFS, no make_pdfs.py) rendered with the pinned
pandoc below, so it comes out the same locally and in CI. Different pandoc versions render the
translations differently (math, roman-numeral dates, quotes), which is why the version is pinned
here and in .github/workflows/deploy.yml. The build date is fixed (SOURCE_DATE_EPOCH, see
BUILD_EPOCH below) and only that date is normalised, so real dates in page text are hashed as text.

Commands (check and approve first make a clean light build in vivarium_site/; needs openpyxl)
  check             verify both manifests; exit 1 on any change
  approve           rewrite both manifests from the working tree and the light build.
                    Only after the user has approved the change in writing. Commit the
                    manifests in the same commit as the change, so the review shows it.
  diff BASE HEAD    print the text changes between two built sites, grouped so one
                    change repeated on many pages prints once
  diff-ref REF      light-build REF in a temporary git worktree and diff it against
                    vivarium_site/ (what CI prints when the check fails)

Typical local use
  python3 tools/content_guard.py check      # downloads the pinned pandoc on first use

--no-build skips the light build and uses vivarium_site/ as it is (it must be a light build made
with the pinned pandoc).
"""
import difflib
import hashlib
import html.parser
import io
import os
import re
import shutil
import subprocess
import sys
import tempfile
import tarfile
import time
import urllib.request
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HERE = os.path.join(ROOT, "tools", "content_guard")
SITE = os.path.join(ROOT, "vivarium_site")
SOURCES_MANIFEST = os.path.join(HERE, "sources.sha256")
PAGES_MANIFEST = os.path.join(HERE, "pages.sha256")
PROTECTED = ["translations_full", "articles", "legacy_data", "BVA Corpus Analysis.xlsx"]

# Keep in step with the pandoc install in .github/workflows/deploy.yml.
PANDOC_VERSION = "3.7.0.2"
PANDOC_ASSETS = {  # platform -> (release asset, sha256)
    ("Darwin", "arm64"): ("pandoc-3.7.0.2-arm64-macOS.zip",
                          "66a579bd8aae83de0bbeba43900953b075a6a3caaa7d1bfc19173e8f95d2ea17"),
    ("Darwin", "x86_64"): ("pandoc-3.7.0.2-x86_64-macOS.zip",
                           "5495af2c548bd49fe00c28a7f6dadaa1348e6338b92368d3d6e29fd3e16061d1"),
    ("Linux", "x86_64"): ("pandoc-3.7.0.2-linux-amd64.tar.gz",
                          "8f8f67fdd540b6519326b0ac49d5c55c5d5d15e43920e80a086e02c8aff83268"),
}


# ---------- pinned pandoc and the light build ----------

def pandoc_bin_dir():
    """A directory whose pandoc is PANDOC_VERSION: the one on PATH if it matches, else a cached
    download (~/.cache/vivarium-pandoc), checked against the pinned sha256."""
    try:
        first = subprocess.run(["pandoc", "--version"], capture_output=True, text=True).stdout.split("\n")[0]
    except FileNotFoundError:
        first = ""
    if first.strip() == "pandoc " + PANDOC_VERSION:
        return None
    bindir = os.path.join(os.path.expanduser("~"), ".cache", "vivarium-pandoc", PANDOC_VERSION)
    exe = os.path.join(bindir, "pandoc")
    if os.path.exists(exe):
        return bindir
    key = (os.uname().sysname, os.uname().machine.replace("aarch64", "arm64"))
    if key not in PANDOC_ASSETS:
        sys.exit("Install pandoc %s yourself (found: %s)." % (PANDOC_VERSION, first or "none"))
    asset, want = PANDOC_ASSETS[key]
    print("Downloading pandoc %s (one time) ..." % PANDOC_VERSION, flush=True)
    url = "https://github.com/jgm/pandoc/releases/download/%s/%s" % (PANDOC_VERSION, asset)
    data = urllib.request.urlopen(url, timeout=120).read()
    if hashlib.sha256(data).hexdigest() != want:
        sys.exit("pandoc download failed its checksum; not using it.")
    os.makedirs(bindir, exist_ok=True)
    if asset.endswith(".zip"):
        zf = zipfile.ZipFile(io.BytesIO(data))
        member = next(n for n in zf.namelist() if n.endswith("/bin/pandoc"))
        blob = zf.read(member)
    else:
        tf = tarfile.open(fileobj=io.BytesIO(data))
        member = next(m for m in tf.getmembers() if m.name.endswith("/bin/pandoc"))
        blob = tf.extractfile(member).read()
    with open(exe, "wb") as f:
        f.write(blob)
    os.chmod(exe, 0o755)
    return bindir


def light_build(root):
    """Clean light build of the checkout at ROOT into ROOT/vivarium_site with the pinned pandoc."""
    env = dict(os.environ)
    env.pop("FULL_PDFS", None)
    env["SOURCE_DATE_EPOCH"] = str(BUILD_EPOCH)
    bindir = pandoc_bin_dir()
    if bindir:
        env["PATH"] = bindir + os.pathsep + env.get("PATH", "")
    shutil.rmtree(os.path.join(root, "vivarium_site"), ignore_errors=True)
    print("Light build (pandoc %s) ..." % PANDOC_VERSION, flush=True)
    for script in ("build_site.py", "gen_site.py"):
        r = subprocess.run([sys.executable, script], cwd=root, env=env, capture_output=True, text=True)
        if r.returncode:
            sys.exit("%s failed:\n%s" % (script, (r.stdout + r.stderr)[-3000:]))


# ---------- protected sources ----------

def protected_files():
    """Tracked files plus untracked-but-not-ignored ones, so a new file is caught before commit."""
    out = subprocess.run(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard", "--"] + PROTECTED,
                         cwd=ROOT, capture_output=True, check=True).stdout
    return sorted({p for p in out.decode("utf-8").split("\0") if p and os.path.isfile(os.path.join(ROOT, p))})


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def source_hashes():
    return {p: sha256_file(os.path.join(ROOT, p)) for p in protected_files()}


# ---------- built pages ----------

class _Text(html.parser.HTMLParser):
    """Visible text of a page, one line per block element; image alt text included."""
    # annotation: the TeX source pandoc embeds in MathML, which browsers do not show
    SKIP = {"script", "style", "head", "noscript", "template", "annotation"}
    BLOCK = {"p", "div", "li", "h1", "h2", "h3", "h4", "h5", "h6", "tr", "br", "section", "article", "td", "th",
             "dt", "dd", "blockquote", "figcaption", "figure", "header", "footer", "nav", "summary", "details",
             "table", "ul", "ol", "dl", "main", "aside", "form", "label", "option", "pre", "hr"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.skip = 0
        self.pre = 0
        self.out = []

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self.skip += 1
        if self.skip:
            return
        if tag in self.BLOCK:
            self.out.append("\n")
        if tag == "pre":
            self.pre += 1
        if tag == "img":
            alt = dict(attrs).get("alt")
            if alt:
                self.out.append("[image: %s]" % alt)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag in self.SKIP:
            self.skip -= 1

    def handle_endtag(self, tag):
        if tag in self.SKIP and self.skip:
            self.skip -= 1
        elif not self.skip and tag in self.BLOCK:
            self.out.append("\n")
            if tag == "pre" and self.pre:
                self.pre -= 1

    def handle_data(self, data):
        # a line break in the HTML source is only wrapping (pandoc wraps at 72 columns); keep it in <pre>
        if not self.skip:
            self.out.append(data if self.pre else data.replace("\n", " "))


# The guard's builds stamp this date (SNAPSHOT_DATE and the datasets' 'built') instead of today's:
# 9 September 2099, a date no page will mention. Only it is normalised, so a real date in page text
# (e.g. the privacy notice's "Last updated") is part of the hash like any other text.
BUILD_EPOCH = 4092595200
BUILD_DATES = [time.strftime("%d %B %Y", time.gmtime(BUILD_EPOCH)).lstrip("0"),
               time.strftime("%Y-%m-%d", time.gmtime(BUILD_EPOCH))]


def _today_dates():
    """Today's and yesterday's dates: what a ref from before BUILD_EPOCH stamps. Used only to keep
    those stamps out of diff-ref output, never for the hashes."""
    out = []
    for t in (time.time(), time.time() - 86400):
        lt = time.localtime(t)
        out += [time.strftime("%d %B %Y", lt).lstrip("0"), time.strftime("%Y-%m-%d", lt)]
    return out


def normalise(text, dates=BUILD_DATES):
    for d in dates:
        text = text.replace(d, "<BUILD_DATE>")
    return text


def page_text(path, dates=BUILD_DATES):
    raw = open(path, encoding="utf-8", errors="replace").read()
    if path.endswith(".html"):
        p = _Text()
        p.feed(raw)
        lines = (" ".join(line.split()) for line in "".join(p.out).split("\n"))
        raw = "\n".join(line for line in lines if line)
    return normalise(raw, dates)


def site_files(site):
    """Every page, the data the JS pages render from, and the public datasets."""
    out = []
    for dirpath, dirnames, files in os.walk(site):
        dirnames[:] = sorted(d for d in dirnames if d not in ("assets", "figures", "pdf", "pdfs"))
        rel_dir = os.path.relpath(dirpath, site)
        for f in sorted(files):
            rel = f if rel_dir == "." else rel_dir + "/" + f
            if f.endswith(".html") or (rel.startswith(("data/", "downloads/")) and f.endswith((".json", ".js", ".csv"))):
                out.append(rel)
    return out


def check_light(site):
    """Refuse a full build: its PDF buttons and links differ from the light build the manifest records."""
    site_js = os.path.join(site, "data", "site.js")
    if not os.path.exists(site_js):
        sys.exit("No built site at %s. Run without --no-build." % site)
    if '"fullPdfs": true' in open(site_js).read() or os.path.isdir(os.path.join(site, "pdf")):
        sys.exit("%s is a full build (FULL_PDFS=1 or English PDFs present). The guard needs a light build:\n"
                 "  python3 tools/content_guard.py check   (without --no-build)" % site)


def page_hashes(site):
    check_light(site)
    return {rel: hashlib.sha256(page_text(os.path.join(site, rel)).encode("utf-8")).hexdigest()
            for rel in site_files(site)}


# ---------- manifests ----------

def read_manifest(path):
    if not os.path.exists(path):
        return None
    out = {}
    for line in open(path, encoding="utf-8"):
        line = line.rstrip("\n")
        if line and not line.startswith("#"):
            h, p = line.split("  ", 1)
            out[p] = h
    return out


def write_manifest(path, hashes, header):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write("# " + header + "\n# Regenerate with: python3 tools/content_guard.py approve (only for approved changes)\n")
        for p in sorted(hashes):
            f.write("%s  %s\n" % (hashes[p], p))


def compare(expected, actual):
    changed = sorted(p for p in actual if p in expected and expected[p] != actual[p])
    added = sorted(p for p in actual if p not in expected)
    removed = sorted(p for p in expected if p not in actual)
    return changed, added, removed


def report(title, changed, added, removed, limit=40):
    n = len(changed) + len(added) + len(removed)
    print("%s: %s" % (title, "unchanged" if not n else "%d difference(s)" % n))
    for label, items in (("changed", changed), ("added", added), ("removed", removed)):
        for p in items[:limit]:
            print("  %-8s %s" % (label, p))
        if len(items) > limit:
            print("  ... and %d more %s" % (len(items) - limit, label))
    return n


# ---------- diffs ----------

def word_diff(old, new, context=6):
    """The changed words of one line, as  ...context [-old-]{+new+} context...  so a one-letter edit in
    a long paragraph is visible."""
    a, b = old.split(" "), new.split(" ")
    out, last = [], 0
    ops = [op for op in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes() if op[0] != "equal"]
    for tag, i1, i2, j1, j2 in ops:
        lead = a[max(last, i1 - context):i1]
        if i1 - context > last:
            out.append("...")
        out += lead
        if i2 > i1:
            out.append("[-" + " ".join(a[i1:i2]) + "-]")
        if j2 > j1:
            out.append("{+" + " ".join(b[j1:j2]) + "+}")
        last = i2
    out += a[last:last + context]
    if last + context < len(a):
        out.append("...")
    return " ".join(out)


def readable(body):
    """Unified-diff lines; a run of n removed lines followed by n added lines becomes n word diffs."""
    out, i = [], 0
    while i < len(body):
        if body[i].startswith("-"):
            j = i
            while j < len(body) and body[j].startswith("-"):
                j += 1
            k = j
            while k < len(body) and body[k].startswith("+"):
                k += 1
            if k - j == j - i:
                out += [(" " + o[1:]) if o[1:] == n[1:] else ("~" + word_diff(o[1:], n[1:]))
                        for o, n in zip(body[i:j], body[j:k])]
                i = k
                continue
        out.append(body[i])
        i += 1
    return out


def diff_sites(base, head, limit_groups=60, limit_lines=80):
    b, h = set(site_files(base)), set(site_files(head))
    loose = BUILD_DATES + _today_dates()   # base may predate BUILD_EPOCH
    groups = {}
    for rel in sorted(b | h):
        a = page_text(os.path.join(base, rel), loose).split("\n") if rel in b else []
        c = page_text(os.path.join(head, rel), loose).split("\n") if rel in h else []
        if a == c:
            continue
        body = tuple(l for l in difflib.unified_diff(a, c, lineterm="", n=1) if not l.startswith(("---", "+++")))
        # group identical edits (e.g. one header change on every page) by their +/- lines only
        key = tuple(l for l in body if l[:1] in "+-")
        groups.setdefault(key, [body, []])[1].append(rel)
    if not groups:
        print("No text differences.")
        return 0
    print("%d distinct change(s) across %d file(s)\n" % (len(groups), sum(len(v[1]) for v in groups.values())))
    for i, (body, pages) in enumerate(sorted(groups.values(), key=lambda v: -len(v[1]))):
        if i >= limit_groups:
            print("... %d more groups not shown" % (len(groups) - limit_groups))
            break
        shown = ", ".join(pages[:6]) + (" and %d more" % (len(pages) - 6) if len(pages) > 6 else "")
        print("=== %d file(s): %s" % (len(pages), shown))
        body = readable(list(body))
        for line in body[:limit_lines]:
            print("   " + line[:400])
        if len(body) > limit_lines:
            print("   ... %d more lines" % (len(body) - limit_lines))
        print()
    return len(groups)


def diff_ref(ref):
    """Light-build REF in a temporary worktree and diff its text against vivarium_site/."""
    tmp = tempfile.mkdtemp(prefix="content-guard-")
    wt = os.path.join(tmp, "base")
    try:
        subprocess.run(["git", "-c", "advice.detachedHead=false", "worktree", "add", "--quiet", "--detach", wt, ref],
                       cwd=ROOT, check=True)
        light_build(wt)
        print("Text changes from %s to the current build:\n" % ref)
        diff_sites(os.path.join(wt, "vivarium_site"), SITE)
    finally:
        subprocess.run(["git", "worktree", "remove", "--force", wt], cwd=ROOT, stdout=subprocess.DEVNULL)
        shutil.rmtree(tmp, ignore_errors=True)


# ---------- commands ----------

def cmd_check(build=True):
    if build:
        light_build(ROOT)
    exp_src, exp_pages = read_manifest(SOURCES_MANIFEST), read_manifest(PAGES_MANIFEST)
    if exp_src is None or exp_pages is None:
        sys.exit("No manifests yet. Create them from an approved state with: python3 tools/content_guard.py approve")
    n = report("Protected sources (translations_full, articles, legacy_data, xlsx)",
               *compare(exp_src, source_hashes()))
    n += report("Built pages and data (visible text)", *compare(exp_pages, page_hashes(SITE)))
    if n:
        print("\nCONTENT GUARD FAILED. Protected content or on-page text changed.\n"
              "If the change is a bug, undo it. If the user approved it in writing, run\n"
              "  python3 tools/content_guard.py approve\n"
              "and commit the updated manifests together with the change.\n"
              "To see the text changes: python3 tools/content_guard.py diff-ref <git ref>")
        return 1
    print("\nContent guard passed.")
    return 0


def cmd_approve(build=True):
    if build:
        light_build(ROOT)
    src, pages = source_hashes(), page_hashes(SITE)
    old_src, old_pages = read_manifest(SOURCES_MANIFEST) or {}, read_manifest(PAGES_MANIFEST) or {}
    report("Protected sources", *compare(old_src, src))
    report("Built pages and data", *compare(old_pages, pages))
    write_manifest(SOURCES_MANIFEST, src, "SHA-256 of protected source files")
    write_manifest(PAGES_MANIFEST, pages, "SHA-256 of the normalised visible text of a light build")
    print("\nManifests written to %s. Commit them with the approved change." % os.path.relpath(HERE, ROOT))
    return 0


def main(argv):
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    build = "--no-build" not in argv
    argv = [a for a in argv if a != "--no-build"]
    cmd, args = argv[0], argv[1:]
    if cmd == "check":
        return cmd_check(build)
    if cmd == "approve":
        return cmd_approve(build)
    if cmd == "diff" and len(args) == 2:
        diff_sites(*args)
        return 0
    if cmd == "diff-ref" and len(args) == 1:
        diff_ref(args[0])
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
