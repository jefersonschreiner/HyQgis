"""Testes de integração com PyQGIS (sem rede: os transportes são substituídos).

Rodam no Python do QGIS (OSGeo4W Shell no Windows):  python -m pytest 02_TESTS
Sem PyQGIS disponível, são pulados.
"""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
qgis_core = pytest.importorskip("qgis.core")

from qgis.core import (  # noqa: E402
    QgsApplication,
    QgsFeature,
    QgsGeometry,
    QgsProcessingContext,
    QgsProcessingFeedback,
    QgsProject,
    QgsVectorLayer,
)

DATA = ROOT / "02_TESTS/data"


@pytest.fixture(scope="module")
def app():
    a = QgsApplication([], False)
    a.initQgis()
    from hyqgis.proc.provider import HyProvider

    prov = HyProvider()
    QgsApplication.processingRegistry().addProvider(prov)
    yield a
    QgsApplication.processingRegistry().removeProvider(prov)


def _run(alg_id, params):
    reg = QgsApplication.processingRegistry()
    alg = reg.createAlgorithmById(alg_id)
    assert alg is not None, alg_id
    ctx = QgsProcessingContext()
    ctx.setProject(QgsProject.instance())
    fb = QgsProcessingFeedback()
    res, ok = alg.run(params, ctx, fb)
    assert ok, res
    return res, ctx


def _poly(wkt, crs="EPSG:4674"):
    lyr = QgsVectorLayer(f"Polygon?crs={crs}", "reg", "memory")
    f = QgsFeature()
    f.setGeometry(QgsGeometry.fromWkt(wkt))
    lyr.dataProvider().addFeatures([f])
    return lyr


def test_algoritmos_registrados(app):
    ids = {a.id() for a in QgsApplication.processingRegistry().providerById("hyqgis").algorithms()}
    assert ids == {"hyqgis:buscar_estacoes", "hyqgis:baixar_series", "hyqgis:disponibilidade",
                   "hyqgis:estat_vazao"}


def test_buscar_com_buffer(app, monkeypatch):
    from hyqgis.proc import alg_est

    page = (DATA / "ana_est_p1.json").read_text(encoding="utf-8")
    p = json.loads(page)
    p["exceededTransferLimit"] = False
    monkeypatch.setattr(alg_est, "post_form", lambda url, prm, fb=None: json.dumps(p).encode())

    # Retângulo que contém só as duas pluviométricas de Curitiba (lon -49,30 e -49,27)
    reg = _poly("POLYGON((-49.32 -25.45, -49.25 -25.45, -49.25 -25.40, -49.32 -25.40, -49.32 -25.45))")
    res, ctx = _run("hyqgis:buscar_estacoes",
                    {"INPUT": reg, "TIPOS": [0, 1], "OPERANDO": False, "BUFFER_KM": 0,
                     "OUTPUT": "memory:"})
    out = ctx.getMapLayer(res["OUTPUT"])
    assert out.crs().authid() == "EPSG:4674"
    cods = sorted(f["codigo"] for f in out.getFeatures())
    assert cods == ["02549002", "02549006"]
    assert all(f["dist_km"] == 0 for f in out.getFeatures())

    # Com 20 km de buffer entra a fluviométrica de Piraquara (~11 km a leste)
    res, ctx = _run("hyqgis:buscar_estacoes",
                    {"INPUT": reg, "TIPOS": [0, 1], "OPERANDO": False, "BUFFER_KM": 20,
                     "OUTPUT": "memory:", "REGIAO": "memory:"})
    out = ctx.getMapLayer(res["OUTPUT"])
    d = {f["codigo"]: f["dist_km"] for f in out.getFeatures()}
    assert "65000910" in d and 5 < d["65000910"] < 20
    assert ctx.getMapLayer(res["REGIAO"]).featureCount() == 1


def test_baixar_e_disponibilidade(app, monkeypatch, tmp_path):
    from hyqgis.utils import net

    xml = (DATA / "ana_serie_65017006.xml").read_bytes()
    def fake_get(url, prm=None, fb=None):
        a, b = int(prm["dataInicio"][-4:]), int(prm["dataFim"][-4:])
        return xml if a <= 2002 and b >= 2001 else b'<DataSet xmlns="http://MRCS/"/>'

    monkeypatch.setattr(net, "get", fake_get)
    pts = QgsVectorLayer("Point?crs=EPSG:4674&field=codigo:string&field=tipo:string",
                         "est", "memory")
    f = QgsFeature(pts.fields())
    f.setAttributes(["65017006", "Fluviométrica"])
    f.setGeometry(QgsGeometry.fromWkt("POINT(-49.9 -25.5)"))
    pts.dataProvider().addFeatures([f])

    res, ctx = _run("hyqgis:baixar_series",
                    {"INPUT": pts, "CAMPO": "codigo", "TIPO": 0, "ANO_INI": 2000,
                     "ANO_FIM": 2003, "PASTA": str(tmp_path), "OUTPUT": "memory:"})
    resumo = list(ctx.getMapLayer(res["OUTPUT"]).getFeatures())
    assert resumo[0]["status"] == "ok" and resumo[0]["variavel"] == "vazao"
    assert (tmp_path / "65017006_vazao.csv").exists()

    fig = tmp_path / "disp.png"
    res, ctx = _run("hyqgis:disponibilidade",
                    {"PASTA": str(tmp_path), "TIPO": 0, "ANO_INI": 0, "ANO_FIM": 0,
                     "FIGURA": str(fig), "OUTPUT": "memory:"})
    rows = {f["ano"]: f["dias_valid"] for f in ctx.getMapLayer(res["OUTPUT"]).getFeatures()}
    assert rows == {2001: 31, 2002: 29}  # dez/2001 completo; jan/2002 com 2 falhas
    assert fig.stat().st_size > 1000

    res, ctx = _run("hyqgis:estat_vazao",
                    {"INPUT": str(tmp_path / "65017006_vazao.csv"), "MIN_DIAS": 350,
                     "OUTPUT": "memory:"})
    r = next(ctx.getMapLayer(res["OUTPUT"]).getFeatures())
    assert r["codigo"] == "65017006" and r["n_dias"] == 60
    assert r["q_max"] == pytest.approx(267.2) and r["q_min_data"] == "2001-12-31"
