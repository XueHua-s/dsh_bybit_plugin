"""AEAD/file/key-store regressions use synthetic mounts and mocked OS calls only."""

import base64
import json
import os
import subprocess
import threading
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from pathlib import Path

import pytest
from quant_engine import credential_encryption as codec
from quant_engine import credential_key_store as keys
from quant_engine.credential_files import publish_document, read_document, record_lock


@pytest.fixture
def vault(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    mount = tmp_path / "external-secret" / "master"
    mount.parent.mkdir(mode=0o700)
    mount.write_bytes(base64.b64encode(bytes(range(32))))
    mount.chmod(0o600)
    monkeypatch.setenv(keys.KEY_FILE_ENV, str(mount))
    records = tmp_path / "records"
    records.mkdir(mode=0o700)
    return records / "record.json"


def test_complete_payload_random_nonce_and_legacy_read_only(vault: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    document: dict[str, object] = {
        "api_key": "public-synthetic-key",
        "api_secret": "public-synthetic-secret",
        "future": [1, 2],
    }
    seal = partial(codec.seal_document, purpose="native-owner", environment="demo", context="scope", storage_path=vault)
    opened = partial(
        codec.open_document, purpose="native-owner", environment="demo", context="scope", storage_path=vault
    )
    one = seal(document)
    two = seal(document)
    assert one != two
    assert b"public-synthetic" not in one
    assert opened(one) == document
    monkeypatch.delenv(keys.KEY_FILE_ENV)
    monkeypatch.setattr(keys, "_run", lambda *_: pytest.fail("Legacy read consulted OS storage"))
    raw = json.dumps(document).encode()
    assert opened(raw) == document
    assert not vault.exists()


@pytest.mark.parametrize(
    "field,value",
    [
        ("purpose", "bybit-credentials"),
        ("environment", "testnet"),
        ("context", "other"),
        ("key_id", "other"),
        ("format", "other"),
        ("nonce", "AAAA"),
        ("ciphertext", "AA=="),
        ("tag", "AAAA"),
    ],
)
def test_scope_tamper_and_malformed_envelope_are_rejected(vault: Path, field: str, value: str) -> None:
    sealed = codec.seal_document(
        {"api_secret": "fixture"}, purpose="native-owner", environment="demo", context="scope", storage_path=vault
    )
    document = json.loads(sealed)
    document[field] = value
    with pytest.raises(ValueError, match="Protected credential document"):
        codec.open_document(
            json.dumps(document).encode(),
            purpose="native-owner",
            environment="demo",
            context="scope",
            storage_path=vault,
        )
    duplicate = sealed.rstrip()[:-1] + b',"format":"bybit-quant-secret-v1"}'
    with pytest.raises(ValueError):
        codec.open_document(duplicate, purpose="native-owner", environment="demo", context="scope", storage_path=vault)


@pytest.mark.parametrize("bad", [b"", b"a" * 44, base64.b64encode(bytes(31)), base64.b64encode(bytes(32)) + b"\n\n"])
def test_invalid_explicit_key_never_uses_os_fallback(vault: Path, monkeypatch: pytest.MonkeyPatch, bad: bytes) -> None:
    mount = Path(os.environ[keys.KEY_FILE_ENV])
    mount.write_bytes(bad)
    monkeypatch.setattr(keys, "_run", lambda *_: pytest.fail("Invalid explicit mount used OS fallback"))
    with pytest.raises(ValueError, match="Secure credential key"):
        keys.master_key(create=True, storage_path=vault)


@pytest.mark.parametrize("case", ["permissions", "symlink", "ancestor", "same-directory"])
def test_key_mount_requires_independent_private_regular_location(
    vault: Path, monkeypatch: pytest.MonkeyPatch, case: str
) -> None:
    mount = Path(os.environ[keys.KEY_FILE_ENV])
    if case == "permissions":
        mount.chmod(0o644)
    elif case == "symlink":
        renamed = mount.with_name("original")
        mount.rename(renamed)
        mount.symlink_to(renamed)
    elif case == "ancestor":
        alias = mount.parent.with_name("alias")
        alias.symlink_to(mount.parent, target_is_directory=True)
        monkeypatch.setenv(keys.KEY_FILE_ENV, str(alias / mount.name))
    else:
        moved = vault.parent / "key"
        mount.rename(moved)
        monkeypatch.setenv(keys.KEY_FILE_ENV, str(moved))
    with pytest.raises(ValueError):
        keys.master_key(create=True, storage_path=vault)


def test_new_key_unavailable_on_linux_and_decryption_never_creates(
    vault: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv(keys.KEY_FILE_ENV)
    monkeypatch.setattr(keys.sys, "platform", "linux")
    with pytest.raises(ValueError):
        keys.master_key(create=True, storage_path=vault)
    monkeypatch.setattr(keys.sys, "platform", "darwin")
    calls: list[list[str]] = []

    def unavailable(arguments: list[str], _payload: bytes | None = None) -> subprocess.CompletedProcess[bytes]:
        calls.append(arguments)
        return subprocess.CompletedProcess(arguments, 1, b"", b"do-not-log")

    monkeypatch.setattr(keys, "_run", unavailable)
    with pytest.raises(ValueError):
        keys.master_key(create=False, storage_path=vault)
    assert len(calls) == 1 and "-i" not in calls[0]


def test_mock_keychain_concurrent_creators_read_the_nonreplace_winner(
    vault: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv(keys.KEY_FILE_ENV)
    monkeypatch.setattr(keys.sys, "platform", "darwin")
    guard = threading.Lock()
    stored: list[bytes] = []
    calls: list[tuple[list[str], bytes | None]] = []

    def fake(arguments: list[str], payload: bytes | None = None) -> subprocess.CompletedProcess[bytes]:
        with guard:
            calls.append((arguments, payload))
            if arguments == ["-i"]:
                assert payload is not None and b" -U" not in payload
                candidate = payload.split(b" -w ", 1)[1].strip()
                if not stored:
                    stored.append(candidate)
                return subprocess.CompletedProcess(arguments, 0, b"", b"")
            return subprocess.CompletedProcess(arguments, 0 if stored else 1, stored[0] + b"\n" if stored else b"", b"")

    monkeypatch.setattr(keys, "_run", fake)
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda _: keys.master_key(create=True, storage_path=vault), range(16)))
    assert len(set(results)) == 1
    assert all(stored[0].decode() not in " ".join(arguments) for arguments, _ in calls)


def test_atomic_no_replace_and_fenced_replacement_never_make_plaintext_backup(vault: Path) -> None:
    with record_lock(vault):
        publish_document(vault, b"ciphertext-one")
        snapshot = read_document(vault)
        with pytest.raises(FileExistsError):
            publish_document(vault, b"other")
        vault.write_bytes(b"concurrent-update")
        with pytest.raises(ValueError, match="changed"):
            publish_document(vault, b"ciphertext-two", expected=snapshot)
        assert vault.read_bytes() == b"concurrent-update"
    assert not list(vault.parent.glob(".bybit-protected-*"))
    assert not list(vault.parent.glob("*.previous"))


@pytest.mark.parametrize("field", ["ciphertext", "tag", "environment", "context"])
def test_authentication_rejects_validly_encoded_modified_payload_or_rebound_scope(vault: Path, field: str) -> None:
    document = json.loads(
        codec.seal_document(
            {"api_secret": "fixture"}, purpose="native-owner", environment="demo", context="profile", storage_path=vault
        )
    )
    expected_environment = "demo"
    expected_context = "profile"
    if field in {"ciphertext", "tag"}:
        value = bytearray(base64.b64decode(document[field]))
        value[0] ^= 1
        document[field] = base64.b64encode(value).decode()
    elif field == "environment":
        document[field] = "testnet"
        expected_environment = "testnet"
    else:
        document[field] = "different-profile"
        expected_context = "different-profile"
    from typing import cast

    with pytest.raises(ValueError):
        codec.open_document(
            json.dumps(document).encode(),
            purpose="native-owner",
            environment=cast(codec.SecretEnvironment, expected_environment),
            context=expected_context,
            storage_path=vault,
        )


def test_os_process_has_fixed_program_no_secret_argv_no_loader_injection(monkeypatch: pytest.MonkeyPatch) -> None:
    observed: list[list[str]] = []

    def child(
        argv: list[str], *, input: bytes | None, capture_output: bool, env: dict[str, str], timeout: int, check: bool
    ) -> subprocess.CompletedProcess[bytes]:
        observed.append(argv)
        assert argv == ["/usr/bin/security", "-i"]
        assert input == b"synthetic-key-only-in-private-stdin"
        assert capture_output and timeout == 10 and not check
        assert "LD_PRELOAD" not in env and "DYLD_INSERT_LIBRARIES" not in env
        return subprocess.CompletedProcess(argv, 1, b"private-output", b"private-error")

    monkeypatch.setenv("LD_PRELOAD", "/synthetic/untrusted-loader")
    monkeypatch.setenv("DYLD_INSERT_LIBRARIES", "/synthetic/untrusted-loader")
    monkeypatch.setattr(keys.subprocess, "run", child)
    result = keys._run(["-i"], b"synthetic-key-only-in-private-stdin")
    assert result.returncode == 1 and len(observed) == 1


def test_platform_temporary_alias_is_resolved_but_user_symlinks_are_not(
    vault: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    if keys.sys.platform != "darwin":
        pytest.skip("Darwin has the two trusted root-owned temporary-directory aliases")
    mount = Path(os.environ[keys.KEY_FILE_ENV])
    if not mount.is_relative_to("/private/var"):
        pytest.skip("This fixture is outside the platform /var temporary directory")
    alias = Path("/var") / mount.relative_to("/private/var")
    monkeypatch.setenv(keys.KEY_FILE_ENV, str(alias))
    assert keys.master_key(create=False, storage_path=vault) == bytes(range(32))
