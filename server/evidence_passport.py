"""Attach type-stable exact evidence receipts; no financial or personal state."""
from functools import lru_cache
from hashlib import sha256
from importlib import metadata
from pathlib import Path
from moonlit_sdk import __version__
from moonlit_sdk.passport import build_passport

ROOT = Path(__file__).resolve().parents[1]
# Hash only files determining the evidence, not secrets, config, or data stores.
# Runtime file identity is distinct from a Git commit (may run from a source tarball).
from moonlit_sdk.engine_sources import PUBLIC_ENGINE_FILES, PUBLIC_IDENTITY_VERSION

@lru_cache(maxsize=1)
def engine_identity():
    hashes = {name: sha256((ROOT / name).read_bytes()).hexdigest() for name in PUBLIC_ENGINE_FILES if (ROOT / name).is_file()}
    versions={}
    for name in ('numpy','pandas','exchange-calendars','yfinance','fastapi'):
        try: versions[name]=metadata.version(name)
        except metadata.PackageNotFoundError: versions[name]=None
    return {'build_version':__version__, 'source_identity_version': PUBLIC_IDENTITY_VERSION, 'historical_cohort_distribution': 'not_included', 'source_sha256': hashes,'missing_identity_files':[name for name in PUBLIC_ENGINE_FILES if name not in hashes],
            'dependency_versions':versions,'note':'Selected public calculation and provider source file digests; no private historical cohort artifacts included or verified. Not exhaustive, signed or a Git revision.'}

def attach_passport(evidence, core, briefs, registry, *, data_mode='live_provider'):
    return build_passport(evidence,core,briefs,registry,engine=engine_identity(),data_mode=data_mode)
