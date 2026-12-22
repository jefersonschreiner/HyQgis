"""Algoritmo: estatísticas descritivas de vazão a partir de CSVs do HidroWeb."""
import re
from pathlib import Path

from qgis.core import (
    Qgis,
    QgsFeature,
    QgsFeatureSink,
    QgsField,
    QgsFields,
    QgsProcessingAlgorithm,
    QgsProcessingException,
    QgsProcessingParameterFeatureSink,
    QgsProcessingParameterFile,
    QgsProcessingParameterNumber,
)

from ..core import stats
from ..core.hm import hymodel
from ..utils.qt import field_type, num_type, src_type

_COD = re.compile(r"(\d{7,8})")


def _br(v, nd=3):
    return f"{v:.{nd}f}".replace(".", ",")


class EstatVazao(QgsProcessingAlgorithm):
    INPUT = "INPUT"
    MIN_DIAS = "MIN_DIAS"
    OUTPUT = "OUTPUT"

    def name(self):
        return "estat_vazao"

    def displayName(self):  # noqa: N802
        return "Estatísticas descritivas de vazão"

    def group(self):
        return "Estações"

    def groupId(self):  # noqa: N802
        return "estacoes"

    def shortHelpString(self):  # noqa: N802
        return (
            "Lê um CSV de vazão do HidroWeb (baixado pelo HyQgis ou exportado do "
            "portal) e calcula estatísticas descritivas: período, dias com dado, % de "
            "falhas, anos com dado e anos completos, média, mínima e máxima diárias "
            "(com datas) e permanências empíricas Q50, Q90 e Q95.<br>"
            "Permanências: todos os dias observados do período, quantil linear "
            "(Flow.flow_duration da Hymodel). Dia com dado bruto e consistido: vale o "
            "consistido.<br>"
            "Para várias estações, use 'Executar como processo em lote'."
        )

    def createInstance(self):  # noqa: N802
        return EstatVazao()

    def initAlgorithm(self, config=None):  # noqa: N802
        self.addParameter(QgsProcessingParameterFile(
            self.INPUT, "CSV de vazão (HidroWeb)", extension="csv"))
        self.addParameter(QgsProcessingParameterNumber(
            self.MIN_DIAS, "Mínimo de dias para ano completo", type=num_type("int"),
            defaultValue=350, minValue=1, maxValue=366))
        self.addParameter(QgsProcessingParameterFeatureSink(
            self.OUTPUT, "Estatísticas", src_type("table")))

    def processAlgorithm(self, parameters, context, feedback):  # noqa: N802
        path = Path(self.parameterAsFile(parameters, self.INPUT, context))
        min_dias = self.parameterAsInt(parameters, self.MIN_DIAS, context)
        hm = hymodel()
        feedback.pushInfo(f"Hymodel {hm.source}")
        try:
            s = hm.ImportCSV(kind="vazao").read(path)
            r = stats.describe(s, min_dias)
        except Exception as e:  # noqa: BLE001
            raise QgsProcessingException(f"{path.name}: {e}")
        m = _COD.search(path.stem)
        cod = m.group(1).zfill(8) if m else path.stem

        fields = QgsFields()
        fields.append(QgsField("codigo", field_type("str")))
        for n, k, _ in stats.FIELDS:
            fields.append(QgsField(n, field_type(k)))
        sink, dest = self.parameterAsSink(
            parameters, self.OUTPUT, context, fields, Qgis.WkbType.NoGeometry)
        if sink is None:
            raise QgsProcessingException("Não foi possível criar a tabela.")
        feat = QgsFeature(fields)
        feat.setAttributes([cod] + [r[n] for n, _, _ in stats.FIELDS])
        sink.addFeature(feat, QgsFeatureSink.FastInsert)

        feedback.pushInfo(f"Estação {cod}: {r['inicio']} a {r['fim']}, "
                          f"{_br(r['falhas_pct'], 1)} % de falhas, "
                          f"{r['anos_compl']}/{r['anos_dados']} anos completos")
        feedback.pushInfo(f"Qmédia {_br(r['q_media'])} | Q50 {_br(r['q50'])} | "
                          f"Q90 {_br(r['q90'])} | Q95 {_br(r['q95'])} m³/s")
        return {self.OUTPUT: dest}
