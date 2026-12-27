# Integração e limites da validação

No Linux Mint 22.2 use as portas 8010 e 5175 livres e os pré-requisitos do
[README](../README.md). Execute na raiz com Docker Compose v2 e Python 3.12.

```bash
python3 tests/ports.py
CHECK_BROWSER=1 bash tests/verify.sh
```

O navegador exige Node 24 e Chrome ou Chromium locais. A variável CHROME_BIN
pode indicar o executável. Sem esses pré-requisitos, use `bash tests/verify.sh`
para executar a mesma sequência sem navegador. Na CI ele é obrigatório.
O npm ci da etapa de navegador recria node_modules do frontend.

## Como interpretar a execução

- O primeiro projeto inicia PostgreSQL sem porta publicada e termina de
  propósito com código 73. O segundo executa a suíte e deve terminar com 0.
  Em cada saída, o script consulta contêineres e redes pelo rótulo do projeto
  aleatório e verifica se o volume de dados ainda existe. Para observar o
  código isoladamente, use `bash tests/integration.sh --fail-after-db`.
- O build executa testes de apresentação em Node, compilação TypeScript e Vite.
  O backend usa unittest e TestClient com banco efêmero. As migrações sobem,
  revertem e sobem novamente antes dos cadastros. A recriação do contêiner
  verifica a persistência de um chamado e de seu evento inicial.
- O relógio controlado permite conferir os limites inclusivos, os cinco casos
  da amostra e as porcentagens de SLA. A indisponibilidade do healthcheck é
  simulada. No rollback, o teste injeta uma divisão por zero real no PostgreSQL
  entre a atualização do chamado e o evento.
- Com os serviços ativos, tests/http_flow.py autentica pelo proxy e usa a API
  via TCP. Verifica isolamento entre solicitantes e perfis, duas tentativas
  concorrentes de iniciar e os seis eventos. SQL via psql no contêiner calcula
  os percentuais P2 pelos horários dos eventos, sem ler o resultado de SLA
  da API. Este cenário usa um único chamado concluído. A suíte de backend
  também verifica denominadores mistos e ausência de marcos.
- O roteiro Playwright testa os três perfis, incluindo login por teclado
  (ordem de foco), fluxo, histórico e filtros. Verifica nomes acessíveis dos
  controles visíveis selecionados, largura da página e alinhamento do SLA em
  375, 768 e 1280 pixels. É uma verificação básica em Chromium, sem certificação
  WCAG, leitor de tela, dispositivos físicos ou outros motores de navegador.
- O verificador de logs procura os segredos gerados, padrões de autenticação
  e trechos fictícios conhecidos. Não detecta todo conteúdo sensível possível.

Volumes preservados ocupam espaço a cada execução. O encerramento por SIGKILL
ou uma falha do daemon pode impedir a limpeza. A concorrência testada é uma
disputa de duas requisições, sem medição de capacidade sob carga sustentada.
