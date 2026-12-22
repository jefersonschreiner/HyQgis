"""Rede via QGIS (respeita proxy/autenticação configurados no QGIS)."""
from __future__ import annotations
from urllib.parse import urlencode

from qgis.core import QgsBlockingNetworkRequest
from qgis.PyQt.QtCore import QByteArray, QUrl
from qgis.PyQt.QtNetwork import QNetworkRequest


def post_form(url: str, params: dict, feedback=None) -> bytes:
    req = QNetworkRequest(QUrl(url))
    req.setHeader(QNetworkRequest.KnownHeaders.ContentTypeHeader,
                  "application/x-www-form-urlencoded")
    blk = QgsBlockingNetworkRequest()
    err = blk.post(req, QByteArray(urlencode(params).encode()), True, feedback)
    ok = getattr(QgsBlockingNetworkRequest, "ErrorCode", QgsBlockingNetworkRequest).NoError
    if err != ok:
        raise RuntimeError(f"Falha de rede: {blk.errorMessage()}")
    return bytes(blk.reply().content())


def get(url: str, params: dict | None = None, feedback=None) -> bytes:
    """GET com query string; levanta RuntimeError em erro de rede/HTTP."""
    q = QUrl(f"{url}?{urlencode(params)}" if params else url)
    blk = QgsBlockingNetworkRequest()
    err = blk.get(QNetworkRequest(q), True, feedback)
    ok = getattr(QgsBlockingNetworkRequest, "ErrorCode", QgsBlockingNetworkRequest).NoError
    if err != ok:
        raise RuntimeError(f"Falha de rede: {blk.errorMessage()}")
    return bytes(blk.reply().content())
