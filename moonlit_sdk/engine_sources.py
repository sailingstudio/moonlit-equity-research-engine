"""Selected reviewed source identities. Historical path sets are immutable allowlists."""
ENGINE_FILES = ('src/range_risk.py','src/analyst_targets.py','src/path_statistics.py','src/research_evidence.py','src/market_evidence.py','src/evidence_registry.py',
    'src/historical_risk_reference.json','src/entry_context.py','src/risk_reconciliation.py',
    'src/financial_health.py','src/filed_quarterly.py','src/relative_evidence.py','src/valuation_history.py',
    'src/valuation_reference.py','src/market_hours.py','src/business_model.py','src/gfs_interim.py','src/issuer_release.py',
    'src/risk_intelligence.py','src/risk_intelligence_context.json',
    'src/completed_bar_cache.py','src/data_spine.py','src/data_provider.py','src/price_history.py','src/yahoo_transport.py',
    'src/model_identity.py','server/business_model_service.py','server/moonlit_sec_service.py','server/research_service.py',
    'server/serialization.py','server/research_evidence_service.py','server/relative_service.py','server/valuation_service.py',
    'server/evidence_passport.py','server/moonlit_main.py','server/moonlit_refresh.py','server/local_policy.py','server/agent_api.py','moonlit_sdk/passport.py','moonlit_sdk/engine_sources.py')

# Source paths recorded before the terminology migration, for exact checkout comparison only.
LEGACY_ENGINE_FILES = ('src/second_gate.py','src/second_gate_market.py','src/second_gate_factors.py',
    'src/second_gate_risk_context.json','src/entry_context.py','src/risk_reconciliation.py',
    'src/financial_health.py','src/filed_quarterly.py','src/relative_evidence.py','src/valuation_history.py',
    'src/valuation_reference.py','src/market_hours.py','src/business_model.py','src/gfs_interim.py','src/issuer_release.py',
    'src/risk_intelligence.py','src/risk_intelligence_context.json',
    'src/completed_bar_cache.py','src/data_spine.py','src/data_provider.py','src/price_history.py','src/yahoo_transport.py',
    'src/model_identity.py','server/business_model_service.py','server/moonlit_sec_service.py','server/research_service.py',
    'server/serialization.py','server/second_gate_service.py','server/relative_service.py','server/valuation_service.py',
    'server/evidence_passport.py','server/moonlit_main.py','server/moonlit_refresh.py','server/local_policy.py','server/agent_api.py','moonlit_sdk/passport.py','moonlit_sdk/engine_sources.py')

# Public-source identity is a distinct policy, never a partial private identity.
PUBLIC_IDENTITY_VERSION_V1 = "moonlit-public-source-v1"
PUBLIC_IDENTITY_VERSION_V2 = "moonlit-public-source-v2"
PRIVATE_REFERENCE_FILES = ("src/historical_risk_reference.json", "src/risk_intelligence_context.json")
PUBLIC_ENGINE_FILES_V1 = tuple(f for f in ENGINE_FILES if f not in PRIVATE_REFERENCE_FILES)
PUBLIC_ENGINE_FILES_V2 = PUBLIC_ENGINE_FILES_V1 + ("src/analyst_intelligence.py", "server/analyst_intelligence_service.py")
PUBLIC_IDENTITY_VERSION_V3 = "moonlit-public-source-v3"
PUBLIC_ENGINE_FILES_V3 = PUBLIC_ENGINE_FILES_V2 + ("src/native_tracking.py", "moonlit_sdk/verdict.py")

PUBLIC_IDENTITY_VERSION = "moonlit-public-source-v4"
PUBLIC_ENGINE_FILES = PUBLIC_ENGINE_FILES_V3 + ("src/path_evidence.py",)
