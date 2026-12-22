# HyQgis

Plugin QGIS para estudos hidrológicos, hidráulicos e confecção de mapas.

## Estrutura

| Pasta | Conteúdo |
|---|---|
| `hyqgis/` | Pacote do plugin (é o que o QGIS carrega) |
| `hyqgis/core/` | Cálculo puro, sem `qgis` (testável com pytest) |
| `hyqgis/proc/` | Processing provider e algoritmos |
| `hyqgis/gui/` | Diálogos/docks |
| `hyqgis/maps/` | Layouts, simbologia, exportação de mapas |
| `hyqgis/utils/` | Utilitários comuns (rede do QGIS, compatibilidade Qt5/Qt6) |
| `hyqgis/ext/hymodel/` | Hymodel 0.2.0 vendorizada (só common, flow e anadata) |
| `00_DOCS/` | Notas técnicas, referências, decisões |
| `01_DATA/` | Dados de teste (rasters/vetores pesados fora do git) |
| `02_TESTS/` | Testes pytest |
| `03_SCRIPTS/` | Scripts de apoio (deploy no perfil do QGIS) |

O pacote do plugin não usa prefixo numérico porque um nome de pacote Python não pode começar com dígito.

## Desenvolvimento

1. `powershell -ExecutionPolicy Bypass -File 03_SCRIPTS\link_plugin.ps1`
2. Abrir o QGIS, ativar **HyQgis** em Complementos (recomendado: plugin *Plugin Reloader*).
3. Testes: `python -m pytest 02_TESTS` no OSGeo4W Shell (roda também os testes de integração com PyQGIS; fora do QGIS eles são pulados).

### Hymodel

O plugin usa a Hymodel instalada no Python do QGIS se ela for >= 0.2 (ex.: `pip install -e` da sua pasta da Hymodel, para desenvolver as duas juntas) e, se não houver, a cópia em `hyqgis/ext/hymodel`. O log de cada ferramenta diz qual foi usada. Para atualizar a cópia: `python 03_SCRIPTS/sync_hymodel.py <pasta da Hymodel>`.

## Ferramentas

### Estações > Buscar estações ANA na região (`hyqgis:buscar_estacoes`)

Recebe uma camada de polígonos (qualquer CRS) e devolve os pontos das estações da ANA contidas nela (ou no buffer), com código de 8 dígitos, tipo, situação, rio, município, responsável/operadora e períodos de operação.

- Fonte: serviço ArcGIS REST do SNIRH, camada *Estações Hidrometeorológicas* (inventário HidroWeb, ~41 mil estações, EPSG:4326). Não exige login.
- Consulta pelo retângulo envolvente, paginada (1000 por página), e filtra ponto-no-polígono localmente.
- Filtros: tipo (fluviométrica/pluviométrica) e "somente em operação".
- Buffer opcional em km em torno da região; `dist_km` = distância ao contorno original (0 = dentro). Buffer e distâncias calculados numa Azimutal Equidistante centrada na região.
- Saída opcional com o polígono da região de busca (útil para conferir o buffer).
- Saída em SIRGAS 2000 (EPSG:4674); nomes de campo com até 10 caracteres (compatível com shapefile).

### Estações > Baixar séries históricas ANA das estações (`hyqgis:baixar_series`)

Recebe a camada de pontos (por exemplo, a saída do buscador; respeita "somente feições selecionadas") e grava um CSV por estação no layout do HidroWeb (`<codigo>_<variavel>.csv`, `;` e vírgula decimal).

- Fonte padrão: webservice público `HidroSerieHistorica` da ANA (sem login). O servidor é lento e dá timeout em períodos longos: busca em blocos de 5 anos, dividindo o bloco ao meio quando falha, com cache por ano em `_cache/` (reexecutar só baixa o que falta).
- Variável automática pelo campo `tipo` (fluviométrica → vazão, pluviométrica → chuva) ou fixa (vazão, cota, chuva).
- Período automático pelos campos de período do buscador; ou anos informados.
- HidroWebService (API nova, com cadastro): previsto como segunda fonte.

### Estações > Diagrama de disponibilidade de dados (`hyqgis:disponibilidade`)

Lê os CSVs de uma pasta e calcula, por estação e ano civil, a % de dias com dado (dia com bruto e consistido: vale o consistido). Saídas: tabela longa (`codigo, ano, dias_valid, dias_ano, pct`) e figura ano × estação (PNG/PDF/SVG) em classes: sem dado, < 50 %, 50–80 %, 80–95 %, ≥ 95 %.

### Estações > Estatísticas descritivas de vazão (`hyqgis:estat_vazao`)

A partir de um CSV de vazão: período, dias com dado, % de falhas, anos com dado e anos completos (≥ mínimo de dias, padrão 350), média, mínima e máxima diárias com datas, Q50/Q90/Q95 empíricas (todos os dias observados, quantil linear). Q7,10, Qmax,T e Qmld ficam para uma etapa própria. Para várias estações, "Executar como processo em lote".
