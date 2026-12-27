"""Provisionamento local único em terminal privado."""
import sys
import warnings
from getpass import GetPassWarning, getpass

from fastapi import HTTPException
from sqlalchemy.exc import SQLAlchemyError

from app.accounts import create
from app.database import database_engine
from app.security import Create


def main():
    if len(sys.argv) != 1 or not sys.stdin.isatty():
        raise SystemExit("Use um terminal interativo, sem argumentos.")
    warnings.simplefilter("error", GetPassWarning)
    try:
        name = input("Nome de exibição: ")
        username = input("Login: ")
        password = getpass("Senha: ")
        if password != getpass("Confirmação: "):
            raise SystemExit("Senhas diferentes.")
        data = Create(name=name, username=username, password=password, role="admin")
        create(database_engine(), data, bootstrap=True)
    except (GetPassWarning, ValueError, EOFError, HTTPException, SQLAlchemyError):
        raise SystemExit("Confira os dados, o terminal e se o banco ainda não possui contas.") from None
    print("Primeiro administrador criado.")


if __name__ == "__main__":
    main()
