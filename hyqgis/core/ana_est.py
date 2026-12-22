"""Inventário de estações da ANA via serviço ArcGIS REST do SNIRH.

Fonte: camada "Estações Hidrometeorológicas" (MapServer/0) publicada pela ANA
no portal SNIRH, ~41 mil estações fluviométricas e pluviométricas, EPSG:4326.
Módulo sem dependência do QGIS: monta a consulta, pagina e normaliza atributos.
O transporte HTTP é injetado (`fetch`), para usar a rede do QGIS no plugin e
urllib em scripts/testes.
"""
from __future__ import annotations

import json
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

URL = (
    "https://portal1.snirh.gov.br/server/rest/services/"
    "Esta%C3%A7%C3%B5es_Hidrometeorol%C3%B3gicas_SNIRH/MapServer/0/query"
)
SRC_CRS = "EPSG:4326"
PAGE = 1000  # maxRecordCount do serviço
TIPOS = {1: "Fluviométrica", 2: "Pluviométrica"}

# (campo de saída <= 10 caracteres p/ shapefile, campo da ANA, tipo)
FIELDS = [
    ("codigo", "Codigo", "cod"),
    ("nome", "Nome", "str"),
    ("tipo", "TipoEstacao", "str"),
    ("operando", "Operando", "str"),
    ("lat", "Latitude", "float"),
    ("lon", "Longitude", "float"),
    ("altitude", "Altitude", "float"),
    ("area_dren", "AreaDrenagem", "float"),
    ("rio", "Rio", "str"),
    ("municipio", "Municipio", "str"),
    ("uf", "UF", "str"),
    ("bacia", "Bacia", "str"),
    ("subbacia", "SubBacia", "str"),
    ("resp_sigla", "ResponsavelSigla", "str"),
    ("oper_sigla", "OperadoraSigla", "str"),
    ("telemetr", "EstacaoTelemetrica", "str"),
    ("plu_ini", "PluviometroConvencionalInicio", "date"),
    ("plu_fim", "PluviometroConvencionalFim", "date"),
    ("esc_ini", "EscalaNivelInicio", "date"),
    ("esc_fim", "EscalaNivelFim", "date"),
    ("desc_ini", "MedicaoDescargaLiquidaInicio", "date"),
    ("desc_fim", "MedicaoDescargaLiquidaInicioFim", "date"),  # nome original da ANA
    ("atualiz", "DataAlteracao", "date"),
]

_EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)


def build_where(tipos=(1, 2), operando: bool = False) -> str:
    tipos = sorted({int(t) for t in tipos})
    if not tipos:
        raise ValueError("Selecione ao menos um tipo de estação.")
    where = f"TipoEstacaoCodigo IN ({','.join(map(str, tipos))})"
    if operando:
        where += " AND Operando = 'Sim'"
    return where


def query_params(bbox, where: str, offset: int = 0, n: int = PAGE) -> dict:
    """bbox = (xmin, ymin, xmax, ymax) em EPSG:4326."""
    xmin, ymin, xmax, ymax = bbox
    return {
        "where": where,
        "geometry": f"{xmin},{ymin},{xmax},{ymax}",
        "geometryType": "esriGeometryEnvelope",
        "inSR": "4326",
        "spatialRel": "esriSpatialRelIntersects",
        "outFields": ",".join(src for _, src, _ in FIELDS),
        "returnGeometry": "true",
        "outSR": "4326",
        "orderByFields": "Codigo",
        "resultOffset": str(offset),
        "resultRecordCount": str(n),
        "f": "json",
    }


def ms_to_date(v):
    """Data ArcGIS (ms desde 1970, pode ser negativa) -> 'AAAA-MM-DD'."""
    if v is None:
        return None
    return (_EPOCH + timedelta(milliseconds=v)).date().isoformat()


def cod8(v) -> str:
    """Código ANA com 8 dígitos (pluviométricas perdem o zero à esquerda no serviço)."""
    return str(int(v)).zfill(8)


def norm(attrs: dict) -> dict:
    out = {}
    for name, src, kind in FIELDS:
        v = attrs.get(src)
        if v is None or v == "":
            out[name] = None
        elif kind == "cod":
            out[name] = cod8(v)
        elif kind == "date":
            out[name] = ms_to_date(v)
        elif kind == "float":
            out[name] = float(v)
        else:
            out[name] = str(v).strip()
    return out


def parse_page(js: dict):
    """Resposta JSON -> (lista de (lon, lat, atributos), há mais páginas?)."""
    if "error" in js:
        err = js["error"]
        raise RuntimeError(f"Serviço ANA/SNIRH: {err.get('code')} {err.get('message')}")
    rows = []
    for f in js.get("features", []):
        a = f.get("attributes", {})
        g = f.get("geometry") or {}
        x, y = g.get("x", a.get("Longitude")), g.get("y", a.get("Latitude"))
        if x is None or y is None:
            continue
        rows.append((float(x), float(y), norm(a)))
    return rows, bool(js.get("exceededTransferLimit"))


def iter_rows(fetch, bbox, where: str, max_pages: int = 100):
    """Percorre todas as páginas. `fetch(params: dict) -> dict` faz o POST."""
    offset = 0
    for _ in range(max_pages):
        rows, more = parse_page(fetch(query_params(bbox, where, offset)))
        yield from rows
        if not more or not rows:
            return
        offset += len(rows)
    raise RuntimeError("Limite de páginas atingido; reduza a região.")


def fetch_urllib(params: dict, timeout: int = 60) -> dict:
    """Transporte simples p/ uso fora do QGIS (scripts, testes de integração)."""
    data = urllib.parse.urlencode(params).encode()
    req = urllib.request.Request(URL, data=data, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


OUT_CRS = "EPSG:4674"  # SIRGAS 2000, padrão de saída do HyQgis


def aeqd_proj(lon: float, lat: float) -> str:
    """PROJ de uma Azimutal Equidistante local (metros), centrada na região.

    Usada para buffer e distâncias: distâncias a partir do centro são exatas e o
    erro cresce devagar com o afastamento, sem depender de fuso UTM.
    """
    return (f"+proj=aeqd +lat_0={lat:.6f} +lon_0={lon:.6f} +x_0=0 +y_0=0 "
            "+ellps=GRS80 +units=m +no_defs")
