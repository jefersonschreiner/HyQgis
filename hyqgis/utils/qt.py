"""Compatibilidade Qt5/Qt6 e versões do QGIS."""
from qgis.core import Qgis

if Qgis.QGIS_VERSION_INT >= 33800:
    from qgis.PyQt.QtCore import QMetaType

    _T = {"str": QMetaType.Type.QString, "float": QMetaType.Type.Double,
          "int": QMetaType.Type.Int}
else:
    from qgis.PyQt.QtCore import QVariant

    _T = {"str": QVariant.String, "float": QVariant.Double, "int": QVariant.Int}


def field_type(kind: str):
    return _T[kind]


_PST = getattr(Qgis, "ProcessingSourceType", None)  # QGIS >= 3.36


def src_type(kind: str):
    """'polygon' | 'point' | 'table' -> tipo de fonte do Processing."""
    if _PST is not None:
        return {"polygon": _PST.VectorPolygon, "point": _PST.VectorPoint,
                "table": _PST.Vector}[kind]
    from qgis.core import QgsProcessing

    return {"polygon": QgsProcessing.TypeVectorPolygon,
            "point": QgsProcessing.TypeVectorPoint,
            "table": QgsProcessing.TypeVector}[kind]


def num_type(kind: str):
    """'double' | 'int' -> tipo do QgsProcessingParameterNumber."""
    from qgis.core import QgsProcessingParameterNumber as N

    enum = getattr(Qgis, "ProcessingNumberParameterType", None)  # QGIS >= 3.36
    if enum is not None:
        return {"double": enum.Double, "int": enum.Integer}[kind]
    return {"double": N.Double, "int": N.Integer}[kind]


def folder_behavior():
    """Comportamento 'pasta' do QgsProcessingParameterFile."""
    enum = getattr(Qgis, "ProcessingFileParameterBehavior", None)  # QGIS >= 3.36
    if enum is not None:
        return enum.Folder
    from qgis.core import QgsProcessingParameterFile

    return QgsProcessingParameterFile.Folder
