#!/usr/bin/env python3
"""
Servidor MCP stdio para integração segura com a API Manda Bem.

Protocolo: JSON-RPC 2.0 sobre stdio (delimitado por newline).
Rotas oficiais documentadas no manual público (https://site.mandabem.com.br/api/):
- valor_envio -> cotar
- consulta_cep -> consultar_cep
- envio -> consultar_envio
- envios -> listar_envios
- gerar_envio -> gerar_envio (modo seco e validação obrigatória de produtos DACE)

Sem rotas de débito/compra, cancelamento ou rastreio.
"""

import json
import os
import sys
from typing import Any, Dict, Optional

# Garante import local dos módulos do MCP
HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from client import MandaBemClient

# -----------------------------------------------------------------------------
# Definição das Ferramentas MCP
# -----------------------------------------------------------------------------

TOOLS = [
    {
        "name": "cotar",
        "description": "Cota o valor do frete e prazos no Manda Bem via endpoint oficial /ws/valor_envio.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "cep_origem": {
                    "type": "string",
                    "description": "CEP de origem (apenas dígitos ou com hífen).",
                },
                "cep_destino": {
                    "type": "string",
                    "description": "CEP de destino (apenas dígitos ou com hífen).",
                },
                "peso": {
                    "type": "string",
                    "description": "Peso em kg (ex: '0.300' para até 300g, '1.000' para até 1kg).",
                },
                "servico": {
                    "type": "string",
                    "enum": ["PACMINI", "PAC", "SEDEX"],
                    "description": "Modalidade de frete: PACMINI (Envio Mini), PAC ou SEDEX.",
                },
                "altura": {
                    "type": "number",
                    "description": "Altura da embalagem em cm (opcional).",
                },
                "largura": {
                    "type": "number",
                    "description": "Largura da embalagem em cm (opcional).",
                },
                "comprimento": {
                    "type": "number",
                    "description": "Comprimento da embalagem em cm (opcional).",
                },
            },
            "required": ["cep_origem", "cep_destino", "peso", "servico"],
        },
    },
    {
        "name": "consultar_cep",
        "description": "Consulta dados de localidade de um CEP via endpoint oficial /ws/consulta_cep.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "cep": {
                    "type": "string",
                    "description": "CEP a ser consultado (8 caracteres numéricos).",
                },
            },
            "required": ["cep"],
        },
    },
    {
        "name": "consultar_envio",
        "description": "Consulta dados e status de um envio específico via endpoint oficial /ws/envio por id ou ref_id.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "id": {
                    "type": "string",
                    "description": "ID numérico do envio no Manda Bem (envio_id).",
                },
                "ref_id": {
                    "type": "string",
                    "description": "Referência única estável do pedido (ex: 'ped-1234abcd').",
                },
            },
        },
    },
    {
        "name": "listar_envios",
        "description": "Lista envios cadastrados via endpoint oficial /ws/envios por período.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "start_date": {
                    "type": "string",
                    "description": "Data de início no padrão YYYY-MM-DD (ex: '2026-10-01').",
                },
                "end_date": {
                    "type": "string",
                    "description": "Data de término no padrão YYYY-MM-DD (ex: '2026-10-07').",
                },
            },
        },
    },
    {
        "name": "gerar_envio",
        "description": (
            "Prepara e valida um envio na fila do Manda Bem com preflight obrigatório de duplicidade por ref_id "
            "e lista de produtos para a Declaração de Conteúdo (DACE). "
            "Roda em MODO SECO (dry_run=true) por padrão, simulando o payload sem postar. "
            "A criação real requer autorização explícita e permanece desativada por segurança neste MVP."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "ref_id": {
                    "type": "string",
                    "description": "Identificador único estável do pedido (obrigatório, ex: 'ped-xxxxxxxx').",
                },
                "forma_envio": {
                    "type": "string",
                    "enum": ["PACMINI", "PAC", "SEDEX"],
                    "description": "Serviço de envio escolhido.",
                },
                "destinatario": {
                    "type": "string",
                    "description": "Nome completo do destinatário (máximo 40 caracteres).",
                },
                "cep": {
                    "type": "string",
                    "description": "CEP de entrega (8 dígitos).",
                },
                "logradouro": {
                    "type": "string",
                    "description": "Endereço / rua.",
                },
                "numero": {
                    "type": "string",
                    "description": "Número do imóvel.",
                },
                "complemento": {
                    "type": "string",
                    "description": "Complemento (máximo 30 caracteres).",
                },
                "bairro": {
                    "type": "string",
                    "description": "Bairro (máximo 30 caracteres).",
                },
                "cidade": {
                    "type": "string",
                    "description": "Cidade de entrega.",
                },
                "estado": {
                    "type": "string",
                    "description": "UF do estado (ex: 'SP', 'RJ', 'SC').",
                },
                "peso": {
                    "type": "string",
                    "description": "Faixa de peso em kg (ex: '0.300').",
                },
                "cpf_destinatario": {
                    "type": "string",
                    "description": "CPF do destinatário para a Declaração de Conteúdo.",
                },
                "email": {
                    "type": "string",
                    "description": "E-mail de contato.",
                },
                "telefone": {
                    "type": "string",
                    "description": "Telefone com DDD.",
                },
                "produtos": {
                    "type": "array",
                    "description": "Lista de produtos para a Declaração de Conteúdo (obrigatório, não-vazia).",
                    "items": {
                        "type": "object",
                        "properties": {
                            "nome": {"type": "string", "description": "Descrição do item."},
                            "quantidade": {"type": "integer", "description": "Quantidade (inteiro positivo)."},
                            "preco": {"type": "number", "description": "Preço unitário em reais (não-negativo)."},
                        },
                        "required": ["nome", "quantidade", "preco"],
                    },
                },
                "confirmar": {
                    "type": "boolean",
                    "description": "Flag de confirmação explícita de emissão. Padrão: false.",
                    "default": False,
                },
                "dry_run": {
                    "type": "boolean",
                    "description": "Se verdadeiro, apenas simula e valida. Padrão: true.",
                    "default": True,
                },
            },
            "required": [
                "ref_id",
                "forma_envio",
                "destinatario",
                "cep",
                "logradouro",
                "numero",
                "bairro",
                "cidade",
                "estado",
                "peso",
                "cpf_destinatario",
                "produtos",
            ],
        },
    },
]

# -----------------------------------------------------------------------------
# Handlers de Execução
# -----------------------------------------------------------------------------

CLIENT = MandaBemClient()


def handle_cotar(args: Dict[str, Any]) -> Dict[str, Any]:
    return CLIENT.cotar_frete(
        cep_origem=args["cep_origem"],
        cep_destino=args["cep_destino"],
        peso=args["peso"],
        servico=args["servico"],
        altura=args.get("altura"),
        largura=args.get("largura"),
        comprimento=args.get("comprimento"),
    )


def handle_consultar_cep(args: Dict[str, Any]) -> Dict[str, Any]:
    return CLIENT.consultar_cep(cep=args["cep"])


def handle_consultar_envio(args: Dict[str, Any]) -> Dict[str, Any]:
    return CLIENT.consultar_envio(id=args.get("id"), ref_id=args.get("ref_id"))


def handle_listar_envios(args: Dict[str, Any]) -> Dict[str, Any]:
    start = args.get("start_date") or args.get("data_inicial")
    end = args.get("end_date")
    return CLIENT.listar_envios(start_date=start, end_date=end)


def handle_gerar_envio(args: Dict[str, Any]) -> Dict[str, Any]:
    dry_run = args.get("dry_run", True)
    confirmar = args.get("confirmar", False)
    return CLIENT.gerar_envio(payload=args, dry_run=dry_run, confirmar=confirmar)


HANDLERS = {
    "cotar": handle_cotar,
    "consultar_cep": handle_consultar_cep,
    "consultar_envio": handle_consultar_envio,
    "listar_envios": handle_listar_envios,
    "gerar_envio": handle_gerar_envio,
}

# -----------------------------------------------------------------------------
# Loop de Protocolo JSON-RPC 2.0 (stdio)
# -----------------------------------------------------------------------------


def send_response(msg: Dict[str, Any]) -> None:
    sys.stdout.write(json.dumps(msg, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def process_request(req: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    mid = req.get("id")
    method = req.get("method")
    params = req.get("params") or {}

    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": mid,
            "result": {
                "protocolVersion": params.get("protocolVersion", "2024-11-05"),
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "mandabem-mcp", "version": "0.1.1"},
            },
        }

    if method in ("notifications/initialized", "initialized"):
        return None

    if method == "ping":
        return {"jsonrpc": "2.0", "id": mid, "result": {}}

    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": mid, "result": {"tools": TOOLS}}

    if method == "tools/call":
        name = params.get("name")
        args = params.get("arguments") or {}
        handler = HANDLERS.get(name)
        if not handler:
            return {
                "jsonrpc": "2.0",
                "id": mid,
                "error": {"code": -32601, "message": f"Ferramenta não encontrada: {name}"},
            }

        try:
            result = handler(args)
        except Exception as e:
            result = {"sucesso": False, "erro": f"{type(e).__name__}: {str(e)}"}

        is_error = isinstance(result, dict) and (result.get("sucesso") is False or "erro" in result)

        return {
            "jsonrpc": "2.0",
            "id": mid,
            "result": {
                "content": [
                    {
                        "type": "text",
                        "text": json.dumps(result, ensure_ascii=False, indent=2),
                    }
                ],
                "isError": is_error,
            },
        }

    if mid is not None:
        return {
            "jsonrpc": "2.0",
            "id": mid,
            "error": {"code": -32601, "message": f"Método não suportado: {method}"},
        }
    return None


def main() -> None:
    try:
        sys.stdin.reconfigure(encoding="utf-8")
        sys.stdout.reconfigure(encoding="utf-8")
    except AttributeError:
        pass

    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError:
            continue

        resp = process_request(req)
        if resp is not None:
            send_response(resp)


if __name__ == "__main__":
    main()
