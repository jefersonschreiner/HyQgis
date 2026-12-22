"""Disponibilidade de dados: % de dias com valor por ano civil e estação.

Entrada: séries diárias (pandas.Series com DatetimeIndex, NaN = falha), como as
devolvidas pelo ImportCSV da Hymodel. Sem dependência do QGIS.
"""
from __future__ import annotations

import calendar

import pandas as pd

# Classes de % de dias válidos e cores (rampa sequencial azul; cinza = sem dado)
BINS = [(0, 0, "sem dado", "#ececec"),
        (0, 50, "< 50 %", "#b6d5f8"),
        (50, 80, "50–80 %", "#6aabf1"),
        (80, 95, "80–95 %", "#257de0"),
        (95, 100.0001, "≥ 95 %", "#0e3d7e")]


def annual(series: pd.Series, y0: int | None = None, y1: int | None = None) -> pd.DataFrame:
    """Tabela ano a ano: dias_validos, dias_ano, pct (0–100)."""
    s = series.dropna()
    if y0 is None:
        y0 = int(s.index.year.min()) if len(s) else int(series.index.year.min())
    if y1 is None:
        y1 = int(s.index.year.max()) if len(s) else int(series.index.year.max())
    cnt = s.groupby(s.index.year).size()
    rows = []
    for y in range(y0, y1 + 1):
        n = 366 if calendar.isleap(y) else 365
        v = int(cnt.get(y, 0))
        rows.append({"ano": y, "dias_validos": v, "dias_ano": n, "pct": 100.0 * v / n})
    return pd.DataFrame(rows)


def table(series_by_code: dict) -> pd.DataFrame:
    """Formato longo (codigo, ano, dias_validos, dias_ano, pct) no período comum a todas."""
    valid = {c: s.dropna() for c, s in series_by_code.items()}
    valid = {c: s for c, s in valid.items() if len(s)}
    if not valid:
        return pd.DataFrame(columns=["codigo", "ano", "dias_validos", "dias_ano", "pct"])
    y0 = min(int(s.index.year.min()) for s in valid.values())
    y1 = max(int(s.index.year.max()) for s in valid.values())
    parts = []
    for c, s in series_by_code.items():
        t = annual(s, y0, y1)
        t.insert(0, "codigo", str(c))
        parts.append(t)
    return pd.concat(parts, ignore_index=True)


def classify(pct: float) -> int:
    if pct <= 0:
        return 0
    for i, (lo, hi, _, _) in enumerate(BINS[1:], 1):
        if lo <= pct < hi:
            return i
    return len(BINS) - 1


def plot(df: pd.DataFrame, path, title: str = "Disponibilidade de dados", labels=None):
    """Diagrama ano × estação (PNG/PDF/SVG conforme a extensão)."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import BoundaryNorm, ListedColormap
    from matplotlib.patches import Patch

    labels = labels or {}
    pv = df.pivot(index="codigo", columns="ano", values="pct").fillna(0.0)
    pv = pv.iloc[::-1]  # primeira estação no topo
    cls = pv.apply(lambda col: col.map(classify))
    ny, nx = cls.shape
    w = min(max(6.0, 2.6 + 0.16 * nx), 24.0)
    h = min(max(2.2, 1.2 + 0.28 * ny), 40.0)
    fig, ax = plt.subplots(figsize=(w, h), dpi=150)
    cmap = ListedColormap([b[3] for b in BINS])
    ax.pcolormesh(cls.values, cmap=cmap, norm=BoundaryNorm(range(len(BINS) + 1), len(BINS)),
                  edgecolors="#ffffff", linewidth=1.0)
    ax.set_yticks([i + 0.5 for i in range(ny)])
    ax.set_yticklabels([labels.get(c, c) for c in cls.index], fontsize=8, color="#191919")
    years = list(cls.columns)
    step = 1 if nx <= 25 else 5 if nx <= 120 else 10
    xt = [i for i, y in enumerate(years) if y % step == 0] if step > 1 else range(nx)
    ax.set_xticks([i + 0.5 for i in xt])
    ax.set_xticklabels([str(years[i]) for i in xt], fontsize=8, color="#666666",
                       rotation=90 if step == 1 else 0)
    ax.tick_params(length=0)
    for sp in ax.spines.values():
        sp.set_visible(False)
    ax.set_title(title, fontsize=10, color="#191919", loc="left")
    handles = [Patch(facecolor=b[3], edgecolor="none", label=b[2]) for b in BINS]
    ax.legend(handles=handles, loc="upper left", bbox_to_anchor=(0, -0.08 if step > 1 else -0.18),
              ncol=len(BINS), frameon=False, fontsize=8, handlelength=1.2)
    fig.tight_layout()
    fig.savefig(path, bbox_inches="tight", facecolor="#ffffff")
    plt.close(fig)
    return path
