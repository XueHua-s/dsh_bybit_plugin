# Connect the DSH desktop to public Testnet market data

Use the local Compose deployment for PostgreSQL and telemetry. Give the market engine its own migrated database and a scoped libpq service that can write market projections. The engine consumes public linear Testnet tickers and serves read-only observations through a same-user Unix socket. [Local Compose setup](local-compose.md) · [Market engine lifecycle](engine-service.md#http-observation-and-lifecycle)

## Keep the local public engine running

Install the locked Python workspace into a separate environment with `uv sync --project python --locked --all-packages --no-editable --no-dev --extra postgres`. The `quant-engine` launcher must be able to load PostgreSQL's libpq. Use a private state directory and a stable socket path with a canonical absolute path of at most 100 encoded bytes. Give its containing directory mode `0700`.

On macOS the user LaunchAgent can start the installed `quant-engine` with the following arguments. Set `PGSERVICEFILE` to the private, absolute libpq service file in the job's environment. Apply the engine's normal `--telemetry-port` when the Collector is running.

```sh
quant-engine --host 127.0.0.1 --port 8765 \
  --postgres-service desktop-market \
  --capability-socket "$ENGINE_SOCKET" \
  --telemetry-port 4318 --symbols BTCUSDT ETHUSDT
```

Use absolute `ProgramArguments` for the job. `RunAtLoad`, `KeepAlive`, `ThrottleInterval` and `ExitTimeOut` control its starts and stops. Keep the job and logs in the user's private deployment directory. Validate the plist with `plutil -lint` before loading it with `launchctl bootstrap gui/$(id -u) <plist>`. Use `launchctl bootout gui/$(id -u)/<label>` for a planned stop. A job bootstrapped from outside `~/Library/LaunchAgents` runs during the current login session. The database and metrics volumes are retained independently of the process. [Apple LaunchAgent lifecycle](https://developer.apple.com/library/archive/documentation/MacOSX/Conceptual/BPSystemStartup/Chapters/CreatingLaunchdJobs.html)

## Apply a configuration-only Bundle

Use the official Electron Plugins panel for the `desktop` Profile. First inspect its Bybit configuration. A Profile or Harness-home override for the same entry takes precedence. Preserve the existing settings and account environment.

Copy the full `config` of the installed `bybit-quant` Host row into a local Bundle patch targeting that same row. Set `engineBaseUrl` to the loopback origin, `engineCapabilitySocket` to the engine socket and `telemetryPort` to the Collector port. Keep the remainder of the entry's config so Cordis can apply it as one unit. The configuration Bundle has its own package name and version and declares `dsh.bundle.patch` in its manifest. It needs only the patch file and package manifest. Keep the local artifact outside the project. [Official DSH configuration Bundles](https://github.com/deepseek-ai/deepseek-harness/blob/dsh-v0.2.2-rc.5/docs/user/develop/practice/dynamic-cordis.md) · [Layer ordering](https://github.com/deepseek-ai/deepseek-harness/blob/dsh-v0.2.2-rc.5/packages/boot/app-boot/README.md)

Pack the configuration Bundle and install it through the manager after the main Bybit Quant Bundle. Enable the configuration Bundle and restart the app if needed. Open the Bybit dashboard, expand **System and runtime status** and select **Check engine**. The service must report public market readiness. Verify Prometheus has `bybit_quant_runtime_ready_ratio{job="bybit-quant-market"}` and the DSH Agent metrics. Order authority belongs to separate native owners and operator grants.

For an upgrade, retain the configuration archive, remove its layer through the manager, then replace the product. Reinstall and enable the configuration layer after the product. Check the resulting settings and public market readiness before resuming the dashboard. To disconnect the dashboard, disable or remove the configuration Bundle through the manager. Stop the LaunchAgent separately during maintenance. Keep the database backups and both Compose volumes for recovery. [Bundle lifecycle](dsh-bundle-upgrade.md) · [Database recovery](../../sdd/reports/ADR_MIGRATION_BACKUP.md)
