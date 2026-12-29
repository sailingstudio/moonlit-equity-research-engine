"""Offline naming, immutable evidence and bundled-record release checks.

Check first-party release files, including file names, code, UI, documentation,
metadata, assets, tests and fictional JSON. Exact legacy machine identifiers
remain supported; archived records are checked by SHA-256, never rewritten.
This is not a secrets, licensing, dependency, data-rights or prediction audit.
"""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
# Immutable baseline material is intentionally exempt from editorial changes.
FROZEN_SHA256 = {
    "LICENSE": "cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30",
    "tests/fixtures/archived-v2-entry.json": "fe65e0cc170bce329c9632f3a4ea87dc1842e2144c33f0848c08bad6c79e082b",
    "tests/fixtures/archived-v3-entry.json": "1403409d3b1b4f0b304e8f879dee9d6603d728c0f0733a852d0aa9c37adeec3d",
    "tests/fixtures/archived-v4-entry.json": "8ca8dc06519aad1145e8c1af37d9f8eb708c9ef8afe74490adf6070cce02cd44",
    "tests/fixtures/prior-v4-wire.json": "a86abb095811f6ab822bcb754498195b75f498eabb9165e3d67575b970e9d470",
    "tests/fixtures/prior-core-numeric.json": "749e3bd744e9b3ae160a471e61705e0202aa227763fe5acd0597bb5a8e4ef836",
}
# Binary assets are reviewed separately; pin the accepted files so additions or
# replacements require review instead of being silently skipped.
REVIEWED_BINARY_SHA256 = {
    "docs/media/intro/moonlit.png": "f05a1820e6586d534dd8c289c8a806a15bfd716895bed45b42aa4ad7717e8959",
    "docs/media/intro/workbench-compact.png": "f9afd327129fce2e13cacb65e36b19722cac36216fb3cf2170bff76dd6da26cc",
    "docs/media/intro/workbench.png": "e9bc9773d1af6ae9fdcd56ca9f30ff719bb76ed5ae13ab879e9f7e63b27706f8",
    "docs/media/analyst-intelligence.png": "40573ff362a431b5724ef63c78f616222b0181d7b94bcaa50c06588669403a31",
    "docs/media/risk-intelligence.png": "85ad6ca54a958899af8bde7700cacfe2f5f7259aaf302ece512f5ab2b827ce4c",
    "docs/media/financial-health.png": "d0824007e2f133eaa34b23768ef1556a730c9201c684dd65ca0650b5d4ab81ba",
    "docs/media/analyst-targets.png": "fd840cac3e142bfb9ff14b22f8e807a0ea88677cc3d938dc4e871a48fd72de3b",
    "web/src/standalone/assets/moonlit-orb.svg": "aded6ae099bae55f18f2ccbda5478d10e123f66768138f0afce750d2e8fdd5b7",
    "web/public-moonlit/moonlit-mark.svg": "f0b0de9458a9f31816c6e34056cdf8e241a955d545fe9220c4c693367c16cdf9",
    "docs/media/evidence-flow.svg": "643fd969125562d7557bc31a68659a7c55ea8fb7d32e7bbe56d2c1b90cb14095",
    "docs/media/moonlit-brand.html": "e6c5ee0506f5b4e03b99904f184807776a61e46db81f41903374b52f529bbd1b",
    "docs/media/moonlit-brand-background.jpg": "0d96118401757ea9ca40b687cfdfc8854002c0a085ba541d658bdc93ea6aeb17",
    "docs/media/relative-valuation.png": "5d66b6b697629b0e4960f82b883d26f01efd3d191eee6689ac3f4bf3e66e6449",
    "docs/media/data-spine.png": "4d11d9c885697013db8f750856dab7252118c0e8d975b0e9998248bc4dbfc5ca",
    "docs/media/market-evidence.png": "1d63df09905cbef1a94f3460768a6e8f8ed0639eaa6ea87a1ee4b693692ac994",
    "docs/media/entry-lab.png": "72b7fae402827370052dd3ef4c8fef83500a8ccde4ac4a648c768732cf0274a1",
    "docs/media/historical-patterns.png": "af66da3ab206a082475bb12beebf44e22dce3989494e022f6e7a2cc94ea2c506",
    "docs/media/market-structure.png": "9c4043973a18c85b68a5c458f2e1a27600124c389e03d492e6d57ad092c6a582",
    "docs/media/mobile-preview.png": "675b9f1921190b0d3c937474b362e89be242d98597034609acdbab3e05480571",
    "docs/media/moonlit-brand.png": "ff23087961650272152c89b4e2248346d9aae20af1ccebd3152f694258ad5884",
    "web/src/standalone/assets/fonts/manrope-latin-ext-variable.woff2": "3911b66d9f2e005a4b989223405d0e5032619c668597ba467cc76a23c8fffcfb",
    "web/src/standalone/assets/fonts/manrope-latin-variable.woff2": "a30ddcd349703aff7464c34bef3fffdff405ee50c113440d7c8693c02d210972",
}
# Names that are part of existing machine-readable contracts, archived source
# allowlists or compatibility modules. Match exact case and full tokens, not
# unlimited prefixes. Their retention is documented in docs/TERMINOLOGY.md.
COMPATIBILITY_TOKENS = (
    "second-gate-evidence-v2", "second-gate-evidence-v3", "second-gate-evidence-v4",
    "second-gate-factor-registry-v1", "second-gate-factor-registry-v2",
    "second-gate-filed-period-v1",
    "second-gate-market-v1", "second-gate-market-v2-completed-prefix",
    "second-gate-observed-risk-v1", "second-gate-observed-risk-v2-inclusive-boundary",
    "moonlit-evidence-passport-v1", "moonlit-data-spine-v2-exact-prefix",
    "second_gate", "second_gate_market", "second_gate_factors",
    "second_gate_risk_context", "second_gate_service", "data_spine",
    "evidence_passport", "verify_evidence_passport",
)
COMPATIBILITY_PATHS = {
    "src/second_gate.py", "src/second_gate_market.py", "src/second_gate_factors.py",
    "server/second_gate_service.py", "src/data_spine.py", "server/evidence_passport.py",
}
# Negative regression tests must still exercise the exact retired routes.
NEGATIVE_TEST_LITERALS = {
    "tests/test_agent_api_guards.py": ("/api/alsa/search?q=TSM", "/api/alsa/watchlist"),
    "tests/test_local_preview.py": ("/api/alsa/kismet/discover",),
    "tests/test_market_evidence_product_boundary.py": (
        "/api/alsa/search?q=MSFT", "/api/alsa/watchlist/refresh",
        "/api/research/TEST/moonly", "/api/alsa/kismet/discover",
    ),
    "tests/test_static_release_safety.py": ("research/moonly-engine/results.json",),
}
EXCLUDED_ROOTS = {
    ".git", ".venv", ".pytest_cache", ".qa", "build", "dist", "data",
    "research-data", "logs", "playwright-report", "test-results",
    "web/node_modules", "web/dist", "web/dist-moonlit",
}
# Research-origin and brand-rights notices may use the approved investment
# research name. It remains prohibited as application, package, API branding,
# a holding or an operational/private data field.
RESEARCH_ORIGIN_ATTRIBUTION_PATHS = {
    "README.md", "NOTICE", "TRADEMARKS.md", "docs/TERMINOLOGY.md",
}
RETIRED_TERMS = re.compile(
    r"(?i)(?<![a-z0-9])(?:alsa|moonly|kismet)(?![a-z0-9])"
    r"|(?i:sailing capital)"
    r"|(?i:second[\s_-]*gate|health8)"
    r"|(?i:proof[\s_-]*intelligence)"
    r"|(?i:stock-specific movement|relative-price bands|causal (?:description|lifecycle))"
)
COMPATIBILITY_RE = re.compile(
    r"(?<![A-Za-z0-9_-])(?:"
    + "|".join(re.escape(x) for x in sorted(COMPATIBILITY_TOKENS, key=len, reverse=True))
    + r")(?![A-Za-z0-9_-])"
)
# Registry's exact lower-case factor key is a machine identifier. Require a
# quoted/backticked token, not a human-facing label or an arbitrary prefix.
REGISTRY_KEY = re.compile(r"""(?<=[`"'\\])health8(?=[`"'\\])""")


def _excluded(rel: str) -> bool:
    parts = rel.split("/")
    return (
        rel in EXCLUDED_ROOTS
        or "__pycache__" in parts
        or any(p.endswith(".egg-info") for p in parts)
        or rel.endswith((".pyc", ".pyo", ".tsbuildinfo"))
        or parts[-1] == ".DS_Store"
        or (parts[-1].startswith(".env") and parts[-1] != ".env.example")
        or parts[-1].endswith((".sqlite3", ".db", ".parquet", ".sqlite3-wal", ".sqlite3-shm", ".db-wal", ".db-shm"))
    )


def _retired(text: str) -> re.Match | None:
    text = COMPATIBILITY_RE.sub(" ", text)
    text = REGISTRY_KEY.sub(" ", text)
    return RETIRED_TERMS.search(text)


def scan_tree(root: Path) -> tuple[list[str], int]:
    """Return violations and reviewed-file count, without reading private data."""
    root = root.resolve()
    failures: list[str] = []
    count = 0
    for folder, dirs, names in os.walk(root, followlinks=False):
        folder_path = Path(folder)
        for directory in sorted(dirs):
            path = folder_path / directory
            rel = path.relative_to(root).as_posix()
            if _excluded(rel):
                dirs.remove(directory)
            elif path.is_symlink():
                failures.append(f"{rel}: unexpected symlink")
                dirs.remove(directory)
        dirs.sort()
        for name in sorted(names):
            p = folder_path / name
            rel = p.relative_to(root).as_posix()
            if _excluded(rel):
                continue
            count += 1
            if p.is_symlink():
                failures.append(f"{rel}: unexpected symlink")
                continue
            if rel not in COMPATIBILITY_PATHS and RETIRED_TERMS.search(rel):
                failures.append(f"{rel}: retired term in path")
            if rel in FROZEN_SHA256 or rel in REVIEWED_BINARY_SHA256:
                expected = FROZEN_SHA256.get(rel) or REVIEWED_BINARY_SHA256[rel]
                if hashlib.sha256(p.read_bytes()).hexdigest() != expected:
                    failures.append(f"{rel}: immutable/reviewed bytes changed")
                continue
            # This file defines the policy, so its patterns are not product copy.
            if rel == "scripts/check_release_tree.py":
                continue
            try:
                contents = p.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                failures.append(f"{rel}: unreviewed binary or non-UTF-8 file")
                continue
            for n, line in enumerate(contents.splitlines(), 1):
                for literal in NEGATIVE_TEST_LITERALS.get(rel, ()):
                    # Match only complete quoted literals in these tests.
                    line = line.replace(f'"{literal}"', '""').replace(f"'{literal}'", "''")
                if (rel.startswith(("web/", "moonlit_sdk/", "server/", "src/")) or rel == "pyproject.toml"):
                    if re.search(r"(?i)Sailing Studio Lab", line) and not (
                        rel == "web/src/standalone/pages/MethodPage.tsx" and "Sailing Studio Lab research" in line
                    ):
                        failures.append(f"{rel}:{n}: research lab used as software attribution")
                if rel in RESEARCH_ORIGIN_ATTRIBUTION_PATHS:
                    line = re.sub(r"(?i)Sailing Capital", " ", line)
                hit = _retired(line)
                if hit:
                    failures.append(f"{rel}:{n}: retired term {hit.group()!r}")
    return failures, count


def validate_brand_metadata(root: Path) -> list[str]:
    """Positive assertions for brand owners and consistent release versions."""
    import json
    import tomllib
    failures = []
    brand = "Moonlit Equity Research Engine"
    studio = "Sailing Studio"
    for rel in ("README.md", "web/moonlit.html", "docs/METHODOLOGY.md",
                "moonlit_sdk/mcp_stdio.py"):
        text = (root / rel).read_text(encoding="utf-8")
        if brand not in text or not re.search(r"Sailing Studio(?! Lab)", text):
            failures.append(f"{rel}: missing canonical product or studio name")
    metadata = tomllib.loads((root / "pyproject.toml").read_text())["project"]
    web_metadata = json.loads((root / "web/package.json").read_text())
    from moonlit_sdk import __version__
    if metadata["version"] != __version__ or web_metadata["version"] != __version__:
        failures.append("release version mismatch across Python and web packages")
    if brand not in metadata["description"] or not re.search(r"Sailing Studio(?! Lab)", metadata["description"]) or metadata.get("authors") != [{"name": studio}]:
        failures.append("pyproject.toml: missing canonical product or studio name")
    if metadata.get("license") != "Apache-2.0" or web_metadata.get("license") != "Apache-2.0" or web_metadata.get("private") is not True:
        failures.append("Software license or private web package metadata mismatch")
    legal_files = {"LICENSE", "NOTICE", "LICENSE-SCOPE.md", "TRADEMARKS.md"}
    if set(metadata.get("license-files", [])) != legal_files or any(not (root / f).is_file() for f in legal_files):
        failures.append("Missing software scope/attribution/legal notice files")
    if (root / "NOTICE").is_file():
        notice = (root / "NOTICE").read_text(encoding="utf-8")
        if not all(token in notice for token in ("Sailing Studio", "https://github.com/sailingstudio/moonlit-equity-research-engine")):
            failures.append("NOTICE: missing software attribution or project URL")
    return failures


def main():
    import moonlit_sdk
    from moonlit_sdk import load_demo, verify_bundle, verify_source
    if not Path(moonlit_sdk.__file__).resolve().is_relative_to(ROOT):
        raise SystemExit("Run python -m scripts.check_release_tree from the source checkout.")

    failures, count = scan_tree(ROOT)
    failures.extend(validate_brand_metadata(ROOT))
    for forbidden in ("src/historical_risk_reference.json", "src/risk_intelligence_context.json", "web/src/standalone/assets/moon-phases-v5/moon-phase-100.png", "research"):
        if (ROOT / forbidden).exists():
            failures.append(f"{forbidden}: private/uncleared material must not enter this source release")
    for rel in (*FROZEN_SHA256, *REVIEWED_BINARY_SHA256):
        if not (ROOT / rel).is_file():
            failures.append(f"{rel}: required immutable/reviewed file missing")
    for case in ("entry", "downside", "upside", "missing", "showcase"):
        receipt = load_demo(case)
        v = verify_bundle(receipt)
        s = verify_source(receipt, ROOT)
        if (v["data_mode"] != "synthetic_demo"
            or receipt["evidence"]["version"] != "second-gate-evidence-v4"
            or s["status"] != "selected_source_matches"):
            failures.append(f"fixture {case}: identity mismatch")
    if failures:
        raise SystemExit("\n".join(failures))
    print(f"Branding and terminology checked in {count} release files; "
          "five fictional Evidence Passports match the selected source bytes.")


if __name__ == "__main__":
    main()
