"""Project persisted reconciliation evidence into the storage-independent records."""

import json

from .models import AccountSession, ReconciliationSnapshot
from .reconciliation_contracts import AccountSessionRecord, ReconciliationEnvironment, ReconciliationRecord


def snapshot_record(
    row: ReconciliationSnapshot,
    environment: ReconciliationEnvironment = ReconciliationEnvironment.TESTNET,
) -> ReconciliationRecord:
    return ReconciliationRecord(
        row.session_id,
        row.generation,
        row.revision,
        row.evidence_digest,
        json.loads(row.wallet_json),
        json.loads(row.positions_json),
        json.loads(row.orders_json),
        json.loads(row.executions_json),
        bool(row.complete),
        row.protected_reason,
        row.observed_at_ns,
        environment,
    )


def account_record(row: AccountSession) -> AccountSessionRecord:
    if row.expected_uid is None:
        raise ValueError("account session is missing its expected UID")
    return AccountSessionRecord(
        row.id,
        row.environment,
        row.account_ref,
        row.expected_uid,
        row.category,
        row.generation,
        row.status,
        bool(row.protected),
        row.protection_reason,
        row.reconciliation_revision,
        row.config_fingerprint,
    )
