# Policy data sources

All files are fetched from the Internet Archive Wayback Machine by `data/fetch_policies.py`
(run `python data/fetch_policies.py` from the project root; add company names to fetch only some,
e.g. `python data/fetch_policies.py zoom`). "Old" is the snapshot nearest 31 Dec 2022, "new" is
the snapshot nearest 1 Dec 2026. Text is the policy body only (menus, language pickers, footers,
cookie banners and Google's glossary pop-ups removed), one paragraph / list item / heading per block,
blocks separated by a blank line.

| Company | Document | Old (version shown on page) | New (version shown on page) |
|---|---|---|---|
| x | Privacy Policy | [2022-12-31](https://web.archive.org/web/20221231234405/https://twitter.com/en/privacy) (Twitter, effective June 10, 2022) | [2026-12-02](https://web.archive.org/web/20261202033402/https://x.com/en/privacy) (X, effective January 15, 2026) |
| reddit | Privacy Policy | [2022-12-31](https://web.archive.org/web/20221231234408/https://www.reddit.com/policies/privacy-policy) (effective December 15, 2022) | [2026-12-01](https://web.archive.org/web/20261201172138/https://www.reddit.com/policies/privacy-policy) (effective July 1, 2026) |
| google | Privacy Policy | [2022-12-31](https://web.archive.org/web/20221231225430/https://policies.google.com/privacy?hl=en-US) | [2026-12-01](https://web.archive.org/web/20261201222231/https://policies.google.com/privacy?hl=en-US) |
| zoom | Terms of Service | [2023-01-01](https://web.archive.org/web/20230101074007/https://explore.zoom.us/en/terms/) (last updated December 30, 2022) | [2026-12-01](https://web.archive.org/web/20261201211244/https://www.zoom.com/en/trust/terms/) (effective August 11, 2023, the version with the AI / customer-content clauses) |

Why these: X added biometric, job-history and AI-training language; Reddit's policy roughly doubled
in length (data licensing, AI, more regional sections); Google's added AI-model and U.S. state-law
language; Zoom's 2023 terms are the well-known rewrite about using customer content for AI.
These change descriptions are background, not verified by reading every clause.
