# Securo, versão do homelab

Fork do [Securo](https://github.com/securo-finance/securo), o gerenciador de finanças pessoais
open source e self-hosted, mantido para rodar no meu [homelab](https://github.com/cabraljv/homelab)
com algumas funcionalidades que o projeto original ainda não tem.

> **Branch de trabalho: `homelab`** (é o branch padrão deste repositório). O `main` antigo acompanhava
> o upstream em uma versão velha e não é mais usado.
>
> Quer o Securo "de verdade", para instalar na sua máquina? Use o projeto original:
> [securo-finance/securo](https://github.com/securo-finance/securo) · [usesecuro.com](https://usesecuro.com).
> Este README fala só do que é diferente aqui. A documentação geral (instalação, bancos, agentes,
> plugins) continua valendo e está em [docs.usesecuro.com](https://docs.usesecuro.com/).

## O que este fork acrescenta

| Funcionalidade | O que faz |
|---|---|
| **Tela de Categorias estilo Visor** (`/categories`) | Visão do mês: donut de gastos (ou receitas) contra o limite, grupos e categorias ordenados pelo valor, com `gasto / limite` em cada linha. Clicar abre as transações do mês já filtradas pela categoria (ou pelo grupo inteiro) |
| **Limites por grupo e por mês** | Limite de grupo e limite total do mês, valendo do mês escolhido em diante. O limite de categoria continua sendo o orçamento recorrente do Securo |
| **Organizar** | Reordenar categorias e grupos por arrastar ou pelas setas |
| **Aba Tags** | Tags continuam sendo `#hashtag` nas notas das transações (os filtros e as ações em massa do Securo seguem funcionando). A aba dá cor e ícone, mostra o total por tag num donut e permite renomear ou excluir (reescrevendo as notas) |
| **Ocultar qualquer categoria ou grupo** | Antes só dava para ocultar as de sistema |
| **Filtros lembrados** | "Mostrar todas", saldo, contas e categorias da análise ficam guardados no navegador |
| **Aba Investimentos** (`/investments`) | Carteira no estilo dos apps de investimento: patrimônio x valor aplicado mês a mês, rentabilidade contra CDI, IPCA, Ibovespa, IFIX, S&P 500 e dólar (sistema de cotas, aportes não contam como ganho), rentabilidade mês a mês com o CDI do lado, distribuição por classe e por ativo, ativos agrupados por classe (Ações, FIIs, ETFs, BDRs, Exterior, Tesouro, Renda fixa, Fundos, Cripto), proventos (detectados ou lançados à mão) e lançamentos. Tudo em R$ ou US$ (PTAX do dia) e por carteira (grupo de ativos). Funciona com a carteira sincronizada do Pluggy, sem precisar lançar compras e vendas |

As migrações do fork se chamam `h001…`, `h002…` e encadeiam no último head do upstream
(`backend/alembic/versions/`). As tabelas novas (`spending_limits`, `tags`) entram no backup, na
remoção de usuário e no contrato da API. A aba Investimentos acrescenta `asset_incomes` (proventos,
por workspace, no backup), `portfolio_snapshots` (cotas diárias, derivadas, fora do backup) e três
tabelas globais de mercado, sem `workspace_id`: `market_prices`, `market_dividends` e `index_values`
([ADR 0074](docs/adr/0074-investments-tab-snapshots-and-market-history.md)).

Interruptores novos, desligados por padrão (no homelab ficam ligados):

| Variável | O que liga |
|---|---|
| `MARKET_HISTORY_ENABLED` | Histórico diário de preços e dividendos dos ativos da carteira (Yahoo Finance e o CSV do Tesouro Direto), com backfill na primeira vez. Sem ele a evolução usa só os preços já salvos |
| `FX_PTAX_ENABLED` | Dólar PTAX diário do Banco Central, para a visão em US$ e para preencher `fx_rates` nos dias sem cotação |
| `PERFORMANCE_BENCHMARKS_ENABLED` (do upstream) | Também é preciso para os índices de comparação (CDI, Selic, IPCA, Ibovespa, IFIX, S&P 500) |

## Como isto roda no homelab

```mermaid
flowchart LR
    dev["Eu, no WSL<br/>~/securo"] -- "git push" --> gh[("GitHub<br/>cabraljv/securo<br/>branch homelab")]
    gh -- "release publicada<br/>ou disparo manual" --> run["runner self-hosted<br/>label securo"]
    run -- "deploy-app.sh securo &lt;tag&gt;" --> srv

    subgraph srv["Servidor homelab · stack finance"]
        direction TB
        fe["frontend (nginx)<br/>financas.home.arpa"] --> be["backend (FastAPI)"]
        mcp["mcp-server<br/>/mcp"] --> be
        be --> db[("Postgres + pgvector")]
        be --> redis[("Redis")]
        cw["celery worker + beat"] --> db
        cw --> redis
    end
```

As imagens **não** vêm do GHCR do projeto original: o `docker compose` do homelab compila o
`backend/` e o `frontend/` direto deste repositório, na tag ou no branch pedido. O compose, as
senhas e o Traefik ficam no repositório do homelab (`home/finance`).

## Deploy

O deploy é por **release**, igual ao resto do homelab. O workflow
[`deploy.yml`](.github/workflows/deploy.yml) roda no runner self-hosted `securo` (um container
no servidor) e chama o `home/deploy-app.sh securo <ref>` do homelab, que:

1. fixa o `<ref>` em `SECURO_REF` no `.env` da stack (um deploy completo do homelab depois disso
   continua na mesma versão);
2. tira um dump do banco (`/srv/appdata/securo/pre-deploy`, guarda os 5 últimos), porque as
   migrações só andam para frente;
3. compila `backend` e `frontend` e sobe a stack `finance`;
4. espera os healthchecks e falha se algum container ficar ruim, dizendo qual era a versão anterior.

```bash
# publicar uma versão (a tag precisa ser do branch homelab)
gh release create v0.26.0-h1 --target homelab --generate-notes

# acompanhar
gh run watch -R cabraljv/securo

# voltar para uma versão ou subir só um branch, sem criar release
gh workflow run deploy.yml -R cabraljv/securo -f ref=v0.25.0-h1
```

### Segurança do runner

O runner usa o Docker do servidor, ou seja, quem roda job nele é root no servidor. Como este
repositório é **público**:

- o `deploy.yml` só dispara em `release` e `workflow_dispatch` (quem tem escrita no repositório),
  nunca em `pull_request`;
- o CI e as demais automações herdadas do upstream rodam só nos runners do GitHub;
- as automações do mantenedor original (aprovação automática de PR de fork, fila de PRs
  paradas) ficam desligadas pelas variáveis `APPROVE_FORK_RUNS=off` e `STALE_QUEUE=off`;
- em *Settings → Actions → General*, PR de fora exige aprovação manual. **Nunca aprove** uma
  execução de PR de fork que altere `.github/`.

## Desenvolvimento

O WSL daqui não tem Node nem Python 3.14, então o ambiente de desenvolvimento roda no servidor:

```bash
# sincroniza o código e sobe uma stack paralela (banco = cópia do de produção)
rsync -a --delete --exclude .git ~/securo/ cabraljv@192.168.2.50:securo-dev/
ssh cabraljv@192.168.2.50 'cd securo-dev && docker compose -p securo-dev up -d --build'
# frontend com hot reload em :3100, backend em :8100
```

Testes do backend: container descartável `ghcr.io/astral-sh/uv:python3.14-trixie-slim`. Uns 74
testes falham nesse ambiente até no upstream puro (plugins, backups que precisam de Postgres), então
compare as falhas com o upstream em vez de esperar zero.

Ao criar tabela nova de workspace: registre-a no `backup_service`, em `AUTHORED`/`PERSONAL` do
`user_removal_service` e atualize a linha de base do contrato da API
(`UPDATE_API_CONTRACT=1`).

### Atualizar com o upstream

```bash
git fetch upstream --tags
git checkout homelab && git merge v0.NN.0       # a tag da release nova do upstream
```

Depois repasse o `down_revision` da primeira migração `h…` para o novo head do upstream, rode os
testes e publique uma release.

## Licença

[AGPL-3.0](LICENSE), a mesma do projeto original. Como as mudanças são usadas como serviço de
rede, o código-fonte delas está aqui, público. O Securo é obra de
[seus mantenedores e colaboradores](https://github.com/securo-finance/securo/graphs/contributors).
