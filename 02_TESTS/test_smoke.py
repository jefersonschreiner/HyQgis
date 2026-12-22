"""Teste mínimo: o core deve importar sem QGIS."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def test_core_import():
    import hyqgis.core  # noqa: F401
