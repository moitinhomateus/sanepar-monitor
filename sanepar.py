import time
import requests

SITUACOES = {
    1: "Manutenção Prevista",
    2: "Manutenção em Execução",
    3: "Abastecimento em Normalização",
    4: "Abastecimento Normalizado"
}

# Alguns servidores recusam pedidos que não parecem vir de um navegador.
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"
    ),
    "Accept": "application/json, text/plain, */*",
    "Referer": "https://www.sanepar.com.br/",
}


class ErroConsulta(Exception):
    """O servidor não devolveu dados válidos."""


def buscar_json(url, params, nome, tentativas=3, espera=20):
    ultimo_erro = ""

    for tentativa in range(1, tentativas + 1):
        try:
            r = requests.get(url, params=params, headers=HEADERS, timeout=30)
            print(f"[{nome}] tentativa {tentativa}: HTTP {r.status_code}")

            try:
                dados = r.json()
            except ValueError:
                trecho = r.text[:200].replace("\n", " ").strip() or "(resposta vazia)"
                ultimo_erro = f"HTTP {r.status_code}, resposta não é JSON: {trecho}"
                print(f"[{nome}] {ultimo_erro}")
            else:
                if isinstance(dados, dict) and "error" in dados:
                    ultimo_erro = f"servidor respondeu com erro: {dados['error']}"
                    print(f"[{nome}] {ultimo_erro}")
                else:
                    return dados

        except requests.RequestException as e:
            ultimo_erro = f"falha de conexão: {e}"
            print(f"[{nome}] {ultimo_erro}")

        if tentativa < tentativas:
            time.sleep(espera)

    raise ErroConsulta(f"{nome}: {ultimo_erro}")


def consultar_cep(cep):

    # -------------------------
    # 1 - Descobrir coordenadas
    # -------------------------

    geo = buscar_json(
        "https://geocode.arcgis.com/arcgis/rest/services/"
        "World/GeocodeServer/findAddressCandidates",
        {
            "SingleLine": cep,
            "countryCode": "BRA",
            "maxSuggestions": 1,
            "f": "json"
        },
        "Localização do endereço",
    )

    candidatos = geo.get("candidates", [])

    if not candidatos:
        raise ErroConsulta("Localização do endereço: endereço/CEP não encontrado")

    x = candidatos[0]["location"]["x"]
    y = candidatos[0]["location"]["y"]

    # -------------------------
    # 2 - Consultar a Sanepar
    # -------------------------

    resposta = buscar_json(
        "https://server.sanepar.com.br/server/rest/services/"
        "Agua/manobras_site/MapServer/0/query",
        {
            "f": "json",
            "returnGeometry": "false",
            "outFields": "*",
            "geometryType": "esriGeometryPoint",
            "spatialRel": "esriSpatialRelIntersects",
            "inSR": 4326,
            "geometry": f'{{"x":{x},"y":{y}}}'
        },
        "Mapa da Sanepar",
    )

    resultado = []

    for item in resposta.get("features", []):

        dados = item.get("attributes", {})

        resultado.append({
            "protocolo": dados.get("man_protocolo"),
            "inicio": dados.get("man_previsao_inicio"),
            "fim": dados.get("man_previsao_fim"),
            "normalizacao": dados.get("man_normalizacao_previsao"),
            "situacao": SITUACOES.get(
                dados.get("man_situacao"),
                str(dados.get("man_situacao"))
            ),
            "motivo": dados.get("man_motivo")
        })

    return resultado


def montar_mensagem(registros):

    if not registros:
        return "✅ Nenhuma parada programada encontrada. O banho tá garantido 🎉🎉🎉"

    mensagem = "🚨 SANEPAR - OCORRÊNCIAS ENCONTRADAS\n\n"

    for item in registros:

        mensagem += (
            f"📍 Situação: {item['situacao']}\n"
            f"🛠 Motivo: {item['motivo']}\n"
            f"🕒 Início: {item['inicio']}\n"
            f"🕒 Fim: {item['fim']}\n"
            f"💧 Normalização: {item['normalizacao']}\n"
            f"\n━━━━━━━━━━━━━━━━━━\n\n"
        )

    return mensagem
