#!/usr/bin/env python3
"""
Marco Zero: robô do fechamento diário.

Comandos:
  python fechamento.py coletar [--data AAAA-MM-DD] [--sem-ia]
      Coleta votações e notícias do dia, filtra o que importa, busca os votos
      da bancada do Amapá e escreve um rascunho de pílulas para revisão.

  python fechamento.py aprovar rascunhos/AAAA-MM-DD.json
      Depois que você revisou o rascunho, publica no site
      (acrescenta em ../data/fechamentos.json).

  python fechamento.py newsletter [--sexta AAAA-MM-DD]
      Monta o e-mail da semana (segunda a sexta) com as pílulas aprovadas.

  python fechamento.py paginas
      Gera de novo as páginas de cada dia (../dia/), o sitemap.xml e o ads.txt.
      O comando "aprovar" já faz isso sozinho.

  python fechamento.py bluesky [--data AAAA-MM-DD]
      Posta no Bluesky os destaques do dia com o link da página do dia.
      Precisa das variáveis BLUESKY_HANDLE e BLUESKY_SENHA_APP.

  python fechamento.py manha [--data AAAA-MM-DD]
      Monta o texto da seleção da manhã (as pílulas mais fortes do dia).
      O comando "aprovar" já faz isso sozinho.

Precisa de Python 3.10+ e, para o rascunho com IA, da biblioteca
"anthropic" e da variável de ambiente ANTHROPIC_API_KEY.
"""
from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import time
import os
import re
import sys
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from pathlib import Path

# ---------------------------------------------------------------- configuração
RAIZ = Path(__file__).resolve().parent
SITE_DATA = RAIZ.parent / "data"
RASCUNHOS = RAIZ / "rascunhos"
NEWSLETTERS = RAIZ / "newsletters"

UF = "AP"                       # bancada acompanhada
MODELO_IA = "claude-sonnet-5-5"
CAMARA = "https://dadosabertos.camara.leg.br/api/v2"
SENADO = "https://legis.senado.leg.br/dadosabertos"

# Feeds RSS. O da Agência Brasil foi testado; acrescente outros aqui.
FEEDS = [
    {"nome": "Agência Brasil", "url": "https://agenciabrasil.ebc.com.br/rss/ultimasnoticias/feed.xml",
     "secoes": ["/politica/", "/economia/", "/justica/", "/geral/"]},
]

# Votações que não viram pílula (procedimento).
DESCARTAR = re.compile(
    r"requerimento|reda[çc][ãa]o final|mantido o texto|preferência|prefer[êe]ncia|"
    r"destaque|emenda (de plen[áa]rio|n[ºo°]|aglutinativa)|emendas de plen[áa]rio|"
    r"emendas? ao substitutivo|subemenda.*rejeitad",
    re.I,
)
# Sinais de que a votação decidiu o mérito de uma proposta.
MANTER = re.compile(
    r"aprovad[oa]s? (o|a|as|os) (projeto|substitutivo|proposta|subemenda substitutiva|"
    r"medida provis[óo]ria|emendas? do senado|pec|parecer)|"
    r"rejeitad[oa]s? (o|a|as|os) (projeto|substitutivo|proposta|emendas? do senado|pec)|"
    r"aprovado o projeto|aprovada a proposta",
    re.I,
)

MESES_NOME = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto",
              "setembro", "outubro", "novembro", "dezembro"]
SELOS = ["Planalto", "Economia", "Trabalho", "Câmara", "Senado", "STF", "STJ", "Saúde", "Amapá", "Cultura"]

INSTRUCOES_IA = f"""Você escreve as pílulas do Marco Zero, canal de notícias políticas para WhatsApp.
Linha editorial: foco nas entregas e ações do governo federal e no que o Amapá conquista em Brasília.
Tom positivo quando o fato permitir, mas SEMPRE fiel aos fatos do material. Nunca invente número,
nome, data, votação ou declaração. Se o material não diz, a pílula não diz.

Regras de cada pílula:
- selo: um de {", ".join(SELOS)}
- titulo: até 70 caracteres, verbo no presente, sem ponto final
- texto: no máximo 3 frases curtas (até 280 caracteres), sem juridiquês; diga o que muda e em que pé está
- fonte_nome e fonte_url: copie exatamente de um item do material
- simples: só nas pílulas com selo STF ou STJ, explique a decisão em até 3 frases bem simples, como para alguém que nunca ouviu falar do tribunal, dizendo o que muda na vida das pessoas

Escolha de 4 a 6 pílulas, das mais relevantes para as menos (as três primeiras vão para a seleção da manhã). Use o selo "STF" ou "STJ" para decisões desses tribunais. Inclua uma pílula com selo "Amapá"
sempre que houver votos da bancada do Amapá no material. Ignore esporte, clima e variedades.
Entregue as pílulas chamando a ferramenta entregar_pilulas (não responda em texto)."""


# Recesso: sem pílulas de decisões judiciais até esta data (inclusive). Depois dela, tudo volta sozinho.
RECESSO_JURIDICO_ATE = "2027-01-31"
INSTRUCOES_RECESSO = """

FASE ATUAL (recesso do Judiciário), vale acima do que foi dito antes: NÃO escreva pílulas sobre decisões, julgamentos
ou teses do STF, do STJ ou de outros tribunais. Dê prioridade, nesta ordem, à formação do novo governo federal
(ministros, equipe, posse) e ao Amapá, inclusive o novo governo do estado. Se faltar material, entregue menos pílulas."""


def recesso_juridico(dia: str) -> bool:
    return dia <= RECESSO_JURIDICO_ATE

def config() -> dict:
    arq = SITE_DATA / "config.json"
    return json.loads(arq.read_text(encoding="utf-8")) if arq.exists() else {}


def base_url(cfg: dict) -> str:
    u = (cfg.get("site_url") or "").strip()
    return (u.rstrip("/") + "/") if u else ""


# ---------------------------------------------------------------- utilidades
def baixar(url: str, aceitar: str = "application/json", tentativas: int = 3) -> bytes:
    req = urllib.request.Request(url, headers={"Accept": aceitar, "User-Agent": "marco-zero-robo/1.0"})
    erro = None
    for n in range(tentativas):
        try:
            with urllib.request.urlopen(req, timeout=40) as r:
                return r.read()
        except Exception as e:  # noqa: BLE001
            erro = e
            time.sleep(5 * (n + 1))
    raise RuntimeError(f"falha ao baixar {url}: {erro}")


def json_url(url: str):
    return json.loads(baixar(url).decode("utf-8"))


def limpa_html(txt: str, limite: int = 900) -> str:
    txt = re.sub(r"<[^>]+>", " ", html.unescape(txt or ""))
    txt = re.sub(r"\s+", " ", txt).strip()
    return txt[:limite]


def aviso(msg: str) -> None:
    print(f"  ! {msg}", file=sys.stderr)


# ---------------------------------------------------------------- Câmara
def votacoes_camara(dia: dt.date) -> list[dict]:
    """Votações do plenário (órgão 180) no dia. A API exige dataFim depois de dataInicio."""
    q = urllib.parse.urlencode({
        "dataInicio": dia.isoformat(), "dataFim": (dia + dt.timedelta(days=1)).isoformat(),
        "idOrgao": 180, "itens": 100, "ordem": "ASC", "ordenarPor": "dataHoraRegistro",
    })
    url, todas = f"{CAMARA}/votacoes?{q}", []
    while url:
        r = json_url(url)
        todas += r.get("dados", [])
        url = next((l["href"] for l in r.get("links", []) if l.get("rel") == "next"), None)
    return [v for v in todas if v.get("data") == dia.isoformat() and v.get("siglaOrgao") == "PLEN"]


def relevante(descricao: str) -> bool:
    d = descricao or ""
    if DESCARTAR.search(d) and not MANTER.search(d):
        return False
    return bool(MANTER.search(d))


def placar(descricao: str) -> str:
    m = re.search(r"Sim:\s*(\d+);\s*N[ãa]o:\s*(\d+)", descricao or "")
    return f"{m.group(1)} a {m.group(2)}" if m else ""


def detalhar_camara(v: dict) -> dict:
    det = json_url(f"{CAMARA}/votacoes/{v['id']}").get("dados", {})
    props = det.get("proposicoesAfetadas") or []
    p = props[0] if props else {}
    item = {
        "casa": "Câmara",
        "id_votacao": v["id"],
        "resultado": "aprovado" if str(det.get("aprovacao")) == "1" else "rejeitado/outro",
        "descricao": det.get("descricao", v.get("descricao", "")),
        "placar": placar(det.get("descricao", "")),
        "proposicao": f"{p.get('siglaTipo', '')} {p.get('numero', '')}/{p.get('ano', '')}".strip(" /"),
        "ementa": limpa_html(p.get("ementa", ""), 700),
        "fonte_nome": "Câmara, dados abertos",
        "fonte_url": f"{CAMARA}/votacoes/{v['id']}",
    }
    if item["placar"]:  # votação nominal: busca os votos da bancada
        try:
            votos = json_url(f"{CAMARA}/votacoes/{v['id']}/votos").get("dados", [])
            item["bancada"] = [
                [x["deputado_"]["nome"], x["deputado_"]["siglaPartido"], x["tipoVoto"]]
                for x in votos if x.get("deputado_", {}).get("siglaUf") == UF
            ]
        except Exception as e:  # noqa: BLE001
            aviso(f"votos da votação {v['id']}: {e}")
    return item


def coletar_camara(dia: dt.date) -> list[dict]:
    print("Câmara: buscando votações do plenário…")
    vs = votacoes_camara(dia)
    print(f"  {len(vs)} registros de votação no dia")
    escolhidas = [v for v in vs if relevante(v.get("descricao", ""))]
    print(f"  {len(escolhidas)} passaram no filtro")
    itens = []
    for v in escolhidas:
        try:
            itens.append(detalhar_camara(v))
        except Exception as e:  # noqa: BLE001
            aviso(f"detalhe da votação {v['id']}: {e}")
    return itens


# ---------------------------------------------------------------- Senado
def coletar_senado(dia: dt.date) -> list[dict]:
    """Votações do plenário do Senado. Endpoint não testado a partir do servidor de teste:
    confira na primeira execução e ajuste os nomes dos campos se preciso."""
    print("Senado: buscando votações…")
    url = f"{SENADO}/votacao?dataInicio={dia.isoformat()}&dataFim={dia.isoformat()}"
    try:
        dados = json_url(url)
    except Exception as e:  # noqa: BLE001
        aviso(f"Senado indisponível ({e}); seguindo sem ele")
        return []
    lista = dados if isinstance(dados, list) else dados.get("votacoes") or dados.get("dados") or []
    itens = []
    for v in lista:
        texto = json.dumps(v, ensure_ascii=False)
        itens.append({
            "casa": "Senado",
            "descricao": limpa_html(v.get("descricaoVotacao") or v.get("descricao") or texto, 500),
            "resultado": v.get("resultadoVotacao") or v.get("resultado") or "",
            "proposicao": v.get("identificacao") or v.get("materia") or "",
            "fonte_nome": "Senado, dados abertos",
            "fonte_url": url,
        })
    print(f"  {len(itens)} votações")
    return itens


# ---------------------------------------------------------------- notícias (RSS)
def coletar_rss(dia: dt.date) -> list[dict]:
    itens = []
    for feed in FEEDS:
        print(f"{feed['nome']}: lendo o feed…")
        try:
            raiz = ET.fromstring(baixar(feed["url"], "application/rss+xml"))
        except Exception as e:  # noqa: BLE001
            aviso(f"{feed['nome']}: {e}")
            continue
        for it in raiz.iter("item"):
            link = (it.findtext("link") or "").strip()
            try:
                quando = parsedate_to_datetime(it.findtext("pubDate") or "").date()
            except Exception:  # noqa: BLE001
                continue
            if quando != dia or not any(s in link for s in feed["secoes"]):
                continue
            if "/justica/" in link and recesso_juridico(dia.isoformat()):
                continue
            itens.append({
                "casa": "Notícia",
                "titulo": (it.findtext("title") or "").strip(),
                "resumo": limpa_html(it.findtext("description") or ""),
                "fonte_nome": feed["nome"],
                "fonte_url": link,
            })
    print(f"  {len(itens)} notícias do dia")
    return itens


# ---------------------------------------------------------------- rascunho
def rascunho_com_ia(material: list[dict]) -> list[dict]:
    import anthropic  # pip install anthropic

    cliente = anthropic.Anthropic()
    # A resposta vem por uma "ferramenta" com formato fixo: assim o JSON sempre chega válido,
    # mesmo quando o texto tem aspas.
    ferramenta = {
        "name": "entregar_pilulas",
        "description": "Entrega as pílulas do dia.",
        "input_schema": {
            "type": "object",
            "properties": {"pilulas": {"type": "array", "items": {
                "type": "object",
                "properties": {k: {"type": "string"} for k in ("selo", "titulo", "texto", "fonte_nome", "fonte_url", "simples")},
                "required": ["selo", "titulo", "texto", "fonte_nome", "fonte_url"],
            }}},
            "required": ["pilulas"],
        },
    }
    resp = cliente.messages.create(
        model=MODELO_IA,
        max_tokens=4000,
        system=INSTRUCOES_IA + (INSTRUCOES_RECESSO if recesso_juridico(dt.date.today().isoformat()) else ""),
        tools=[ferramenta],
        messages=[{"role": "user", "content": "Material do dia:\n" + json.dumps(material, ensure_ascii=False, indent=1)}],
    )
    uso = next((b.input for b in resp.content if getattr(b, "type", "") == "tool_use"), None)
    if uso is None:  # plano B: a IA respondeu em texto
        texto = "".join(b.text for b in resp.content if getattr(b, "type", "") == "text")
        uso = json.loads(texto[texto.find("{"): texto.rfind("}") + 1])
    pilulas = uso["pilulas"]
    for p in pilulas:
        if not p.get("simples"):
            p.pop("simples", None)
    urls = {m["fonte_url"] for m in material}
    for p in pilulas:  # trava de segurança: a fonte tem que existir no material
        if p.get("fonte_url") not in urls:
            p["revisar"] = "fonte não encontrada no material coletado"
        if p.get("selo") not in SELOS:
            p["revisar"] = f"selo desconhecido: {p.get('selo')}"
    return pilulas


def rascunho_simples(material: list[dict]) -> list[dict]:
    """Sem IA: transforma o material cru em pílulas para você reescrever."""
    pilulas = []
    for m in material:
        if m["casa"] == "Notícia":
            pilulas.append({"selo": "Planalto", "titulo": m["titulo"][:90], "texto": m["resumo"][:280],
                            "fonte_nome": m["fonte_nome"], "fonte_url": m["fonte_url"]})
        else:
            pl = f" por {m['placar']}" if m.get("placar") else ""
            pilulas.append({"selo": m["casa"], "titulo": f"{m.get('proposicao', '')}: {m.get('resultado', '')}{pl}",
                            "texto": m.get("ementa") or m.get("descricao", ""),
                            "fonte_nome": m["fonte_nome"], "fonte_url": m["fonte_url"]})
    return pilulas


def bancada_do_dia(material: list[dict]) -> dict | None:
    """Pega a votação nominal com maior placar que teve votos do Amapá."""
    candidatas = [m for m in material if m.get("bancada")]
    if not candidatas:
        return None
    m = max(candidatas, key=lambda x: sum(int(n) for n in re.findall(r"\d+", x.get("placar", "0"))))
    return {
        "materia": m.get("proposicao", ""),
        "resultado": f"{m['resultado'].capitalize()} por {m['placar']}" if m.get("placar") else m["resultado"],
        "fonte_url": m["fonte_url"] + "/votos",
        "votos": sorted(m["bancada"]),
        "sem_voto": max(0, 8 - len(m["bancada"])),  # o Amapá tem 8 deputados federais
    }


def texto_whatsapp(dia: dt.date, pilulas: list[dict]) -> str:
    dias = ["Segunda", "Terça", "Quarta", "Quinta", "Sexta", "Sábado", "Domingo"]
    blocos = [f"*{p['selo'].upper()}* · {p['titulo']}\n{corpo_texto(p)}\nFonte: {p['fonte_url']}" for p in pilulas]
    return (f"*MARCO ZERO · Pílulas do dia*\n{dias[dia.weekday()]}, {dia.strftime('%d/%m/%Y')}\n\n"
            + "\n\n".join(blocos) + "\n\nResumo da semana toda sexta: marcozeronews.com.br")


# ---------------------------------------------------------------- Bluesky
BSKY = "https://bsky.social/xrpc"


def _post(url: str, dados: bytes, tipo: str, token: str | None = None) -> dict:
    h = {"Content-Type": tipo, "User-Agent": "marco-zero-robo/1.0"}
    if token:
        h["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, data=dados, headers=h, method="POST")
    with urllib.request.urlopen(req, timeout=40) as r:
        return json.loads(r.read().decode("utf-8"))


def texto_bluesky(f: dict, url: str) -> str:
    d = dt.date.fromisoformat(f["data"])
    rotulo = (f.get("edicao") or {}).get("titulo") or "Pílulas do dia"
    texto = f"{rotulo} · {d.strftime('%d/%m')}\n"
    for i in indices_manha(f):
        linha = f"\n• {f['pilulas'][i]['titulo']}"
        if len(texto + linha) + len(url) + 2 > 295:
            break
        texto += linha
    return texto + (f"\n\n{url}" if url else "")


def cmd_bluesky(a) -> None:
    handle, senha = os.environ.get("BLUESKY_HANDLE"), os.environ.get("BLUESKY_SENHA_APP")
    if not (handle and senha):
        print("Bluesky: sem BLUESKY_HANDLE e BLUESKY_SENHA_APP, nada foi postado.")
        return
    cfg = config()
    todos = json.loads((SITE_DATA / "fechamentos.json").read_text(encoding="utf-8"))
    f = next((x for x in todos if x["data"] == a.data), None) if getattr(a, "data", None) else max(todos, key=lambda x: x["data"])
    if not f:
        sys.exit("Esse dia não está publicado.")
    base = base_url(cfg)
    url = f"{base}dia/{f['data']}.html" if base else ""
    texto = texto_bluesky(f, url)
    sess = _post(f"{BSKY}/com.atproto.server.createSession",
                 json.dumps({"identifier": handle, "password": senha}).encode(), "application/json")
    tok, did = sess["accessJwt"], sess["did"]
    rec = {"$type": "app.bsky.feed.post", "text": texto, "langs": ["pt"],
           "createdAt": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")}
    if url:
        b, u = texto.encode("utf-8"), url.encode("utf-8")
        ini = b.rfind(u)
        rec["facets"] = [{"index": {"byteStart": ini, "byteEnd": ini + len(u)},
                          "features": [{"$type": "app.bsky.richtext.facet#link", "uri": url}]}]
        d = dt.date.fromisoformat(f["data"])
        ext = {"uri": url, "title": f"{(f.get('edicao') or {}).get('titulo') or 'Pílulas do dia'} · {data_longa(d)}",
               "description": " · ".join(p["titulo"] for p in f["pilulas"])[:290]}
        img = SITE_DATA.parent / "og" / f"{f['data']}.jpg"
        if img.exists():
            try:
                ext["thumb"] = _post(f"{BSKY}/com.atproto.repo.uploadBlob", img.read_bytes(), "image/jpeg", tok)["blob"]
            except Exception as e:  # noqa: BLE001
                aviso(f"Bluesky: imagem do cartão não enviada ({e})")
        rec["embed"] = {"$type": "app.bsky.embed.external", "external": ext}
    r = _post(f"{BSKY}/com.atproto.repo.createRecord",
              json.dumps({"repo": did, "collection": "app.bsky.feed.post", "record": rec}).encode(),
              "application/json", tok)
    print("Bluesky: publicado", r.get("uri", ""))


# ---------------------------------------------------------------- seleção da manhã
DIAS_SEMANA = ["segunda-feira", "terça-feira", "quarta-feira", "quinta-feira", "sexta-feira", "sábado", "domingo"]
MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro",
         "outubro", "novembro", "dezembro"]


def data_longa(d: dt.date) -> str:
    return f"{DIAS_SEMANA[d.weekday()]}, {d.day} de {MESES[d.month - 1]} de {d.year}"


def indices_manha(f: dict) -> list[int]:
    """Os 3 destaques da manhã. Sempre um do Amapá, quando o dia tiver pílula do Amapá."""
    ps = f["pilulas"]
    idx = [i for i in (f.get("manha") or [0, 1, 2]) if 0 <= i < len(ps)][:3]
    if idx and not any(ps[i]["selo"] == "Amapá" for i in idx):
        ap = next((i for i, p in enumerate(ps) if p["selo"] == "Amapá"), None)
        if ap is not None:
            idx = (idx[:2] + [ap]) if len(idx) >= 3 else idx + [ap]
    return idx


def em_recesso(d: dt.date) -> bool:
    """Recesso do Congresso: 23/12 a 1º/2 (e 18 a 31/7)."""
    return (d.month == 12 and d.day >= 23) or d.month == 1 or (d.month == 7 and 18 <= d.day <= 31)


def agenda_do_dia(d: dt.date) -> list[dict]:
    """O que o plenário da Câmara e do Senado têm marcado para o dia `d`. Falha em silêncio."""
    itens: list[dict] = []
    if em_recesso(d):
        return itens
    try:
        url = (f"{CAMARA}/eventos?dataInicio={d.isoformat()}&dataFim={d.isoformat()}"
               "&ordem=ASC&ordenarPor=dataHoraInicio&itens=100")
        for ev in json_url(url).get("dados", []):
            orgaos = [o.get("sigla", "") for o in ev.get("orgaos", [])]
            if "PLEN" not in orgaos or "Sessão" not in (ev.get("descricaoTipo") or ""):
                continue
            hora = (ev.get("dataHoraInicio") or "")[11:16].replace(":", "h").replace("h00", "h")
            itens.append({"hora": hora, "texto": f"Câmara: {ev.get('descricaoTipo')}"})
    except Exception as e:  # noqa: BLE001
        aviso(f"agenda da Câmara indisponível ({e})")
    try:
        dados = json_url(f"{SENADO}/plenario/agenda/dia/{d.strftime('%Y%m%d')}.json")
        sessoes = (((dados.get("AgendaPlenario") or {}).get("Sessoes") or {}).get("Sessao")) or []
        if isinstance(sessoes, dict):
            sessoes = [sessoes]
        for se in sessoes:
            hora = (se.get("Hora") or "")[:5].replace(":", "h").replace("h00", "h")
            itens.append({"hora": hora, "texto": f"Senado: {se.get('TipoSessao') or 'Sessão'}"})
    except Exception as e:  # noqa: BLE001
        aviso(f"agenda do Senado indisponível ({e})")
    return itens[:4]


def proximo_dia_util(d: dt.date) -> dt.date:
    d += dt.timedelta(days=1)
    while d.weekday() >= 5:
        d += dt.timedelta(days=1)
    return d


def agenda_ou_recesso(f: dict) -> tuple[list[dict], str]:
    """Agenda do rascunho e, se vazia, uma nota (recesso, fim de semana ou dia sem sessão)."""
    import carrossel
    ag = f.get("agenda") or []
    return (ag, "") if ag else ([], carrossel.nota_sem_agenda(carrossel.dia_da_manha(f)))


def texto_manha(f: dict, cfg: dict) -> str:
    import carrossel
    d = carrossel.dia_da_manha(f)
    itens = []
    for n, i in enumerate(indices_manha(f), 1):
        p = f["pilulas"][i]
        primeira = f"São {len(p['lista'])} nomes. Veja a lista no site." if p.get("lista") else re.split(r"(?<!\bDr\.)(?<!\bDra\.)(?<!\bSr\.)(?<!\bSra\.)(?<!\bProf\.)(?<!\bProfa\.)(?<=\.)\s", p["texto"], maxsplit=1)[0]
        itens.append(f"{n}. *{p['titulo']}*\n{primeira}")
    link = f"\n\nTodas as pílulas: {base_url(cfg)}dia/{f['data']}.html" if base_url(cfg) else ""
    dia = DIAS_SEMANA[d.weekday()].replace("-feira", "")
    ag, nota = agenda_ou_recesso(f)
    hoje = ""
    if ag:
        hoje = "\n\n*Hoje em Brasília*\n" + "\n".join(f"• {(x.get('hora') + ' · ') if x.get('hora') else ''}{x['texto']}" for x in ag)
    elif nota:
        hoje = f"\n\n*Hoje em Brasília*\n{nota}"
    return (f"*Bom dia, grupo!* ☀️☕\nPassa o café que as notícias já chegaram. São só 3, rapidinho.\n_Marco Zero · {dia}, {d.strftime('%d/%m')}_\n\n"
            + "\n\n".join(itens) + hoje + link)


# ---------------------------------------------------------------- páginas por dia
CORES = {"Planalto": "#8a6400", "Economia": "#0e7490", "Trabalho": "#be185d", "Câmara": "#1f7a4d",
         "Senado": "#1d4e89", "STF": "#7a1f3d", "STJ": "#5b3fb5", "Amapá": "#c2410c", "Cultura": "#9d174d",
         "Saúde": "#3f6212"}


CORES_ESCURO = {"Planalto": "#ffd45c", "Economia": "#67d3ea", "Trabalho": "#f78fbd", "Câmara": "#62d39a",
                "Senado": "#86b6f2", "STF": "#f08fb0", "STJ": "#c9b8ff", "Amapá": "#ff9a62", "Cultura": "#f9a8d4",
                "Saúde": "#bef264"}


def cor_selo(selo: str) -> str:
    """Cor do selo no modo claro e no escuro."""
    return f"light-dark({CORES.get(selo, '#8a6400')},{CORES_ESCURO.get(selo, '#ffd45c')})"


def pagina_dia(f: dict, anterior: str | None, proximo: str | None, cfg: dict) -> str:
    e = html.escape
    d = dt.date.fromisoformat(f["data"])
    base = base_url(cfg)
    url = f"{base}dia/{f['data']}.html" if base else ""
    titulo = f"{(f.get('edicao') or {}).get('titulo') or 'Pílulas do dia'} · {data_longa(d)} · {cfg.get('nome_do_site', 'Marco Zero')}"
    resumo = " · ".join(p["titulo"] for p in f["pilulas"][:3])
    og_img = f"{base}og/{f['data']}.jpg{V_OG}" if (SITE_DATA.parent / "og" / f"{f['data']}.jpg").exists() else f"{base}og-image.png{V_OG}"
    cards = []
    for n, p in enumerate(f["pilulas"], 1):
        purl = f"{base}pilula/{id_pilula(f, p)}.html"
        txt_wa = f"*{p['selo'].upper()}* · {p['titulo']}\n{corpo_texto(p)}\n{purl}\nFonte: {p['fonte_url']}"
        curto = f"{p['titulo']}\n\n{purl}"
        q = urllib.parse.quote
        simples = (f'<details><summary>Notícia simplificada</summary><p>{e(p["simples"])}</p></details>'
                   if p.get("simples") else "")
        cards.append(f"""<article id="p{n}">
  <span class="sel" style="color:{cor_selo(p['selo'])}">{e(p['selo'])}</span> {SELO_BOATO if p.get("boato") else ""}
  <h2><a href="../pilula/{id_pilula(f, p)}.html" style="color:inherit;text-decoration:none">{e(p['titulo'])}</a></h2>{corpo_html(p)}{simples}
  <p class="src">Fonte: <a href="{e(p['fonte_url'])}" rel="noopener">{e(p['fonte_nome'])}</a></p>
  <p class="acts"><a class="wa" href="https://wa.me/?text={q(txt_wa)}">WhatsApp</a>
  <a href="https://x.com/intent/post?text={q(curto)}">X</a>
  <a href="https://bsky.app/intent/compose?text={q(curto)}">Bluesky</a>
  <a href="../index.html#compartilhar">Imagem para o Status</a></p>
</article>""")
    nav = ""
    if anterior:
        nav += f'<a href="{anterior}.html">← Dia anterior</a>'
    nav += '<a href="../index.html#compartilhar">Todos os dias</a>'
    if f.get("carrossel"):
        nav += f'<a href="../carrossel/{f["data"]}.zip" download>Imagens para o Instagram</a>'
    if proximo:
        nav += f'<a href="{proximo}.html">Dia seguinte →</a>'
    ad = cfg.get("adsense") or {}
    anuncio = ""
    if ad.get("ativo") and ad.get("cliente") and ad.get("bloco_entre_pilulas"):
        anuncio = (f'<div class="ad"><small>Publicidade</small><ins class="adsbygoogle" style="display:block" '
                   f'data-ad-client="{e(ad["cliente"])}" data-ad-slot="{e(ad["bloco_entre_pilulas"])}" '
                   f'data-ad-format="auto" data-full-width-responsive="true"></ins></div>'
                   f'<script async crossorigin="anonymous" src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client={e(ad["cliente"])}"></script>'
                   '<script>try{if(localStorage.getItem("mz-consent")==="nao")(adsbygoogle=window.adsbygoogle||[]).requestNonPersonalizedAds=1}catch(e){}(adsbygoogle=window.adsbygoogle||[]).push({});</script>')
    meio = len(cards) // 2 or 1
    corpo = "\n".join(cards[:meio]) + anuncio + "\n".join(cards[meio:])
    ed = f.get("editorial")
    if ed:
        paras = "".join(f"<p>{e(x)}</p>" for x in str(ed.get("texto", "")).split("\n") if x.strip())
        assin = f'<p class="src">— {e(ed["assinatura"])}</p>' if ed.get("assinatura") else ""
        corpo = (f'<section class="edit">'
                 f'<div class="k">{e(ed.get("rotulo") or "Editorial")}</div>'
                 f'<h2>{e(ed.get("titulo", ""))}</h2>{paras}{assin}</section>' + corpo)
    topo = (f'<div style="color:var(--acc);font-weight:600">{e((f.get("edicao") or {}).get("titulo") or "Pílulas do dia")}</div>'
            f'<h1>{e(data_longa(d).capitalize())}</h1>')
    return moldura(titulo, resumo, url, og_img, topo, corpo, nav, cfg)


def slug(t: str) -> str:
    """Mesma regra do index.html (função slug). Se mudar uma, mude a outra."""
    import unicodedata
    t = unicodedata.normalize("NFD", t.lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", "-", t).strip("-")[:70].strip("-")


def corpo_texto(p: dict) -> str:
    """Texto da pílula para o WhatsApp. Com o campo "lista" ([[cargo, nome]]), um nome por linha."""
    return "\n".join(f"• {a}: {b}" for a, b in p["lista"]) if p.get("lista") else p["texto"]


def corpo_html(p: dict, classe: str = "") -> str:
    e = html.escape
    if p.get("lista"):
        return '<ul class="nomes">' + "".join(f"<li><b>{e(a)}</b> {e(b)}</li>" for a, b in p["lista"]) + "</ul>"
    return f'<p{classe}>{e(p["texto"])}</p>'


def id_pilula(f: dict, p: dict) -> str:
    return f"{f['data']}-{slug(p['titulo'])}"


# Veículos públicos que autorizam reproduzir texto e foto com crédito. Fora desta lista, só com o campo "autorizacao" preenchido.
LIVRES = ("agência brasil", "agência senado", "agência câmara")


def problemas_de_credito(itens: list[dict]) -> list[str]:
    """Trava da publicação: foto sem crédito, ou material de outro veículo sem autorização, não vai ao ar."""
    erros = []
    for p in itens:
        t = p.get("titulo", "")
        for campo, nome in (("foto", "foto"), ("reproducao", "matéria reproduzida")):
            x = p.get(campo)
            if not x:
                continue
            precisa = ("arquivo", "alt", "autor", "veiculo") if campo == "foto" else ("texto", "autor", "veiculo", "url")
            falta = [k for k in precisa if not x.get(k)]
            if falta:
                erros.append(f"{t}: {nome} sem {', '.join(falta)}")
            if campo == "foto" and x.get("arquivo") and not (SITE_DATA.parent / x["arquivo"]).is_file():
                erros.append(f"{t}: o arquivo da foto não está no site ({x['arquivo']})")
            v = (x.get("veiculo") or "").strip().lower()
            if v and v not in LIVRES and not x.get("autorizacao"):
                erros.append(f"{t}: {nome} de {x['veiculo']} precisa do campo \"autorizacao\" (quem autorizou e quando, ou \"foto própria\")")
            if "direitos reservados" in f"{x.get('autor', '')} {x.get('veiculo', '')}".lower():
                erros.append(f"{t}: {nome} marcada como \"direitos reservados\"")
    return erros


def credito(x: dict) -> str:
    return x["autor"] if x["veiculo"].strip().lower() == x["autor"].strip().lower() else f"{x['autor']}/{x['veiculo']}"


def foto_html(p: dict) -> str:
    x, e = p.get("foto"), html.escape
    if not x:
        return ""
    cred = e(credito(x))
    if x.get("url"):
        cred = f'<a href="{e(x["url"])}" rel="noopener">{cred}</a>'
    return f'<figure class="ft"><img src="../{e(x["arquivo"])}" alt="{e(x["alt"])}"><figcaption>Foto: {cred}</figcaption></figure>'


def reproducao_html(p: dict) -> str:
    x, e = p.get("reproducao"), html.escape
    if not x:
        return ""
    paras = "".join(f"<p>{e(t.strip())}</p>" for t in x["texto"].split("\n") if t.strip())
    return (f'<section class="rep"><h2>Leia a matéria completa</h2><p class="src">Texto de {e(x["autor"])}, publicado originalmente por '
            f'<a href="{e(x["url"])}" rel="noopener">{e(x["veiculo"])}</a>.</p>{paras}</section>')


REACOES_JS = """<script>(function(){var el=document.querySelector('.rea'),c='pilula:'+el.dataset.id,k='mz-'+c,m=null,U='/api/votos';try{m=localStorage.getItem(k)}catch(e){}
function p(v){el.hidden=false;el.querySelectorAll('button').forEach(function(b){var o=b.dataset.o;b.querySelector('i').textContent=v[o]||'';b.disabled=!!m;b.className=m===o?'on':''})}
function j(r){if(!r.ok)throw 0;return r.json()}
fetch(U+'?c='+encodeURIComponent(c)).then(j).then(function(x){p(x.votos)}).catch(function(){});
el.addEventListener('click',function(e){var b=e.target.closest('button');if(!b||m)return;b.disabled=true;fetch(U,{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify({c:c,o:b.dataset.o})}).then(j).then(function(x){m=b.dataset.o;try{localStorage.setItem(k,m)}catch(e){}p(x.votos)}).catch(function(){b.disabled=false})})})()</script>"""


def reacoes_html(pid: str) -> str:
    """Começa escondido: só aparece se o contador de votos (functions/api/votos.js) responder."""
    return (f'<div class="rea" data-id="{pid}" hidden><span>O que achou?</span><button type="button" data-o="entendi">👍 Entendi <i></i></button>'
            f'<button type="button" data-o="saber-mais">🔎 Quero saber mais <i></i></button></div>{REACOES_JS}')


def pagina_coluna(c: dict, ed: dict, cfg: dict) -> str:
    e, q, base = html.escape, urllib.parse.quote, base_url(cfg)
    nome = f"{ed['data']}-{slug(ed['titulo'])}"
    url = f"{base}coluna/{nome}.html"
    og = f"{base}{ed['foto']['arquivo']}" if ed.get("foto") else f"{base}og-image.png{V_OG}"
    d = data_longa(dt.date.fromisoformat(ed["data"]))
    topo = (f'<div class="pil"><span class="sel" style="color:#c2410c">Opinião</span> <span class="src">{e(c["nome"])} · {e(d)}</span>'
            f'<h1>{e(ed["titulo"])}</h1><p class="src">Por <b>{e(c["autor"])}</b></p></div>')
    paras = "".join(f"<h2>{e(t[3:])}</h2>" if t.startswith("## ") else f"<p>{e(t)}</p>" for t in (x.strip() for x in ed["texto"].split("\n")) if t)
    txt = f"*{c['nome'].upper()}* · {ed['titulo']}\n{ed['resumo']}\nPor {c['autor']}\n{url}"
    corpo = (f'{foto_html(ed)}<div class="tcol">{paras}</div><p class="src">Coluna de opinião. O texto é do autor e não faz parte das notícias do Marco Zero.</p>'
             f'<p class="acts"><a class="wa" href="https://wa.me/?text={q(txt)}">Enviar no WhatsApp</a></p>')
    ld = json.dumps({"@context": "https://schema.org", "@type": "OpinionNewsArticle", "headline": ed["titulo"][:110], "description": ed["resumo"],
                     "datePublished": ed["data"], "inLanguage": "pt-BR", "image": [og], "mainEntityOfPage": url,
                     "author": {"@type": "Person", "name": c["autor"]}, "publisher": {"@type": "Organization", "name": "Marco Zero", "url": base}},
                    ensure_ascii=False).replace("<", "\\u003c")
    return moldura(f"{ed['titulo']} · {c['nome']}", ed["resumo"], url, og, topo, corpo,
                   '<a href="../index.html#coluna">Todas as colunas</a><a href="../index.html">Página inicial</a>', cfg,
                   f'<script type="application/ld+json">{ld}</script>')


def ler_coluna() -> dict | None:
    arq = SITE_DATA / "coluna.json"
    return json.loads(arq.read_text(encoding="utf-8")) if arq.exists() else None


def aprovar_coluna(f: dict) -> None:
    """Rascunho {"tipo": "coluna", "data", "titulo", "resumo", "texto", "foto"?}. No texto, linha com "## " vira subtítulo."""
    falta = [k for k in ("data", "titulo", "resumo", "texto") if not f.get(k)]
    erros = ([f"coluna sem {', '.join(falta)}"] if falta else []) + problemas_de_credito([f]) + (["coluna marcada com \"revisar\""] if f.get("revisar") else [])
    if erros:
        sys.exit("A coluna não pode sair:\n- " + "\n- ".join(erros))
    c = ler_coluna()
    f = {k: v for k, v in f.items() if k not in ("tipo", "status", "revisar")}
    c["edicoes"] = sorted([x for x in c["edicoes"] if x["data"] != f["data"]] + [f], key=lambda x: x["data"], reverse=True)
    (SITE_DATA / "coluna.json").write_text(json.dumps(c, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Coluna publicada: {f['titulo']} ({f['data']})")
    cmd_paginas()


# selo da patinha do Tucuju: aparece quando a pílula tem "boato": true
SELO_BOATO = ('<span class="bt" title="Checado pelo Marco Zero"><svg viewBox="0 0 120 112" width="15" height="14" aria-hidden="true"><g fill="currentColor"><path d="M60 50C84 50 102 76 98 93C94 108 75 101 60 101C45 101 26 108 22 93C18 76 36 50 60 50Z"/><ellipse cx="17" cy="50" rx="12" ry="17" transform="rotate(-24 17 50)"/><ellipse cx="44" cy="24" rx="13" ry="19" transform="rotate(-8 44 24)"/><ellipse cx="76" cy="24" rx="13" ry="19" transform="rotate(8 76 24)"/><ellipse cx="103" cy="50" rx="12" ry="17" transform="rotate(24 103 50)"/></g></svg>É boato</span> ')


# muda quando o desenho das imagens de link muda, para o WhatsApp e o X buscarem de novo
V_OG = "?v=3"


def pagina_pilula(f: dict, p: dict, cfg: dict) -> str:
    e, q = html.escape, urllib.parse.quote
    d = dt.date.fromisoformat(f["data"])
    base, pid = base_url(cfg), id_pilula(f, p)
    url = f"{base}pilula/{pid}.html" if base else ""
    og_img = f"{base}og/{pid}.jpg{V_OG}" if (SITE_DATA.parent / "og" / f"{pid}.jpg").exists() else f"{base}og-image.png{V_OG}"
    txt_wa = f"*{p['selo'].upper()}* · {p['titulo']}\n{corpo_texto(p)}\n{url}\nFonte: {p['fonte_url']}"
    curto = f"{p['titulo']}\n\n{url}"
    topo = (f'<div class="pil"><span class="sel" style="color:{cor_selo(p["selo"])}">{e(p["selo"])}</span> {SELO_BOATO if p.get("boato") else ""}'
            f'<span class="src">{e(data_longa(d).capitalize())}</span><h1>{e(p["titulo"])}</h1></div>')
    simples = (f'<details><summary>Notícia simplificada</summary><p>{e(p["simples"])}</p></details>' if p.get("simples") else "")
    canal = (cfg.get("redes") or {}).get("canal_whatsapp")
    convite = (f'<div class="canal"><span>Receba as pílulas no seu WhatsApp.</span><a class="wa" href="{e(canal)}" rel="noopener">Seguir o canal</a></div>'
               if canal else '<div class="canal"><span>O resumo da semana, toda sexta no seu e-mail.</span><a href="../index.html#newsletter">Assinar de graça</a></div>')
    promo, a = "", next((x for x in cfg.get("anuncios") or [] if x.get("ativo") and x.get("link")), None)
    if a:  # na notícia entra só o primeiro anúncio ativo de data/config.json
        promo = (f'<aside class="promo" aria-label="Publicidade"><img src="../{e(a["imagem"])}" alt="{e(a.get("imagem_alt", ""))}" width="560" height="560" loading="lazy">'
                 f'<div><small>{e(a["rotulo"])}</small><b>{e(a["titulo"])}</b></div>'
                 f'<a href="{e(a["link"])}" target="_blank" rel="noopener sponsored" data-goatcounter-click="anuncio-{e(a["id"])}-noticia" data-goatcounter-title="Clique no anúncio do e-book (notícia)">Ver o e-book · {e(a["preco"])}</a></aside>')
    outras = [x for x in f["pilulas"] if x is not p][:4]
    mais = ""
    if outras:
        itens = "".join(f'<li><a href="{id_pilula(f, x)}.html"><span class="sel" style="color:{cor_selo(x["selo"])}">{e(x["selo"])}</span>{e(x["titulo"])}</a></li>' for x in outras)
        mais = f'<h2>Do mesmo dia</h2><ul class="tb">{itens}</ul>'
    duvidas = ""
    if p.get("video"):
        v = p["video"]
        duvidas = (f'<video class="vp" src="../{e(v["arquivo"])}" poster="../{e(v["capa"])}" controls playsinline preload="none"></video>')
    if p.get("perguntas"):  # lista de [pergunta, resposta]
        duvidas += ('<h2>Tire suas dúvidas</h2><dl class="dv">'
                   + "".join(f"<dt>{e(a)}</dt><dd>{e(b)}</dd>" for a, b in p["perguntas"]) + "</dl>")
        if p.get("perguntas_fonte"):
            nome, link = p["perguntas_fonte"]
            duvidas += f'<p class="src">Fonte das respostas: <a href="{e(link)}" rel="noopener">{e(nome)}</a></p>'
    corpo = (f'{foto_html(p)}<div class="pil">{corpo_html(p, ' class="tx"')}{simples}'
             f'<p class="src">Fonte: <a href="{e(p["fonte_url"])}" rel="noopener">{e(p["fonte_nome"])}</a></p>'
             f'<p class="acts"><a class="wa" href="https://wa.me/?text={q(txt_wa)}">Enviar no WhatsApp</a>'
             f'<a href="https://x.com/intent/post?text={q(curto)}">X</a>'
             f'<a href="https://bsky.app/intent/compose?text={q(curto)}">Bluesky</a></p></div>{reacoes_html(pid)}{reproducao_html(p)}{duvidas}{convite}{mais}{promo}')
    nav = f'<a href="../dia/{f["data"]}.html">Todas as pílulas do dia</a><a href="../index.html">Página inicial</a>'
    ld = json.dumps({"@context": "https://schema.org", "@type": "NewsArticle", "headline": p["titulo"][:110],
                     "description": p["texto"], "datePublished": f["data"], "inLanguage": "pt-BR", "image": [og_img],
                     "mainEntityOfPage": url, "author": {"@type": "Person", "name": "Thomaz Tavares"},
                     "publisher": {"@type": "Organization", "name": "Marco Zero", "url": base}}, ensure_ascii=False).replace("<", "\\u003c")
    return moldura(f"{p['titulo']} · Marco Zero", p["texto"], url, og_img, topo, corpo, nav, cfg,
                   f'<script type="application/ld+json">{ld}</script>')


def moldura(titulo: str, resumo: str, url: str, og_img: str, topo: str, corpo: str, nav: str, cfg: dict, extra: str = "") -> str:
    """Página simples (dia ou pílula) com o cabeçalho, o rodapé e os dados para o link."""
    e = html.escape
    contador = (f'<script data-goatcounter="https://{e(cfg["contador_goatcounter"])}.goatcounter.com/count" async src="https://gc.zgo.at/count.js"></script>'
                if cfg.get("contador_goatcounter") else "")
    return f"""<!DOCTYPE html><html lang="pt-BR"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>{e(titulo)}</title>
{f'<meta name="google-adsense-account" content="{e(cfg["adsense"]["cliente"])}">' if (cfg.get("adsense") or {}).get("cliente") else ""}
<script>try{{var t=localStorage.getItem("mz-theme");if(t)document.documentElement.dataset.theme=t;if(localStorage.getItem("mz-leitura")==="1")document.documentElement.classList.add("leitura")}}catch(e){{}}</script>
<meta name="description" content="{e(resumo)}">
{f'<link rel="canonical" href="{e(url)}">' if url else ''}
<meta property="og:title" content="{e(titulo)}"><meta property="og:description" content="{e(resumo)}">
<meta property="og:image" content="{e(og_img)}"><meta property="og:type" content="article">
<meta property="og:site_name" content="Marco Zero"><meta property="og:locale" content="pt_BR">
<meta property="og:image:width" content="1200"><meta property="og:image:height" content="630">{f'<meta property="og:url" content="{e(url)}">' if url else ""}
<meta name="twitter:card" content="summary_large_image"><meta name="twitter:site" content="@marcozeronews_">
<link rel="icon" type="image/png" sizes="192x192" href="/icone.png">
<link rel="apple-touch-icon" href="/apple-touch-icon.png">
<style>
:root{{color-scheme:light dark;--bg:light-dark(#fff,#101413);--ink:light-dark(#121614,#ebefec);--soft:light-dark(#56605b,#a7b1ac);--line:light-dark(#e8dfd0,#352d24);--tint:light-dark(#f8f3ea,#1a1713);--field:light-dark(#b23a1e,#7a2412);--acc:light-dark(#b23a1e,#ffab8a);--lfs:17px}}
:root[data-theme=light]{{color-scheme:light}}:root[data-theme=dark]{{color-scheme:dark}}
body{{margin:0;font:var(--lfs)/1.6 Inter,system-ui,Arial,sans-serif;color:var(--ink);background:var(--bg)}}
header{{background:var(--field);color:#fff;padding:12px max(5vw,16px);display:flex;align-items:center;justify-content:space-between;gap:10px}}header a{{color:#fff;text-decoration:none;font:800 24px Arial,sans-serif}}header a i{{font-style:normal;color:#ffd23f;font-size:16px}}
.tools{{display:flex;gap:8px}}.tools button{{min-height:36px;border-radius:999px;border:1.5px solid rgba(255,255,255,.4);background:transparent;color:#fff;font:600 13px Inter,system-ui,sans-serif;padding:0 12px;cursor:pointer}}
main{{max-width:760px;margin:0 auto;padding:24px 16px 48px}}h1{{font:800 32px/1.1 Arial,sans-serif;margin:8px 0 20px}}
article{{border-bottom:1px solid var(--line);padding:18px 0;scroll-margin-top:16px}}h2{{font:800 calc(var(--lfs) + 5px)/1.15 Arial,sans-serif;margin:8px 0}}
.sel{{display:inline-block;font-size:13px;font-weight:600;padding:1px 9px;border:1.5px solid currentColor;border-radius:999px}}
.bt{{display:inline-flex;align-items:center;gap:6px;font-size:13px;font-weight:700;padding:3px 11px;border-radius:999px;background:#121614;color:#ffd23f;white-space:nowrap;vertical-align:middle}}
.src{{font-size:14px;color:var(--soft)}}.src a{{color:var(--ink)}}
.acts{{display:flex;gap:8px;flex-wrap:wrap}}.acts a{{font-size:13px;font-weight:600;text-decoration:none;color:var(--ink);border:1px solid var(--line);border-radius:999px;padding:8px 14px}}
.acts a.wa{{background:#25d366;border-color:#25d366;color:#06301a}}
details summary{{cursor:pointer;display:inline-block;background:light-dark(#fff7d6,#2a2410);color:light-dark(#5a4500,#fff3c4);border-radius:999px;padding:6px 14px;font-size:13px;font-weight:600}}
details p{{background:light-dark(#fffbea,#2a2410);border-left:4px solid #ffd23f;padding:10px 14px;border-radius:0 12px 12px 0}}
nav{{display:flex;gap:16px;flex-wrap:wrap;justify-content:space-between;margin-top:28px}}nav a{{color:var(--acc);font-weight:600}}
.ad{{text-align:center;padding:12px 0}}.ad small{{display:block;color:var(--soft);font-size:11px}}
.edit{{background:var(--tint);border-radius:16px;padding:20px 22px;margin:0 0 10px}}.edit .k{{color:var(--acc);font-weight:600;font-size:13px;letter-spacing:.08em;text-transform:uppercase}}
footer{{background:#0f4a38;color:#fff;padding:20px max(5vw,16px);font-size:14px}}footer a{{color:#fff}}
:root.leitura{{--lfs:19px}}:root.leitura main{{max-width:68ch}}:root.leitura p{{line-height:1.75}}
:root.leitura .acts,:root.leitura .ad{{display:none}}:root.leitura [data-leitura]{{background:#fff;color:#b23a1e}}
.pil h1{{font-size:clamp(30px,6vw,44px);margin:12px 0 14px}}.pil .tx{{font-size:calc(var(--lfs) + 3px)}}.pil .acts{{margin:20px 0}}.pil .acts a{{padding:11px 18px;font-size:15px}}
.vp{{display:block;width:min(100%,300px);aspect-ratio:9/16;border-radius:16px;background:#b23a1e;margin:22px 0}}
.nomes{{list-style:none;margin:14px 0;padding:0;columns:2 230px;column-gap:28px}}.nomes li{{break-inside:avoid;padding:5px 0}}.nomes b{{display:block;font-size:14px;opacity:.72;font-weight:600}}
.ft{{margin:0 0 20px}}.ft img{{display:block;width:100%;height:auto;border-radius:14px}}.ft figcaption{{margin-top:6px;font-size:13px;color:var(--soft)}}.ft a{{color:inherit}}
.rea{{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin:22px 0;padding:14px 0;border:solid var(--line);border-width:1px 0}}.rea[hidden]{{display:none}}.rea span{{font-weight:600;font-size:15px;margin-right:4px}}.rea button{{min-height:42px;padding:0 16px;border:1.5px solid var(--line);border-radius:999px;background:transparent;color:var(--ink);font:600 14px Inter,system-ui,sans-serif;cursor:pointer}}.rea button:disabled{{cursor:default}}.rea button.on{{border-color:var(--acc);background:var(--tint)}}.rea i{{font-style:normal;color:var(--acc)}}
.rep{{border-top:3px solid #ffd23f;margin-top:28px;padding-top:12px}}.tcol p{{margin:0 0 18px;font-size:calc(var(--lfs) + 2px)}}.tcol h2{{margin:28px 0 10px}}
.dv{{margin:0 0 12px}}.dv dt{{font-weight:700;margin-top:14px}}.dv dd{{margin:2px 0 0}}
.tb{{list-style:none;padding:0;margin:8px 0 0}}.tb li{{border-top:1px solid var(--line);padding:12px 0}}.tb a{{color:var(--ink);font-weight:600;text-decoration:none}}.tb a:hover{{text-decoration:underline}}.tb .sel{{margin-right:8px;font-size:12px}}
.canal{{display:flex;gap:14px;align-items:center;justify-content:space-between;flex-wrap:wrap;background:var(--tint);border-radius:16px;padding:16px 20px;margin:26px 0}}.canal a{{background:#ffd23f;color:#121614;border-radius:999px;padding:11px 18px;font-weight:600;font-size:15px;text-decoration:none}}.canal a.wa{{background:#25d366;color:#06301a}}
.promo{{display:grid;grid-template-columns:72px minmax(0,1fr) auto;gap:16px;align-items:center;border:1px solid var(--line);border-radius:16px;padding:12px 16px 12px 12px;margin:26px 0}}.promo img{{display:block;width:100%;height:auto;border-radius:10px}}.promo small{{display:block;font-size:12px;color:var(--soft)}}.promo b{{display:block;font-size:16px;line-height:1.3}}.promo a{{color:var(--ink);border:1px solid var(--line);border-radius:999px;padding:9px 16px;font-weight:600;font-size:14px;text-align:center;text-decoration:none}}
@media(max-width:560px){{.promo{{grid-template-columns:64px minmax(0,1fr);gap:12px}}.promo a{{grid-column:1/-1}}}}
:root.leitura .canal,:root.leitura .promo{{display:none}}
</style>{extra}{contador}</head><body>
<header><a href="../index.html">{e(cfg.get('nome_do_site', 'Marco Zero'))} <i>0°</i></a><div class="tools"><button type="button" data-leitura>Modo leitura</button><button type="button" data-tema aria-label="Alternar modo claro e escuro">◐</button></div></header>
<main>{topo}
{corpo}
<nav>{nav}</nav></main>
<script>document.addEventListener('click',function(e){{var r=document.documentElement;if(e.target.closest('[data-tema]')){{var d=r.dataset.theme?r.dataset.theme==='dark':matchMedia('(prefers-color-scheme: dark)').matches;r.dataset.theme=d?'light':'dark';try{{localStorage.setItem('mz-theme',r.dataset.theme)}}catch(x){{}}}}if(e.target.closest('[data-leitura]')){{var on=r.classList.toggle('leitura');try{{localStorage.setItem('mz-leitura',on?'1':'0')}}catch(x){{}}}}}})</script>
<footer>Seu site de notícias para compartilhar no WhatsApp · <a href="../index.html#apoie">Apoie</a> · <a href="../index.html#sobre-privacidade">Privacidade</a></footer>
</body></html>"""


def imagens_do_link(todos: list[dict], cfg: dict) -> None:
    """Imagem que aparece no WhatsApp ao mandar o link: uma por dia e uma por pílula."""
    pasta = SITE_DATA.parent / "og"
    pasta.mkdir(exist_ok=True)
    try:
        import carrossel
        recente = max(f["data"] for f in todos)
        for f in todos:
            arq = pasta / f"{f['data']}.jpg"
            if f["data"] == recente or not arq.exists():
                carrossel.cartao_dia(f, cfg).save(arq, quality=86)
            for p in f["pilulas"]:
                arq = pasta / f"{id_pilula(f, p)}.jpg"
                if not arq.exists():
                    carrossel.cartao_pilula(p, cfg).save(arq, quality=86)
    except Exception as e:  # noqa: BLE001  sem as imagens, vale a imagem geral do site
        aviso(f"imagens do link não geradas ({e})")


def cmd_paginas(_a=None) -> None:
    cfg = config()
    todos = json.loads((SITE_DATA / "fechamentos.json").read_text(encoding="utf-8"))
    datas = sorted(f["data"] for f in todos)
    pasta = SITE_DATA.parent / "dia"
    pasta.mkdir(exist_ok=True)
    por_data = {f["data"]: f for f in todos}
    imagens_do_link(todos, cfg)
    pp = SITE_DATA.parent / "pilula"
    pp.mkdir(exist_ok=True)
    atuais = set()
    for f in todos:
        for p in f["pilulas"]:
            nome = f"{id_pilula(f, p)}.html"
            atuais.add(nome)
            (pp / nome).write_text(pagina_pilula(f, p, cfg), encoding="utf-8")
    for velho in pp.glob("*.html"):  # título corrigido: o link antigo leva para a página do dia
        if velho.name not in atuais:
            alvo = f"../dia/{velho.name[:10]}.html" if velho.name[:10] in por_data else "../index.html"
            velho.write_text(f'<!DOCTYPE html><html lang="pt-BR"><meta charset="utf-8"><meta name="robots" content="noindex">'
                             f'<meta http-equiv="refresh" content="0;url={alvo}"><title>Marco Zero</title><a href="{alvo}">Ver a página do dia</a></html>', encoding="utf-8")
    for i, d in enumerate(datas):
        ant = datas[i - 1] if i > 0 else None
        prox = datas[i + 1] if i + 1 < len(datas) else None
        (pasta / f"{d}.html").write_text(pagina_dia(por_data[d], ant, prox, cfg), encoding="utf-8")
    col = ler_coluna()
    if col and col["edicoes"]:
        pc = SITE_DATA.parent / "coluna"
        pc.mkdir(exist_ok=True)
        for ed in col["edicoes"]:
            (pc / f"{ed['data']}-{slug(ed['titulo'])}.html").write_text(pagina_coluna(col, ed, cfg), encoding="utf-8")
    base = base_url(cfg)
    if base:
        urls = [f"{base}"] + [f"{base}coluna/{x['data']}-{slug(x['titulo'])}.html" for x in (col or {}).get("edicoes", [])]
        for d in reversed(datas):
            urls += [f"{base}dia/{d}.html"] + [f"{base}pilula/{id_pilula(por_data[d], p)}.html" for p in por_data[d]["pilulas"]]
        xml = "".join(f"<url><loc>{html.escape(u)}</loc></url>" for u in urls)
        (SITE_DATA.parent / "sitemap.xml").write_text(
            f'<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{xml}</urlset>',
            encoding="utf-8")
        from email.utils import format_datetime
        itens = []
        for d in list(reversed(datas))[:30]:
            fx = por_data[d]
            quando = dt.datetime.combine(dt.date.fromisoformat(d), dt.time(19, 0), dt.timezone(dt.timedelta(hours=-3)))
            corpo = "".join(f"<p><b>{html.escape(p['titulo'])}</b><br>{html.escape(p['texto'])}</p>" for p in fx["pilulas"])
            itens.append(f"<item><title>Pílulas do dia · {html.escape(data_longa(dt.date.fromisoformat(d)))}</title>"
                         f"<link>{base}dia/{d}.html</link><guid>{base}dia/{d}.html</guid>"
                         f"<pubDate>{format_datetime(quando)}</pubDate><description>{html.escape(corpo)}</description></item>")
        nome = html.escape(cfg.get("nome_do_site", "Marco Zero"))
        (SITE_DATA.parent / "feed.xml").write_text(
            f'<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel><title>{nome}</title><link>{base}</link>'
            f'<description>Seu site de notícias para compartilhar no WhatsApp</description><language>pt-br</language>{"".join(itens)}</channel></rss>',
            encoding="utf-8")
        (SITE_DATA.parent / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {base}sitemap.xml\n", encoding="utf-8")
    cliente = ((cfg.get("adsense") or {}).get("cliente") or "").replace("ca-pub-", "pub-")
    if cliente:
        (SITE_DATA.parent / "ads.txt").write_text(f"google.com, {cliente}, DIRECT, f08c47fec0942fa0\n", encoding="utf-8")
    print(f"Páginas geradas: {len(datas)} dias em {pasta}" + ("" if base else " (preencha site_url no config.json para o sitemap)"))


def cmd_manha(a) -> None:
    cfg = config()
    todos = json.loads((SITE_DATA / "fechamentos.json").read_text(encoding="utf-8"))
    f = next((x for x in todos if x["data"] == a.data), None) if getattr(a, "data", None) else max(todos, key=lambda x: x["data"])
    if not f:
        sys.exit("Esse dia não está publicado.")
    RASCUNHOS.mkdir(exist_ok=True)
    arq = RASCUNHOS / f"{f['data']}-manha.txt"
    arq.write_text(texto_manha(f, cfg), encoding="utf-8")
    print(f"Seleção da manhã pronta em {arq}")


# ---------------------------------------------------------------- comandos
def cmd_coletar(a) -> None:
    dia = dt.date.fromisoformat(a.data) if a.data else dt.date.today()
    print(f"Fechamento de {dia.strftime('%d/%m/%Y')}\n")
    material = []
    for nome, fonte in (("Câmara", coletar_camara), ("Senado", coletar_senado), ("Agência Brasil", coletar_rss)):
        try:
            material += fonte(dia)
        except Exception as e:  # noqa: BLE001  uma fonte fora do ar não derruba as outras
            aviso(f"{nome} fora do ar hoje ({e}); seguindo sem essa fonte")
    if not material:
        print("\nNada coletado para este dia (sem sessão ou fontes fora do ar).")
        return
    usar_ia = not a.sem_ia and os.environ.get("ANTHROPIC_API_KEY")
    if usar_ia:
        print("\nEscrevendo o rascunho com IA…")
        try:
            pilulas = rascunho_com_ia(material)
        except Exception as e:  # noqa: BLE001
            aviso(f"IA falhou ({e}); usando rascunho simples")
            pilulas = rascunho_simples(material)
    else:
        print("\nSem IA: gerando rascunho simples para você reescrever.")
        pilulas = rascunho_simples(material)

    RASCUNHOS.mkdir(exist_ok=True)
    saida = {"data": dia.isoformat(), "status": "rascunho", "pilulas": pilulas}
    if (b := bancada_do_dia(material)):
        saida["bancada"] = b
    if (ag := agenda_do_dia(dia + dt.timedelta(days=1))):
        saida["agenda"] = ag  # revise: é o que aparece em "Hoje em Brasília" na manhã seguinte
    arq = RASCUNHOS / f"{dia.isoformat()}.json"
    arq.write_text(json.dumps(saida, ensure_ascii=False, indent=2), encoding="utf-8")
    (RASCUNHOS / f"{dia.isoformat()}-material.json").write_text(
        json.dumps(material, ensure_ascii=False, indent=2), encoding="utf-8")
    (RASCUNHOS / f"{dia.isoformat()}-whatsapp.txt").write_text(texto_whatsapp(dia, pilulas), encoding="utf-8")
    print(f"\nPronto: {len(pilulas)} pílulas em {arq.relative_to(RAIZ)}")
    print("Revise o arquivo e depois rode:  python fechamento.py aprovar", arq.relative_to(RAIZ))


def cmd_aprovar(a) -> None:
    arq = Path(a.arquivo)
    f = json.loads(arq.read_text(encoding="utf-8"))
    if f.get("tipo") == "coluna":
        return aprovar_coluna(f)
    erros = problemas_de_credito(f["pilulas"])
    if erros:
        sys.exit("Problema de crédito ou autorização:\n- " + "\n- ".join(erros))
    pend = [p["titulo"] for p in f["pilulas"] if p.get("revisar")]
    if (f.get("editorial") or {}).get("revisar"):
        pend.append("Editorial: " + f["editorial"].get("titulo", ""))
    if pend:
        sys.exit("Ainda há pílulas marcadas com \"revisar\":\n- " + "\n- ".join(pend))
    f.pop("status", None)
    destino = SITE_DATA / "fechamentos.json"
    todos = json.loads(destino.read_text(encoding="utf-8")) if destino.exists() else []
    try:  # imagens do carrossel do Instagram (precisa do Pillow)
        import carrossel
        f["carrossel"] = carrossel.gerar(f, config())
        print(f"Carrossel: {f['carrossel']} imagens em carrossel/{f['data']}/")
    except Exception as e:  # noqa: BLE001  sem imagens o dia sai mesmo assim
        aviso(f"carrossel não gerado ({e})")
        f.pop("carrossel", None)
    antigo = next((x for x in todos if x["data"] == f["data"]), None)
    if antigo and f.pop("no_topo", False):
        # pílulas da noite num dia que já tem edição: as novas abrem o dia e as antigas ficam logo abaixo
        vistos = {p["titulo"] for p in f["pilulas"]}
        f["frente"] = len(f["pilulas"])  # só estas vão no texto "enviar o dia" e no carrossel
        f["pilulas"] = f["pilulas"] + [p for p in antigo["pilulas"] if p["titulo"] not in vistos]
        antigo = None
    if antigo and (antigo.get("edicao") or f.get("edicao")) and not (antigo.get("edicao") and f.get("edicao")):
        # edição especial e pílulas comuns no mesmo dia: junta as duas, a edição primeiro
        esp, comum = (f, antigo) if f.get("edicao") else (antigo, f)
        vistos = {p["titulo"] for p in esp["pilulas"]}
        esp["pilulas"] = esp["pilulas"] + [p for p in comum["pilulas"] if p["titulo"] not in vistos]
        f = esp
        try:
            import carrossel
            f["carrossel"] = carrossel.gerar(f, config())
        except Exception:  # noqa: BLE001
            pass
    f.pop("no_topo", None)
    if f.get("frente"):  # refaz as imagens do "Bom dia/Boa noite, grupo!" com o dia já completo
        try:
            import carrossel
            for noite, nome in ((False, "bom-dia"), (True, "boa-noite")):
                carrossel.bom_dia(f, config(), noite=noite).save(SITE_DATA.parent / "carrossel" / f"{f['data']}-{nome}.png", optimize=True)
        except Exception as e:  # noqa: BLE001
            aviso(f"imagem do grupo não refeita ({e})")
    todos = [x for x in todos if x["data"] != f["data"]] + [f]
    todos.sort(key=lambda x: x["data"], reverse=True)
    destino.write_text(json.dumps(todos, ensure_ascii=False, indent=2), encoding="utf-8")
    (SITE_DATA.parent / "og" / f"{f['data']}.jpg").unlink(missing_ok=True)  # refaz a capa do link
    print(f"Publicado: {f['data']} com {len(f['pilulas'])} pílulas em {destino}")
    cmd_paginas()
    class _A: data = f["data"]
    cmd_manha(_A())


def cmd_resumo_mes(a) -> None:
    """Rascunha o resumo do mês: as pílulas mais importantes + um editorial para você reescrever."""
    import calendar
    hoje = dt.date.today()
    mes = a.mes or hoje.strftime("%Y-%m")
    ano, m = (int(x) for x in mes.split("-"))
    ultimo = dt.date(ano, m, calendar.monthrange(ano, m)[1])
    todos = json.loads((SITE_DATA / "fechamentos.json").read_text(encoding="utf-8"))
    do_mes = [f for f in todos if f["data"].startswith(mes) and not f.get("edicao")]
    material = [dict(p, data=f["data"]) for f in sorted(do_mes, key=lambda x: x["data"]) for p in f["pilulas"]]
    if not material:
        sys.exit(f"Nenhuma pílula publicada em {mes}.")
    nome_mes = f"{MESES_NOME[m - 1]} de {ano}"
    escolha, editorial = None, None
    if os.environ.get("ANTHROPIC_API_KEY") and not a.sem_ia:
        try:
            import anthropic
            cliente = anthropic.Anthropic()
            ferramenta = {"name": "entregar_resumo", "description": "Entrega o resumo do mês.",
                          "input_schema": {"type": "object", "properties": {
                              "indices": {"type": "array", "items": {"type": "integer"}},
                              "titulo": {"type": "string"}, "texto": {"type": "string"}},
                              "required": ["indices", "titulo", "texto"]}}
            lista = "\n".join(f"[{i}] {p['data']} · {p['selo']} · {p['titulo']}: {p['texto']}" for i, p in enumerate(material))
            resp = cliente.messages.create(
                model=MODELO_IA, max_tokens=3000, tools=[ferramenta],
                system=("Você ajuda o editor do Marco Zero a fazer o resumo do mês. Escolha de 6 a 8 pílulas "
                        "mais importantes (pelos índices), da mais para a menos relevante, cobrindo governo federal, "
                        "Congresso, STF/STJ e Amapá quando houver. Depois rascunhe um editorial curto (3 ou 4 parágrafos, "
                        "até 1.200 caracteres), em primeira pessoa do plural, tom sereno e otimista, usando SOMENTE fatos "
                        "das pílulas listadas. Nada de número, nome ou fato que não esteja nelas. Entregue pela ferramenta."),
                messages=[{"role": "user", "content": f"Pílulas de {nome_mes}:\n{lista}"}])
            uso = next((b.input for b in resp.content if getattr(b, "type", "") == "tool_use"), None)
            if uso:
                escolha = [i for i in uso["indices"] if 0 <= i < len(material)][:8]
                editorial = {"titulo": uso["titulo"], "texto": uso["texto"]}
        except Exception as e:  # noqa: BLE001
            aviso(f"IA falhou ({e}); usando rascunho simples")
    if not escolha:
        vistos, escolha = set(), []
        for i, p in enumerate(material):  # a primeira pílula de cada dia, até 8
            if p["data"] not in vistos:
                vistos.add(p["data"]); escolha.append(i)
        escolha = escolha[-8:]
    if not editorial:
        editorial = {"titulo": f"O que ficou de {MESES_NOME[m - 1]}", "texto": "Escreva aqui o editorial do mês."}
    editorial.update({"rotulo": "Editorial do mês", "assinatura": a.assinatura or "",
                      "revisar": "Rascunho: reescreva com a sua voz e apague este campo para aprovar."})
    pilulas = []
    for i in escolha:
        p = {k: v for k, v in material[i].items() if k != "data"}
        pilulas.append(p)
    rascunho = {"data": ultimo.isoformat(),
                "edicao": {"rotulo": "Resumo do mês", "titulo": f"O mês em Brasília · {nome_mes}"},
                "editorial": editorial, "pilulas": pilulas}
    RASCUNHOS.mkdir(exist_ok=True)
    arq = RASCUNHOS / f"resumo-{mes}.json"
    arq.write_text(json.dumps(rascunho, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Resumo de {nome_mes}: {len(pilulas)} pílulas em {arq} (sai em {ultimo.strftime('%d/%m')} depois de aprovado)")


def cmd_carrossel(a) -> None:
    import carrossel
    destino = SITE_DATA / "fechamentos.json"
    todos = json.loads(destino.read_text(encoding="utf-8"))
    f = next((x for x in todos if x["data"] == a.data), None)
    if not f:
        sys.exit(f"Dia {a.data} não está publicado.")
    f["carrossel"] = carrossel.gerar(f, config())
    destino.write_text(json.dumps(todos, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"{f['carrossel']} imagens em carrossel/{a.data}/")
    cmd_paginas()


def cmd_newsletter(a) -> None:
    sexta = dt.date.fromisoformat(a.sexta) if a.sexta else dt.date.today()
    segunda = sexta - dt.timedelta(days=sexta.weekday())
    todos = json.loads((SITE_DATA / "fechamentos.json").read_text(encoding="utf-8"))
    semana = [f for f in todos if segunda.isoformat() <= f["data"] <= sexta.isoformat()]
    if not semana:
        sys.exit("Nenhum fechamento aprovado nesta semana.")
    por_selo: dict[str, list] = {}
    for f in sorted(semana, key=lambda x: x["data"]):
        for p in f["pilulas"]:
            por_selo.setdefault(p["selo"], []).append((f["data"], p))
    pausa = []
    if (SITE_DATA / "cultura.json").exists():
        pausa = json.loads((SITE_DATA / "cultura.json").read_text(encoding="utf-8"))
    dica = next((d for d in pausa if d.get("destaque")), pausa[0] if pausa else None)

    e = html.escape
    secoes = ""
    for selo in SELOS:
        if selo not in por_selo:
            continue
        itens = "".join(
            f'<li style="margin-bottom:10px"><b>{e(p["titulo"])}.</b> {e(p["texto"])} '
            f'<a href="{e(p["fonte_url"])}" style="color:#56605b">{d[8:]}/{d[5:7]} · {e(p["fonte_nome"])}</a></li>'
            for d, p in por_selo[selo])
        secoes += (f'<h2 style="font:800 18px Arial;color:#0d3b36;margin:24px 0 8px">{e(selo)}</h2>'
                   f'<ul style="padding-left:18px;margin:0">{itens}</ul>')
    if dica:
        secoes += (f'<h2 style="font:800 18px Arial;color:#0d3b36;margin:24px 0 8px">Dica cultural</h2>'
                   f'<p><b>{e(dica["titulo"])}</b>, {e(dica["autor"])}. {e(dica["texto"])} '
                   f'<a href="{e(dica["link"])}">{e(dica.get("link_nome", "Abrir"))}</a></p>')
    corpo = f"""<!DOCTYPE html><html lang="pt-BR"><meta charset="utf-8"><title>Marco Zero da semana</title>
<body style="margin:0;background:#f3f6f4;font:16px/1.55 Arial,sans-serif;color:#121614">
<div style="max-width:620px;margin:0 auto;background:#fff">
<div style="background:#0d3b36;color:#fff;padding:24px;border-bottom:3px solid #ffcc33">
<div style="font:800 26px Arial">Marco Zero da semana</div>
<div style="opacity:.85">{segunda.strftime('%d/%m')} a {sexta.strftime('%d/%m/%Y')}</div></div>
<div style="padding:8px 24px 24px">{secoes}</div>
<div style="padding:16px 24px;font-size:13px;color:#56605b;border-top:1px solid #e2e6e3">
Você recebe este e-mail porque se inscreveu no Marco Zero. {{{{unsubscribe}}}}</div></div></body></html>"""
    NEWSLETTERS.mkdir(exist_ok=True)
    arq = NEWSLETTERS / f"{sexta.isoformat()}.html"
    arq.write_text(corpo, encoding="utf-8")
    print(f"Newsletter pronta em {arq}. Cole o HTML no seu serviço de e-mail ou envie pela API dele.")


def main() -> None:
    ap = argparse.ArgumentParser(description="Robô do fechamento do Marco Zero")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("coletar", help="coleta o dia e escreve o rascunho")
    c.add_argument("--data", help="AAAA-MM-DD (padrão: hoje)")
    c.add_argument("--sem-ia", action="store_true", help="não usa IA, só organiza o material")
    c.set_defaults(func=cmd_coletar)
    p = sub.add_parser("aprovar", help="publica um rascunho revisado no site")
    p.add_argument("arquivo")
    p.set_defaults(func=cmd_aprovar)
    n = sub.add_parser("newsletter", help="monta o e-mail da semana")
    n.add_argument("--sexta", help="AAAA-MM-DD (padrão: hoje)")
    n.set_defaults(func=cmd_newsletter)
    pg = sub.add_parser("paginas", help="gera as páginas por dia, o sitemap e o ads.txt")
    pg.set_defaults(func=cmd_paginas)
    bs = sub.add_parser("bluesky", help="posta os destaques do dia no Bluesky")
    bs.add_argument("--data", help="AAAA-MM-DD (padrão: o último dia publicado)")
    bs.set_defaults(func=cmd_bluesky)
    rm = sub.add_parser("resumo-mes", help="rascunha o resumo do mês com editorial")
    rm.add_argument("--mes", help="AAAA-MM (padrão: mês atual)")
    rm.add_argument("--assinatura", default="")
    rm.add_argument("--sem-ia", action="store_true")
    rm.set_defaults(func=cmd_resumo_mes)
    cr = sub.add_parser("carrossel", help="refaz as imagens do Instagram de um dia publicado")
    cr.add_argument("--data", required=True)
    cr.set_defaults(func=cmd_carrossel)
    m = sub.add_parser("manha", help="monta o texto da seleção da manhã")
    m.add_argument("--data", help="AAAA-MM-DD (padrão: o último dia publicado)")
    m.set_defaults(func=cmd_manha)
    a = ap.parse_args()
    a.func(a)


if __name__ == "__main__":
    main()
