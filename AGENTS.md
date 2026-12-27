# Desenvolvimento do Service Desk

- Leia a issue completa, os comentários e o [contrato](docs/requirements.md). Confira dependências e o estado do checkout. Preserve alterações locais. Trabalhe em uma issue por vez, em branch própria a partir da main atualizada por fast-forward.
- Use português na documentação e nomes técnicos consistentes com a [amostra fictícia](examples/tickets.json). Não antecipe outras entregas. Registre decisões, hipóteses e divergências no PR.
- Ambiente de referência Linux Mint 22.2. Use Docker Compose exclusivo ou .venv local, sem sudo ou instalações globais. Isole banco, rede e volume de teste. Não use PostgreSQL do host, remova volumes, execute limpezas globais ou interrompa outros projetos.
- Use apenas dados fictícios. Mantenha credenciais externas ao código e fora de imagens, logs, exemplos e Git. Não exponha informações pessoais. Preserve TLS, a privacidade do repositório e a licença MIT.
- Valide os critérios da issue, confira exemplos por cálculo independente e teste limites e acessos negados quando aplicáveis. Para correções, reproduza a falha e inclua regressão. Diferencie verificações executadas, simulações e pendências.
- Antes de cada commit, confira o diff preparado e execute `git diff --cached --check`. Verifique silenciosamente autor e committer efetivos contra o noreply confirmado do GitHub. Pare se houver dúvida.
- Abra PR para main vinculado por referência à issue. Informe arquivos, evidências, comandos e limitações. Aguarde aprovação do mantenedor antes de integrar, encerrar a issue ou iniciar a próxima. Não publique sem autorização.
