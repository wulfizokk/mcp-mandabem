"""
Cliente de integração com a API WebService (WS) do Manda Bem.
Rotas oficiais documentadas no manual público (https://site.mandabem.com.br/api/):
- valor_envio
- consulta_cep
- envio
- envios
- gerar_envio

Nenhuma rota fora dessa lista é autorizada.
"""

import json
import urllib.parse
import urllib.request
from typing import Any, Callable, Dict, List, Optional, Tuple

from config import get_credentials, is_live_creation_allowed

ROTAS_PERMITIDAS = {
    "valor_envio",
    "consulta_cep",
    "envio",
    "envios",
    "gerar_envio",
}

BASE_URL = "https://mandabem.com.br/ws/"


def validar_e_achatar_produtos(produtos: Any) -> Tuple[bool, Optional[str], Dict[str, str]]:
    """
    Valida a lista de produtos da declaração de conteúdo (DACE/DC-e) e a achata
    no formato form-urlencoded oficial:
    produtos[i][nome], produtos[i][quantidade], produtos[i][preco] (i iniciando em 0).
    """
    if not isinstance(produtos, list) or len(produtos) == 0:
        return (
            False,
            "Declaração de conteúdo ('produtos') é obrigatória e deve ser uma lista não-vazia.",
            {},
        )

    achatados: Dict[str, str] = {}
    for i, item in enumerate(produtos):
        if not isinstance(item, dict):
            return (
                False,
                f"Item {i} em 'produtos' deve ser um dicionário com nome, quantidade e preco.",
                {},
            )

        nome = str(item.get("nome") or "").strip()
        if not nome:
            return False, f"Item {i} em 'produtos' deve conter 'nome' não-vazio.", {}

        # Quantidade: inteiro positivo
        try:
            qtd_val = item.get("quantidade")
            qtd = int(qtd_val)
            if qtd <= 0:
                return (
                    False,
                    f"Item {i} ('{nome}') possui quantidade inválida ({qtd_val}). Deve ser inteiro positivo.",
                    {},
                )
        except (ValueError, TypeError):
            return (
                False,
                f"Item {i} ('{nome}') possui quantidade não-numérica ({item.get('quantidade')}).",
                {},
            )

        # Preço: decimal não-negativo
        try:
            preco_val = item.get("preco")
            preco = float(preco_val)
            if preco < 0:
                return (
                    False,
                    f"Item {i} ('{nome}') possui preço negativo ({preco_val}). Deve ser não-negativo.",
                    {},
                )
        except (ValueError, TypeError):
            return (
                False,
                f"Item {i} ('{nome}') possui preço inválido ({item.get('preco')}).",
                {},
            )

        achatados[f"produtos[{i}][nome]"] = nome
        achatados[f"produtos[{i}][quantidade]"] = str(qtd)
        achatados[f"produtos[{i}][preco]"] = f"{preco:.2f}"

    return True, None, achatados


class MandaBemClient:
    """Cliente para a API Manda Bem WebService."""

    def __init__(
        self,
        plataforma_id: Optional[str] = None,
        plataforma_chave: Optional[str] = None,
        transport_fn: Optional[Callable[[str, Dict[str, Any]], Dict[str, Any]]] = None,
    ):
        self._plataforma_id = plataforma_id
        self._plataforma_chave = plataforma_chave
        self._transport_fn = transport_fn

    def _obter_auth(self) -> Tuple[str, str]:
        if self._plataforma_id and self._plataforma_chave:
            return self._plataforma_id, self._plataforma_chave
        return get_credentials()

    def _post(self, rota: str, campos: Dict[str, Any]) -> Dict[str, Any]:
        """Executa POST form-urlencoded na rota autorizada."""
        if rota not in ROTAS_PERMITIDAS:
            raise ValueError(f"Rota '{rota}' não autorizada. Rotas permitidas: {sorted(ROTAS_PERMITIDAS)}")

        pid, chave = self._obter_auth()
        payload = dict(campos)
        payload["plataforma_id"] = pid
        payload["plataforma_chave"] = chave

        # Se houver transporte mockado (para testes sem rede), utiliza-o
        if self._transport_fn is not None:
            return self._transport_fn(rota, payload)

        url = f"{BASE_URL}{rota}"
        data_encoded = urllib.parse.urlencode(payload).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=data_encoded,
            headers={
                "Content-Type": "application/x-www-form-urlencoded",
                "User-Agent": "MandaBemMCP/0.1.0",
            },
            method="POST",
        )

        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                raw = resp.read().decode("utf-8")
                try:
                    parsed = json.loads(raw)
                    return parsed
                except json.JSONDecodeError:
                    return {
                        "sucesso": False,
                        "erro": "Resposta não-JSON retornada pelo servidor Manda Bem",
                        "raw": raw[:200],
                    }
        except Exception as e:
            return {
                "sucesso": False,
                "erro": f"Falha de comunicação HTTP: {type(e).__name__}: {str(e)}",
            }

    # -------------------------------------------------------------------------
    # Operações de Leitura
    # -------------------------------------------------------------------------

    def cotar_frete(
        self,
        cep_origem: str,
        cep_destino: str,
        peso: float | str,
        servico: str,
        altura: Optional[float | int] = None,
        largura: Optional[float | int] = None,
        comprimento: Optional[float | int] = None,
    ) -> Dict[str, Any]:
        """Cota o valor do frete via /ws/valor_envio."""
        params: Dict[str, Any] = {
            "cep_origem": str(cep_origem).replace("-", "").strip(),
            "cep_destino": str(cep_destino).replace("-", "").strip(),
            "peso": str(peso).strip(),
            "servico": servico.strip().upper(),
        }
        if altura is not None:
            params["altura"] = str(altura)
        if largura is not None:
            params["largura"] = str(largura)
        if comprimento is not None:
            params["comprimento"] = str(comprimento)

        return self._post("valor_envio", params)

    def consultar_cep(self, cep: str) -> Dict[str, Any]:
        """Consulta endereço de um CEP via /ws/consulta_cep."""
        clean_cep = str(cep).replace("-", "").strip()
        return self._post("consulta_cep", {"cep": clean_cep})

    def consultar_envio(
        self,
        id: Optional[str | int] = None,
        ref_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Consulta um envio via /ws/envio por id ou ref_id."""
        if not id and not ref_id:
            raise ValueError("Informe 'id' ou 'ref_id' para consultar o envio.")

        params: Dict[str, Any] = {}
        if id:
            params["id"] = str(id).strip()
        if ref_id:
            params["ref_id"] = str(ref_id).strip()

        return self._post("envio", params)

    def listar_envios(
        self,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        **kwargs,
    ) -> Dict[str, Any]:
        """Consulta lista de envios via /ws/envios por período (start_date, end_date no padrão YYYY-MM-DD)."""
        params: Dict[str, Any] = dict(kwargs)
        if start_date:
            params["start_date"] = start_date
        if end_date:
            params["end_date"] = end_date
        return self._post("envios", params)

    # -------------------------------------------------------------------------
    # Geração de Envio Controlada (com preflight de duplicidade e validação de DC-e)
    # -------------------------------------------------------------------------

    def gerar_envio(
        self,
        payload: Dict[str, Any],
        dry_run: bool = True,
        confirmar: bool = False,
    ) -> Dict[str, Any]:
        """
        Prepara ou cria uma remessa via /ws/gerar_envio.
        Regras estritas:
        1. ref_id é obrigatório.
        2. produtos (declaração de conteúdo) é obrigatória e deve ser válida.
        3. Preflight por ref_id: se já existe, bloqueia duplicidade; se falhar/timeout/resposta
           inutilizável, responde inconclusivo (não aprovado).
        4. dry_run e confirmar NÃO são enviados no corpo do POST.
        5. Padrão é dry_run=True (não posta). Criação real bloqueada por padrão (exige MANDABEM_ALLOW_LIVE_CREATION).
        """
        ref_id = str(payload.get("ref_id") or "").strip()
        if not ref_id:
            return {
                "sucesso": False,
                "motivo": "ref_id_obrigatorio",
                "erro": "ref_id é obrigatório para garantir idempotência e evitar duplicidade de notas.",
                "executado": False,
            }

        # Validação obrigatória da Declaração de Conteúdo (produtos)
        produtos_raw = payload.get("produtos")
        valido, erro_dce, produtos_achatados = validar_e_achatar_produtos(produtos_raw)
        if not valido:
            return {
                "sucesso": False,
                "motivo": "declaracao_conteudo_invalida",
                "erro": erro_dce or "Declaração de conteúdo ('produtos') inválida ou ausente.",
                "executado": False,
            }

        # Preflight de Duplicidade consultando /ws/envio por ref_id
        preflight_ok = False
        try:
            preflight = self.consultar_envio(ref_id=ref_id)
            if not isinstance(preflight, dict):
                raise ValueError("Resposta do preflight não é um objeto JSON válido.")

            resultado_pf = preflight.get("resultado")
            res_dict = resultado_pf if isinstance(resultado_pf, dict) else preflight

            dados = res_dict.get("dados") or {}
            envio_id = dados.get("envio_id") or res_dict.get("envio_id")

            if envio_id:
                # Duplicidade detectada
                return {
                    "sucesso": False,
                    "motivo": "duplicidade_detectada",
                    "erro": f"Envio com ref_id '{ref_id}' já existe no Manda Bem (envio_id: {envio_id}).",
                    "envio_existente": dados or res_dict,
                    "executado": False,
                }

            # Avalia se a resposta confirma legitimamente que o envio não existe
            sucesso_flag = res_dict.get("sucesso")
            msg_erro = str(res_dict.get("erro") or res_dict.get("error") or res_dict.get("mensagem") or "").lower()

            if (sucesso_flag in (False, "false", "0")) and (
                "não" in msg_erro
                or "inexistente" in msg_erro
                or "encontrad" in msg_erro
                or "nenhum" in msg_erro
            ):
                preflight_ok = True
            elif sucesso_flag in (True, "true") and not dados and not envio_id:
                preflight_ok = True
            elif not envio_id and sucesso_flag in (False, "false"):
                preflight_ok = True
            else:
                preflight_ok = False
        except Exception:
            preflight_ok = False

        if not preflight_ok:
            return {
                "sucesso": False,
                "modo": "dry_run" if (dry_run or not confirmar) else "real",
                "motivo": "preflight_inconclusivo",
                "preflight": "inconclusivo",
                "erro": "Preflight de consulta por ref_id falhou, sofreu timeout ou retornou resposta inutilizável. Operação inconclusiva abortada.",
                "executado": False,
            }

        # Montagem do payload limpando chaves internas do MCP
        chaves_internas_ignoradas = {
            "dry_run",
            "confirmar",
            "plataforma_id",
            "plataforma_chave",
            "produtos",
        }
        campos_preparados: Dict[str, Any] = {}
        for k, v in payload.items():
            if k not in chaves_internas_ignoradas:
                campos_preparados[k] = v

        campos_preparados["ref_id"] = ref_id
        # Injeta produtos[i][nome], produtos[i][quantidade], produtos[i][preco]
        campos_preparados.update(produtos_achatados)

        # Modo Seco (padrão)
        if dry_run or not confirmar:
            return {
                "sucesso": True,
                "modo": "dry_run",
                "preflight": "aprovado_sem_duplicata",
                "payload_preparado": campos_preparados,
                "total_itens_dce": len(produtos_raw),
                "executado": False,
                "mensagem": "Modo seco: envio e declaração de conteúdo (DACE) validados com sucesso sem duplicata. Nenhum registro foi criado no Manda Bem.",
            }

        # Criação Real (bloqueada neste MVP por padrão)
        if not is_live_creation_allowed():
            return {
                "sucesso": False,
                "motivo": "criacao_real_desativada",
                "erro": "Criação real de envios está desativada no ambiente (MANDABEM_ALLOW_LIVE_CREATION=false). Operação cancelada.",
                "executado": False,
            }

        # Post real oficial
        return self._post("gerar_envio", campos_preparados)
