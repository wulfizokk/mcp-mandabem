# mcp-mandabem

Servidor **MCP** para cotar frete e consultar envios do [Manda Bem](https://mandabem.com.br) pelo Claude Code, Codex ou outro cliente MCP.

*English: a dependency-free MCP server for Manda Bem, a Brazilian shipping platform. Quotes, ZIP lookup, shipment status and a dry-run-first shipment creator.*

Usa só a biblioteca padrão do Python e só as cinco rotas do [manual público da API](https://site.mandabem.com.br/api/). Projeto independente, sem vínculo com o Manda Bem.

## Ferramentas

| Ferramenta | Rota | O que faz |
|---|---|---|
| `cotar` | `/ws/valor_envio` | preço e prazo de PACMINI, PAC e SEDEX |
| `consultar_cep` | `/ws/consulta_cep` | endereço de um CEP |
| `consultar_envio` | `/ws/envio` | situação de um envio, por `id` ou `ref_id` |
| `listar_envios` | `/ws/envios` | envios de um período |
| `gerar_envio` | `/ws/gerar_envio` | valida e, se você liberar, cria o envio |

Não existe ferramenta para comprar etiqueta, gastar saldo ou cancelar envio.

## Configurar

Precisa de Python 3.10+. Defina as variáveis de ambiente ou crie `mandabem.env` ao lado do `server.py` (o `.gitignore` já ignora esse arquivo):

```ini
MANDABEM_PLATAFORMA_ID=seu_id
MANDABEM_PLATAFORMA_CHAVE=sua_chave
```

Para guardar em outro lugar, aponte `MANDABEM_ENV_FILE` para o caminho.

```bash
claude mcp add mandabem -- python -X utf8 /caminho/para/server.py
```

## Como `gerar_envio` evita erro caro

Uma IA criando envio de verdade pode duplicar pedido. Por isso:

1. **Roda em modo seco por padrão.** Mostra o que seria enviado e não cria nada.
2. **Exige `ref_id`,** a referência do seu pedido, e consulta antes se ela já existe. Se existir, para.
3. **Na dúvida, para.** Só segue quando o Manda Bem responde que o envio não foi encontrado. Queda de rede, chave recusada ou resposta estranha contam como `inconclusivo`.
4. **Exige a declaração de conteúdo:** nome, quantidade e preço de cada produto.
5. **A criação real precisa de três liberações:** `dry_run=false`, `confirmar=true` e a variável `MANDABEM_ALLOW_LIVE_CREATION=true`.

```json
{
  "ref_id": "pedido-001",
  "forma_envio": "PACMINI",
  "destinatario": "Destinatário Exemplo",
  "cep": "01000000",
  "logradouro": "Rua Fictícia",
  "numero": "100",
  "bairro": "Centro",
  "cidade": "São Paulo",
  "estado": "SP",
  "peso": "0.300",
  "cpf_destinatario": "00000000000",
  "produtos": [{ "nome": "Produto teste", "quantidade": 2, "preco": 20.0 }]
}
```

## Testes

```bash
python -X utf8 -m unittest
```

Tudo com respostas simuladas, sem rede e sem dado real. A criação real de envio não foi exercitada por estes testes.

## Licença

MIT.
