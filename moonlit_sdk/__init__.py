"""Moonlit Equity Research Engine evidence client, by Sailing Studio; no brokerage functions or credentials."""
from .passport import verify_bundle, verify_source, VerificationError
from .client import read_security, load_demo, summarize
from .claims import Claim, ClaimError, metric_specs, audit_claim, verify_claim_card

__all__ = ['verify_bundle', 'verify_source', 'VerificationError', 'read_security', 'load_demo', 'summarize', 'Claim', 'ClaimError', 'metric_specs', 'audit_claim', 'verify_claim_card']
from .agent_tools import tool_manifest, invoke_tool

__all__ += ['tool_manifest', 'invoke_tool']
__version__ = '5.3.0'
