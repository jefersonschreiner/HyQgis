"""Estatísticas descritivas de uma série diária de vazão.

Somente estatísticas empíricas (sem ajuste de distribuição): Q7,10, Qmax,T e
Qmld ficam para uma etapa própria. Permanências via Flow.flow_duration da
Hymodel (modo período, todos os dias observados, quantil 'linear').
"""
from __future__ import annotations

import pandas as pd

from .hm import hymodel

PROBS = (50, 90, 95)


def describe(series: pd.Series, min_days_per_year: int = 350) -> dict:
    s = series.astype(float).sort_index()
    obs = s.dropna()
    if obs.empty:
        raise ValueError("Série sem nenhum valor observado.")
    span = s[obs.index.min():obs.index.max()].asfreq("D")
    n_tot = len(span)
    n_obs = int(span.notna().sum())
    por_ano = obs.groupby(obs.index.year).size()

    flow = hymodel().Flow(s)
    qp = flow.flow_duration(PROBS, mode="period").values

    return {
        "inicio": obs.index.min().date().isoformat(),
        "fim": obs.index.max().date().isoformat(),
        "n_dias": n_obs,
        "falhas_pct": round(100.0 * (n_tot - n_obs) / n_tot, 2),
        "anos_dados": int(len(por_ano)),
        "anos_compl": int((por_ano >= min_days_per_year).sum()),
        "q_media": float(obs.mean()),
        "q_min": float(obs.min()),
        "q_min_data": obs.idxmin().date().isoformat(),
        "q_max": float(obs.max()),
        "q_max_data": obs.idxmax().date().isoformat(),
        **{f"q{p}": float(qp[f"Q{p}"]) for p in PROBS},
    }


# (campo, tipo, descrição) na ordem de saída
FIELDS = [
    ("inicio", "str", "primeiro dia com dado"),
    ("fim", "str", "último dia com dado"),
    ("n_dias", "int", "dias com dado"),
    ("falhas_pct", "float", "% de dias sem dado entre início e fim"),
    ("anos_dados", "int", "anos civis com algum dado"),
    ("anos_compl", "int", "anos civis com >= mín. dias"),
    ("q_media", "float", "média dos dias observados (m³/s)"),
    ("q_min", "float", "mínima diária (m³/s)"),
    ("q_min_data", "str", "data da mínima"),
    ("q_max", "float", "máxima diária (m³/s)"),
    ("q_max_data", "str", "data da máxima"),
    ("q50", "float", "Q50 (m³/s)"),
    ("q90", "float", "Q90 (m³/s)"),
    ("q95", "float", "Q95 (m³/s)"),
]
