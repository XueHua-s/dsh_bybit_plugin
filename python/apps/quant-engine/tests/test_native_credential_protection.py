"""Normal owner CLI encryption/opt-in migration; synthetic files, signed mocks and no real Keychain."""

import base64
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Literal

import pytest
from quant_engine import bybit_mainnet_launcher as mainnet
from quant_engine import bybit_operator_launcher as launcher
from quant_engine import credential_encryption as codec
from quant_engine import credential_key_store as keys
from quant_engine.credential_files import PrivateDocument, publish_document
from test_bybit_mainnet_launcher import _credential_source
from test_bybit_operator_launcher import _credentials, _oauth_credentials


@pytest.fixture
def record_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    mount = tmp_path / "external-secret" / "master"
    mount.parent.mkdir(mode=0o700)
    mount.write_bytes(base64.b64encode(bytes(range(32))))
    mount.chmod(0o600)
    monkeypatch.setenv(keys.KEY_FILE_ENV, str(mount))
    records = tmp_path / "records"
    records.mkdir(mode=0o700)
    return records / "owner.json"


@pytest.mark.parametrize("environment", ["demo", "testnet"])
def test_normal_configure_encrypts_and_reads_without_overwriting(
    record_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    environment: Literal["demo", "testnet"],
) -> None:
    prompts = iter(("synthetic-owner-key", "synthetic-owner-secret"))
    monkeypatch.setattr(launcher.getpass, "getpass", lambda _: next(prompts))
    command = [
        "configure",
        "--environment",
        environment,
        "--profile-ref",
        "profile",
        "--expected-uid",
        "81234567",
        "--credentials-file",
        str(record_path),
    ]
    launcher.main(command)
    original = record_path.read_bytes()
    assert json.loads(original)["purpose"] == "native-owner"
    assert b"synthetic-owner" not in original and record_path.stat().st_mode & 0o777 == 0o600
    assert launcher._read_credentials(record_path, environment, "profile").api_secret == "synthetic-owner-secret"
    with pytest.raises(SystemExit, match="2"):
        launcher.main(command)
    assert record_path.read_bytes() == original
    assert "synthetic-owner" not in capsys.readouterr().out


@pytest.mark.parametrize("environment", ["demo", "testnet"])
def test_opt_in_protect_preserves_content_and_is_idempotent(
    record_path: Path, environment: Literal["demo", "testnet"]
) -> None:
    common = _credentials(record_path, environment)
    original = record_path.read_bytes()
    original_document = json.loads(original)
    before = launcher._read_credentials(record_path, environment, common[3])
    assert record_path.read_bytes() == original
    launcher.main(["protect", *common])
    encrypted = record_path.read_bytes()
    assert encrypted != original and original_document["api_secret"].encode() not in encrypted
    assert (
        codec.open_document(
            encrypted, purpose="native-owner", environment=environment, context=common[3], storage_path=record_path
        )
        == original_document
    )
    assert launcher._read_credentials(record_path, environment, common[3]) == before
    launcher.main(["protect", *common])
    assert record_path.read_bytes() == encrypted
    assert not list(record_path.parent.glob("*.previous"))
    assert not list(record_path.parent.glob(".bybit-protected-*"))


def test_protect_unavailable_key_or_wrong_scope_preserves_original(
    record_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    common = _credentials(record_path)
    original = record_path.read_bytes()
    monkeypatch.delenv(keys.KEY_FILE_ENV)
    monkeypatch.setattr(keys, "_run", lambda *_: (_ for _ in ()).throw(ValueError("mock locked")))
    with pytest.raises(SystemExit, match="2"):
        launcher.main(["protect", *common])
    assert record_path.read_bytes() == original
    wrong = common.copy()
    wrong[3] = "other-profile"
    with pytest.raises(SystemExit, match="2"):
        launcher.main(["protect", *wrong])
    assert record_path.read_bytes() == original
    assert "api_secret" not in capsys.readouterr().err


def test_protect_detects_concurrent_change_before_atomic_publication(
    record_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    common = _credentials(record_path)
    replacement = record_path.read_bytes().replace(b"81234567", b"81234568")

    def changed(path: Path, ciphertext: bytes, *, expected: PrivateDocument | None = None) -> None:
        path.write_bytes(replacement)
        publish_document(path, ciphertext, expected=expected)

    monkeypatch.setattr(launcher, "publish_document", changed)
    with pytest.raises(SystemExit, match="2"):
        launcher.main(["protect", *common])
    assert record_path.read_bytes() == replacement
    assert not list(record_path.parent.glob(".bybit-protected-*"))


def test_concurrent_protect_serializes_and_no_key_means_no_new_plaintext(
    record_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    common = _credentials(record_path)
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(lambda _: launcher._protect_credentials(record_path, "testnet", common[3]), range(8)))
    assert json.loads(record_path.read_bytes())["format"] == codec.FORMAT
    new_path = record_path.with_name("new.json")
    monkeypatch.delenv(keys.KEY_FILE_ENV)
    monkeypatch.setattr(keys, "_run", lambda *_: (_ for _ in ()).throw(ValueError("mock locked")))
    with pytest.raises(ValueError):
        launcher._read_credentials(record_path, "testnet", common[3])
    with pytest.raises(ValueError):
        launcher._CredentialRecord("testnet", "profile", "81234567", None, "synthetic-key", "synthetic-secret").persist(
            new_path
        )
    assert not new_path.exists()
    assert not list(record_path.parent.glob(".bybit-protected-*"))


def test_javascript_testnet_source_and_mainnet_source_old_new_equivalence(record_path: Path) -> None:
    common = _oauth_credentials(record_path)
    parser = launcher.argparse.Namespace(
        oauth_credentials_file=record_path, expected_uid="81234567", expected_parent_uid=None, profile_ref=common[3]
    )
    plain = launcher._operator_credentials(parser, "testnet", record_path)
    before = json.loads(record_path.read_bytes())
    record_path.write_bytes(
        codec.seal_document(before, purpose="bybit-credentials", environment="testnet", storage_path=record_path)
    )
    assert launcher._operator_credentials(parser, "testnet", record_path) == plain
    live = record_path.with_name("live.json")
    _credential_source(live)
    import argparse

    args = argparse.Namespace(credentials_file=live, expected_uid="12345678", profile_ref="profile")
    old = mainnet._credential_frame(args)
    source = json.loads(live.read_bytes())
    live.write_bytes(codec.seal_document(source, purpose="bybit-credentials", environment="live", storage_path=live))
    assert mainnet._credential_frame(args) == old
    with pytest.raises(ValueError):
        codec.open_document(live.read_bytes(), purpose="bybit-credentials", environment="testnet", storage_path=live)
