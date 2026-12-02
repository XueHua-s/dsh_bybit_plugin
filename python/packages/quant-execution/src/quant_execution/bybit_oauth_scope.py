"""Recognize the reviewed Testnet AI sub-account permission groups."""

from collections.abc import Mapping

_REVIEWED_SCOPES = {
    "ContractTrade": frozenset({"Order", "Position"}),
    "Spot": frozenset({"SpotTrade"}),
    "Wallet": frozenset({"AccountTransfer", "SubMemberTransferList"}),
    "Options": frozenset({"OptionsTrade"}),
    "Derivatives": frozenset({"DerivativesTrade"}),
    "Exchange": frozenset({"ExchangeHistory"}),
    "Earn": frozenset({"Earn"}),
}


def matches_reviewed_oauth_scopes(key: Mapping[str, object]) -> bool:
    """Check the signed grant without using the key type as OAuth provenance."""
    master = key.get("isMaster", key.get("is_master"))
    permissions = key.get("permissions")
    if not (master is False or (type(master) is int and master == 0)) or not isinstance(permissions, Mapping):
        return False
    for group, values in permissions.items():
        if not isinstance(group, str) or not isinstance(values, list) or not all(isinstance(v, str) for v in values):
            return False
        roles = frozenset(values)
        if len(roles) != len(values) or not roles <= _REVIEWED_SCOPES.get(group, frozenset()):
            return False
    contract = permissions.get("ContractTrade")
    return isinstance(contract, list) and frozenset(contract) == _REVIEWED_SCOPES["ContractTrade"]
