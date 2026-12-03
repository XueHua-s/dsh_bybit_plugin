"""Exercise a built DSH credential writer and its native Testnet consumer."""

import base64
import json
import os
import secrets
import subprocess
import sys
from pathlib import Path
from unittest.mock import Mock

import pytest
from quant_engine import bybit_operator_launcher as launcher

_KEY_ENV = "BYBIT_QUANT_VAULT_KEY_FILE"


def test_cross_process_credential_store(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    backend = os.environ.get("BYBIT_QUANT_TEST_VAULT_BACKEND")
    if backend not in {"file", "hosted-keychain"}:
        pytest.skip("requires an explicitly isolated keystore integration run")
    if backend == "hosted-keychain":
        if (
            sys.platform != "darwin"
            or os.environ.get("GITHUB_ACTIONS") != "true"
            or os.environ.get("RUNNER_ENVIRONMENT") != "github-hosted"
        ):
            pytest.fail("The system Keychain integration requires a disposable hosted macOS runner")
        if _KEY_ENV in os.environ:
            pytest.fail("The Keychain integration must use its isolated system store")
    else:
        key_dir = tmp_path / "external-secret-mount"
        key_dir.mkdir(mode=0o700)
        key_file = key_dir / "master"
        with os.fdopen(os.open(key_file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as mounted:
            mounted.write(base64.b64encode(secrets.token_bytes(32)) + b"\n")
        monkeypatch.setenv(_KEY_ENV, str(key_file))

    root = Path(__file__).resolve().parents[4]
    writer = root / "apps/dsh-plugin/dist/cli/credentials.js"
    assert writer.is_file(), "Build the DSH plugin before running the credential integration"
    pairs = [(secrets.token_hex(16), secrets.token_hex(30)) for _ in range(2)]
    profiles = [tmp_path / f"profile-{i}" for i in range(len(pairs))]
    child_env = {
        "HOME": os.environ["HOME"] if backend == "hosted-keychain" else str(tmp_path),
        "PATH": os.environ["PATH"],
    }
    if backend == "file":
        child_env[_KEY_ENV] = os.environ[_KEY_ENV]
    writers: list[subprocess.Popen[bytes]] = []
    try:
        for (key, _), home in zip(pairs, profiles, strict=True):
            home.mkdir(mode=0o700)
            env = dict(child_env, DSH_HOME=str(home))
            process = subprocess.Popen(
                ["node", str(writer), "--env=testnet", "key", "--stdin"],
                stdin=subprocess.PIPE,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                env=env,
            )
            writers.append(process)
            assert process.stdin is not None
            process.stdin.write(key.encode() + b"\n")
            process.stdin.close()
        for process in writers:
            assert process.wait(timeout=30) == 0, "Initial credential creation failed"
    finally:
        for process in writers:
            if process.poll() is None:
                process.kill()
                process.wait(timeout=5)

    exchange = Mock()
    monkeypatch.setattr(launcher, "_preflight", exchange)
    for (key, secret), home in zip(pairs, profiles, strict=True):
        env = dict(child_env, DSH_HOME=str(home))
        result = subprocess.run(
            ["node", str(writer), "--env=testnet", "secret", "--stdin"],
            input=secret.encode() + b"\n",
            capture_output=True,
            env=env,
            timeout=30,
            check=False,
        )
        concealed = all(v.encode() not in result.stdout + result.stderr for v in (key, secret))
        assert result.returncode == 0 and concealed, "Credential update failed its output check"
        file = home / "bybit-quant/credentials.json"
        payload = file.read_bytes()
        encrypted = all(v.encode() not in payload for v in (key, secret))
        assert encrypted and json.loads(payload)["format"] == "bybit-quant-secret-v1"
        monkeypatch.setenv("DSH_HOME", str(home))
        launcher.main(
            [
                "preflight",
                "--environment",
                "testnet",
                "--profile-ref",
                "vault-interop",
                "--expected-uid",
                "80000001",
                "--symbol",
                "ETHUSDT",
                "--oauth-credentials-file",
                str(file),
            ]
        )
        exchange.assert_called_once()
        record = exchange.call_args.args[0]
        matched = secrets.compare_digest(record.api_key, key) and secrets.compare_digest(record.api_secret, secret)
        assert matched, "The native Testnet consumer recovered a different record"
        exchange.reset_mock()
