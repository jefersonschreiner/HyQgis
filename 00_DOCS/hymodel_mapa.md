# Hymodel → HyQgis: mapa da biblioteca e ideias de ferramentas

Base analisada: GitHub `jefersonschreiner/Hymodel` (commit `9191780`, "chore: v0.2.0"), igual ao wheel `hymodel-0.2.0` do PyPI. Somente leitura, nada foi alterado. Os 95 testes do repositório passam (Python 3.11, numpy/scipy/pandas atuais).

## 1. O que existe de fato

| Módulo | Estado | Conteúdo público |
|---|---|---|
| `hydrology.flow` (876 linhas) | **Maduro, testado** | `Flow(series, start_month=10, start_day=1, min_days_per_year=350, station=None)`; métodos `annual_extremes`, `annual_minima`, `annual_maxima`, `min_flow` (Qd,T), `max_flow` (Qmax d,T), `flow_duration` (Qp, modo período/anual, mensal/sazonal via `months`), `qx`, `permanence`, `permanence_curve`, `mean_flow` (Qmld anual/diária). Resultados `FlowResult`, `DurationResult`, `MeanFlowResult` com `to_frame()`; `results_table`, `to_csv`/`read_csv` (layout fixo `TABLE_COLUMNS`, `;` e vírgula decimal). Aliases `LowFlow`, `LowFlowResult`. |
| `hydrology._freq` (503) | Maduro (interno) | Ajuste por L-momentos, momentos e MLE: Weibull 3p (mín.), Gumbel mín./máx., GEV / GEV-mín., lognormal, LP3. KS com p-valor por bootstrap paramétrico, IC do quantil por bootstrap. |
| `hydrology.stochastic` (389) | Maduro, testado | `Stoch.ar_p`, `ar_p_skewed`, `arma`, `sarima`, `fit_ar` (Yule-Walker). `seed`, `init_value`. |
| `anadata` (403) | Funcional | `ImportCSV(kind='vazao'|'cota'|'chuva', station, consistency)` → `pd.Series` diária com NaN nas falhas; lê formato longo e largo (Vazao01..31), detecta separador/decimal/encoding/preâmbulo. `read_csv_hidroweb`, utilitários `standardize`. |
| `examples/hidroweb_workflow.py` | **Protótipo** (não é módulo) | Cliente do HidroWebService da ANA: token, inventário, download ano a ano com cache JSON, conversão para série diária via `ImportCSV._read_wide`, relatório Q50/Q90/Q95, Q7,10, Qmax,100. O docstring diz que vira `hymodel.anadata.api`. |
| `analysis.metrics` (24) | Simples | `rmse`, `nash_sutcliffe`, `kge`, `pbias` (sem tratamento de NaN). |
| `analysis.plots` (48) | Simples | `plot_hidrograma`, `plot_curva_permanencia`, `plot_secao_transversal` (trapezoidal desenha retângulo, ignora `z`). |
| `common` (103) | Simples | Constantes (`G`, `GAMMA_AGUA`, `RHO_AGUA`, `NU_AGUA`), conversões de unidade, `check_*`. |
| `hydraulics`, `hydrosedimentology`, `hydrology.{rainfall, regionalization, water_balance, deterministic}`, `analysis.{frequency, statistics, reports}` | **Vazios** (arquivos de 0 bytes) | Nada utilizável ainda. |

**Dependências:** numpy ≥ 1.21, scipy ≥ 1.7, pandas ≥ 1.3, matplotlib ≥ 3.4. Python ≥ 3.9. Puro Python, sem extensões compiladas.

### Pontos de atenção encontrados (para corrigir na Hymodel, não no plugin)

- `hymodel.__version__` ainda é `'0.1.0'` (o pyproject e o PyPI estão em 0.2.0); o README também fala em v0.1.0.
- `hymodel/__init__.py` não importa `anadata` (funciona com `import hymodel.anadata`, mas não aparece em `hymodel.anadata` após só `import hymodel`).
- `import hymodel` carrega `analysis.plots`, que importa `matplotlib.pyplot` no topo. Dentro do QGIS isso funciona, mas é custo de import e escolhe backend; no plugin é melhor importar só `hymodel.hydrology.flow` / `hymodel.anadata`.
- `metrics` sem `nan`-safe; `plot_secao_transversal` trapezoidal incorreto.
- O cliente HidroWebService usa `ImportCSV._read_wide` (método privado) — vale promover a API pública antes de o plugin depender dele.

## 2. Ideias de ferramentas para o plugin

Esforço: **P** ≈ até 1 dia, **M** ≈ 2–4 dias, **G** ≈ 1–2 semanas (inclui algoritmo Processing, testes do core e doc).

| # | Ferramenta (grupo Processing) | O que faz | Usa da Hymodel | Esforço | Comentário |
|---|---|---|---|---|---|
| 1 | **Estatísticas de vazão de uma estação** (Estações) | Entrada: CSV HidroWeb (+ código). Saída: tabela com Q7,10, Q95/Q90/Q50, Qmld, Qmax,T, IC, KS, anos usados/descartados; opcional CSV no layout `TABLE_COLUMNS`. Parâmetros: distribuição, método, início do ano hidrológico, mín. dias/ano. | `ImportCSV`, `Flow`, `results_table` | **P** | Menor caminho até algo útil; quase só cola de parâmetros. |
| 2 | **Download de séries HidroWeb** das estações da camada | Pega os pontos do buscador já existente e baixa as séries (vazão/cota/chuva) via HidroWebService, com cache em disco e credenciais no `QgsAuthManager`. | Protótipo `hidroweb_workflow.py` + `ImportCSV` | **M** (G se fizer o módulo `anadata.api` na Hymodel antes) | Recomendo levar o cliente para a Hymodel (`anadata.api`) com transporte injetável, igual ao `ana_est.py` do plugin, e o plugin só passar o `fetch` da rede do QGIS. |
| 3 | **Estatísticas em lote → atributos da camada** | Para cada estação da camada (com CSV local ou baixado), grava `q710`, `q95`, `qmld`, `qmax100`, `n_anos`, `falhas_%` nos pontos. Base para mapas temáticos (vazão específica L/s·km², disponibilidade). | `Flow` + 1 e 2 | **M** | Conecta direto com `maps/` (simbologia graduada). |
| 4 | **Diagrama de disponibilidade de dados** | Para as estações selecionadas, gráfico/tabela ano × estação com % de dias válidos e nível de consistência; ajuda a escolher estações e período comum. | `ImportCSV`, `Flow.missing_days`, `_year_table` (hoje interno) | **P–M** | Muito útil na etapa de triagem; pediria expor um método público de completude anual na Hymodel. |
| 5 | **Transferência de vazões por área de drenagem** | Usuário desenha/seleciona a bacia do ponto de interesse; o plugin calcula a área (geodésica, EPSG:4674), pega a estação de referência e transfere Qref·(A/Aref)^n, com aviso fora da faixa 0,5–2 de razão de áreas. | Resultados do `Flow` | **P–M** | A Hymodel não tem isso; a regra é simples e pode morar em `hyqgis/core` ou, melhor, em `hymodel.hydrology.regionalization` (hoje vazio). |
| 6 | **Regionalização de vazões** (regressão Q = a·A^b, vazão específica por região homogênea) | Ajuste com as estações da camada, mapa de resíduos e aplicação a pontos/ottobacias. | `Flow` + módulo novo | **G** | Exige preencher `regionalization` na Hymodel primeiro; maior valor técnico, maior esforço. |
| 7 | **Curva de permanência e hidrograma da estação** | Gera PNG/HTML (e opcional no layout de mapa) a partir da série. | `Flow.permanence_curve`; `plots` atual é básico | **P** | Melhor desenhar no plugin (vírgula decimal, estilo do relatório) do que usar `analysis.plots` como está. |
| 8 | **Séries sintéticas** (AR/ARMA/SARIMA) a partir de uma estação | Ajusta `fit_ar` na série mensal e gera N séries. | `Stoch` | **P** | Pouca relação com SIG; mais natural como script/notebook que como ferramenta do QGIS. Baixa prioridade. |
| — | Hidráulica, hidrossedimentologia, chuva-vazão | — | Módulos vazios | — | Só depois de existirem na Hymodel. |

**Sequência sugerida:** 1 → 4 → 2 → 3 (dá um fluxo completo: buscar estações → baixar → triar → calcular → mapear). 5 entra em paralelo por ser barato. 6 é o passo seguinte de valor técnico.

## 3. Como integrar a dependência

O ponto favorável: as quatro dependências (numpy, scipy, pandas, matplotlib) já vêm no Python do QGIS (instalador standalone/OSGeo4W no Windows). A Hymodel em si é puro Python. Então a questão é só como entregar o pacote `hymodel`.

| Opção | Prós | Contras |
|---|---|---|
| **A. Vendorizar** em `hyqgis/ext/hymodel/` (cópia fixa de uma versão, só os subpacotes usados: `hydrology`, `anadata`, `common`) | Funciona em qualquer QGIS sem pip; versão travada e reprodutível; aceito no repositório oficial de plugins (licença MIT, sua). | Precisa de um script de sincronização (`03_SCRIPTS/sync_hymodel.ps1`) a cada release; import precisa ser relativo/isolado para não conflitar com um `hymodel` instalado pelo usuário. |
| **B. pip no Python do QGIS** (`python -m pip install hymodel` no OSGeo4W Shell, ou instalar na pasta do perfil a partir do plugin) | Sempre a versão do PyPI; sem código duplicado. | Usuário final precisa fazer um passo manual ou dar permissão de escrita; falha em instalações gerenciadas/corporativas; plugins que rodam pip na inicialização costumam ser mal vistos na revisão do repositório oficial. |
| **C. Híbrido**: tenta `import hymodel` instalado (≥ versão mínima) e cai no vendorizado | Desenvolvimento usa a versão editável (`pip install -e`) da sua pasta; usuário final usa a cópia. | Duas fontes possíveis: precisa logar qual foi carregada para não confundir resultados. |

**Recomendação:** C (na prática, A com fallback). No seu PC você trabalha com `pip install -e` da pasta `3.Python\Hymodel` no Python do OSGeo4W e vê mudanças da biblioteca na hora; o plugin distribuído leva `hyqgis/ext/hymodel` congelado na versão testada. Os cálculos ficam em `hyqgis/core` chamando a Hymodel, testáveis com pytest sem QGIS, como já é o padrão do projeto.
