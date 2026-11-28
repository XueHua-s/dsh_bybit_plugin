# Signed Bybit conditional-order reconciliation

## Drift and acceptance

The original execution specification requires stop orders, take profit, and stop loss. The existing signed account projection labels Bybit's `Untriggered` and `Triggered` reports unknown and discards their trigger parameters. Native entry, position exit, emergency drain, and authorization use separate lists of working order states.

- A signed linear order report keeps the conditional lifecycle and known trigger price, direction, reference, and type. Fields absent from venue evidence stay absent. Legacy order observations remain readable.
- The projector recognizes `Untriggered`, `Triggered`, and `Deactivated`. It keeps release into a working order distinct from terminal settlement. Genuine unknown states, reversed progress, and inconsistent fills still protect reconciliation.
- Risk, scoped approval, position exit, and emergency drain count a waiting or triggering conditional order as a working obligation. Ordinary system-managed orders reject contradictory conditional evidence. Unmanaged conditional orders cannot become managed orders or gain cancellation authority.
- The existing read-only Demo, Testnet and Mainnet books expose structured trigger fields through OpenAPI and the generated SDK. A missing field is omitted from the book. Submission of stop or take-profit orders remains a separate execution stage.

## Implementation decision

The new shared order-report module owns the normalized working and terminal sets and the vocabulary of signed trigger fields. The signed REST reader translates trigger fields at ingress. Private WebSocket events retain their existing payload shape and identity so replay remains byte-compatible with existing audit records. The projector stores the normalized values in existing protected reconciliation JSON, keeping append-only rows and the database schema stable. Existing risk and protective controls read the shared status sets. The book uses typed optional fields so ordinary order observations retain their wire shape.

The implementation covers the shared Python data, execution and engine packages, generated SDK contracts, targeted regressions and operator documentation. The gates include mocked signed reads, isolated policy and settlement tests, the built Host account-book path, and the workspace verification suite.

[Bybit order statuses](https://bybit-exchange.github.io/docs/v5/enum#orderstatus) · [Bybit order report fields](https://bybit-exchange.github.io/docs/v5/order/open-order) · [Nautilus Bybit order types](https://nautilustrader.io/docs/latest/integrations/bybit/#orders-capability)
