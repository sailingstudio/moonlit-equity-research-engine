from __future__ import annotations

import hashlib
import json
from typing import Any

MODEL_VERSION = "moonlit-independent-evidence-v1"


CONTROL_VERSION = "moonlit-controls-2026.12.5-independent"
COMPONENT_SCHEMA_VERSION = "moonlit-independent-evidence-v1"
PRICE_BASIS = "yahoo-close-with-action-audit-v1"
INSTRUMENT_SCOPE_EQUITY = "full_equity"
INSTRUMENT_SCOPE_ETF = "price_only_etf"
INSTRUMENT_SCOPE_UNCLASSIFIED = "price_only_unclassified"
RESEARCH_PERIOD = "5y"
RESEARCH_CACHE_TTL_SECONDS = 60 * 60 * 3


MODEL_MANIFEST: dict[str, Any] = {
    "evidence_model_version": MODEL_VERSION,
    "control_version": CONTROL_VERSION,
    "component_schema_version": COMPONENT_SCHEMA_VERSION,
    "price_basis": PRICE_BASIS,
    "components": ["price_position", "recovery_lifecycle", "relative_strength", "observed_risk", "annual_health", "valuation_reference", "dated_issuer_evidence"],
    "instrument_scopes": [
        INSTRUMENT_SCOPE_EQUITY,
        INSTRUMENT_SCOPE_ETF,
        INSTRUMENT_SCOPE_UNCLASSIFIED,
    ],
}


def _manifest_hash(manifest: dict[str, Any]) -> str:
    encoded = json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


COMPONENT_MANIFEST_HASH = _manifest_hash(MODEL_MANIFEST)


def model_identity(*, period: str, instrument_scope: str) -> dict[str, Any]:
    return {
        "model_version": MODEL_VERSION,
        "control_version": CONTROL_VERSION,
        "component_manifest_hash": COMPONENT_MANIFEST_HASH,
        "price_basis": PRICE_BASIS,
        "period": str(period),
        "instrument_scope": instrument_scope,
    }
