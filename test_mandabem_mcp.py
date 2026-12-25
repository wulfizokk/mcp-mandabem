"""
Testes unitários para o MCP Manda Bem.
Execução 100% local com transporte HTTP mockado (sem rede e sem PII).
"""

import json
import os
import sys
import unittest
from typing import Any, Dict

# Garante path local
HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from client import MandaBemClient, ROTAS_PERMITIDAS, validar_e_achatar_produtos
from config import is_live_creation_allowed
from server import process_request


class TestMandaBemMCP(unittest.TestCase):

    def setUp(self):
        self.mock_pid = "MOCK_PLATAFORMA_ID"
        self.mock_chave = "MOCK_PLATAFORMA_CHAVE"

    def test_rotas_permitidas_estritas(self):
        """Verifica se apenas as 5 rotas documentadas no manual oficial são autorizadas."""
        esperadas = {"valor_envio", "consulta_cep", "envio", "envios", "gerar_envio"}
        self.assertEqual(ROTAS_PERMITIDAS, esperadas)

        client = MandaBemClient(
            plataforma_id=self.mock_pid,
            plataforma_chave=self.mock_chave,
            transport_fn=lambda r, p: {"sucesso": True},
        )

        rotas_proibidas = ["gerar_etiqueta", "rastreio", "cancelar", "printer/correios", "saldo"]
        for rota in rotas_proibidas:
            with self.subTest(rota=rota):
                with self.assertRaises(ValueError):
                    client._post(rota, {})

    def test_validar_e_achatar_produtos(self):
        """Testa validação e achatamento correto da Declaração de Conteúdo (produtos)."""
        # Caso válido
        produtos_validos = [
            {"nome": "Item Alfa", "quantidade": 2, "preco": 25.5},
            {"nome": "Item Beta", "quantidade": 1, "preco": 10.0},
        ]
        valido, err, achatados = validar_e_achatar_produtos(produtos_validos)
        self.assertTrue(valido)
        self.assertIsNone(err)
        self.assertEqual(achatados["produtos[0][nome]"], "Item Alfa")
        self.assertEqual(achatados["produtos[0][quantidade]"], "2")
        self.assertEqual(achatados["produtos[0][preco]"], "25.50")
        self.assertEqual(achatados["produtos[1][nome]"], "Item Beta")
        self.assertEqual(achatados["produtos[1][quantidade]"], "1")
        self.assertEqual(achatados["produtos[1][preco]"], "10.00")

        # Casos inválidos
        with self.subTest(caso="lista_vazia"):
            v, e, _ = validar_e_achatar_produtos([])
            self.assertFalse(v)
            self.assertIn("não-vazia", e)

        with self.subTest(caso="nome_vazio"):
            v, e, _ = validar_e_achatar_produtos([{"nome": "   ", "quantidade": 1, "preco": 10}])
            self.assertFalse(v)
            self.assertIn("nome", e)

        with self.subTest(caso="quantidade_invalida"):
            v, e, _ = validar_e_achatar_produtos([{"nome": "Item", "quantidade": 0, "preco": 10}])
            self.assertFalse(v)
            self.assertIn("quantidade", e)

        with self.subTest(caso="preco_negativo"):
            v, e, _ = validar_e_achatar_produtos([{"nome": "Item", "quantidade": 1, "preco": -5.0}])
            self.assertFalse(v)
            self.assertIn("preço negativo", e)

    def test_cotar_frete_mock(self):
        """Testa cotação de frete com mock de resposta da API."""
        chamadas = []

        def mock_transport(rota: str, payload: Dict[str, Any]) -> Dict[str, Any]:
            chamadas.append((rota, payload))
            return {
                "resultado": {
                    "sucesso": True,
                    "servico": payload.get("servico"),
                    "valor": "22.50",
                    "prazo": "5",
                }
            }

        client = MandaBemClient(
            plataforma_id=self.mock_pid,
            plataforma_chave=self.mock_chave,
            transport_fn=mock_transport,
        )

        resp = client.cotar_frete(
            cep_origem="88010-000",
            cep_destino="01001-000",
            peso="0.300",
            servico="pacmini",
            altura=4,
            largura=16,
            comprimento=24,
        )

        self.assertEqual(len(chamadas), 1)
        rota, payload = chamadas[0]
        self.assertEqual(rota, "valor_envio")
        self.assertEqual(payload["cep_origem"], "88010000")
        self.assertEqual(payload["cep_destino"], "01001000")
        self.assertEqual(payload["servico"], "PACMINI")
        self.assertEqual(resp["resultado"]["valor"], "22.50")

    def test_consultar_cep_mock(self):
        """Testa consulta de CEP."""
        chamadas = []

        def mock_transport(rota: str, payload: Dict[str, Any]) -> Dict[str, Any]:
            chamadas.append((rota, payload))
            return {"sucesso": True, "cidade": "Municipio Ficticio", "uf": "SC"}

        client = MandaBemClient(
            plataforma_id=self.mock_pid,
            plataforma_chave=self.mock_chave,
            transport_fn=mock_transport,
        )

        resp = client.consultar_cep("88000-000")
        self.assertEqual(chamadas[0][0], "consulta_cep")
        self.assertEqual(chamadas[0][1]["cep"], "88000000")
        self.assertTrue(resp["sucesso"])

    def test_consultar_envio_mock(self):
        """Testa consulta de envio por ref_id."""
        client = MandaBemClient(
            plataforma_id=self.mock_pid,
            plataforma_chave=self.mock_chave,
            transport_fn=lambda r, p: {"sucesso": True, "dados": {"envio_id": "12345"}},
        )

        with self.assertRaises(ValueError):
            client.consultar_envio()

        resp = client.consultar_envio(ref_id="ped-test-01")
        self.assertTrue(resp["sucesso"])
        self.assertEqual(resp["dados"]["envio_id"], "12345")

    def test_listar_envios_mock(self):
        """Testa listagem de envios com start_date e end_date."""
        chamadas = []

        def mock_transport(rota: str, payload: Dict[str, Any]) -> Dict[str, Any]:
            chamadas.append((rota, payload))
            return {"sucesso": True, "envios": []}

        client = MandaBemClient(
            plataforma_id=self.mock_pid,
            plataforma_chave=self.mock_chave,
            transport_fn=mock_transport,
        )

        resp = client.listar_envios(start_date="2026-10-01", end_date="2026-10-07")
        self.assertTrue(resp["sucesso"])
        self.assertEqual(chamadas[0][1]["start_date"], "2026-10-01")
        self.assertEqual(chamadas[0][1]["end_date"], "2026-10-07")

    def test_gerar_envio_exige_ref_id_e_produtos(self):
        """Verifica que gerar_envio rejeita payload sem ref_id ou sem produtos."""
        client = MandaBemClient(
            plataforma_id=self.mock_pid,
            plataforma_chave=self.mock_chave,
            transport_fn=lambda r, p: {},
        )

        # Sem ref_id
        res1 = client.gerar_envio({"destinatario": "Destinatario Teste"})
        self.assertFalse(res1["sucesso"])
        self.assertEqual(res1["motivo"], "ref_id_obrigatorio")

        # Sem produtos
        res2 = client.gerar_envio({"ref_id": "ped-sem-produtos", "destinatario": "Destinatario Teste"})
        self.assertFalse(res2["sucesso"])
        self.assertEqual(res2["motivo"], "declaracao_conteudo_invalida")

    def test_gerar_envio_preflight_duplicidade(self):
        """Se o ref_id já existe na consulta prévia, bloqueia imediatamente."""
        def mock_transport(rota: str, payload: Dict[str, Any]) -> Dict[str, Any]:
            if rota == "envio":
                return {"sucesso": True, "dados": {"envio_id": "999888", "status": "gerado"}}
            return {"sucesso": True}

        client = MandaBemClient(
            plataforma_id=self.mock_pid,
            plataforma_chave=self.mock_chave,
            transport_fn=mock_transport,
        )

        res = client.gerar_envio({
            "ref_id": "ped-duplicado",
            "destinatario": "Destinatario Teste",
            "produtos": [{"nome": "Item Teste", "quantidade": 1, "preco": 10.0}],
        })
        self.assertFalse(res["sucesso"])
        self.assertEqual(res["motivo"], "duplicidade_detectada")
        self.assertIn("já existe no Manda Bem", res["erro"])

    def test_gerar_envio_preflight_inconclusivo(self):
        """Se a consulta prévia por ref_id falhar ou sofrer timeout, modo seco responde inconclusivo."""
        def mock_transport(rota: str, payload: Dict[str, Any]) -> Dict[str, Any]:
            if rota == "envio":
                raise TimeoutError("Conexão expirada durante preflight")
            return {"sucesso": True}

        client = MandaBemClient(
            plataforma_id=self.mock_pid,
            plataforma_chave=self.mock_chave,
            transport_fn=mock_transport,
        )

        res = client.gerar_envio({
            "ref_id": "ped-timeout-01",
            "destinatario": "Destinatario Teste",
            "produtos": [{"nome": "Item Teste", "quantidade": 1, "preco": 10.0}],
        }, dry_run=True, confirmar=False)

        self.assertFalse(res["sucesso"])
        self.assertEqual(res["preflight"], "inconclusivo")
        self.assertEqual(res["motivo"], "preflight_inconclusivo")

    def test_gerar_envio_preflight_so_aprova_com_nao_encontrado(self):
        """Falha de rede ou de credencial chega como sucesso=False e não prova que o envio não existe."""
        respostas = {
            "queda de rede": {"sucesso": False, "erro": "Falha de comunicação HTTP: URLError: timed out"},
            "chave recusada": {"sucesso": False, "erro": "Plataforma não autorizada"},
            "sem mensagem": {"sucesso": False},
            "sucesso vazio": {"sucesso": True},
        }
        for caso, resposta in respostas.items():
            with self.subTest(caso=caso):
                client = MandaBemClient(self.mock_pid, self.mock_chave, transport_fn=lambda r, p: resposta)
                res = client.gerar_envio({
                    "ref_id": "ped-falha",
                    "produtos": [{"nome": "Item Teste", "quantidade": 1, "preco": 10.0}],
                })
                self.assertEqual(res.get("preflight"), "inconclusivo")
                self.assertFalse(res["sucesso"])

    def test_gerar_envio_modo_seco_sem_flags_internas(self):
        """Modo seco aprovado: não posta na API e limpa chaves internas dry_run/confirmar do payload."""
        chamadas = []

        def mock_transport(rota: str, payload: Dict[str, Any]) -> Dict[str, Any]:
            chamadas.append(rota)
            if rota == "envio":
                return {"sucesso": False, "erro": "não foi encontrado"}
            return {"sucesso": True}

        client = MandaBemClient(
            plataforma_id=self.mock_pid,
            plataforma_chave=self.mock_chave,
            transport_fn=mock_transport,
        )

        res = client.gerar_envio(
            {
                "ref_id": "ped-novo-001",
                "destinatario": "Destinatario Teste",
                "cep": "01000000",
                "dry_run": True,
                "confirmar": False,
                "produtos": [
                    {"nome": "Item A", "quantidade": 2, "preco": 15.0},
                    {"nome": "Item B", "quantidade": 1, "preco": 30.0},
                ],
            },
            dry_run=True,
            confirmar=False,
        )

        # Deve chamar apenas o preflight ("envio"), NUNCA "gerar_envio"
        self.assertEqual(chamadas, ["envio"])
        self.assertTrue(res["sucesso"])
        self.assertEqual(res["modo"], "dry_run")
        self.assertEqual(res["preflight"], "aprovado_sem_duplicata")
        self.assertFalse(res["executado"])

        # As flags internas 'dry_run' e 'confirmar' NÃO devem estar no payload_preparado
        prep = res["payload_preparado"]
        self.assertNotIn("dry_run", prep)
        self.assertNotIn("confirmar", prep)
        self.assertNotIn("produtos", prep)  # O original em lista foi achatado
        self.assertEqual(prep["produtos[0][nome]"], "Item A")
        self.assertEqual(prep["produtos[0][quantidade]"], "2")
        self.assertEqual(prep["produtos[0][preco]"], "15.00")
        self.assertEqual(prep["produtos[1][nome]"], "Item B")

    def test_gerar_envio_confirmado_bloqueado_sem_flag_ambiente(self):
        """Mesmo com confirmar=True, bloqueia criação real se flag de ambiente estiver desligada."""
        os.environ["MANDABEM_ALLOW_LIVE_CREATION"] = "false"

        def mock_transport(rota: str, payload: Dict[str, Any]) -> Dict[str, Any]:
            if rota == "envio":
                return {"sucesso": False, "erro": "inexistente"}
            return {"sucesso": True}

        client = MandaBemClient(
            plataforma_id=self.mock_pid,
            plataforma_chave=self.mock_chave,
            transport_fn=mock_transport,
        )

        res = client.gerar_envio(
            {
                "ref_id": "ped-novo-002",
                "destinatario": "Destinatario Teste",
                "produtos": [{"nome": "Item", "quantidade": 1, "preco": 10.0}],
            },
            dry_run=False,
            confirmar=True,
        )

        self.assertFalse(res["sucesso"])
        self.assertEqual(res["motivo"], "criacao_real_desativada")

    def test_mcp_protocol_initialize_and_tools(self):
        """Verifica ciclo básico do protocolo MCP JSON-RPC e schema atualizado."""
        # 1. Initialize
        res_init = process_request({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
        self.assertEqual(res_init["id"], 1)
        self.assertEqual(res_init["result"]["serverInfo"]["name"], "mandabem-mcp")

        # 2. Tools list
        res_tools = process_request({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        tools_dict = {t["name"]: t for t in res_tools["result"]["tools"]}
        self.assertEqual(len(tools_dict), 5)
        self.assertIn("produtos", tools_dict["gerar_envio"]["inputSchema"]["properties"])
        self.assertIn("produtos", tools_dict["gerar_envio"]["inputSchema"]["required"])


if __name__ == "__main__":
    unittest.main()
