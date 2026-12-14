# Mainnet conditional position exits

## Drift and requirements

Brief §12 requires native stop and take-profit orders and a distinct Mainnet environment. The Mainnet control API and DSH approval currently bind a single IOC limit exit. Mainnet reconciliation already observes venue-side conditional orders. It holds protected entry when accounted obligations remain unresolved. There is no Mainnet submit path for an independently approved conditional exit.

- When an enabled Live Profile requests a conditional exit, the protected owner shall prepare a preview for exactly one signed one-way position. The preview shall bind the action, side, exact position quantity, order quantity, trigger price, `LastPrice` trigger basis, direction, limit, account, generation, reconciliation revision and expiry. An ordinary position exit shall keep the existing IOC request and stored fingerprint.
- When DSH asks for a user's approval, the confirmation shall show the full conditional terms from the owner response. A rejection, expiry, mismatched digest, changed signed position, uncertain command, superseding control or stopped owner shall leave the account protected and withhold dispatch.
- When the confirmed permit is current, the owner shall check fresh venue rules, account risk and balance, spread, displayed liquidity, fees, latest actual trade and exact native position before releasing one durable reduce-only GTC native order. An adverse limit gap against the trigger or a risk budget exceeded by the trigger-inclusive notional shall veto release.
- When a working conditional survives the approval deadline or a restart, the owner shall use signed venue reports to observe its original client order ID. A separately confirmed emergency cancellation shall use that identity. Recovery shall never reset the original submission claim. The Mainnet launcher and public tools shall remain disabled by default.

## Implementation decision

Extend the existing Mainnet preview and permit with conditional terms. The prepare request schema remains separate from the normal opening request so opening authorization cannot carry a conditional action. Preserve the existing DSH tool name and add an optional `condition` object with both the action and price required. Show action, trigger direction, basis, threshold and time in force in DSH's `ctx.approve` reason before sending the confirmation. Update the generated OpenAPI and client contracts together.

The Mainnet exit draft already stores a canonical JSON command and includes the command in its approval digest. Carry conditional terms through that document and bind the latest native trade and its timestamp to the risk context digest. Move the read-only exit progress projection out of the write authority module so changing either can stay within its source size limit. Keep the one-shot Mainnet dispatch and independent emergency cancellation stores as the only write authorities. The pinned Nautilus Mainnet WebSocket builder includes `LastPrice` on a conditional order. Verify this for each side and order kind using the local parameter builder. The scoped native strategy loads its instruments and subscribes to trade, quote, mark and funding updates without running the unused venue-wide status seed. [Pinned Nautilus order parameters](https://github.com/nautechsystems/nautilus_trader/blob/v1.231.0/crates/adapters/bybit/src/websocket/client.rs#L1601-L1640)

## Verify gate

- Start from the existing Mainnet SQLite and PostgreSQL fixture owners. Use an in-process or loopback Nautilus sandbox with synthetic signed reports. Exercise the standard DSH approval contract, both conditional kinds, loss of generation and stale risk evidence, mismatch on approval replay, half fills, restart with protected observation, and the separately approved emergency cancellation against a resting exit.
- Validate two generated entry points. Opening order bodies refuse conditional fields. Exit previews deliver server-reviewed conditional terms and reject incomplete pairs. Verify owner and SDK rejections map to the established failure outcomes and preserve ordinary IOC exits.
- Run the native adapter mapping and full repository source, contract, test and secret gates. Record Mainnet venue acceptance separately from the sandbox evidence.

[Mainnet exit acceptance baseline](../reports/BUILD_REPORT_MAINNET_POSITION_EXIT.md) · [Shared conditional settlement design](DESIGN_BYBIT_CONDITIONAL_ORDER_RECONCILIATION.md)
