"""Verifica logs do Compose por pipe sem imprimir o conteúdo."""
import os
import re
import sys

values = [os.environ[name] for name in
          ("JWT_SECRET", "E2E_PASSWORD", "API_DB_PASSWORD", "POSTGRES_PASSWORD")]
values.extend(["Enlace HTTP fictício", "Teste de conectividade", "Enlace virtual restaurado"])
pattern = re.compile(r"\$argon2id\$|eyJ[\w-]+\.eyJ[\w-]+\.[\w-]+|authorization:\s*bearer", re.I)
seen = False
for line in sys.stdin:
    seen = True
    if pattern.search(line) or any(value in line for value in values):
        raise SystemExit("Conteúdo sensível detectado nos logs de teste.")
if not seen:
    raise SystemExit("Sem logs para conferir.")
