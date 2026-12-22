"""Atualiza a cópia vendorizada da Hymodel em hyqgis/ext/hymodel.

Uso (do diretório do HyQgis):
    python 03_SCRIPTS/sync_hymodel.py "C:/.../3.Python/Hymodel"

Copia só o subconjunto usado pelo plugin (common, hydrology.flow/_freq,
anadata) e reescreve os __init__ mínimos (sem Stoch e sem matplotlib).
Depois, rode os testes: python -m pytest 02_TESTS
"""
import re
import shutil
import sys
from pathlib import Path

ARQS = {
    "common": ["__init__.py", "units.py", "validation.py"],
    "hydrology": ["flow.py", "_freq.py"],
    "anadata": ["__init__.py", "hidroweb.py", "standardize.py"],
}


def main(src: str):
    src = Path(src)
    pkg = src / "hymodel" if (src / "hymodel").is_dir() else src
    dst = Path(__file__).resolve().parents[1] / "hyqgis" / "ext" / "hymodel"
    toml = (src / "pyproject.toml")
    ver = "?"
    if toml.exists():
        m = re.search(r'^version\s*=\s*"([^"]+)"', toml.read_text(encoding="utf-8"), re.M)
        ver = m.group(1) if m else ver
    for sub, files in ARQS.items():
        (dst / sub).mkdir(parents=True, exist_ok=True)
        for f in files:
            shutil.copy2(pkg / sub / f, dst / sub / f)
    lic = src / "LICENSE"
    if lic.exists():
        shutil.copy2(lic, dst / "LICENSE")
    (dst / "hydrology" / "__init__.py").write_text(
        "# Subconjunto vendorizado: apenas Flow (Stoch e módulos vazios ficam de fora).\n"
        "from .flow import *  # noqa: F401,F403\n", encoding="utf-8")
    init = (dst / "__init__.py").read_text(encoding="utf-8")
    init = re.sub(r'__version__ = "[^"]*"', f'__version__ = "{ver}"', init)
    (dst / "__init__.py").write_text(init, encoding="utf-8")
    print(f"Hymodel {ver} copiada para {dst}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
