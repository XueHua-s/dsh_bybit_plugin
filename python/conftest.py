"""Opt-in isolated PostgreSQL fixtures shared by the data and process suites."""

import os
from collections.abc import Iterator
from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine, make_url


@pytest.fixture
def postgres_engine() -> Iterator[Engine]:
    raw_url = os.environ.get("BYBIT_TEST_POSTGRES_URL")
    if not raw_url:
        pytest.skip("BYBIT_TEST_POSTGRES_URL is unset")
    url = make_url(raw_url)
    assert url.drivername == "postgresql+psycopg"
    schema = f"test_quant_{uuid4().hex}"
    admin = create_engine(url, hide_parameters=True)
    try:
        with admin.begin() as db:
            db.exec_driver_sql(f"CREATE SCHEMA {schema}")
        engine = create_engine(
            url,
            hide_parameters=True,
            connect_args={"options": f"-c search_path={schema} -c statement_timeout=10000"},
        )
        try:
            yield engine
        finally:
            engine.dispose()
            with admin.begin() as db:
                db.exec_driver_sql(f"DROP SCHEMA {schema} CASCADE")
    finally:
        admin.dispose()


@pytest.fixture
def postgres_service(postgres_engine: Engine, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    with postgres_engine.connect() as db:
        schema = db.scalar(text("SELECT current_schema()"))
    assert isinstance(schema, str)
    profile = tmp_path / "pg_service.conf"
    profile.touch(mode=0o600)
    url = postgres_engine.url
    parameters = url.translate_connect_args(username="user", database="dbname")
    parameters.update(url.query)
    password = parameters.pop("password", None)
    parameters.update(options=f"-c search_path={schema}", application_name=schema)
    assert all("\n" not in str(value) and "\r" not in str(value) for value in parameters.values())
    settings = "".join(f"{key}={value}\n" for key, value in parameters.items())
    service = "quant-postgres-fixture"
    profile.write_text(f"[{service}]\n{settings}[{service}-alias]\n{settings}")
    monkeypatch.setenv("PGSERVICEFILE", str(profile))
    monkeypatch.delenv("PGPASSWORD", raising=False)
    if password is not None:
        monkeypatch.setenv("PGPASSWORD", str(password))
    return service
