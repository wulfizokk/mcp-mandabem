"""
Módulo de configuração e carregamento de credenciais para o MCP Manda Bem.
Carrega variáveis de ambiente ou um arquivo .env local sem expor valores.
"""

import os
from typing import Dict, Optional, Tuple

ENV_ID = "MANDABEM_PLATAFORMA_ID"
ENV_CHAVE = "MANDABEM_PLATAFORMA_CHAVE"
ENV_ALLOW_LIVE = "MANDABEM_ALLOW_LIVE_CREATION"


def get_secrets_file_path() -> str:
    """Retorna o caminho padrão esperado para o arquivo de segredos."""
    # MANDABEM_ENV_FILE aponta para outro lugar; sem ela, usa mandabem.env ao lado deste arquivo
    base_dir = os.path.dirname(os.path.abspath(__file__))
    return os.environ.get("MANDABEM_ENV_FILE") or os.path.join(base_dir, "mandabem.env")


def load_env_file(file_path: Optional[str] = None) -> None:
    """
    Carrega variáveis do arquivo de segredos se ainda não estiverem no os.environ.
    Não imprime nem expõe os valores.
    """
    path = file_path or get_secrets_file_path()
    if not os.path.isfile(path):
        return

    try:
        with open(path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                if line.startswith("export "):
                    line = line[len("export "):].strip()
                if "=" in line:
                    key, val = line.split("=", 1)
                    key = key.strip()
                    val = val.strip().strip('"').strip("'")
                    if key and key not in os.environ:
                        os.environ[key] = val
    except Exception:
        # Falha silenciosa para evitar vazamento em traces
        pass


def get_credentials(auto_load: bool = True) -> Tuple[str, str]:
    """
    Obtém plataforma_id e plataforma_chave.
    Lança ValueError se não estiverem definidas.
    """
    if auto_load:
        load_env_file()

    pid = os.environ.get(ENV_ID, "").strip()
    chave = os.environ.get(ENV_CHAVE, "").strip()

    if not pid or not chave:
        raise ValueError(
            f"Credenciais Manda Bem ausentes. Defina {ENV_ID} e {ENV_CHAVE} no ambiente ou no arquivo mandabem.env."
        )

    return pid, chave


def is_live_creation_allowed() -> bool:
    """
    Indica se o envio real (POST gerar_envio) está explicitamente liberado.
    Por padrão é False e deve permanecer False neste MVP.
    """
    val = os.environ.get(ENV_ALLOW_LIVE, "").strip().lower()
    return val in ("true", "1", "yes")
