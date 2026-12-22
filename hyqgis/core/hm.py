"""Carrega a Hymodel: versão instalada (>= 0.2) se houver, senão a vendorizada.

Em desenvolvimento, `pip install -e` da pasta da Hymodel no Python do QGIS faz
o plugin usar a versão editável; o usuário final usa a cópia em hyqgis/ext.
"""
from types import SimpleNamespace

MIN = (0, 2)
_HM = None


def _installed():
    from importlib.metadata import version

    v = version("hymodel")
    if tuple(int(x) for x in v.split(".")[:2]) < MIN:
        raise ImportError(f"hymodel {v} < {MIN}")
    from hymodel.anadata import ImportCSV
    from hymodel.hydrology.flow import Flow

    return SimpleNamespace(ImportCSV=ImportCSV, Flow=Flow, source=f"instalada {v}")


def _vendored():
    from ..ext.hymodel import __version__ as v
    from ..ext.hymodel.anadata import ImportCSV
    from ..ext.hymodel.hydrology.flow import Flow

    return SimpleNamespace(ImportCSV=ImportCSV, Flow=Flow, source=f"vendorizada {v}")


def hymodel():
    """Namespace com ImportCSV, Flow e `source` (qual cópia foi carregada)."""
    global _HM
    if _HM is None:
        try:
            _HM = _installed()
        except Exception:
            _HM = _vendored()
    return _HM
