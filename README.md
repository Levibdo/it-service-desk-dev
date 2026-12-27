# Service Desk de TI · it-service-desk-dev

**Gestão de chamados com histórico auditável e dois prazos de atendimento.**

Um incidente pode receber uma resposta tardia e ainda ser resolvido dentro do prazo.
Para que a equipe de suporte consiga distinguir essas situações, o sistema registra
quem assumiu cada chamado, quando o trabalho começou e qual solução foi confirmada.
O painel separa a fila que precisa de ação dos chamados resolvidos que ainda aguardam confirmação.

[Instalação](#instalação-no-linux-mint-222) · [Demonstração](#demonstração) · [Contrato](docs/requirements.md) · [Portfólio](docs/portfolio.md) · [Licença MIT](LICENSE)

![Painel administrativo com fila ativa, conformidade de resposta e resolução e distribuições por estado, prioridade e categoria](docs/images/painel.png)

*Captura do Chromium com dados fictícios do banco de integração. O painel geral inclui os demais cenários de teste além da amostra de cinco chamados.*

## Arquitetura

```mermaid
flowchart LR
    UI["Navegador · 127.0.0.1:5175"] --> Web["Nginx + React"]
    Web -->|/api/v1 e /health| API["FastAPI"]
    Local["Swagger · 127.0.0.1:8010/docs"] --> API
    API -->|desk_api| DB[(PostgreSQL 16)]
    Mig["Alembic"] -->|migrações| DB
    DB --> Vol[(Volume data)]
```

| Camada | Tecnologias e responsabilidade |
|---|---|
| [Interface](frontend/src) | React 19, TypeScript, Vite 7 e Nginx. Sessão em memória, fila, painel e administração. |
| [API](backend/app) | Python 3.12, FastAPI, Pydantic e Uvicorn. Validação, autorização e transições. |
| [Persistência](backend/app/models.py) | SQLAlchemy 2, Psycopg 3, PostgreSQL 16 e [Alembic](backend/migrations/versions). |
| [Operação](compose.yaml) | Docker Compose, serviços web sem root, banco na rede interna sem porta publicada. |
| [Qualidade](.github/workflows/architecture.yml) | unittest, Node Test Runner, Playwright e GitHub Actions. |

O Nginx encaminha as chamadas da interface à API na mesma origem. A API valida
o JWT de 15 minutos, a conta ativa e a versão da credencial. As senhas são
protegidas com Argon2id. Veja [autenticação e revogação](docs/authentication.md).

### Modelo relacional

```mermaid
erDiagram
    USERS ||--o| CREDENTIALS : autentica
    USERS ||--o{ TICKETS : solicita
    USERS |o--o{ TICKETS : atende
    CATEGORIES ||--o{ TICKETS : classifica
    SLA_POLICIES ||--o{ TICKETS : orienta
    TICKETS ||--o{ TICKET_EVENTS : registra
    USERS ||--o{ TICKET_EVENTS : autoria
    USERS |o--o{ TICKET_EVENTS : destino
```

O chamado guarda o estado atual, os vencimentos definidos na abertura e os
marcos alcançados. A chave composta `(ticket_id, sequence)` ordena eventos até
quando ocorrem no mesmo segundo. A API bloqueia a linha, revalida a ação e grava
a mudança e o evento na mesma transação. Uma falha antes da confirmação desfaz
ambos. Consulte o [diagrama com campos e restrições](docs/architecture.md).

## Perfis e fluxo

| Perfil | Visibilidade da fila, histórico e painel | Ações |
|---|---|---|
| Solicitante | Chamados próprios | Abrir e confirmar o encerramento |
| Técnico | Atribuídos a si | Registrar primeira resposta e solução |
| Administrador | Todos | Gerenciar contas, triar, atribuir, transferir e encerrar |

**Aberto → Triado → Atribuído → Em atendimento → Resolvido → Encerrado**

A transferência preserva o estado e os dois relógios. O novo técnico pode resolver
um chamado já em atendimento. Cada ação após a abertura exige motivo de 5 a 500
caracteres. A API aplica a visibilidade antes dos filtros, contagens e paginação.

![Fila administrativa filtrada por abertura, com os cinco chamados da amostra em ordem decrescente](docs/images/fila.png)

*Recorte de abertura em UTC de 01/03/2026 às 03h até 02/03/2026 às 12h, com fim exclusivo. Os IDs são gerados pelo banco de teste.*

## SLA e indicadores

| Prioridade | Impacto | Primeira resposta | Resolução |
|---|---|---:|---:|
| P1 | Serviço coletivo indisponível | 15 min | 2 h |
| P2 | Atividade essencial bloqueada | 1 h | 8 h |
| P3 | Degradação com alternativa | 4 h | 24 h |
| P4 | Dúvida ou ajuste | 8 h | 48 h |

Ambos os prazos começam na abertura e contam tempo corrido em UTC. O início
do atendimento fixa a resposta e o registro da solução fixa a resolução.
Exatamente no limite, o marco ainda cumpre a meta. Um segundo depois, há
um segundo de atraso. O encerramento posterior preserva os resultados.

A fila ativa soma os quatro primeiros estados. Para cada prazo, a conformidade
é **100 × cumpridos / (cumpridos + concluídos com atraso)**, com duas casas decimais.
Pendentes e vencidos aparecem separados. Sem marcos concluídos, o painel mostra N/D.

Na [amostra fictícia](examples/tickets.json), com relógio fixado em 02/03/2026
às 12h UTC, há **5 chamados e 3 ativos**. Duas das três respostas cumpriram a
meta (66,67%) e uma das duas resoluções ficou no prazo (50,00%). A instalação
persistente começa sem essa carga de teste.

## Instalação no Linux Mint 22.2

Use Bash, Python 3.12 e Docker Engine com Compose v2 com suporte a --wait.
Execute na raiz com acesso ao Docker. O projeto reserva 127.0.0.1 nas portas
8010 para FastAPI e 5175 para React. Se houver conflito de porta ou já existir
outro projeto chamado it-service-desk-dev, preserve o ambiente existente e adie a execução.
O Compose usa o identificador `it-service-desk-dev` para separar redes e volumes. Execute sem sobrescrever o nome do projeto com `-p` ou `COMPOSE_PROJECT_NAME`. As portas locais devem estar livres.

### 1. Conferir o ambiente

O verificador espera uma falha deliberada com código 73 no primeiro projeto. O segundo deve sair com 0. Para incluir o navegador, prefixe o último comando com `CHECK_BROWSER=1` em uma máquina com Node 24 e Chrome ou Chromium.

```bash
docker compose version
python3 tests/ports.py
bash tests/verify.sh
```

Execute antes de subir o ambiente persistente. O [script](tests/integration.sh)
verifica portas, gera senhas e um projeto aleatório, cria banco e volume exclusivos,
executa os testes de apresentação com Node 24, compila TypeScript, aplica 0001 a 0004, reverte em banco de teste vazio, reaplica e
confere o modelo com Alembic. Verifica restrições, mapeamentos e HTTP direto
e pelo proxy. Na saída remove apenas redes e contêineres do projeto temporário.
Volumes permanecem e consomem disco. Falha do daemon pode impedir a limpeza.

### 2. Configurar a instalação persistente

Na primeira execução crie o .env privado. O modo exclusivo impede sobrescrita.
Confira os nomes em [.env.example](.env.example). Evite variáveis exportadas com
os mesmos nomes, pois o Compose lhes dá precedência.

```bash
(
  umask 077
  python3 - <<'PY'
from secrets import token_hex
with open(".env", "x") as output:
    for key in ("POSTGRES_PASSWORD", "API_DB_PASSWORD"):
        output.write(key + "=" + token_hex(32) + "\n")
PY
)
```

Para instalações anteriores **preserve o .env e o volume**. Em instalações
novas ou anteriores, gere uma única vez a chave adicional em .env.auth.
O modo exclusivo evita sobrescrita. Mantenha os dois arquivos privados.
Faça backup antes de migrar uma instalação existente.

```bash
(
  umask 077
  python3 - <<'PY'
from secrets import token_hex
with open(".env.auth", "x") as output:
    output.write("JWT_SECRET=" + token_hex(32) + "\n")
PY
)
```

Em cada terminal configure a função abaixo. Se a instalação deste projeto
estiver em uso, pare somente ela com `desk_compose stop` antes do teste de portas.


```bash
desk_compose() { docker compose --env-file .env --env-file .env.auth "$@"; }
python3 tests/ports.py &&
desk_compose config -q &&
desk_compose up -d --build --wait
desk_compose ps -a
curl --noproxy '*' -fsS http://127.0.0.1:8010/health
curl --noproxy '*' -fsS http://127.0.0.1:5175/health
```

Ambas as respostas devem ser `{"status":"ok"}`. O serviço migrate aplica a revisão
0004 antes da API. Confira com `desk_compose run --rm --no-deps migrate current`.
A revisão 0002 preserva perfis anteriores sem criar logins para eles. O downgrade
descarta credenciais e só é exercitado no banco de teste.

### 3. Criar o primeiro administrador

Em terminal privado, sem argumentos e apenas quando não há credenciais no banco:

```bash
desk_compose run --rm --no-deps api python -m app.bootstrap
```

Escolha nome fictício, login (3 a 40 letras minúsculas ASCII, dígitos ou sublinhado)
e senha exclusiva de 12 a 128 caracteres. A senha não é exibida. Abra
http://127.0.0.1:5175/ e entre. Em Usuários crie uma conta de teste, saia e
confirme que o perfil não administrativo não acessa a lista. Para encerrar use
`desk_compose stop`. Preserve os volumes. Não troque as senhas do banco apenas
editando .env em uma instalação existente.

## Demonstração

1. Como administrador, crie um solicitante e um técnico fictícios em **Usuários**.
2. Entre como solicitante e abra **Teste da fila web**, categoria Rede, prioridade P2,
   descrição “Falha de conexão fictícia”. Anote o ID.
3. Como administrador, procure o título em **Chamados**, confirme a triagem e
   atribua o chamado ao técnico. Informe o diagnóstico e o motivo da atribuição.
4. Como técnico, inicie o atendimento com “Diagnóstico em andamento” e registre
   a solução “Enlace virtual restaurado”.
5. Como solicitante, confirme o encerramento. Confira os seis eventos, o prazo
   de uma hora para resposta e o de oito horas para resolução.
6. No painel, filtre pelo título e estado Encerrado. Se esse for o único resultado
   e ambos os marcos tiverem ocorrido no prazo, cada taxa será 100,00%.

![Chamado P2 encerrado, com os dois prazos e seis eventos desde a abertura](docs/images/detalhe.png)

A [documentação das ações](docs/tickets.md) traz os corpos JSON. Para consultar
o mesmo recorte pela API, use o [Swagger local](http://127.0.0.1:8010/docs)
com uma sessão Bearer válida. Não compartilhe o token nem capture a tela de login.

```http
GET /api/v1/metrics?q=Teste%20da%20fila%20web&status=closed
```

## Evidências e limites

| Verificação | Resultado da integração |
|---|---|
| [Backend](backend/tests) | 36 testes, incluindo autenticação, autorização, concorrência, rollback e SLA |
| [Apresentação](frontend/presentation.test.mjs) | 3 testes de filtros e formatação |
| [HTTP real](tests/http_flow.py) | 2 testes com login pelo proxy, API via TCP e conferência SQL pelos eventos |
| [Navegador](frontend/session.mjs) | Roteiro adicional com três perfis e larguras de 375, 768 e 1280 px |
| [Isolamento](tests/verify.sh) | Saídas 73 e 0, sem contêineres ou redes residuais e com volumes preservados |

Os **41 testes** são distintos do roteiro de navegador e das verificações de infraestrutura.
A CI também recria o PostgreSQL e confere a persistência. O teste de rollback
induz uma falha SQL real. A indisponibilidade do serviço no teste de saúde é simulada.

O MVP opera localmente, sem pausas, calendário útil, anexos ou reabertura.
A trava compartilhada com a gestão de contas limita a concorrência. Ainda faltam
medições de carga sustentada e uma avaliação de acessibilidade com tecnologias
assistivas. Veja os [limites da validação](docs/limitations.md).

## Autoria e licença

Projeto de estudo com requisitos e validação do mantenedor e desenvolvimento
assistido por ChatGPT e Codex. O [material de apresentação](docs/portfolio.md)
detalha a participação de cada parte. Distribuição sujeita à [licença MIT](LICENSE).
