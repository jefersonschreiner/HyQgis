"""Processing provider do HyQgis: cada ferramenta vira um algoritmo aqui."""
from qgis.core import QgsProcessingProvider

from .alg_disp import Disponibilidade
from .alg_est import BuscarEstacoes
from .alg_serie import BaixarSeries
from .alg_stats import EstatVazao

# Registrar novos algoritmos nesta lista (classes QgsProcessingAlgorithm).
ALGS = [BuscarEstacoes, BaixarSeries, Disponibilidade, EstatVazao]


class HyProvider(QgsProcessingProvider):
    def id(self):
        return "hyqgis"

    def name(self):
        return "HyQgis"

    def longName(self):  # noqa: N802
        return "HyQgis - Hidrologia, Hidráulica e Mapas"

    def loadAlgorithms(self):  # noqa: N802
        for alg in ALGS:
            self.addAlgorithm(alg())
