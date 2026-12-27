# Arquitetura do Service Desk

O [frontend](../frontend/src/main.tsx) usa rotas por fragmento, login,
sessão em memória e guarda de administração. Nginx encaminha /health e
/api/v1/ à API na mesma origem. Veja [identidade e acesso](authentication.md).

```mermaid
flowchart LR
    Browser[Navegador] -->|127.0.0.1:5175| Web[Nginx e React]
    Web -->|HTTP| API[FastAPI]
    Local[Cliente local] -->|127.0.0.1:8010| API
    API -->|desk_api| DB[(PostgreSQL 16)]
    Alembic -->|migração| DB
    DB --> Data[(Volume data)]
```

A API participa das redes web e internal. O banco só participa da rede interna
sem publicação de porta. Apenas migrações e testes usam o proprietário do banco
em seus respectivos projetos. Em volume vazio, init.sql cria desk_api sem privilégio
administrativo. A revisão 0002 amplia os privilégios da 0001 para gerenciar contas e verificar atribuições.
O processo HTTP usa conexões curtas com UTC e parâmetros ocultos. A sondagem
executa uma consulta real e responde 503 sem detalhes se o banco falhar.
O frontend e a API executam sem root. As imagens usam contextos separados.

## Modelo entidade-relacionamento

```mermaid
erDiagram
    USERS ||--o| CREDENTIALS : autentica
    CREDENTIALS {
        bigint user_id PK,FK
        varchar username UK
        varchar password_hash
        integer version
    }
    USERS ||--o{ TICKETS : solicita
    USERS |o--o{ TICKETS : atende
    CATEGORIES ||--o{ TICKETS : classifica
    SLA_POLICIES ||--o{ TICKETS : orienta
    TICKETS ||--o{ TICKET_EVENTS : registra
    USERS ||--o{ TICKET_EVENTS : autoria
    USERS |o--o{ TICKET_EVENTS : designacao
    USERS {
        bigint id PK
        varchar name
        varchar role
        boolean active
    }
    CATEGORIES {
        bigint id PK
        varchar name UK
        boolean active
    }
    SLA_POLICIES {
        varchar priority PK
        integer response_minutes
        integer resolution_minutes
    }
    TICKETS {
        bigint id PK
        bigint requester_id FK
        bigint technician_id FK
        bigint category_id FK
        varchar priority FK
        varchar status
        varchar title
        varchar description
        timestamptz created_at
        timestamptz response_due_at
        timestamptz resolution_due_at
        timestamptz started_at
        timestamptz resolved_at
        timestamptz closed_at
    }
    TICKET_EVENTS {
        bigint ticket_id PK,FK
        integer sequence PK
        bigint actor_id FK
        bigint technician_id FK
        varchar action
        varchar reason
        timestamptz at
    }
```

- [Modelos](../backend/app/models.py) e [revisão congelada](../backend/migrations/versions/0001_initial.py)
  usam identidades positivas, FKs sem cascata, nomes de categoria únicos e perfis
  restritos. A [revisão 0002](../backend/migrations/versions/0002_credentials.py) cria credenciais opcionais por perfil existente, sem senha padrão.
- A política usa minutos por prioridade conforme RF04. Os vencimentos ficam no
  chamado para preservar os prazos de abertura. Datas com fuso e precisão de segundo.
  Não persistir classificações de atraso que dependem do instante de consulta.
- O técnico é opcional até a atribuição. Os marcos de início, resolução e fechamento
  dependem do estado. Restrições verificam ordem temporal, textos e combinações de campos.
  Índices por abertura e ID atendem à ordenação geral e por solicitante ou técnico.
- A sequência por chamado distingue eventos no mesmo segundo. O primeiro evento
  deve ser create. Motivo obrigatório nos demais, técnico de destino apenas em
  assign e reassign. O diagrama mostra cardinalidade física.
  A [gestão dos chamados](tickets.md) grava o chamado e o evento na mesma
  transação e serializa alterações de responsável com a gestão de contas.
  A revisão 0004 permite consultar os eventos e atualizar os três marcos.
  O detalhe calcula os dois resultados de SLA no mesmo instante UTC.
