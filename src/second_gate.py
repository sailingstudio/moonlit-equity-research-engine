"""Compatibility import; new code should import src.research_evidence."""

from importlib import import_module
import sys

sys.modules[__name__] = import_module("src.research_evidence")
