"""Testes do core.ana_est com resposta real gravada (sem rede, sem QGIS)."""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from hyqgis.core import ana_est  # noqa: E402

P1 = json.loads((ROOT / "02_TESTS/data/ana_est_p1.json").read_text(encoding="utf-8"))


def test_where():
    assert ana_est.build_where([2, 1]) == "TipoEstacaoCodigo IN (1,2)"
    assert ana_est.build_where([1], True).endswith("AND Operando = 'Sim'")
    with pytest.raises(ValueError):
        ana_est.build_where([])


def test_parse_page():
    rows, more = ana_est.parse_page(P1)
    assert more and len(rows) == 3
    x, y, a = rows[0]
    assert (x, y) == pytest.approx((-49.3, -25.4167))
    assert a["codigo"] == "02549002"          # zero à esquerda restaurado
    assert a["plu_ini"] == "1937-01-01"        # data negativa (antes de 1970)
    assert a["rio"] is None                    # string vazia -> nulo
    assert rows[2][2]["codigo"] == "65000910"
    assert all(len(n) <= 10 for n, _, _ in ana_est.FIELDS)


def test_paginacao():
    calls = []

    def fake(params):
        calls.append(int(params["resultOffset"]))
        last = dict(P1, exceededTransferLimit=len(calls) < 2)
        return last

    rows = list(ana_est.iter_rows(fake, (-50, -26, -49, -25), "1=1"))
    assert calls == [0, 3] and len(rows) == 6


def test_erro_servico():
    with pytest.raises(RuntimeError):
        ana_est.parse_page({"error": {"code": 400, "message": "x"}})


def test_aeqd_proj():
    s = ana_est.aeqd_proj(-49.27, -25.43)
    assert "+proj=aeqd" in s and "+lat_0=-25.430000" in s and "+lon_0=-49.270000" in s
    assert ana_est.OUT_CRS == "EPSG:4674"
