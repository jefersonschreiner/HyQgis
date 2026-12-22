"""Algoritmo: baixar séries históricas da ANA para as estações de uma camada."""
from datetime import date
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
    QgsProcessingParameterFeatureSource,
    QgsProcessingParameterField,
    QgsProcessingParameterFolderDestination,
    QgsProcessingParameterNumber,
)

from ..core import ana_serie
from ..utils import net
from ..utils.qt import field_type, num_type, src_type

_OPC = ["Automático (fluviométrica → vazão, pluviométrica → chuva)", "Vazão", "Cota", "Chuva"]
_KIND = [None, "vazao", "cota", "chuva"]
ANO_PADRAO = 1930  # início quando não há período no inventário nem informado


class BaixarSeries(QgsProcessingAlgorithm):
    INPUT = "INPUT"
    CAMPO = "CAMPO"
    TIPO = "TIPO"
    ANO_INI = "ANO_INI"
    ANO_FIM = "ANO_FIM"
    PASTA = "PASTA"
    OUTPUT = "OUTPUT"

    def name(self):
        return "baixar_series"

    def displayName(self):  # noqa: N802
        return "Baixar séries históricas ANA das estações"

    def group(self):
        return "Estações"

    def groupId(self):  # noqa: N802
        return "estacoes"

    def shortHelpString(self):  # noqa: N802
        return (
            "Baixa as séries convencionais (vazão, cota ou chuva) das estações da "
            "camada (use 'Somente feições selecionadas' para filtrar) pelo webservice "
            "público da ANA (HidroSerieHistorica, sem login).<br>"
            "Grava um CSV por estação no layout do HidroWeb (<i>codigo_variavel.csv</i>, "
            "';' e vírgula decimal), legível pelo ImportCSV da Hymodel e pelas demais "
            "ferramentas do HyQgis.<br>"
            "O servidor da ANA é lento: o download é feito em blocos de anos, com "
            "cache por ano em <i>_cache</i> dentro da pasta de saída. Rodar de novo só "
            "baixa o que falta. Ano inicial/final 0 = período do inventário (campos do "
            "buscador) ou, sem ele, 1930 até o ano atual."
        )

    def createInstance(self):  # noqa: N802
        return BaixarSeries()

    def initAlgorithm(self, config=None):  # noqa: N802
        self.addParameter(QgsProcessingParameterFeatureSource(
            self.INPUT, "Estações (pontos)", [src_type("point")]))
        self.addParameter(QgsProcessingParameterField(
            self.CAMPO, "Campo com o código da estação", defaultValue="codigo",
            parentLayerParameterName=self.INPUT))
        self.addParameter(QgsProcessingParameterEnum(
            self.TIPO, "Variável", options=_OPC, defaultValue=0))
        self.addParameter(QgsProcessingParameterNumber(
            self.ANO_INI, "Ano inicial (0 = automático)", type=num_type("int"),
            defaultValue=0, minValue=0))
        self.addParameter(QgsProcessingParameterNumber(
            self.ANO_FIM, "Ano final (0 = automático)", type=num_type("int"),
            defaultValue=0, minValue=0))
        self.addParameter(QgsProcessingParameterFolderDestination(
            self.PASTA, "Pasta de saída dos CSV"))
        self.addParameter(QgsProcessingParameterFeatureSink(
            self.OUTPUT, "Resumo do download", src_type("table")))

    @staticmethod
    def _kind_auto(attrs, cod):
        tipo = str(attrs.get("tipo") or "").lower()
        if tipo.startswith("pluvi"):
            return "chuva"
        if tipo.startswith("fluvi"):
            return "vazao"
        # sem campo 'tipo': pluviométricas têm código começando por 0 (lat/lon)
        return "chuva" if ana_serie.cod8(cod).startswith("0") else "vazao"

    def processAlgorithm(self, parameters, context, feedback):  # noqa: N802
        source = self.parameterAsSource(parameters, self.INPUT, context)
        if source is None:
            raise QgsProcessingException("Camada de estações inválida.")
        campo = self.parameterAsString(parameters, self.CAMPO, context)
        kind_fix = _KIND[self.parameterAsEnum(parameters, self.TIPO, context)]
        a_ini = self.parameterAsInt(parameters, self.ANO_INI, context)
        a_fim = self.parameterAsInt(parameters, self.ANO_FIM, context)
        pasta = Path(self.parameterAsString(parameters, self.PASTA, context))
        pasta.mkdir(parents=True, exist_ok=True)
        cache = pasta / "_cache"
        hoje = date.today()

        fields = QgsFields()
        for n, k in [("codigo", "str"), ("variavel", "str"), ("ano_ini", "int"),
                     ("ano_fim", "int"), ("n_meses", "int"), ("arquivo", "str"),
                     ("status", "str")]:
            fields.append(QgsField(n, field_type(k)))
        sink, dest = self.parameterAsSink(
            parameters, self.OUTPUT, context, fields, Qgis.WkbType.NoGeometry,
            source.sourceCrs())
        if sink is None:
            raise QgsProcessingException("Não foi possível criar o resumo.")

        def fetch(url, prm):
            if feedback.isCanceled():
                raise QgsProcessingException("Cancelado.")
            try:
                return net.get(url, prm, feedback)
            except RuntimeError as e:  # timeout/HTTP: deixa o core dividir o bloco
                raise ana_serie.ServiceError(str(e))

        feats = list(source.getFeatures())
        names = source.fields().names()
        if campo not in names:
            raise QgsProcessingException(f"Campo '{campo}' não existe na camada.")
        vistos = set()
        total = max(len(feats), 1)
        for i, f in enumerate(feats):
            if feedback.isCanceled():
                break
            attrs = dict(zip(names, f.attributes()))
            raw = attrs.get(campo)
            try:
                cod = ana_serie.cod8(raw)
            except (TypeError, ValueError):
                feedback.reportError(f"Código inválido: {raw!r}")
                continue
            kind = kind_fix or self._kind_auto(attrs, cod)
            if (cod, kind) in vistos:
                continue
            vistos.add((cod, kind))

            rng = ana_serie.year_range(attrs, kind, hoje)
            y0 = a_ini or (rng[0] if rng else ANO_PADRAO)
            y1 = a_fim or (rng[1] if rng else hoje.year)
            if y1 < y0:
                y0, y1 = y1, y0
            feedback.pushInfo(f"[{i + 1}/{len(feats)}] {cod} {kind} {y0}–{y1}")
            out = pasta / f"{cod}_{kind}.csv"
            status, n = "ok", 0
            try:
                rows = ana_serie.download(fetch, cod, kind, y0, y1, cache,
                                          log=feedback.pushInfo, today=hoje)
                n = len(rows)
                if rows:
                    ana_serie.write_csv(rows, out, kind)
                else:
                    status = "sem dados no período"
            except QgsProcessingException:
                raise
            except Exception as e:  # noqa: BLE001 - segue para a próxima estação
                status = f"erro: {e}"[:250]
                feedback.reportError(f"{cod}: {status}")
            feat = QgsFeature(fields)
            feat.setAttributes([cod, kind, y0, y1, n, str(out) if n else None, status])
            sink.addFeature(feat, QgsFeatureSink.FastInsert)
            feedback.setProgress(100.0 * (i + 1) / total)

        return {self.OUTPUT: dest, self.PASTA: str(pasta)}
