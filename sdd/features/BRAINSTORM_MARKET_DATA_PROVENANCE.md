# Distinguish chart data from the trading environment

2026-12-04. Independent installed 1.7.7 HTTP/Chrome review of the exact GitHub archive reproduced a Testnet Profile whose ordinary ETH chart reads unsigned public Mainnet REST while its native engine shows Testnet prices. The snapshot reports `env=testnet` without a market-source field, and the visible global badge plus “Live market” text can imply the wrong chart venue. The README already documents the intentional ordinary-chart Mainnet route.

Keep those routes and all Profile, native, signed, model and permission behavior. Show the transaction environment as such, and separately identify the received chart/price source from the Host's actual market client. Unknown/custom/old sources remain unknown. This is provenance display, not a venue switch or a research-scoring change.
