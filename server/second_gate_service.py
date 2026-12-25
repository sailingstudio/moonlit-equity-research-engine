"""Compatibility import; new code should import server.research_evidence_service."""

from importlib import import_module
import sys

sys.modules[__name__] = import_module("server.research_evidence_service")
