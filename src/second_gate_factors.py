"""Compatibility import; new code should import src.evidence_registry."""

from importlib import import_module
import sys

sys.modules[__name__] = import_module("src.evidence_registry")
