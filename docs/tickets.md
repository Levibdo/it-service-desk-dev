# Ciclo de atendimento e SLA · RF01 a RF05

Use o [login](authentication.md) e entre em **Chamados**. A API atende em
`/api/v1`. Todos os caminhos abaixo exigem Bearer. O servidor obtém o ID e
o perfil da sessão e recusa campos extras, inclusive autor, datas e estado.

| Método e caminho | Perfil e resposta |
|---|---|
| GET /categories | Todos. Categorias ativas por ID crescente, 200 |
| POST /tickets | Solicitante, apenas para si. Detalhe e Location, 201 |
| GET /tickets | Fila visível ao perfil, 200 |
| GET /tickets/{id} | Detalhe visível, 200. Inexistente ou fora do escopo, 404 |
| POST /tickets/{id}/actions | Ações por perfil conforme RF03, 200 |
| GET /tickets/{id}/history | Mesmo acesso do detalhe, sequência crescente, 200 |

## Demonstração local

1. Como administrador, cadastre um solicitante e dois técnicos fictícios.
2. Como solicitante, escolha Novo chamado. Use um ID ativo obtido em /categories.
   Exemplo de corpo de abertura para a categoria de ID 2 em banco novo:

```json
{"title":"Falha de conexão","description":"Laboratório fictício sem rede","category_id":2,"priority":"P1"}
```

3. O detalhe abre em estado open, sem técnico. Os prazos obrigatórios são
   preenchidos em UTC na abertura com as metas cadastradas. P1 soma 15 e
   120 minutos ao mesmo instante.
4. Como administrador, consulte o chamado e envie as ações abaixo na ordem,
   cada objeto em uma requisição. Substitua os IDs pelos técnicos cadastrados.

```json
{"action":"triage","reason":"Interrupção coletiva confirmada"}
```

```json
{"action":"assign","reason":"Verificar enlace virtual","technician_id":3}
```

```json
{"action":"reassign","reason":"Transferência de turno","technician_id":4}
```

5. Confira que somente o novo técnico vê o registro entre os dois. O solicitante
   mantém acesso aos próprios chamados e o administrador vê a fila completa.
   Uma página já carregada é uma fotografia. Atualize a consulta após mudanças.

## Filtros e integridade

Listas retornam items, page, page_size e total. Página inicial 1, tamanho padrão
20 e máximo 100. A interface exibe dez chamados por página. A consulta aplica
visibilidade e filtros antes da contagem e usa uma única visão do banco por
requisição. Ordenação por criação e ID decrescentes. Páginas distintas podem
refletir alterações entre consultas.

Combine status, priority, category_id, requester_id, technician_id e abertura
em UTC com from inclusivo e to exclusivo. Exemplo:

```text
GET /api/v1/tickets?priority=P1&status=open&from=2026-03-01T00:00:00Z&to=2026-04-01T00:00:00Z&page=1&page_size=10
```

Texto sem controles e com limites do contrato após remover espaços externos.
Credencial inválida gera 401, ação sem permissão 403, transição incompatível ou
transferência para o mesmo técnico 409, referência inválida ou inativa, campos
e filtros inválidos 422. O ID da categoria pode variar entre instalações.

A revisão 0003 adiciona apenas categorias ausentes e preserva as inativas.
O downgrade retira permissões e mantém os cadastros. A conta da API não pode
excluir chamados ou alterar eventos. A permissão de UPDATE na coluna active
de categorias atende ao bloqueio FOR SHARE. Não há rota de edição de categorias.

Cada gravação inclui o evento na mesma transação. A atribuição usa a trava da
administração de contas e bloqueia a linha do chamado, revalidando o perfil,
o técnico e o estado. Isso serializa classificações, com custo de vazão.
Duas aberturas independentes criam dois registros. Transferências sucessivas
válidas são aplicadas em ordem de bloqueio. Não há chave de idempotência.

## Atendimento, solução e confirmação

No detalhe do chamado atribuído, o técnico atual escolhe **Iniciar atendimento**
e registra a primeira resposta. Depois escolhe **Registrar solução**. O solicitante
proprietário ou o administrador confirma em **Encerrar chamado**. Envie cada
objeto separadamente para POST /api/v1/tickets/{id}/actions.

```json
{"action":"start","reason":"Verificando a conexão do laboratório fictício"}
```

```json
{"action":"resolve","reason":"Enlace virtual restaurado"}
```

```json
{"action":"close","reason":"Conexão conferida"}
```

Cada motivo deve ter de 5 a 500 caracteres após remover espaços externos.
A transferência em atendimento conserva a primeira resposta. O novo responsável
pode resolver diretamente. Encerramento é definitivo. Recorrências exigem outro chamado.

O histórico paginado informa sequência, autor por ID, instante UTC, ação, origem,
destino, motivo e técnico de destino nas atribuições. A origem da abertura e seu
motivo são nulos. A sequência desempata eventos no mesmo segundo. Uma falha ao
gravar o evento desfaz também a atualização do chamado. A revisão 0004 usa as
colunas existentes e não reescreve eventos.

### Como conferir os prazos

Use **Atualizar chamado** para obter uma nova leitura. Os campos response_sla e
resolution_sla comparam os prazos de [RF04](requirements.md) ao mesmo instante
UTC, substituído por started_at e resolved_at quando disponíveis. closed_at
não afeta nenhum relógio. Os campos response_delay_seconds e
resolution_delay_seconds mostram somente o atraso, em segundos corridos.

| Situação | Até o prazo inclusive | Após o prazo |
|---|---|---|
| Sem marco | pending | overdue |
| Com marco | met | late |

A integração reproduz os cinco chamados da amostra por HTTP com relógio
controlado e arquivo montado somente para leitura. Às 12:00 UTC de 02/03/2026,
101 cumpriu ambos os prazos no limite, 102 atrasou 60 s em ambos, 103 aguarda
resposta há 3600 s além da meta, 104 preservou a resposta após a transferência
e 105 passa de pending a overdue um segundo depois. O teste de rollback
provoca uma divisão por zero no PostgreSQL de teste antes da gravação do evento.

## Painel e fila · RF05 e RF06

Após o login, **Painel** consulta GET /api/v1/metrics. **Chamados** consulta
GET /api/v1/tickets. Cada tela mantém filtros próprios até sair dela.
Em ambas, pesquise por trecho do título, escolha estado, prioridade e categoria.
Em **Mais filtros** combine os resultados de SLA, intervalo de abertura e IDs
permitidos pelo perfil. Use **Filtrar** para atualizar e **Limpar** para restaurar
a visão inicial. O painel cobre todas as páginas. Cada consulta usa um instante
UTC próprio. Os resultados podem mudar entre duas consultas.

A API aceita q (1–120 caracteres, pesquisa literal sem distinguir maiúsculas),
response_sla e resolution_sla (pending, overdue, met ou late), além dos filtros
anteriores. Apenas a fila aceita page e page_size. Exemplo de recorte:

```text
GET /api/v1/metrics?priority=P1&status=open&response_sla=pending
```

A API limita os chamados ao proprietário ou ao técnico atual antes de agregar.
O administrador vê o conjunto completo. Cada chamado participa de um único
grupo por combinação de estado, prioridade, categoria e resultados de SLA.
A fila ativa soma abertos, triados, atribuídos e em atendimento. Resolvidos
aguardam confirmação e ficam separados dos encerrados.

Cada percentual usa 100 × cumpridos / (cumpridos + concluídos com atraso),
arredondado para duas casas com metade para cima. Sem marcos concluídos a API
retorna null e o painel apresenta N/D. Pendentes dentro do prazo e vencidos são
contagens separadas. Os prazos no detalhe ficam agrupados com seus rótulos.
O navegador solicita confirmação antes de enviar ações do fluxo.

### Conferência

Em banco isolado, o teste test_workflow_sample reproduz a amostra com o relógio
fixado em 02/03/2026 às 12:00 UTC. Esperam-se 5 chamados, 3 ativos, 66,67% de
respostas e 50,00% de resoluções no prazo. O teste test_metrics_independent_sql
compara a API com SQL direto para dois chamados P1 fictícios, recalculando
os vencimentos a partir da abertura. Nenhuma dessas cargas é executada no
ambiente persistente. O painel da instalação mostra somente os dados dela.
