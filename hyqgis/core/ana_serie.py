"""Séries históricas convencionais da ANA (webservice HidroSerieHistorica).

Serviço público, sem login: telemetriaws1.ana.gov.br/ServiceANA.asmx. Devolve
um registro por mês e nível de consistência, no layout "largo" do HidroWeb
(Vazao01..Vazao31, Chuva01..31, Cota01..31). O servidor é lento e estoura o
tempo com períodos longos, então a busca é feita em blocos de anos, com cache
em disco por bloco e divisão automática do bloco quando dá timeout.

Sem dependência do QGIS: o transporte é injetado (`fetch(url, params) -> bytes`).

Fontes: este módulo é a fonte padrão (sem login). O HidroWebService (API nova,
com cadastro na ANA) entra como outro módulo com a mesma saída (`rows` no layout
largo + `write_csv`), escolhido por parâmetro no algoritmo de download.
"""
from __future__ import annotations

import csv
import json
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import date
from pathlib import Path

URL = "https://telemetriaws1.ana.gov.br/ServiceANA.asmx/HidroSerieHistorica"
KINDS = {"cota": 1, "chuva": 2, "vazao": 3}
PREFIX = {"cota": "Cota", "chuva": "Chuva", "vazao": "Vazao"}
STEP = 5  # anos por requisição (reduzido automaticamente se der timeout)

# Campos de cabeçalho mantidos no CSV, na ordem do HidroWeb
HEAD = ["EstacaoCodigo", "NivelConsistencia", "Data"]


class ServiceError(RuntimeError):
    """Resposta inválida do servidor (HTML de erro, timeout 504, SQL timeout...)."""


def cod8(v) -> str:
    return str(int(v)).zfill(8)


def params(cod, kind: str, y0: int, y1: int) -> dict:
    return {
        "codEstacao": cod8(cod),
        "dataInicio": f"01/01/{y0}",
        "dataFim": f"31/12/{y1}",
        "tipoDados": str(KINDS[kind]),
        "nivelConsistencia": "",
    }


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def parse_xml(content: bytes, kind: str) -> list[dict]:
    """XML do serviço -> lista de registros mensais (dict com HEAD + dias + status)."""
    try:
        root = ET.fromstring(content)
    except ET.ParseError as e:
        snippet = content[:120].decode("utf-8", "replace").replace("\n", " ")
        raise ServiceError(f"Resposta não é XML ({e}): {snippet}") from None
    if _local(root.tag) != "DataSet":
        snippet = content[:120].decode("utf-8", "replace").replace("\n", " ")
        raise ServiceError(f"Resposta inesperada do servidor: {snippet}")
    p = PREFIX[kind]
    rows = []
    for el in root.iter():
        if _local(el.tag) != "SerieHistorica":
            continue
        d = {_local(c.tag): (c.text or "").strip() for c in el}
        dt = d.get("DataHora", "")[:10]  # 'AAAA-MM-DD hh:mm:ss'
        if not dt:
            continue
        row = {"EstacaoCodigo": d.get("EstacaoCodigo", ""),
               "NivelConsistencia": d.get("NivelConsistencia", ""),
               "Data": dt}
        for i in range(1, 32):
            row[f"{p}{i:02d}"] = d.get(f"{p}{i:02d}", "")
            row[f"{p}{i:02d}Status"] = d.get(f"{p}{i:02d}Status", "")
        rows.append(row)
    if not rows and b"Exception" in content[:2000]:
        raise ServiceError(content[:300].decode("utf-8", "replace"))
    return rows


def chunks(y0: int, y1: int, step: int = STEP):
    a = y0
    while a <= y1:
        b = min(a + step - 1, y1)
        yield a, b
        a = b + 1


def year_range(attrs: dict, kind: str, today: date | None = None):
    """Período provável a partir dos campos do buscador (None se não houver)."""
    today = today or date.today()
    keys = {"vazao": ("esc", "desc"), "cota": ("esc",), "chuva": ("plu",)}[kind]
    ini, fim, aberto = [], [], False
    for k in keys:
        a, b = attrs.get(f"{k}_ini"), attrs.get(f"{k}_fim")
        if not a:
            continue
        ini.append(int(str(a)[:4]))
        if b:
            fim.append(int(str(b)[:4]))
        else:
            aberto = True  # sem data de fim = ainda operando
    if not ini:
        return None
    y1 = today.year if aberto else max(fim)
    return min(ini), max(y1, min(ini))


def _runs(years, step):
    """Agrupa anos em blocos consecutivos de até `step` anos."""
    out = []
    for y in sorted(years):
        if out and y == out[-1][1] + 1 and y - out[-1][0] < step:
            out[-1][1] = y
        else:
            out.append([y, y])
    return [tuple(r) for r in out]


def download(fetch, cod, kind: str, y0: int, y1: int, cache_dir=None,
             step: int = STEP, log=None, today: date | None = None) -> list[dict]:
    """Baixa [y0, y1] em blocos de até `step` anos.

    Cache por ano (só anos encerrados, < ano atual): reexecutar só busca o que falta.
    Bloco com timeout/erro é dividido ao meio até chegar a 1 ano.
    """
    today = today or date.today()
    cache = Path(cache_dir) if cache_dir else None
    if cache:
        cache.mkdir(parents=True, exist_ok=True)

    def cfile(y):
        return cache / f"{cod8(cod)}_{kind}_{y}.json" if cache else None

    by_year: dict[int, list] = {}
    falta = []
    for y in range(y0, y1 + 1):
        f = cfile(y)
        if f and f.exists():
            by_year[y] = json.loads(f.read_text(encoding="utf-8"))
        else:
            falta.append(y)

    todo = _runs(falta, step)
    while todo:
        a, b = todo.pop(0)
        if log:
            log(f"{cod8(cod)} {kind}: {a}-{b}")
        try:
            part = parse_xml(fetch(URL, params(cod, kind, a, b)), kind)
        except ServiceError:
            if b > a:  # divide o bloco e tenta de novo
                mid = (a + b) // 2
                todo[:0] = [(a, mid), (mid + 1, b)]
                if log:
                    log(f"  timeout/erro; dividindo em {a}-{mid} e {mid + 1}-{b}")
                continue
            raise
        for y in range(a, b + 1):
            by_year[y] = [r for r in part if int(r["Data"][:4]) == y]
            f = cfile(y)
            if f and y < today.year:
                f.write_text(json.dumps(by_year[y], ensure_ascii=False), encoding="utf-8")

    rows = [r for y in sorted(by_year) for r in by_year[y]]
    rows.sort(key=lambda r: (r["Data"], r["NivelConsistencia"]))
    return rows


def _br(v: str) -> str:
    return v.replace(".", ",") if v else ""


def write_csv(rows: list[dict], path, kind: str) -> Path:
    """Grava no layout largo do HidroWeb (';' e vírgula decimal), legível pelo ImportCSV."""
    p = PREFIX[kind]
    days = [f"{p}{i:02d}" for i in range(1, 32)]
    cols = HEAD + days + [f"{d}Status" for d in days]
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(cols)
        for r in rows:
            y, m, d = r["Data"].split("-")
            out = [r["EstacaoCodigo"], r["NivelConsistencia"], f"{d}/{m}/{y}"]
            out += [_br(r.get(c, "")) for c in days]
            out += [r.get(f"{c}Status", "") for c in days]
            w.writerow(out)
    return path


def fetch_urllib(url: str, prm: dict, timeout: int = 90) -> bytes:
    """Transporte simples para uso fora do QGIS."""
    with urllib.request.urlopen(f"{url}?{urllib.parse.urlencode(prm)}", timeout=timeout) as r:
        return r.read()
