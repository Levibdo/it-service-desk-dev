# Service Desk de TI · apresentação técnica

## Resumo

Aplicação de portfólio para uma equipe fictícia de suporte. O solicitante
acompanha o próprio incidente, o técnico registra o atendimento e o administrador
coordena a fila. A implementação liga um painel React a uma API FastAPI e a um
banco PostgreSQL com histórico transacional. O problema central é medir dois
compromissos independentes, primeira resposta e solução, sem expor chamados de
outros usuários.

## Currículo

**Service Desk de TI | Projeto pessoal assistido por IA**
Definição de requisitos e validação de um sistema com React, TypeScript,
FastAPI e PostgreSQL. Conferência de permissões por perfil, histórico e
indicadores de SLA em Linux Mint com Docker Compose. Suíte de 41 testes
automatizados e cenário de navegador no GitHub Actions.

## LinkedIn · sugestão de texto

Um chamado pode ter a primeira resposta atrasada e ainda ser resolvido no prazo?
Foi esse o cenário que conferi no meu projeto de Service Desk de TI.

Ao validar um chamado fictício no Linux Mint, recalculei um atraso de 13.428
segundos na primeira resposta. A resolução cumpriu a meta. Separar esses dois
relógios ajuda a identificar onde a equipe precisa agir.

O projeto combina React, FastAPI e PostgreSQL. A suíte também testa duas
tentativas simultâneas de iniciar o mesmo chamado e verifica se o histórico
continua consistente. Usei ChatGPT e Codex para apoiar o desenvolvimento,
revisei as entregas e validei o fluxo localmente.

## Competências demonstradas pelo projeto

- Modelagem de estados e permissões por perfil e propriedade do recurso.
- Transações e restrições relacionais, migrações e consultas SQL de conferência.
- Componentes React, formulários, filtros e tratamento de ausência de dados.
- Testes automatizados, isolamento com Compose e revisão de entregas por PR.

## Roteiro de dois minutos

**0–25 s · Problema.** Mostre a [fila](images/fila.png). Explique que o suporte
precisa saber quais incidentes continuam ativos e quem pode agir em cada um.

**25–55 s · Fluxo.** Abra o [detalhe](images/detalhe.png). Aponte a triagem,
a atribuição e a primeira resposta. Mostre que a resolução é registrada pelo
técnico e a confirmação pode ser feita pelo solicitante. Identifique os seis
eventos e o autor de cada ação.

**55–85 s · Indicadores.** No [painel](images/painel.png), explique por que
8 respostas no prazo em 9 concluídas resultam em 88,89%. Compare com 5 soluções
no prazo em 6 concluídas, ou 83,33%. Os vencidos ainda sem marco ficam separados.
Essas contagens pertencem ao banco dos testes, incluindo cenários adicionais.

**85–110 s · Integridade.** Mostre o [teste HTTP](../tests/http_flow.py).
Duas requisições simultâneas produzem um sucesso e um conflito. O teste verifica
que existe apenas um evento de início e recalcula os percentuais por SQL.

**110–120 s · Participação.** Explique o auxílio da IA, sua validação local e
uma melhoria que investigaria, como medir o efeito dos bloqueios sob carga.

## Dez perguntas de entrevista

1. **Por que verificar o perfil na API?** Um cliente pode ignorar a interface.
   A [política](../backend/app/security.py) verifica o papel e a relação do usuário
   com o chamado. O escopo também limita as agregações.
2. **Como evitar que o painel revele dados de terceiros?** Fila e indicadores
   usam a mesma [consulta filtrada](../backend/app/tickets.py). A visibilidade
   restringe os registros antes do agrupamento, inclusive nas pesquisas por ID de técnico.
3. **Por que guardar os vencimentos na abertura?** As metas da prioridade são
   copiadas para o [chamado](../backend/app/models.py). Uma mudança futura de política
   não recalcula silenciosamente os prazos anteriores.
4. **O que acontece exatamente no vencimento?** A [comparação](../backend/app/workflow.py)
   é inclusiva. Sem marco ainda está no prazo. Com marco, a meta foi cumprida.
5. **Como ordenar eventos no mesmo segundo?** A chave composta por chamado e
   sequência elimina a ambiguidade. O [histórico](../backend/app/tickets.py)
   também usa a posição do início para interpretar transferências.
6. **Como duas requisições concorrentes são tratadas?** A [transação](../backend/app/tickets.py)
   bloqueia o registro e verifica novamente o estado. Depois do primeiro início,
   o segundo encontra o chamado em atendimento e recebe 409.
7. **Como provar o rollback?** O [teste de regressão](../backend/tests/test_tickets.py)
   provoca uma divisão por zero antes de inserir o evento. Depois compara o
   detalhe e o histórico com os valores anteriores.
8. **Qual a diferença entre 0% e N/D?** Zero significa que todos os marcos
   concluídos atrasaram. Sem nenhum marco concluído o denominador é zero.
   A API retorna null e a [interface](../frontend/src/presentation.ts) mostra N/D.
9. **Como revogar um JWT antes de expirar?** O servidor compara a versão do
   token com a versão atual da credencial. A [gestão de contas](../backend/app/accounts.py)
   permite invalidar sessões ao alterar a versão.
10. **O que a CI ainda não comprova?** O [roteiro](limitations.md) testa uma
    disputa entre duas requisições e navegação em Chromium. Avaliar capacidade
    sustentada e acessibilidade com leitor de tela exigiria ensaios adicionais.

## Participação

O mantenedor orientou o escopo, revisou e aprovou etapas, executou validações
no Linux Mint e conferiu manualmente prazos e indicadores. ChatGPT auxiliou
na estruturação das tarefas e na discussão dos resultados. Codex produziu
código, testes e documentação, executou verificações no ambiente de nuvem e
preparou os PRs. O material descreve um projeto de estudo, sem alegar experiência
profissional em produção ou autoria individual de todo o código.
