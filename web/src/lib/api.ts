export type FinancialHealthCheck={
  id:string;pillar:string;label:string;unit:'percent'|'multiple'|'pp';formula:string
  value:number|null;score:number|null;points:number|null;weight:number;status:string;note?:string|null
  anchors:Array<{value:number;score:number}>
}
export type FinancialHealthPayload={
  version:string;status:'complete'|'limited'|'stale'|'not_applicable'|'unavailable';scope:string;reason:string
  score:number|null;label:string;lower:number|null;upper:number|null;coverage:number;checks_available:number;checks_total:number
  period:string|null;prior_period:string|null;age_days:number|null;financial_currency:string|null
  pillars:Array<{id:string;label:string;score:number|null;lower:number;upper:number;points:number;coverage:number;checks_available:number}>
  checks:FinancialHealthCheck[];flags:Array<{id:string;title:string;severity:string}>
  source_dates:Record<string,string|null>;facts:Record<string,{value:number|null;field:string|null;table:string;period:string|null;currency:string}>
  weakest_pillar?:string|null;weight_sensitivity?:{lower:number;upper:number;weight_min:number;weight_max:number;note:string}|null;method:string;limitations:string
}

export type ValuationQuote={ticker:string;name?:string;status:string;reason?:string;industry?:string;quote_currency?:string|null;financial_currency?:string|null;price?:number|null;quote_session?:string|null;quote_time?:string|null;retrieved_at?:string|null;trailing?:number|null;forward?:number|null;trailing_eps?:number|null;forward_eps?:number|null;eps_assumption_shift?:number|null}
export type ValuationComparison={value:number|null;peer_median:number|null;gap:number|null;available:number;expected:number;class:string}
export type SelfValuation={version:string;status:string;class:string;label:string;current:number|null;median:number|null;gap:number|null;percentile:number|null;p25:number|null;p75:number|null;available:number;expected:number;earnings_windows:number;samples:Array<{date:string;value:number;close:number;reported_eps_sum:number;earnings_date:string}>;current_events:Array<{date:string;eps:number;sign?:number;end?:string;accn?:string}>;current_eps?:number;reconstructed_eps?:number;profile_eps?:number;eps_gap?:number;first_date?:string|null;last_date?:string|null;reference_start?:string;reference_end?:string;split_date?:string|null;retrieved_at?:string|null;source:string;reason:string;note:string;method?:string;filing_source?:string;alternate_source_reason?:string}
export type ValuationPayload={analyst_intelligence?:import("../standalone/components/AnalystIntelligence").AnalystIntelligence;company_readout?:string[];analyst_targets?:import("../standalone/components/AnalystPanel").Targets;version:string;status:string;label:string;target:ValuationQuote;group:{id:string;name:string;expected:number;members:string[];caveat:string}|null;peers:ValuationQuote[];comparisons:Partial<Record<'trailing'|'forward',ValuationComparison>>;note:string;reason:string;threshold:number;large_eps_assumption:boolean;self_history?:SelfValuation;research_generation?:string|null;market_as_of?:string|null}

export type DataProvenancePayload = {
  version:string
  prepared_at:string
  completed_market_date:string|null
  expected_completed_date:string|null
  calendar:string
  market_status:'current'|'behind'|'unverified'
  latest_row_partial:boolean
  history_integrity?:{status:string;completed_rows_checked:number;invalid_native_rows:number;adjusted_complete:boolean;missing_scheduled_sessions:number|null}
  reference_status?:string
  reference_completed_dates?:Record<string,string|null>
  policy:string
  sources:Array<{name:string;provider:string;basis:string;retrieved_at:string|null;observation:string|null;status:string;currency:string|null;observations:number|null;note?:string|null}>
}

export type LifecycleObservation={status:string;state?:string|null;timing_state?:string|null;history_limited?:boolean;fixed_depth?:number|null;rebound?:number|null;peak_date?:string|null;known_trough_date?:string|null;age_sessions?:number|null}
export type TimelineRow={date:string;adjusted_close:number|null;depth126:number|null;return20:number|null;spy_excess20:number|null;quadrant:string|null;lifecycle:LifecycleObservation}
export type RiskChallenger={version:string;status:string;reason?:string;as_of?:string;training_end?:string;horizon?:number;score_effect?:boolean;level_model_sha256?:string;challenger_sha256?:string;level24?:number;corrected_log6?:number;annualized_volatility?:number;difference_from_level?:number;weight_level?:number}
export type VolatilityOutlook={model_kind?:string;requested_model?:string;fallback_reason?:string;level_component?:{kind:string;model_sha256:string;annualized_volatility:number;intercept:number;contributions:Record<string,number>};research_scope?:{kind:string;training_names:number;training_observations:number;score_effect:false};challenger?:RiskChallenger;version:string;status:string;reason?:string;as_of?:string;horizon?:number;annualized_volatility?:number;reference?:number;intercept?:number;contributions?:Record<string,number>;historical_range?:{lower:number;upper:number;dates:number;through:string}|null;model_sha256?:string;training_end?:string;systematic63?:number;residual63?:number}
export type MarketPresentation={version:string;ticker:string;research_generation:string;as_of:string|null;timeline?:{version:string;as_of:string;lifecycle_version:string;rows:TimelineRow[];note:string}|null;risk_explanation?:{version:string;as_of:string;model_sha256:string;features:{name:string;group:string;value:number;standardized_clipped:number;coefficient:number;contribution:number}[]}|null}

export type ResearchPayload = {
  market_presentation?:MarketPresentation
  financial_health?:FinancialHealthPayload
  valuation_target?:ValuationQuote
  data_spine?:DataProvenancePayload
  second_gate_market?: {status:string;as_of:string|null;current?:{return20?:number|null;spy_excess20?:number|null;depth126?:number|null;rsi14?:number|null;risk?:{grade?:string|null};lifecycle?:{timing_state?:string|null}}|null}
  ticker:string
  name:string
  sector?:string
  industry?:string
  is_etf:boolean
  quote_type:string
  instrument_scope:'full_equity'|'price_only_etf'|'price_only_unclassified'
  as_of:string
  fetched_at:string
  expires_at:string
  price:number|null
  change?:number|null
  quote_currency?:string|null
  model_identity?:{model_version?:string;price_basis?:string}
  price_history: Array<{
    date: string
    close: number|null
    adjusted_close?:number|null
    adjusted_open?:number|null
    volume: number|null
    completed?:boolean
  }>
  warnings?:string[]
}
