# Sistema de chamados de TI · Contrato do MVP

Uma equipe de suporte fictícia precisa saber quem é responsável por cada incidente,
quando o atendimento começou e quais prazos venceram. O MVP organiza uma fila única,
mantém histórico de decisões e mede resposta e resolução separadamente.
Este documento propõe regras para revisão. A [amostra](../examples/tickets.json)
é um conjunto de resultados esperados, sem contas utilizáveis.

## RF01 · Identidade e propriedade

Os identificadores de perfil do JSON são `requester` (solicitante), `technician` (técnico) e `admin` (administrador).

Cada conta tem ID positivo único, nome de exibição fictício, um perfil e estado ativo.
Exigir autenticação e conta ativa. Negar por padrão. O solicitante é o autor da
abertura e permanece imutável. O técnico atribuído é o responsável pelo atendimento.
O administrador coordena a fila. Não há acesso anônimo aos chamados.

| Operação | Solicitante | Técnico | Administrador |
|---|---|---|---|
| Abrir | Para si | Não | Não |
| Listar, consultar histórico e indicadores | Próprios | Atribuídos a si | Todos |
| Consultar categorias ativas | Sim | Sim | Sim |
| Triar, atribuir ou trocar responsável | Não | Não | Sim |
| Iniciar atendimento e resolver | Não | Somente atribuídos a si | Não |
| Encerrar após resolução | Próprios | Não | Sim |

Aplicar o escopo antes de filtros, contagens e paginação. Não expor chamados de terceiros
por ID, histórico ou agregados. Somente contas ativas de perfil técnico podem receber
atribuições. Contas e categorias são cadastros prévios. Impedir desativar um técnico
com chamados atribuídos ou em atendimento até a transferência.

## RF02 · Abertura e classificação

- JSON UTF-8 estrito. Recusar campos extras, nulos explícitos de entrada e coerções.
  IDs positivos inteiros, sem booleanos. Gerar ID, autor, estado e horário no servidor.
- Abertura exige `title` (5–120 caracteres), `description` (10–2000),
  `category_id` ativo e `priority`. Remover espaços externos dos textos, contar
  caracteres após remoção e rejeitar controles ou texto só em branco.
- Categorias iniciais com ID único, nome único e atividade booleana. Acesso cobre
  permissões, Rede cobre conectividade, Equipamento cobre dispositivos e Software
  cobre aplicativos. Inativação futura preserva referências históricas.
- O solicitante escolhe prioridade conforme impacto. Triagem confirma o enquadramento
  e registra diagnóstico. Categoria e prioridade ficam fixas desde a abertura para
  manter o cálculo reproduzível. Reclassificação, anexos, exclusão e notificações
  externas ficam fora do MVP.

## RF03 · Fluxo e auditoria

| Ação | Origem | Destino | Autor e dados obrigatórios |
|---|---|---|---|
| create | inexistente | open | Solicitante, campos de RF02 |
| triage | open | triaged | Administrador, reason com diagnóstico |
| assign | triaged | assigned | Administrador, technician_id e reason |
| reassign | assigned ou in_progress | mesmo estado | Administrador, outro technician_id e reason |
| start | assigned | in_progress | Técnico atual, reason com primeira resposta visível |
| resolve | in_progress | resolved | Técnico atual, reason com solução |
| close | resolved | closed | Solicitante proprietário ou administrador, reason com confirmação |

Cada ação posterior à abertura exige `reason` de 5–500 caracteres segundo RF02.
Registrar evento imutável com ação, instante UTC e actor_id. A posição na lista
define a sequência, inclusive em empates de horário. A origem e o destino são
derivados da sequência acima. O primeiro evento identifica o solicitante e o
último assign ou reassign identifica o responsável, inclusive após encerrar.
Antes da atribuição não há responsável. Uma transferência em atendimento mantém
a primeira resposta e permite ao novo técnico resolver diretamente.

Gravar alteração e evento na mesma transação. Revalidar estado e autoria sob
bloqueio. Duas tentativas concorrentes de iniciar o mesmo chamado produzem uma
mudança e um conflito. Recusar saltos, repetições e mudanças após encerramento.
Sem reabertura no MVP. Uma recorrência gera novo chamado com prazos independentes.

## RF04 · SLA de primeira resposta e resolução

Hipóteses propostas para a equipe fictícia, em minutos corridos, todos os dias.

| Prioridade | Impacto | Resposta | Resolução |
|---|---|---:|---:|
| P1 | Serviço coletivo indisponível | 15 | 120 |
| P2 | Atividade essencial bloqueada sem alternativa | 60 | 480 |
| P3 | Degradação com alternativa | 240 | 1440 |
| P4 | Dúvida ou ajuste sem bloqueio | 480 | 2880 |

Ambos os relógios começam em create. Somar a meta à abertura, sem pausas, calendário
útil ou reinício por transferência. Usar UTC RFC 3339 com precisão de segundo e
sufixo Z. A resposta termina em start, a resolução em resolve. Triagem, atribuição
e encerramento não substituem esses eventos. Congelar cada resultado ao atingir
seu marco, mesmo se o encerramento ocorrer muito depois.

Para cada relógio, comparar o marco ou, se ausente, o instante de referência comum
da consulta com o vencimento. Até o limite inclusive, classificar como `met` se
concluído e `pending` se pendente. Depois do limite, usar `late` se concluído e
`overdue` se pendente. Atraso em segundos é o máximo entre zero e a diferença
comparada. Nunca arredondar antes dessa decisão. Na amostra, `as_of` fixa o relógio.

## RF05 · Contrato HTTP previsto

Base /api/v1, autenticação Bearer. POST /auth/login recebe credenciais e devolve
200 com token para conta ativa ou 401 genérico. Demais operações exigem identidade.
O contrato detalhado de autenticação pertence à etapa de usuários.

| Método e caminho relativo | Entrada | Sucesso |
|---|---|---|
| GET /categories | Paginação | 200, categorias ativas |
| POST /tickets | RF02 | 201, detalhe e Location |
| GET /tickets | Filtros e paginação | 200, resumo dos chamados visíveis |
| GET /tickets/{id} | ID | 200, detalhe com prazos e situação de cada SLA |
| GET /tickets/{id}/history | ID e paginação | 200, eventos em sequência crescente |
| POST /tickets/{id}/actions | action e dados da linha de RF03, exceto create | 200, detalhe atualizado |
| GET /metrics | Mesmos filtros de chamados sem paginação | 200, RF06 |

Resumo inclui ID, título, categoria, prioridade, estado, solicitante, responsável
ou null e abertura. Detalhe acrescenta descrição e dados de SLA. Listas usam
`items`, `page`, `page_size` e `total` após filtros e antes do recorte. Página
mínima e padrão 1, tamanho de 1 a 100, padrão 20. Ordenar chamados por abertura
decrescente e ID decrescente, categorias por ID crescente. Além do fim, 200 com lista vazia.

Combinar por interseção status, priority, category_id, requester_id, technician_id,
response_sla e resolution_sla por igualdade exata. from inclusivo e to exclusivo
filtram abertura em UTC. Exigir from anterior a to quando ambos presentes.
Recusar parâmetros repetidos, desconhecidos ou inválidos com 422.

Erros seguem `{"error":{"code":"forbidden","message":"Acesso negado.","fields":[]}}`.
Usar mensagens em português e nomes de campos sem reproduzir valores. Verificar
identidade, permissão do perfil, visibilidade, entrada e transição nessa ordem.

| HTTP | Código | Caso |
|---|---|---|
| 401 | unauthorized | Credencial ausente, inválida ou inativa |
| 403 | forbidden | Perfil não permite a ação |
| 404 | not_found | ID inexistente ou chamado fora do escopo |
| 400 | invalid_json | Corpo malformado |
| 415 | unsupported_media_type | Corpo enviado fora de application/json |
| 422 | invalid_request | Campo, filtro, categoria ou técnico inválido |
| 409 | conflict | Transição inválida ou conflito concorrente |
| 500 / 503 | internal_error / unavailable | Falha interna ou indisponibilidade, sem detalhes técnicos |

## RF06 · Indicadores e reconciliação

Usar um instante único por consulta e contar IDs distintos visíveis após os filtros.
Exibir total, distribuição por estado, prioridade e categoria e fila ativa
(open, triaged, assigned, in_progress). Resolvidos aguardando encerramento
ficam separados da fila ativa. Para cada SLA, contar os quatro resultados de RF04.
Conformidade percentual = 100 × met / (met + late). Exibir duas casas com
arredondamento de metade para cima e N/D se não houver marcos concluídos.
Exibir overdue separadamente para não ocultar pendências vencidas.

### Critérios de aceite da amostra

Corte em 2026-03-02T12:00:00Z. Todos os horários abaixo são UTC de 02/03/2026,
exceto a abertura de 104 em 01/03. Valores após a barra são atrasos em segundos.

| ID | Estado | Vence resposta | Resultado | Vence resolução | Resultado |
|---|---|---|---|---|---|
| 101 | closed | 09:15 | met / 0 | 11:00 | met / 0 |
| 102 | resolved | 04:00 | late / 60 | 11:00 | late / 60 |
| 103 | assigned | 11:00 | overdue / 3600 | 03/03 07:00 | pending / 0 |
| 104 | in_progress | 01/03 11:00 | met / 0 | 03/03 03:00 | pending / 0 |
| 105 | open | 12:00 | pending / 0 | 13:45 | pending / 0 |

- **CA01 · RF01–02.** Em 02/03 às 12:00, solicitante 1 vê 101, 103 e 105.
  Consultar 102 retorna 404. Tentar atribuir 103 retorna 403. Abrir com
  título em branco ou categoria 99 retorna 422. Nenhum evento adicional.
- **CA02 · RF03.** Em 02/03 às 12:01, resolver 103 antes de iniciar retorna 409.
  Tentar reiniciar 101 por nova ação start retorna 409 para o técnico responsável.
  Em 104, após transferência, o técnico anterior recebe 404 no detalhe.
- **CA03 · RF04.** 101 atinge os dois limites exatamente. 105 ainda está no prazo
  às 12:00 e passa a overdue às 12:00:01 com um segundo de atraso se nada mudar.
- **CA04 · RF05.** Na visão administrativa, page_size=2 produz [105,101],
  [103,102], [104] e depois lista vazia, sempre total 5. Combinar P1 e open
  retorna apenas 105. O intervalo [09:00,11:45) retorna apenas 101.
- **CA05 · RF06.** Cinco chamados, três ativos, um por estado exceto triaged (zero).
  P1 tem dois, demais prioridades um cada. Rede tem dois e demais categorias um cada.
  Resposta tem dois met, um late, um overdue e um pending (66,67%). Resolução
  tem um met, um late e três pending (50,00%). Somente 105 resulta em N/D para ambos.
- **CA06 · RF03.** Em cenário independente às 12:02, dois start válidos simultâneos
  do responsável por 103 retornam 200 e 409, com um único evento novo.

## RNF01–03 · Qualidade e rastreabilidade

- **RNF01** Linux Mint 22.2, Docker ou .venv isolada, sem banco do host.
- **RNF02** Dados exclusivamente fictícios, segredos externos, sem corpos, tokens
  ou dados pessoais em logs. Não retornar credenciais ou hashes nas consultas.
- **RNF03** Preservar histórico e integridade referencial. Falha antes do commit
  deve deixar estado e eventos inalterados. Testar com relógio controlado.

Rastreabilidade das etapas do projeto.

| Etapa | Referências |
|---|---|
| Arquitetura e modelo | RF01–03, RNF01–03 |
| Identidade | RF01, RF05, CA01 |
| Cadastro | RF02, RF05, CA01 |
| Fluxo e SLA | RF03–04, CA02–03 e CA06 |
| Interface | RF05–06, CA04–05 |
| Integração | CA01–06 e RNF01–03 |
| Apresentação | Contrato, demonstração e evidências de validação |
