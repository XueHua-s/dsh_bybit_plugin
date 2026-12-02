# Bybit Quant for DeepSeek Harness

Install this archive from the **Plugins** panel in DeepSeek Harness. Keep
the archive in a persistent directory because the Profile records its path.
Open **Bybit → Settings → Connect with Bybit OAuth** and select your
subaccount. New installations start on Testnet. Mainnet execution requires
a separate native owner and explicit approval.

The six installed skills have English and Chinese descriptions. Ask for market analysis, a strategy hypothesis, a backtest, a portfolio risk review, an algorithm repository review or an environment status check. You can also select a skill by its registered name in DSH.

## Review a research decision

Open **Bybit → AI Research Team** and look up the job. In 1.5.1 an ordinary
research run freezes the portfolio proposal and all seven analyst reports. A
ninth researcher reads that snapshot, records an opposing case and gives a price
threshold with an observation window. The panel links the later observation when
one is available. Price changes in this panel are gross. The strategy research
CLI separately checks fees, funding, executed fills and returns against cash and
passive exposure before a strategy can enter the approval workflow.

## Back up dashboard state

Run these commands in the installed Bundle directory with Node.js 22.19 or
later. Set `STATE_FILE` to the absolute path of the Host state file and
`BACKUP_FILE` to the desired backup path.

```sh
npm run backup -- create "$STATE_FILE" "$BACKUP_FILE"
npm run backup -- restore "${BACKUP_FILE}.manifest.json"
```

Omit `BACKUP_FILE` to use `$STATE_FILE.bak`. Restore verifies the checksum
and replaces the state file recorded in the manifest. The Host keeps the
previous dashboard save in `$STATE_FILE.previous`. If a backup is interrupted,
keep the adjacent `.manifest.json.work` directory with its manifest until
the next successful backup. Native trading databases have a separate migration and recovery
procedure. [Platform guide](https://github.com/XueHua-s/dsh_bybit_plugin#readme) · [中文说明](README.zh-CN.md)
