"""HyQgis: plugin QGIS para estudos hidrológicos/hidráulicos e mapas."""


def classFactory(iface):  # noqa: N802 (nome exigido pelo QGIS)
    from .plugin import HyQgis

    return HyQgis(iface)
