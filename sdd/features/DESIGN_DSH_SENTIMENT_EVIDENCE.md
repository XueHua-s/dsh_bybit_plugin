# DSH sentiment evidence

Original §§9 and 17 require news and social research alongside funding and open
interest. The current team records both external sources as unavailable for
every asset. The public sentiment tool is missing. This increment extends the
[research team](DESIGN_DSH_RESEARCH_TEAM.md) under AT-023 and AT-027.

## Input and boundaries

Use the validated public instrument's base coin to look up an explicit asset
name and aliases. Query the official Cointelegraph RSS feed and Hacker News
Algolia recent comment search. Both endpoints are fixed. Only the known public
asset name and lookback go to the search provider. Excerpts carry provider,
publication time, canonical source link and the existing untrusted-text marker.
Pull at most six per source from a three-day news and seven-day discussion
window. Enforce UTF-8, response type, byte, request time and redirect bounds.
Reject document types in RSS. Keep text and fixed-origin citation URLs from
validated fields. Strip comment markup without allowing any HTML rendering.
Exclude identities and unsolicited metadata. Treat external text as sample
observations and classify each source as available, empty, unsupported or
unavailable. Keep each source usable during independent failures.

The Host gathers the same read-only sentiment evidence for an explicit team
job and `quant_analyze_sentiment`. Only the sentiment role receives the raw
excerpts in the team job. The manager gets coverage and the accepted analyst
report. Existing research risk arithmetic and tool scopes remain in force.
The direct read tool gives the requesting conversation tagged evidence using a
closed success or error schema. It has research permissions. Persist the exact
bounded source sample with the existing team snapshot and its checksum.

## Design decisions

Use the publisher RSS and curated asset-name matching for a reproducible news
sample. CoinDesk Data required authentication and GDELT timed out in the
deployment probe. Hacker News provides an auditable discussion sample while
Bluesky search did not yield a usable public result in the probe. Coverage is
limited by the fixed public feeds and the asset map. Empty coverage leaves the
derivatives metrics available when applicable.
[Publisher feed](https://cointelegraph.com/rss) · [Hacker News search API](https://hn.algolia.com/api)

One Host source module owns the provider formats, validation and transport.
Bundle `@rgrove/parse-xml`, an ISC XML parser with no dependencies, into the
Host. Use its XML node model for direct item fields and cap XML input before
parsing. Keep the license notice in the packed artifact. The existing DSH
Agent service and the existing engine API remain the runtime boundaries.
[XML parser](https://github.com/rgrove/parse-xml)

## File manifest and verification

| Files | Change |
| --- | --- |
| `apps/dsh-plugin/src/lib/sentiment-evidence.ts`, `trust.ts` | Bound public requests and normalize provenance and coverage |
| `host-runtime.ts`, `host-tools-research-team.ts`, `research-team-contract.ts`, `research-team.ts` | Reuse the public candidate check, register the sentiment tool and isolate excerpts |
| `prompts/bybit-quant/research-team-v2.ts`, `research-team-agent.ts` | Preserve report contracts and require disclosure of missing or narrow inputs |
| Plugin build and dependency files, ISC notice and SBOM | Pack a self-contained Host and account for XML parsing |
| Host regression, lifecycle fixture, English and Chinese documentation | Verify available, empty and failed sources, untrusted payload handling, role scoping, archive and live data |

Run the built Host with origin-fenced fixture requests. Exercise a malformed,
oversized or stale response and an instruction embedded in social markup.
Confirm the analyst capability set contains only report submission and a
malicious excerpt reaches no other team session. Confirm the provider endpoints
accept a credential-free public BTC request, verify the dedicated tool and
official lifecycle, and run the workspace and security gates.
