#!/usr/bin/env python3
"""Link check for a deployed copy of the site (staging, production or a local server).

Crawls every page reachable from the home page and checks:
  internal   every link, image, script, stylesheet and PDF on the same host loads
  anchors    every #fragment points at an id that exists on the target page
  external   every outside link answers. DOI links are checked at doi.org only (is the DOI
             registered?), not at the publisher, which often blocks robots. Hosts that refuse
             robots (403/429) are listed as "blocked", not as broken.
  own domain links to SITE_DOMAIN (canonical / og:url, citations) must serve this site, not a
             parking page; before the DNS switch they are reported as "not live yet"

Usage
  python3 tools/link_check.py                                   # staging, with external links
  python3 tools/link_check.py https://viennavivarium.com        # production
  python3 tools/link_check.py http://localhost:8000 --internal-only
  options: --internal-only   skip external links (about 30 s instead of about 12 min)
           --json FILE       also write the full results as JSON

On a local server (python3 -m http.server) the three /dl/*.zip links show as 404: those redirects
live in vivarium_site/_redirects, which only Cloudflare Pages applies.

Exit code 1 if anything internal is broken or an anchor is missing; external problems are
reported but do not fail the run (outside sites come and go). Standard library only.
Not run in CI: the external part is slow and depends on other people's servers.
"""
import collections
import concurrent.futures as cf
import html.parser
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

DEFAULT_BASE = "https://staging.viennavivarium.pages.dev"
SITE_DOMAIN = "viennavivarium.com"
SITE_MARKER = b"Vienna Vivarium"          # every page of ours has it in <title>
# Cloudflare blocks Python's default user agent; a named checker is let through.
UA = "Mozilla/5.0 (compatible; viennavivarium-linkcheck/1.0)"
WORKERS_INTERNAL, WORKERS_EXTERNAL = 8, 6


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


_follow = urllib.request.build_opener()
_no_redirect = urllib.request.build_opener(_NoRedirect)


def quote(url):
    """Percent-encode non-ASCII characters (e.g. ß in PDF names) the way a browser does."""
    return urllib.parse.quote(url, safe=":/?#[]@!$&'()*+,;=%~")


def fetch(url, method="GET", follow=True, body=False, timeout=25, tries=3):
    """(status, final_url, body, content_type); status is an int or 'ERR:...'. Connection errors are
    retried, so a busy server (or python -m http.server) does not show up as broken links."""
    for attempt in range(tries):
        r = _fetch_once(url, method, follow, body, timeout)
        if not str(r[0]).startswith("ERR") or attempt == tries - 1:
            return r
        time.sleep(1 + attempt)


def _fetch_once(url, method, follow, body, timeout):
    req = urllib.request.Request(quote(url), method=method, headers={"User-Agent": UA, "Accept": "*/*"})
    if method == "GET" and not body:
        req.add_header("Range", "bytes=0-0")
    try:
        r = (_follow if follow else _no_redirect).open(req, timeout=timeout)
        return r.status, r.geturl(), (r.read() if body else b""), r.headers.get("Content-Type", "")
    except urllib.error.HTTPError as e:
        return e.code, e.headers.get("Location") or url, b"", ""
    except Exception as e:  # DNS, TLS, timeout
        return "ERR:%s" % type(e).__name__, url, b"", ""


class _Links(html.parser.HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.links, self.ids = [], set()

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if a.get("id"):
            self.ids.add(a["id"])
        if tag == "a" and a.get("name"):
            self.ids.add(a["name"])
        if tag in ("a", "link", "script", "img", "source", "iframe"):
            for k in ("href", "src"):
                if a.get(k):
                    self.links.append(a[k])


def strip_fragment(u):
    p = urllib.parse.urlsplit(u)
    return urllib.parse.urlunsplit((p.scheme, p.netloc, p.path, p.query, ""))


def is_page(path, query):
    last = path.rsplit("/", 1)[-1]
    return not query and (path.endswith((".html", "/")) or "." not in last)


def crawl(base):
    host = urllib.parse.urlsplit(base).netloc
    pages, ids = {}, {}
    refs = collections.defaultdict(set)        # link as written (absolute, with #fragment) -> pages using it
    seen, queue = {base}, [base]
    with cf.ThreadPoolExecutor(WORKERS_INTERNAL) as ex:
        while queue:
            batch, queue = queue, []
            for url, (st, final, data, ctype) in zip(batch, ex.map(lambda u: fetch(u, body=True), batch)):
                pages[url] = st
                if st != 200 or "html" not in ctype:
                    continue
                p = _Links()
                p.feed(data.decode("utf-8", "replace"))
                ids[url] = ids[strip_fragment(final)] = p.ids
                for link in p.links:
                    if link.startswith(("mailto:", "javascript:", "tel:", "data:")) or link == "#":
                        continue
                    full = urllib.parse.urljoin(final, link)
                    refs[full].add(url)
                    n = strip_fragment(full)
                    sp = urllib.parse.urlsplit(n)
                    if sp.netloc == host and n not in seen:
                        seen.add(n)
                        if is_page(sp.path, sp.query):
                            queue.append(n)
    return host, pages, ids, refs


def check(base, external=True):
    t0 = time.time()
    host, pages, ids, refs = crawl(base)
    by_target = collections.defaultdict(set)   # link without fragment -> pages using it
    for link, srcs in refs.items():
        by_target[strip_fragment(link)] |= srcs

    internal = sorted(u for u in by_target if urllib.parse.urlsplit(u).netloc == host and u not in pages)
    status = dict(pages)
    with cf.ThreadPoolExecutor(WORKERS_INTERNAL) as ex:
        for u, r in zip(internal, ex.map(lambda u: fetch(u, "HEAD"), internal)):
            status[u] = r[0]
    broken = {u: st for u, st in status.items() if st not in (200, 206)}

    bad_anchors = {}
    for link, srcs in refs.items():
        sp = urllib.parse.urlsplit(link)
        target = strip_fragment(link)
        if sp.netloc == host and sp.fragment and target in ids and urllib.parse.unquote(sp.fragment) not in ids[target]:
            bad_anchors[link] = srcs

    ext_results = {}
    if external:
        ext = sorted(u for u in by_target if urllib.parse.urlsplit(u).scheme in ("http", "https")
                     and urllib.parse.urlsplit(u).netloc != host)

        def one(u):
            h = urllib.parse.urlsplit(u).netloc
            if h in ("doi.org", "dx.doi.org"):
                st = fetch(u, "HEAD", follow=False)[0]
                return "ok" if st in (301, 302, 303, 307, 308) else st
            if h.endswith(SITE_DOMAIN):
                st, _, data, _ = fetch(u, body=True)
                return "ok" if st == 200 and SITE_MARKER in data else "not live yet"
            st = fetch(u, "HEAD")[0]
            if st not in (200, 206):
                st = fetch(u, "GET")[0]
            if st in (200, 206):
                return "ok"
            return "blocked" if st in (401, 403, 429) else st

        with cf.ThreadPoolExecutor(WORKERS_EXTERNAL) as ex:
            ext_results = dict(zip(ext, ex.map(one, ext)))

    return dict(base=base, seconds=round(time.time() - t0), pages=len(pages), internal_checked=len(status),
                broken=broken, bad_anchors=bad_anchors, external=ext_results, used_on=by_target)


def report(r):
    print("Link check of %s (%d s)\n" % (r["base"], r["seconds"]))
    print("Internal: %d pages crawled, %d links checked, %d broken, %d missing anchors"
          % (r["pages"], r["internal_checked"], len(r["broken"]), len(r["bad_anchors"])))
    for u, st in sorted(r["broken"].items()):
        print("  %-8s %s\n           used on: %s" % (st, u, ", ".join(sorted(r["used_on"].get(u, []))[:3])))
    for u, srcs in sorted(r["bad_anchors"].items()):
        print("  no anchor %s\n           used on: %s" % (u, ", ".join(sorted(srcs)[:3])))
    if not r["external"]:
        print("\nExternal: not checked")
        return
    ext = r["external"]
    counts = collections.Counter("ok" if v == "ok" else str(v) for v in ext.values())
    print("\nExternal: %d unique links; %s" % (len(ext), ", ".join("%s %d" % kv for kv in counts.most_common())))
    hosts = collections.Counter(urllib.parse.urlsplit(u).netloc for u, v in ext.items() if v == "ok")
    print("  ok by host: " + ", ".join("%s %d" % kv for kv in hosts.most_common(8)))
    for label in ("broken", "not live yet", "blocked"):
        items = sorted(u for u, v in ext.items() if (label == "broken" and v not in ("ok", "blocked", "not live yet"))
                       or v == label)
        if not items:
            continue
        print("\n  %s (%d):" % (label, len(items)))
        for u in items[:25]:
            print("    %-8s %s\n             used on: %s"
                  % (ext[u] if label == "broken" else "", u, ", ".join(sorted(r["used_on"][u])[:2])))
        if len(items) > 25:
            print("    ... and %d more" % (len(items) - 25))


def main(argv):
    if "-h" in argv or "--help" in argv:
        print(__doc__)
        return 0
    external = "--internal-only" not in argv
    out = None
    if "--json" in argv:
        i = argv.index("--json")
        out = argv[i + 1]
        argv = argv[:i] + argv[i + 2:]
    args = [a for a in argv if not a.startswith("--")]
    base = (args[0] if args else DEFAULT_BASE).rstrip("/") + "/"
    r = check(base, external)
    report(r)
    if out:
        with open(out, "w") as f:
            json.dump({k: ({u: sorted(v) for u, v in r[k].items()} if k in ("bad_anchors", "used_on") else r[k])
                       for k in r}, f, indent=1, default=str)
    return 1 if r["broken"] or r["bad_anchors"] else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
