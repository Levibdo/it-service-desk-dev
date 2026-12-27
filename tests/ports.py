"""Verificação local antes de publicar os serviços do projeto."""
import socket

for port in (8010, 5175):
    with socket.socket() as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind(("127.0.0.1", port))
        except OSError:
            raise SystemExit(f"Porta {port} indisponível. Preserve os serviços existentes.")
print("Portas locais 8010 e 5175 disponíveis.")
