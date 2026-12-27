# Identidade e acesso · RF01 e RF05

A rota técnica GET /health continua pública. Em /api/v1, o único acesso anônimo
é POST /auth/login. O proxy do frontend encaminha /api/v1/ sem CORS. Para testar
no Swagger em http://127.0.0.1:8010/docs, envie username e password em JSON
e use apenas access_token em Authorize. Não compartilhe a tela ou exemplos
gerados com credenciais. O Swagger pode manter dados na sessão do navegador.

| Operação | Permissão | Resultado |
|---|---|---|
| POST /auth/login | Público | 200 com access_token, token_type Bearer e expires_in 900 |
| GET /auth/me | Conta ativa autenticada | 200, próprio perfil |
| GET /users | admin | 200, items, page, page_size e total por ID crescente |
| POST /users | admin | 201 com perfil ativo e Location |
| GET /users/{id} | admin | 200, perfil |
| PATCH /users/{id} | admin | 200, perfil atualizado |

Perfis públicos para o titular ou administrador incluem id, username, name, role e
active. Na criação, informe username imutável de 3–40 letras minúsculas ASCII,
dígitos ou sublinhado, name de 1–120 caracteres visíveis após aparar espaços,
role (requester, technician ou admin) e password de 12–128 caracteres sem normalização.
Na alteração envie pelo menos um de name, role, active, password ou revoke=true.
Não envie null. A listagem aceita page a partir de 1 e page_size de 1 a 100,
padrões 1 e 20. Não há exclusão ou autocadastro.

As respostas de erro seguem o envelope de RF05, com fields vazio para não refletir
dados. 401 para falha de login, expiração ou revogação, 403 para acesso proibido,
404 para conta ausente, 409 para duplicidade ou proteção administrativa, 400 para
JSON inválido, 415 para mídia inválida, 422 para entrada inválida e 503 para
indisponibilidade do banco. O [contrato](requirements.md) define as
operações de chamados. A política de propriedade em security.allowed recebe IDs
confiáveis do servidor e é testada isoladamente. A [fila](tickets.md) aplica o escopo também nas consultas SQL.

## Segurança e limites

- Argon2id usa salt aleatório por senha. A assinatura HS256 exige uma chave externa
  independente de 32 bytes. Validação de emissor, audiência, sujeito, emissão,
  expiração e versão. A API consulta o perfil e a atividade no banco a cada acesso.
  Ignora perfis declarados pelo cliente e rejeita cabeçalhos Bearer duplicados.
- Trocar senha, enviar role ou active ou revogar incrementa a versão na transação.
  Uma trava consultiva serializa alterações administrativas e protege o último
  admin ativo. Técnico em assigned ou in_progress não pode ser desativado ou
  mudar de perfil sem transferência. A futura atribuição deve respeitar essa
  mesma sincronização. Requisições já autorizadas podem terminar.
- React mantém o JWT em memória. Sair ou recarregar descarta a sessão local.
  Sair não revoga cópias externas. O token expira em 15 minutos, sem renovação.
  O cliente revalida ao recuperar foco e a cada minuto. Uma resposta 401 encerra
  a sessão e 403 indica acesso negado. Senhas não vão para armazenamento web.
- Apenas uso local. Sem limitação de tentativas, MFA ou recuperação pública de
  senha. Preserve acesso administrativo. Trocar a chave e recriar a API invalida
  todas as sessões. Não publicar o serviço diretamente na internet.
