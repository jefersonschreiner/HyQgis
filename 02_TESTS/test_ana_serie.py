"""Testes do core.ana_serie (registro real de dez/2001 da 65017006 + variações)."""
import sys
from datetime import date
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from hyqgis.core import ana_serie as S  # noqa: E402

XML = (ROOT / "02_TESTS/data/ana_serie_65017006.xml").read_bytes()


def test_parse():
    rows = S.parse_xml(XML, "vazao")
    assert len(rows) == 3
    r = rows[0]
    assert r["EstacaoCodigo"] == "65017006" and r["NivelConsistencia"] == "1"
    assert r["Data"] == "2001-12-01" and r["Vazao01"] == "243.44"


def test_parse_erro_html():
    with pytest.raises(S.ServiceError):
        S.parse_xml(b"<html><head><title>504 Gateway Time-out</title></head>", "vazao")


def test_chunks():
    assert list(S.chunks(2000, 2011, 5)) == [(2000, 2004), (2005, 2009), (2010, 2011)]


def test_year_range():
    hoje = date(2026, 12, 19)
    assert S.year_range({"plu_ini": "1937-01-01", "plu_fim": "1980-03-01"}, "chuva", hoje) == (1937, 1980)
    assert S.year_range({"plu_ini": "1937-01-01", "plu_fim": None}, "chuva", hoje) == (1937, 2026)
    assert S.year_range({"esc_ini": "1950-01-01", "esc_fim": "2000-01-01",
                         "desc_ini": None, "desc_fim": None}, "vazao", hoje) == (1950, 2000)
    assert S.year_range({}, "vazao", hoje) is None


def test_download_divide_e_cache(tmp_path):
    calls = []

    def fetch(url, prm):
        a, b = int(prm["dataInicio"][-4:]), int(prm["dataFim"][-4:])
        calls.append((a, b))
        if b - a >= 2:  # simula timeout em blocos longos
            return b"<html>504 Gateway Time-out</html>"
        return XML if a <= 2002 and b >= 2001 else b'<DataSet xmlns="http://MRCS/"/>'

    hoje = date(2026, 1, 1)
    rows = S.download(fetch, 65017006, "vazao", 2000, 2004, tmp_path, step=5, today=hoje)
    assert (2000, 2004) in calls and (2000, 2002) in calls and len(rows) == 3
    n = len(calls)
    rows2 = S.download(fetch, 65017006, "vazao", 2000, 2004, tmp_path, step=5, today=hoje)
    assert len(calls) == n and rows2 == rows  # tudo veio do cache
    assert S._runs([2000, 2001, 2003, 2004, 2005, 2006], 3) == [(2000, 2001), (2003, 2005), (2006, 2006)]


def test_csv_lido_pela_hymodel(tmp_path):
    pytest.importorskip("pandas")
    from hyqgis.ext.hymodel.anadata import ImportCSV

    path = S.write_csv(S.parse_xml(XML, "vazao"), tmp_path / "65017006_vazao.csv", "vazao")
    s = ImportCSV(kind="vazao").read(path)
    assert s.index[0].strftime("%Y-%m-%d") == "2001-12-01"
    assert s["2001-12-01"] == pytest.approx(240.0)   # nível 2 (consistido) prevalece
    assert s["2001-12-31"] == pytest.approx(19.5)
    assert s["2002-01-05"] != s["2002-01-05"]        # falha = NaN
    assert len(s) == 62


def test_estat_descritivas():
    pd = pytest.importorskip("pandas")
    from hyqgis.core import stats

    idx = pd.date_range("2000-01-01", "2001-12-31")
    s = pd.Series(range(1, len(idx) + 1), index=idx, dtype=float)
    s.iloc[10:20] = float("nan")
    r = stats.describe(s, 350)
    assert r["inicio"] == "2000-01-01" and r["fim"] == "2001-12-31"
    assert r["n_dias"] == len(idx) - 10 and r["falhas_pct"] == round(1000 / len(idx), 2)
    assert r["anos_dados"] == 2 and r["anos_compl"] == 2
    assert r["q_max"] == len(idx) and r["q_min"] == 1.0
    assert r["q95"] < r["q90"] < r["q50"]
