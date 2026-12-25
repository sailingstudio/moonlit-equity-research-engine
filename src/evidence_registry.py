"""Canonical observation roles, not a new scoring model.

Registry documents the active evidence roles; no weights or aggregate score.
"""
VERSION="second-gate-factor-registry-v2"
FACTORS=(
    ("depth126","dislocation","fraction","1 - current adjusted close / highest of last 126 closes","security"),
    ("rsi14","dislocation","points","Seeded Wilder RSI14 on bounded verified history","security"),
    ("return5","repair","fraction","5 completed-session intervals","security"),
    ("return20","repair","fraction","20 complete closes (19 intervals)","security"),
    ("spy_excess20","relative","fraction","return20 minus same-window SPY return","same-date duplicate of return20 rank"),
    ("industry_excess20","relative","fraction","Return above named industry proxy","security; separate diagnostic"),
    ("volume_ratio","participation","multiple","Current divided by previous 20-session average native volume","diagnostic"),
    ("vol20","risk","annualized fraction","Sample standard deviation over 20 daily simple returns","risk only"),
    ("vol63","risk","annualized fraction","Sample standard deviation over 63 daily simple returns","risk only"),
    ("vol126","risk","annualized fraction","Sample standard deviation over 126 daily simple returns","risk only"),
    ("beta126","risk","ratio","Covariance with matched SPY divided by SPY variance","risk only"),
    ("downside20","risk","annualized fraction","RMS of negative part of 19 returns from 20 closes","risk only"),
    ("drawdown20","risk","fraction","Worst peak-to-trough during 20 closes","risk only"),
    ("health8","business","rubric","Independent annual 8-check rubric","not a market timing weight"),
    ("filed_ttm","business","native amount / fraction","Content filed before session; exact quarterly bridge","dated facts, not score"),
    ("valuation_references","valuation","multiple / fraction","Peer and self-history P/E, no implied intrinsic value","independent evidence"),
)
def registry():
    return {"version":VERSION,"factors":[{"id":a,"role":b,"unit":c,"definition":d,"ranking_role":e} for a,b,c,d,e in FACTORS],
            "exact_rank_dependency":{"input":"spy_excess20","same_rank_as":"return20","scope":"one eligible cross-section on one date with common SPY reference",
            "treatment":"Display both when evaluating one security. No independent extra rank vote; no strategy or combined ranking is calculated."},
            "timing_score":None}
