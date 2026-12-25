# Source trust and compliance pull requests

Read this before you change a rule, a deadline or a claim in this repository. The rules that hold for all work are in [AGENTS.md](../../AGENTS.md).

When acting as an AI agent on this repository, you must strictly adhere to the following source trust hierarchy and verification rules when reviewing guidelines, updating policies, or proposing/creating compliance changes and pull requests.

## Source Trust Hierarchy

Priority 1, Official Regulatory and Standardization Bodies:
- European Commission
- EUR-Lex
- Official Journal of the European Union
- ENISA (European Union Agency for Cybersecurity)
- EDPB (European Data Protection Board)
- FTC (Federal Trade Commission)
- NIST (National Institute of Standards and Technology)
- CISA (Cybersecurity and Infrastructure Security Agency)
- ICO (Information Commissioner's Office)
- Government publications

Priority 2, Reputable News Agencies:
- Reuters
- AP (Associated Press)
- Bloomberg

Priority 3, Academic Publications:
- Academic papers and peer-reviewed journals

Priority 4, Industry Material:
- Industry blogs and vendor publications

Priority 5, Social Media and AI Summaries:
- LinkedIn
- Reddit
- Twitter
- AI generated summaries

## Compliance Pull Request Rules

- Never trust secondary sources before official sources.
- Never create compliance pull requests using Priority 4 or Priority 5 sources unless verified by a Priority 1 source. Any citation or claim sourced from Priority 4 or 5 must be traceably corroborated by an official publication from Priority 1.
- A store operator's own documentation (Apple Developer and App Store Connect Help, Play Console Help, Android Developers) is the primary source for that store's rules only, such as a testing requirement or a review step. It never outranks Priority 1 on law. Name it as such in `source_note`, and keep any entry whose operator page was not read as `unverified` with no number.
- Waiting periods a store imposes live in `data/store-lead-times.json` with the same `source_url` and `verified_on` rules, and `scripts/validate.py` checks them.
- A deadline that is postponed, withdrawn, or narrowed is updated in place in `data/regulatory-deadlines.json`, never deleted. Keep the old date and the reason in a `history` note on the entry. A deadline that has passed gets `absorbed_into` naming the doc section that now carries the rule, and `scripts/validate.py` fails a passed entry without one after 7 days. That failure is for CI and maintainers: `release-audit.py` runs `validate.py` only with `--self-check`, and then with `--user-audit`, which reports it as a warning so the calendar never stops someone's app audit.
- Every deadline carries `source_url` (the source its claim was read from) and `verified_on` (the day that page was last fetched and confirmed to name the instrument). Where the read went through a mirror, an archive, a secondary summary, or a machine record such as the Publications Office CELLAR, say so in `source_note`, never pass it off as primary. `scripts/validate.py` fails an entry missing either field and warns when `verified_on` is older than 180 days.
