# Design doc: Aba de Investimentos

2026-12-06 · versão editável: [Claude Doc](https://claude.ai/artifact/8iDUQG5eLfPQryqLScGW3F)

## Contexto e objetivo

O Securo ganha uma aba **Investimentos** que funciona como a carteira do Investidor10: o usuário registra compras, vendas e proventos, e vê a evolução do patrimônio investido, a rentabilidade e a comparação com índices.

Objetivos:

- Mostrar a **evolução do patrimônio** investido mês a mês, separando valor aplicado e valor de mercado.
- Exibir tudo em **real (BRL) ou dólar (USD)**, com um seletor, usando o câmbio de cada data.
- Comparar a **rentabilidade da carteira com índices**: CDI, IPCA, Ibovespa, IFIX, S&P 500 e dólar.
- Listar **ativos e posições** por classe (ações, FIIs, ETFs, BDRs, stocks, renda fixa, cripto) com preço médio, resultado e peso.
- Registrar e projetar **proventos** (dividendos, JCP, rendimentos).

Não é objetivo ter cotação em tempo real: preços com atraso de um dia (fechamento) bastam, vindos de APIs gratuitas.

## Referência: a carteira do Investidor10

A carteira do Investidor10 se organiza em um resumo com quatro números, gráficos de evolução e rentabilidade, e a lista de ativos por classe. A carteira de referência só abre com login e JavaScript, então esta seção descreve o produto como ele é conhecido publicamente; os detalhes devem ser conferidos na tela real.

| Bloco | O que mostra |
| --- | --- |
| Resumo | Patrimônio total, valor aplicado, variação (lucro) e rentabilidade; proventos recebidos nos últimos 12 meses |
| Evolução do patrimônio | Barras mensais com valor aplicado e ganho de capital empilhados, filtro de período |
| Rentabilidade | Linha da carteira contra CDI, IPCA, Ibovespa, IFIX e outros, acumulada no período; tabela de rentabilidade mês a mês por ano |
| Distribuição | Pizza por classe de ativo, por setor e por ativo |
| Ativos | Uma tabela por classe: ativo, quantidade, preço médio, preço atual, variação, saldo, % da carteira |
| Proventos | Barras mensais de proventos recebidos e a receber, por ativo; yield on cost |
| Lançamentos | Histórico de compras, vendas e eventos; importação da Área do Investidor da B3 por planilha |

## Escopo

O MVP entrega a aba Resumo completa em BRL e USD, a lista de ativos e os proventos de ações e FIIs; o restante vem depois.

| Item | MVP | Depois |
| --- | --- | --- |
| Evolução do patrimônio (aplicado + ganho) | Sim | |
| Alternância BRL / USD | Sim | |
| Rentabilidade vs CDI, IPCA, Ibovespa, S&P 500, dólar | Sim | IFIX, Selic, índices escolhidos por busca |
| Tabela de rentabilidade mês a mês | Sim | |
| Ativos por classe com preço médio e resultado | Sim | Detalhe do ativo com fundamentos |
| Histórico de preços (backfill) | Sim | |
| Proventos de ações e FIIs (automáticos) | Sim | Stocks americanos com imposto retido |
| Renda fixa privada (CDB, LCI, LCA) por taxa | | Sim |
| Cripto | | Sim |
| Importação da Área do Investidor da B3 | | Sim; hoje há importação por CSV de ordens |
| Metas de alocação e rebalanceamento | | Sim |
| Cálculo de IR e DARF | | Fora do escopo |

## Experiência: a aba Investimentos

A aba abre no **Resumo**, cuja peça central é o gráfico de evolução do patrimônio. Dois controles valem para a página toda: a **moeda** (BRL ou USD) e o **período** (12 meses, no ano, 2, 5 anos, desde o início, personalizado).

Sub-abas, na ordem:

1. **Resumo**
    - Cartões: patrimônio, valor aplicado, ganho de capital (R$ e %), rentabilidade no período, proventos em 12 meses.
    - Evolução do patrimônio: barras mensais com aplicado e ganho empilhados; alternar para linha diária.
    - Rentabilidade x índices: linha acumulada da carteira e dos índices escolhidos (CDI, IPCA, Ibovespa, IFIX, S&P 500, dólar), com chips para ligar e desligar cada um.
    - Tabela mês a mês: uma linha por ano, colunas jan–dez, ano e acumulado, com a carteira e o CDI.
    - Distribuição: rosca por classe; clique abre por ativo.
2. **Ativos**: uma tabela por classe (ações, FIIs, ETFs, BDRs, stocks, renda fixa, Tesouro, cripto) com quantidade, preço médio, preço atual, variação, saldo, % da carteira e % da classe. A linha abre o detalhe do ativo: gráfico de preço com as compras e vendas marcadas, lançamentos e proventos.
3. **Proventos**: barras mensais de recebidos e a receber, por tipo (dividendo, JCP, rendimento), tabela por ativo e yield on cost.
4. **Lançamentos**: compras, vendas, proventos e eventos (desdobramento, grupamento, bonificação), com criação manual e importação.

Na visão em USD os valores exibem `US$` e todos os gráficos, cartões e rentabilidades são recalculados em dólar. O modo de privacidade do Securo oculta os valores, como nas outras páginas.

## O que já existe no Securo

O módulo `assets` já cobre a maior parte do motor: lançamentos com preço médio, cotação diária via Yahoo, série de valor da carteira, rentabilidade TWR e MWR, e benchmarks CDI, Ibovespa e S&P 500. A aba Investimentos é sobretudo uma nova experiência sobre esse motor, mais quatro lacunas.

| Peça | Onde está | Situação |
| --- | --- | --- |
| Ativos, carteiras e lançamentos (compra, venda, desdobramento) | `models/asset.py`, `asset_group.py`, `asset_transaction.py` | Reaproveitar; quantidade com 8 casas (ADR 0061) |
| Preço médio, custo, lucro realizado | `asset_transaction_service._recompute` | Reaproveitar |
| Cotação diária (Yahoo) e Tesouro Direto | `providers/market_price.py`, `tesouro_direto.py`, job diário em `worker.py` | Reaproveitar; só busca o último preço |
| Série de valor da carteira, em qualquer moeda | `asset_service.get_portfolio_trend` | Reaproveitar; aceita `primary_currency="USD"` |
| Capital investido acumulado | `portfolio_invested_service.get_invested_capital` | Reaproveitar para “valor aplicado” |
| Rentabilidade TWR e MWR, até 5 benchmarks, métricas de risco | `portfolio_performance_service.py`, `components/portfolio-performance.tsx` | Reaproveitar |
| Benchmarks CDI (BCB SGS 12), Ibovespa e S&P 500 (Yahoo) | `providers/benchmark.py`, atrás de `PERFORMANCE_BENCHMARKS_ENABLED` (ADR 0025) | Reaproveitar; histórico só em cache de memória |
| Câmbio histórico | tabela `fx_rates`, Open Exchange Rates | Exige app id; datas com mais de 31 dias são amostradas por mês |
| Página `/assets` com posições, lançamentos e performance | `pages/assets.tsx` (4.104 linhas) | Base visual; será reorganizada |

Lacunas que este projeto fecha:

1. **Proventos**: não existem. `asset_transactions` só tem `buy`, `sell` e `split`, e o Pluggy descarta os rendimentos de propósito.
2. **Preços históricos**: o histórico de um ativo só começa quando ele passa a ser acompanhado; antes disso o gráfico usa o preço das compras. Uma carteira importada com 5 anos de compras fica com a evolução errada.
3. **IPCA, Selic e IFIX** como índices de comparação.
4. **Câmbio diário sem chave**: a visão em USD depende do Open Exchange Rates, que exige app id e amostra o passado por mês.

Também faltam: séries de índices persistidas (hoje refeitas a cada hora em memória), a tabela de rentabilidade mês a mês e a alternância BRL/USD na página toda.

## Fontes de dados gratuitas

Todas as cotações são de fechamento, buscadas uma vez por dia por jobs Celery e guardadas no banco; as telas nunca chamam APIs externas. O Yahoo Finance (via `yfinance`) e o SGS do Banco Central já são usados pelo Securo, e cobrem quase tudo: o projeto não adiciona nenhum host novo na primeira fase.

| Dado | Fonte | O que traz | Situação no Securo |
| --- | --- | --- | --- |
| Ações, FIIs, ETFs, BDRs (B3) | Yahoo Finance (`PETR4.SA`) | Fechamento diário, histórico completo, dividendos e desdobramentos | Integrado só para o último preço; falta buscar histórico e dividendos |
| Stocks e ETFs dos EUA | Yahoo Finance (`AAPL`, `VOO`) | Idem, em USD | Idem |
| Tesouro Direto | CSV do Tesouro Transparente | Preço unitário diário por título, desde a emissão | Integrado; só o último preço é usado, o histórico está no mesmo CSV |
| CDI | BCB SGS, série 12 | Taxa diária | Integrado como benchmark (`B3:DI`) |
| Selic | BCB SGS, série 11 | Taxa diária | Novo, mesmo cliente SGS |
| IPCA | BCB SGS, série 433 | Variação mensal | Novo, mesmo cliente SGS |
| Dólar (PTAX venda) | BCB SGS, série 1 | Cotação diária BRL/USD | Novo; dá câmbio diário sem chave do Open Exchange Rates |
| Ibovespa, S&P 500 | Yahoo Finance (`^BVSP`, `^GSPC`) | Pontos diários | Integrado como benchmark |
| IFIX | Yahoo Finance (ticker a confirmar) | Pontos diários | Cobertura do Yahoo a validar |
| Alternativa B3 | brapi.dev | Cotação, histórico e dividendos da B3 | Não usado; host novo, só se o Yahoo falhar |
| Cripto | CoinGecko | Preço diário em BRL e USD | Não usado; host novo, segunda fase |

Renda fixa privada (CDB, LCI, LCA, debêntures) não tem preço público: o valor é calculado pela taxa contratada (por exemplo 110% do CDI ou IPCA + 6%) aplicada sobre a série do índice, desde a data da aplicação.

Pela ADR 0016, cada uso novo de uma fonte precisa de switch e de uma ADR que atualize a lista de chamadas permitidas. Histórico e dividendos do Yahoo e PTAX do SGS são usos novos de hosts já liberados; a ADR nova os registra. Os números das séries do SGS são os usuais e devem ser conferidos na implementação.

## Cálculos

A rentabilidade usa o **sistema de cotas** (retorno ponderado pelo tempo, TWR), o mesmo de fundos e do Investidor10: aportes e resgates não contam como ganho. Tudo é calculado em `Decimal` a partir de um snapshot diário da carteira.

O `portfolio_performance_service` já calcula TWR e MWR com essas regras. O projeto reaproveita esse cálculo e muda duas coisas: proventos passam a contar como retorno, e a série diária passa a vir de um snapshot persistido em vez de ser refeita a cada requisição.

### Patrimônio diário

Para cada dia útil d, e cada ativo, a posição é a quantidade acumulada pelos lançamentos até d (ajustada por desdobramentos e grupamentos) vezes o fechamento de d, convertido para BRL pelo câmbio de d quando o ativo é em outra moeda. Dia sem cotação usa o último fechamento conhecido.

```latex
V_d = \sum_{a} q_{a,d} \cdot p_{a,d} \cdot fx_{a,d}
```

O valor aplicado é a soma dos aportes líquidos (compras menos vendas, pelo custo médio). O ganho de capital é a diferença entre os dois, e é o que as barras empilhadas mostram.

### Cota e rentabilidade

O fluxo do dia F_d é o dinheiro que entrou (compras) menos o que saiu (vendas e proventos recebidos fora da carteira). A cota começa em 1 no primeiro aporte:

```latex
C_d = C_{d-1} \cdot \frac{V_d - F_d}{V_{d-1}}
```

A rentabilidade entre duas datas é C_fim / C_início − 1. Proventos reinvestidos ou mantidos em caixa da carteira entram em V_d e contam como retorno.

### Em dólar

A visão em USD divide cada V_d e cada F_d pela PTAX do dia e refaz a série de cotas. Assim a rentabilidade em dólar inclui a variação cambial, e um ativo americano parado mostra 0% em USD e a variação do dólar em BRL.

### Índices de comparação

Cada índice vira uma série de cotas na mesma base, no mesmo período da carteira:

- CDI e Selic: produtório de (1 + taxa diária).
- IPCA: produtório das variações mensais, distribuídas pelos dias úteis do mês; o mês corrente sem IPCA divulgado fica de fora.
- Ibovespa, IFIX, S&P 500 e dólar: pontos do dia sobre os pontos do início.

Na visão em USD, os índices em BRL também são convertidos, para a comparação ficar justa.

## Modelo de dados e migrações

O projeto adiciona três tabelas e estende uma. Todas têm `workspace_id` (ADR 0002), dinheiro em `Numeric` e `currency` em cada linha (ADR 0008). A cabeça atual é `h001`; a primeira migração nova tem `down_revision="h001"` (ver questões em aberto sobre a numeração).

| Tabela | Mudança | Colunas principais |
| --- | --- | --- |
| `asset_transactions` | Novos `kind`: `dividend`, `jcp`, `income`, `amortization`, `bonus` | `amount` Numeric(15,2) líquido, `gross_amount`, `tax_withheld`, `ex_date`, `pay_date`; `bonus` usa `old_units`/`new_units` como o `split` |
| `market_prices` (nova, global) | Preço diário por símbolo, compartilhado entre workspaces | `symbol`, `date`, `close` Numeric(18,6), `adj_factor`, `currency`, `source`; único em (`symbol`, `date`) |
| `index_values` (nova, global) | Séries de índices e câmbio | `index_code` (`CDI`, `SELIC`, `IPCA`, `IBOV`, `IFIX`, `SPX`, `USDBRL`), `date`, `value` Numeric(20,10), `kind` (`rate_daily`, `rate_monthly`, `level`); único em (`index_code`, `date`) |
| `portfolio_snapshots` (nova, por workspace) | Uma linha por dia, por carteira e total | `workspace_id`, `group_id` (nulo = total), `date`, `currency`, `market_value`, `invested`, `net_flow`, `income`, `quota` Numeric(20,10); único em (`workspace_id`, `group_id`, `date`, `currency`) |

`market_prices` e `index_values` são dados públicos de mercado, sem dado do usuário; entram na lista de exceções de `tests/test_workspace_boundary_schema.py` com essa justificativa. Os snapshots são gravados em BRL e em USD, para a troca de moeda na tela ser instantânea.

`asset_values` continua existindo para ativos manuais e por regra de crescimento; ativos com cotação passam a ler de `market_prices`.

## Backend

A aba fica dentro do módulo `assets` existente, sem módulo novo: os dados são os mesmos ativos, e separar módulos dividiria a permissão. A lógica vive em serviços novos (ADR 0011); o router só valida, checa acesso e chama.

### Serviços

| Serviço | Responsabilidade |
| --- | --- |
| `market_history_service.py` | `backfill_symbol(symbol, since)` grava o histórico do Yahoo em `market_prices`; `refresh_symbols()` acrescenta o dia; `price_on(symbol, date)` com o último fechamento conhecido. Tesouro lê o histórico do CSV que já baixa. |
| `index_service.py` | `sync_index(code)` para CDI, Selic, IPCA (SGS) e IBOV, IFIX, S&P 500 (Yahoo) em `index_values`; `quota_series(code, start, end)`. Os providers de `benchmark.py` passam a ler daqui em vez do cache em memória. |
| `fx_rate_service.py` (estendido) | Fonte `bcb_ptax`: grava a PTAX diária em `fx_rates`, sem app id, para BRL/USD. |
| `income_service.py` | `detect_dividends(workspace)` cruza os eventos do Yahoo com a quantidade na data ex e cria lançamentos `dividend` / `jcp` com `source="market"`, editáveis; `income_summary(...)` para a aba Proventos. |
| `portfolio_snapshot_service.py` | `rebuild(workspace, since)` refaz os snapshots diários (BRL e USD) a partir da data afetada, reaproveitando o replay de `asset_transaction_service` e o TWR de `portfolio_performance_service`. |
| `investments_service.py` | Leitura para a tela: `summary`, `evolution`, `returns_vs_indices`, `monthly_returns`, `allocation`, `income`. Só lê snapshots e índices. |

### Rotas

Novo router `app/api/investments.py` em `/api/investments`, com `require_module("assets")` nas leituras:

- `GET /summary`, `/evolution`, `/returns`, `/monthly-returns`, `/allocation`, `/income`, todos com `currency=BRL|USD`, `start`, `end` e `group_id` opcional.
- `POST /rebuild` refaz os snapshots; usa `require_module_write("assets")` (ADR 0003).
- Proventos são lançamentos: entram pelas rotas existentes de `/api/assets/.../transactions`, com os novos `kind`.

O prefixo `/api/investments` entra no recurso `assets` de `access_token_scopes.py` (escopos `assets:read` e `assets:write`), e as rotas novas entram em `tests/api_contract/baseline.json`.

### Jobs e switches

| Job (Celery beat) | Quando | Switch |
| --- | --- | --- |
| `refresh_market_history` | Diário, 21h BRT, após o fechamento | `MARKET_HISTORY_ENABLED` |
| `backfill_symbol` | Ao cadastrar ativo ou importar lançamentos | `MARKET_HISTORY_ENABLED` |
| `sync_indices` | Diário, 21h30 BRT | `PERFORMANCE_BENCHMARKS_ENABLED` (já existe) |
| `sync_fx_ptax` | Diário, 21h30 BRT | `FX_PTAX_ENABLED` |
| `detect_dividends` | Diário, após o histórico | `MARKET_HISTORY_ENABLED` |
| `rebuild_snapshots` | Diário, após preços e índices; e ao salvar um lançamento, a partir da data dele | sempre que o módulo está ativo |

Os switches novos ficam em `core/config.py`, desligados por padrão (ADR 0004), documentados em `.env.example` e no README. Desligado, a aba funciona com os preços que já existem e mostra um aviso de histórico incompleto. As chamadas ao Yahoo passam pelo `market_data_guard` (cache e 4 chamadas por segundo).

## Frontend

A rota nova `/investments` fica atrás de `ModuleRoute module="assets"` e ganha um item **Investimentos** na barra lateral (`lib/nav-items.ts`). A página `/assets` continua para imóveis, veículos e bens; os ativos com cotação aparecem nas duas até decidirmos a fusão.

| Arquivo | Conteúdo |
| --- | --- |
| `pages/investments.tsx` | Cabeçalho com seletor de moeda e período, sub-abas por `?tab=` |
| `components/investments/summary-cards.tsx` | Cartões do resumo |
| `components/investments/wealth-evolution-chart.tsx` | Barras empilhadas aplicado + ganho (Recharts `ComposedChart`), alterna para linha diária |
| `components/investments/returns-vs-indices.tsx` | Linha acumulada com chips de índice; reaproveita partes de `portfolio-performance.tsx` |
| `components/investments/monthly-returns-table.tsx` | Tabela ano × mês, células coloridas por sinal |
| `components/investments/allocation-donut.tsx` | Rosca por classe e por ativo |
| `components/investments/holdings-by-class.tsx` | Tabelas de ativos por classe; extrai a tabela de `pages/assets.tsx` |
| `components/investments/income-tab.tsx` | Barras de proventos e tabela por ativo |
| `components/investments/ledger-tab.tsx` | Lançamentos; reaproveita `AssetTransactionsTab` e o diálogo de lançamento, com os novos tipos |

Detalhes:

- API em `lib/api.ts` como `api.investments.*`; tipos em `types/index.ts`; chaves de query `['investments', tab, currency, period]`, invalidadas junto com `['assets']` em `lib/invalidate-queries.ts`.
- Moeda e período ficam na URL (`?currency=USD&period=5y`) para o link ser compartilhável; a escolha de índices segue o padrão atual de preferências do usuário.
- Valores com `formatCurrency` na moeda escolhida e respeitando o modo de privacidade.
- Todas as strings em `locales/*.json` sob a chave `investments`, em todos os idiomas.
- Testes com `renderWithProviders` e `vi.mock('@/lib/api')` para cada sub-aba; os testes de contrato de páginas e componentes pegam os arquivos novos sozinhos.

## Regras do Securo e ADR nova

A feature segue as regras do `AGENTS.md` e traz uma ADR nova, “Histórico de mercado, proventos e PTAX”, que complementa as ADRs 0016 e 0025.

| Regra | Como a feature cumpre |
| --- | --- |
| Workspace como fronteira (ADR 0002) | Snapshots e lançamentos têm `workspace_id`; `market_prices` e `index_values` são globais e listadas como exceção com motivo |
| Escrita com permissão (ADR 0003) | `POST /rebuild` e os novos lançamentos usam `require_module_write("assets")` |
| Opcional = um switch, desligado (ADR 0004) | `MARKET_HISTORY_ENABLED` e `FX_PTAX_ENABLED` em `config.py`, `.env.example` e README |
| Módulos (ADR 0005) | Tudo dentro do módulo `assets` |
| Dinheiro exato (ADR 0008) | `Numeric` e `Decimal` em preços, cotas e proventos; moeda em cada linha |
| “Hoje” via `app_today()` (ADR 0009) | Snapshot do dia e períodos usam `app_today()` |
| Migrações lineares (ADR 0010) | Uma migração por tabela, encadeadas a partir da cabeça |
| Chamadas externas (ADR 0016) | Nenhum host novo; usos novos de Yahoo e BCB registrados na ADR nova |
| Tokens de acesso (ADR 0012) | `/api/investments` mapeado no recurso `assets` |
| Tradução | Chaves `investments.*` em todos os `locales/*.json` |

A ADR nova decide: guardar preços e índices em tabelas globais, usar o sistema de cotas com snapshots persistidos, tratar proventos como lançamentos do ativo, e usar a PTAX como câmbio diário BRL/USD.

## Plano de entrega

O trabalho sai em quatro fases, cada uma um pull request revisável, e a fase 3 é a que o usuário vê. Dados e motor vêm antes da tela porque a evolução do patrimônio só é confiável com preços históricos.

| Fase | Entrega | Critério para seguir |
| --- | --- | --- |
| 1. Dados de mercado | Tabelas `market_prices` e `index_values`; backfill Yahoo e Tesouro; CDI, IPCA, Ibovespa, S&P 500 e PTAX diários; jobs e switches | Carteira de 5 anos com preço real em cada dia |
| 2. Motor de snapshots | `portfolio_snapshots` em BRL e USD, cotas, rebuild por data; rotas `/api/investments`, escopos de token, testes de contrato | Rentabilidade confere com a do Investidor10, mesma carteira |
| 3. Tela de investimentos | Página `/investments`: resumo, evolução, rentabilidade x índices, tabela mês a mês, distribuição, ativos por classe, BRL / USD | Toda a página troca de moeda e de período sem recarregar |
| 4. Proventos | Tipos `dividend`, `jcp`, `income` e `bonus`; detecção pelo Yahoo; aba Proventos com recebidos, a receber e yield on cost | Proventos de ações e FIIs batem com o extrato da B3 |

O critério da fase 2 usa a mesma carteira cadastrada nos dois sistemas: a rentabilidade no período deve bater com a do Investidor10, com diferenças explicadas (por exemplo, proventos ainda não lançados).

## Questões em aberto

- [ ] **Página nova ou reforma de `/assets`?** O doc propõe `/investments` separada; a alternativa é reorganizar `pages/assets.tsx` (4.104 linhas) em sub-abas.
- [ ] **Proventos automáticos ou sugeridos?** Criar direto (como o Investidor10) ou deixar para o usuário confirmar.
- [ ] **Qualidade do Yahoo para a B3**: dividendos de FIIs, JCP (o Yahoo não separa JCP de dividendo) e o ticker do IFIX precisam ser testados. Se falhar, a brapi entra como provedor opcional, com ADR própria.
- [ ] **Preço ajustado ou não**: o patrimônio usa o fechamento sem ajuste e aplica desdobramentos pelos lançamentos; confirmar que os eventos do Yahoo batem com os `split` registrados.
- [ ] **Numeração das migrações**: a cabeça do fork é `h001`, fora da sequência numérica da ADR 0010. Definir se as novas seguem `h002…` (fork) ou `157…` (upstream).
- [ ] **Upstream ou fork**: se a ideia é enviar ao Securo original, os switches e a ADR são obrigatórios; só no fork, dá para ligá-los por padrão.
- [ ] **Contas do tipo investimento** (saldo vindo do banco) entram no patrimônio investido ou ficam só no patrimônio total?
