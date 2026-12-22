"""Algoritmo: diagrama de disponibilidade de dados a partir de CSVs do HidroWeb."""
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
    QgsProcessingParameterEnum,
    QgsProcessingParameterFeatureSink,
    QgsProcessingParameterFile,
    QgsProcessingParameterFileDestination,
    QgsProcessingParameterNumber,
)

from ..core import disp
from ..core.hm import hymodel
from ..utils.qt import field_type, folder_behavior, num_type, src_type

_KINDS = ["vazao", "cota", "chuva"]
_NOMES = {"vazao": "Vazão", "cota": "Cota", "chuva": "Chuva"}
_COD = re.compile(r"(\d{7,8})")


class Disponibilidade(QgsProcessingAlgorithm):
    PASTA = "PASTA"
    TIPO = "TIPO"
    ANO_INI = "ANO_INI"
    ANO_FIM = "ANO_FIM"
    FIGURA = "FIGURA"
    OUTPUT = "OUTPUT"

    def name(self):
        return "disponibilidade"

    def displayName(self):  # noqa: N802
        return "Diagrama de disponibilidade de dados"

    def group(self):
        return "Estações"

    def groupId(self):  # noqa: N802
        return "estacoes"

    def shortHelpString(self):  # noqa: N802
        return (
            "Lê os CSVs do HidroWeb de uma pasta (os baixados pelo HyQgis ou exportados "
            "do portal) e calcula, por estação e ano civil, a porcentagem de dias com "
            "dado. Quando há dado bruto e consistido no mesmo dia, vale o consistido "
            "(regra do ImportCSV da Hymodel).<br>"
            "Saídas: tabela (codigo, ano, dias_validos, dias_ano, pct) e figura "
            "ano × estação. Ano inicial/final 0 = período coberto pelos dados."
        )

    def createInstance(self):  # noqa: N802
        return Disponibilidade()

    def initAlgorithm(self, config=None):  # noqa: N802
        self.addParameter(QgsProcessingParameterFile(
            self.PASTA, "Pasta com os CSV", behavior=folder_behavior()))
        self.addParameter(QgsProcessingParameterEnum(
            self.TIPO, "Variável", options=[_NOMES[k] for k in _KINDS], defaultValue=0))
        self.addParameter(QgsProcessingParameterNumber(
            self.ANO_INI, "Ano inicial (0 = automático)", type=num_type("int"),
            defaultValue=0, minValue=0))
        self.addParameter(QgsProcessingParameterNumber(
            self.ANO_FIM, "Ano final (0 = automático)", type=num_type("int"),
            defaultValue=0, minValue=0))
        self.addParameter(QgsProcessingParameterFileDestination(
            self.FIGURA, "Figura", "PNG (*.png);;PDF (*.pdf);;SVG (*.svg)", optional=True))
        self.addParameter(QgsProcessingParameterFeatureSink(
            self.OUTPUT, "Disponibilidade anual", src_type("table")))

    def processAlgorithm(self, parameters, context, feedback):  # noqa: N802
        pasta = Path(self.parameterAsFile(parameters, self.PASTA, context))
        kind = _KINDS[self.parameterAsEnum(parameters, self.TIPO, context)]
        a_ini = self.parameterAsInt(parameters, self.ANO_INI, context) or None
        a_fim = self.parameterAsInt(parameters, self.ANO_FIM, context) or None
        fig = self.parameterAsFileOutput(parameters, self.FIGURA, context)

        hm = hymodel()
        feedback.pushInfo(f"Hymodel {hm.source}")
        def _match(p):
            stem = p.stem.lower()
            if p.name.startswith("_"):
                return False
            # CSV do HyQgis (<codigo>_<variavel>.csv) ou exportação sem sufixo
            return f"_{kind}" in stem or not any(f"_{k}" in stem for k in _KINDS)

        arquivos = sorted(p for p in pasta.glob("*.csv") if _match(p))
        series = {}
        for p in arquivos:
            if feedback.isCanceled():
                break
            m = _COD.search(p.stem)
            cod = m.group(1).zfill(8) if m else p.stem
            try:
                s = hm.ImportCSV(kind=kind).read(p)
            except Exception as e:  # noqa: BLE001
                feedback.reportError(f"{p.name}: {e}")
                continue
            if a_ini:
                s = s[s.index.year >= a_ini]
            if a_fim:
                s = s[s.index.year <= a_fim]
            series[cod] = s
        if not series:
            raise QgsProcessingException(f"Nenhum CSV de {kind} legível em {pasta}.")

        df = disp.table(series)
        fields = QgsFields()
        for n, k in [("codigo", "str"), ("ano", "int"), ("dias_valid", "int"),
                     ("dias_ano", "int"), ("pct", "float")]:
            fields.append(QgsField(n, field_type(k)))
        sink, dest = self.parameterAsSink(
            parameters, self.OUTPUT, context, fields, Qgis.WkbType.NoGeometry)
        if sink is None:
            raise QgsProcessingException("Não foi possível criar a tabela.")
        for r in df.itertuples(index=False):
            feat = QgsFeature(fields)
            feat.setAttributes([r.codigo, int(r.ano), int(r.dias_validos),
                                int(r.dias_ano), round(float(r.pct), 2)])
            sink.addFeature(feat, QgsFeatureSink.FastInsert)

        res = {self.OUTPUT: dest}
        if fig:
            disp.plot(df, fig, f"Disponibilidade de dados — {_NOMES[kind].lower()}")
            res[self.FIGURA] = fig
            feedback.pushInfo(f"Figura: {fig}")
        feedback.pushInfo(f"{len(series)} estações, {df['ano'].nunique()} anos.")
        return res
