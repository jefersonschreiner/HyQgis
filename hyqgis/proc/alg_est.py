"""Algoritmo: buscar estações da ANA dentro de um polígono (com buffer opcional)."""
import json

from qgis.core import (
    Qgis,
    QgsCoordinateReferenceSystem,
    QgsCoordinateTransform,
    QgsFeature,
    QgsFeatureSink,
    QgsField,
    QgsFields,
    QgsGeometry,
    QgsPointXY,
    QgsProcessingAlgorithm,
    QgsProcessingException,
    QgsProcessingParameterBoolean,
    QgsProcessingParameterEnum,
    QgsProcessingParameterFeatureSink,
    QgsProcessingParameterFeatureSource,
    QgsProcessingParameterNumber,
)

from ..core import ana_est
from ..utils.net import post_form
from ..utils.qt import field_type, num_type, src_type

_TIPO_KEYS = list(ana_est.TIPOS)  # [1, 2]
_SEGS = 16  # segmentos por quadrante no buffer


class BuscarEstacoes(QgsProcessingAlgorithm):
    INPUT = "INPUT"
    TIPOS = "TIPOS"
    OPERANDO = "OPERANDO"
    BUFFER = "BUFFER_KM"
    OUTPUT = "OUTPUT"
    REGIAO = "REGIAO"

    def name(self):
        return "buscar_estacoes"

    def displayName(self):  # noqa: N802
        return "Buscar estações ANA na região"

    def group(self):
        return "Estações"

    def groupId(self):  # noqa: N802
        return "estacoes"

    def shortHelpString(self):  # noqa: N802
        return (
            "Consulta o inventário de estações da ANA (serviço SNIRH, Estações "
            "Hidrometeorológicas) e retorna, como pontos, as estações contidas nos "
            "polígonos de entrada, opcionalmente ampliados por um buffer em km.<br>"
            "Saída em SIRGAS 2000 (EPSG:4674). O campo dist_km é a distância da "
            "estação ao contorno original (0 = dentro).<br>"
            "Buffer e distâncias são calculados numa projeção Azimutal Equidistante "
            "centrada na região. Requer internet."
        )

    def createInstance(self):  # noqa: N802
        return BuscarEstacoes()

    def initAlgorithm(self, config=None):  # noqa: N802
        self.addParameter(QgsProcessingParameterFeatureSource(
            self.INPUT, "Região (polígono)", [src_type("polygon")]))
        self.addParameter(QgsProcessingParameterEnum(
            self.TIPOS, "Tipos de estação", options=[ana_est.TIPOS[k] for k in _TIPO_KEYS],
            allowMultiple=True, defaultValue=[0, 1]))
        self.addParameter(QgsProcessingParameterBoolean(
            self.OPERANDO, "Somente estações em operação", defaultValue=False))
        self.addParameter(QgsProcessingParameterNumber(
            self.BUFFER, "Buffer em torno da região (km, 0 = sem buffer)",
            type=num_type("double"), defaultValue=0.0, minValue=0.0))
        self.addParameter(QgsProcessingParameterFeatureSink(
            self.OUTPUT, "Estações", src_type("point")))
        self.addParameter(QgsProcessingParameterFeatureSink(
            self.REGIAO, "Região de busca (com buffer)", src_type("polygon"),
            optional=True, createByDefault=False))

    def processAlgorithm(self, parameters, context, feedback):  # noqa: N802
        source = self.parameterAsSource(parameters, self.INPUT, context)
        if source is None:
            raise QgsProcessingException("Camada de região inválida.")
        tipos = [_TIPO_KEYS[i] for i in self.parameterAsEnums(parameters, self.TIPOS, context)]
        if not tipos:
            raise QgsProcessingException("Selecione ao menos um tipo de estação.")
        operando = self.parameterAsBoolean(parameters, self.OPERANDO, context)
        buf_m = self.parameterAsDouble(parameters, self.BUFFER, context) * 1000.0

        tctx = context.transformContext()
        crs_src = QgsCoordinateReferenceSystem(ana_est.SRC_CRS)  # serviço ANA
        crs_out = QgsCoordinateReferenceSystem(ana_est.OUT_CRS)  # saída

        # 1) Região unificada, na projeção métrica local
        xf_in = QgsCoordinateTransform(source.sourceCrs(), crs_src, tctx)
        geoms = []
        for f in source.getFeatures():
            g = QgsGeometry(f.geometry())
            if g.isEmpty():
                continue
            g.transform(xf_in)
            geoms.append(g)
        if not geoms:
            raise QgsProcessingException("A camada de região não tem polígonos.")
        reg_geo = QgsGeometry.unaryUnion(geoms).makeValid()
        c = reg_geo.centroid().asPoint()
        crs_m = QgsCoordinateReferenceSystem.fromProj(ana_est.aeqd_proj(c.x(), c.y()))
        if not crs_m.isValid():
            raise QgsProcessingException("Falha ao criar a projeção local (AEQD).")
        geo2m = QgsCoordinateTransform(crs_src, crs_m, tctx)
        m2geo = QgsCoordinateTransform(crs_m, crs_src, tctx)
        geo2out = QgsCoordinateTransform(crs_src, crs_out, tctx)

        reg_m = QgsGeometry(reg_geo)
        reg_m.transform(geo2m)
        busca_m = reg_m.buffer(buf_m, _SEGS) if buf_m > 0 else QgsGeometry(reg_m)
        busca_geo = QgsGeometry(busca_m)
        busca_geo.transform(m2geo)

        r = busca_geo.boundingBox()
        bbox = (r.xMinimum(), r.yMinimum(), r.xMaximum(), r.yMaximum())
        eng_busca = QgsGeometry.createGeometryEngine(busca_m.constGet())
        eng_busca.prepareGeometry()
        eng_reg = QgsGeometry.createGeometryEngine(reg_m.constGet())
        eng_reg.prepareGeometry()
        if buf_m > 0:
            feedback.pushInfo(f"Buffer de {buf_m / 1000:g} km aplicado.")

        # 2) Saídas
        fields = QgsFields()
        for name, _, kind in ana_est.FIELDS:
            fields.append(QgsField(name, field_type("float" if kind == "float" else "str")))
        fields.append(QgsField("dist_km", field_type("float")))
        sink, dest = self.parameterAsSink(
            parameters, self.OUTPUT, context, fields, Qgis.WkbType.Point, crs_out)
        if sink is None:
            raise QgsProcessingException("Não foi possível criar a saída.")

        results = {self.OUTPUT: dest}
        rf = QgsFields()
        rf.append(QgsField("buffer_km", field_type("float")))
        rsink, rdest = self.parameterAsSink(
            parameters, self.REGIAO, context, rf, Qgis.WkbType.MultiPolygon, crs_out)
        if rsink is not None:
            g = QgsGeometry(busca_geo)
            g.transform(geo2out)
            g.convertToMultiType()
            feat = QgsFeature(rf)
            feat.setGeometry(g)
            feat.setAttributes([buf_m / 1000.0])
            rsink.addFeature(feat, QgsFeatureSink.FastInsert)
            results[self.REGIAO] = rdest

        # 3) Consulta paginada + filtro ponto-no-polígono
        def fetch(params):
            if feedback.isCanceled():
                raise QgsProcessingException("Cancelado.")
            feedback.pushInfo(f"Consultando ANA (offset {params['resultOffset']})...")
            return json.loads(post_form(ana_est.URL, params, feedback))

        where = ana_est.build_where(tipos, operando)
        n_box = n_in = 0
        try:
            for x, y, attrs in ana_est.iter_rows(fetch, bbox, where):
                n_box += 1
                pt_m = QgsGeometry.fromPointXY(QgsPointXY(x, y))
                pt_m.transform(geo2m)
                if not eng_busca.intersects(pt_m.constGet()):
                    continue
                dist = 0.0 if eng_reg.intersects(pt_m.constGet()) \
                    else eng_reg.distance(pt_m.constGet()) / 1000.0
                pt_out = QgsGeometry.fromPointXY(QgsPointXY(x, y))
                pt_out.transform(geo2out)
                feat = QgsFeature(fields)
                feat.setGeometry(pt_out)
                feat.setAttributes(
                    [attrs[name] for name, _, _ in ana_est.FIELDS] + [round(dist, 3)])
                sink.addFeature(feat, QgsFeatureSink.FastInsert)
                n_in += 1
        except RuntimeError as e:
            raise QgsProcessingException(str(e))

        feedback.pushInfo(
            f"{n_box} estações no retângulo envolvente, {n_in} na região de busca.")
        return results
