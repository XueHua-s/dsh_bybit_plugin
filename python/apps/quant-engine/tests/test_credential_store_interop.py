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


def _writer_result(
    stage: str, index: int, rc: int, stdout: bytes, stderr: bytes, values: list[str], *, timed_out: bool = False
) -> bool:
    concealed = all(value.encode() not in stdout + stderr for value in values)
    if not concealed:
        category = "output_exposed"
    elif timed_out:
        category = "timeout"
    elif rc == 0:
        category = "ok"
    elif b"Secure credential key unavailable" in stderr:
        category = "secure_storage_unavailable"
    elif b"EACCES" in stderr or b"Permission denied" in stderr:
        category = "permission_denied"
    else:
        category = "other_failure"
    print(f"credential_store stage={stage} index={index} rc={rc} category={category}")
    return rc == 0 and concealed and not timed_out


def test_writer_diagnostic_never_emits_child_output(capsys: pytest.CaptureFixture[str]) -> None:
    value = secrets.token_hex(16)
    ok = _writer_result("initial_write", 0, 1, b"", value.encode(), [value])
    output = capsys.readouterr()
    concealed = value not in output.out + output.err
    assert not ok and concealed
    assert output.out == "credential_store stage=initial_write index=0 rc=1 category=output_exposed\n"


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
    values = [value for pair in pairs for value in pair]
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
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                env=env,
            )
            writers.append(process)
            assert process.stdin is not None
            process.stdin.write(key.encode() + b"\n")
            process.stdin.close()
            process.stdin = None
        results = []
        for index, process in enumerate(writers):
            try:
                stdout, stderr = process.communicate(timeout=30)
                results.append(_writer_result("initial_write", index, process.returncode, stdout, stderr, values))
            except subprocess.TimeoutExpired:
                process.kill()
                stdout, stderr = process.communicate(timeout=5)
                results.append(_writer_result("initial_write", index, -1, stdout, stderr, values, timed_out=True))
        if not all(results):
            pytest.fail("Initial credential creation failed; see finite stage diagnostics", pytrace=False)
    finally:
        for process in writers:
            if process.poll() is None:
                process.kill()
                process.wait(timeout=5)

    exchange = Mock()
    monkeypatch.setattr(launcher, "_preflight", exchange)
    for index, ((key, secret), home) in enumerate(zip(pairs, profiles, strict=True)):
        env = dict(child_env, DSH_HOME=str(home))
        result = subprocess.run(
            ["node", str(writer), "--env=testnet", "secret", "--stdin"],
            input=secret.encode() + b"\n",
            capture_output=True,
            env=env,
            timeout=30,
            check=False,
        )
        if not _writer_result("update_write", index, result.returncode, result.stdout, result.stderr, values):
            pytest.fail("Credential update failed; see finite stage diagnostics", pytrace=False)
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
        if exchange.call_count != 1:
            pytest.fail("Native consumer did not perform exactly one preflight", pytrace=False)
        record = exchange.call_args.args[0]
        matched = secrets.compare_digest(record.api_key, key) and secrets.compare_digest(record.api_secret, secret)
        print(
            f"credential_store stage=native_read index={index} rc={0 if matched else 1} category={'ok' if matched else 'consumer_mismatch'}"
        )
        if not matched:
            pytest.fail("The native Testnet consumer recovered a different record", pytrace=False)
        exchange.reset_mock()
