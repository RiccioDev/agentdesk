"""Leitura de um ficheiro .env, sem dependencias.

O produto precisa de segredos fora do YAML. Este carregador aceita linhas
`CHAVE=valor`, ignora comentarios e linhas vazias, e nunca sobrepoe uma variavel
que ja exista no ambiente (o ambiente real manda).
"""

from __future__ import annotations

import os
from pathlib import Path


def load_dotenv(path: str | Path = ".env", *, override: bool = False) -> dict[str, str]:
    """Carrega o .env para os.environ e devolve o que foi aplicado."""
    ficheiro = Path(path)
    aplicadas: dict[str, str] = {}
    if not ficheiro.exists():
        return aplicadas

    for linha in ficheiro.read_text(encoding="utf-8").splitlines():
        linha = linha.strip()
        if not linha or linha.startswith("#") or "=" not in linha:
            continue
        chave, _, valor = linha.partition("=")
        chave = chave.strip()
        valor = valor.strip().strip('"').strip("'")
        if not chave:
            continue
        if chave in os.environ and not override:
            continue
        os.environ[chave] = valor
        aplicadas[chave] = valor
    return aplicadas
