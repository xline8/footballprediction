# Q1 — SOT Over @ line 8.5 calibration correction (SHADOW, prospective)

Registered 2026-11-29 21:25 WIB in league/IMPROVEMENT_STATUS.md
(section 'Pattern candidates'), user order 'gas 1-3'.

Evidence (live league grading ledger 2026-11-10..28): SOT picks
with chosen side Over at primary line 8.5: n=146, hit 71.9% vs
mean model 58.8% (gap +13.1pp). SOT Over all lines +5.9pp
(n=316), stable across both halves. Under @8.5 neutral.

FROZEN RULE: shadow arm only. For SOT predictions with chosen
side Over and primary line 8.5: p_adj = min(p_chosen + 0.07,
0.97). Shipped picks are never modified.
Population: predictions with run_date >= 2026-11-30 only.
GATE at >=150 settled scoped picks: (i) shadow calibration
error within its own 1-SE band AND smaller in absolute value
than the shipped arm's on the same picks; (ii) shadow
log-loss <= shipped log-loss on the same picks.
KILL RULE: either leg fails at n=150 -> candidate dies; a
different delta is a new candidate, never a retune.
