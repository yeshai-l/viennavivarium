# Third-party code served by the site

Copied in unchanged, so visitors' browsers never contact a third-party server and the
offline site download works without a network. `gen_site.py` copies these into
`vivarium_site/assets/`. (D3, older, lives in `legacy_data/vendor/`.)

| Library | File | Source | Check |
|---|---|---|---|
| Chart.js 4.4.1 (MIT, see LICENSE.md) | `chart.js-4.4.1/chart.umd.js` | `dist/chart.umd.js` of the npm package `chart.js@4.4.1` | package integrity `sha512-C74QN1bxwV1v2PEujhmKjOZ7iUM4w6BWs23Md/6aOZZSlwMzeCIDGuZay++rBgChYru7/+QFeoQW0fQoP534Dg==` (as published on registry.npmjs.org); file sha256 `74401d738dd3e03ee5dfb3b6841210fe2c4ead8a960c4011ca4ba0b78a9fd8f3` |

Used by the Analytics page. Replaced Dec 3, 2026 the `cdnjs.cloudflare.com` copy of the same
version (cdnjs serves its own re-minified build, so its bytes differ).

To update: download the new npm tarball, check its integrity against the registry, copy
`dist/chart.umd.js` and `LICENSE.md` into a new `chart.js-<version>/` folder, update the path
in `gen_site.py` and this table.
