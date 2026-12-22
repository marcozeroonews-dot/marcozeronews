"""Gastos dos deputados federais do Amapá, direto da página oficial de cada um na Câmara.

Escreve data/bancada.json. Só grava se conseguir ler a bancada; se a página de um
deputado falhar, mantém o último valor bom dele (com a data em que foi lido).
Uso: python bancada.py
"""
import datetime as dt
import html
import json
import re
import sys

from fechamento import CAMARA, SITE_DATA, UF, aviso, baixar, json_url

ARQ = SITE_DATA / "bancada.json"
PAGINA = "https://www.camara.leg.br/deputados/{id}"
REAIS = r"(?:R\$\s*)?([\d.]+,\d{2})"
PCT = r"(\d+(?:[.,]\d+)?)\s*%"


def num(t: str) -> float:
    return float(t.replace(".", "").replace(",", "."))


def texto(h: str) -> str:
    h = re.sub(r"(?s)<(script|style)\b.*?</\1>", " ", h)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", h)))


def bloco(h: str, tabela: str, titulo: str) -> dict:
    """Total e percentual do ano. Procura a tabela pelo id; se mudar, procura pelo título."""
    m = re.search(rf'(?s)id="{tabela}".*?</table>', h)
    t = texto(m.group(0)) if m else texto(h)
    if not m:
        i = t.lower().find(titulo)
        if i < 0:
            raise ValueError(f"não achei '{titulo}' na página")
        t = t[i:i + 1500]
    g = re.search(rf"(?<!\w)Gasto\s+{REAIS}(?:\s+{PCT})?", t)
    if not g:
        raise ValueError(f"não achei o total de '{titulo}'")
    pct = float(g.group(2).replace(",", ".")) if g.group(2) else None  # a página usa ponto: 74.80%
    if pct is not None and pct > 200:
        raise ValueError(f"percentual estranho em '{titulo}': {pct}")
    return {"valor": num(g.group(1)), "pct": pct}


def main() -> int:
    hoje = dt.date.today()
    ano = hoje.year if hoje.month > 2 else hoje.year - 1  # jan. e fev.: mostra o ano fechado
    antigos = {}
    if ARQ.exists():
        antigos = {d["id"]: d for d in json.loads(ARQ.read_text(encoding="utf-8")).get("deputados", [])}
    lista = json_url(f"{CAMARA}/deputados?siglaUf={UF}&ordem=ASC&ordenarPor=nome&itens=100")["dados"]
    saida, falhas = [], 0
    for d in lista:
        item = {"id": d["id"], "nome": d["nome"], "partido": d["siglaPartido"], "url": PAGINA.format(id=d["id"]) + f"?ano={ano}"}
        try:
            h = baixar(item["url"], aceitar="text/html").decode("utf-8", "replace")
            item.update(ano=ano, lido_em=hoje.isoformat(),
                        cota=bloco(h, "percentualgastocotaparlamentar", "cota para o exercício"),
                        gabinete=bloco(h, "percentualgastoverbagabinete", "verba de gabinete"))
            print(item["nome"], item["cota"], item["gabinete"])
        except Exception as e:  # noqa: BLE001
            falhas += 1
            aviso(f"gastos de {d['nome']}: {e}")
            v = antigos.get(d["id"], {})
            item.update({k: v[k] for k in ("ano", "lido_em", "cota", "gabinete") if k in v})
        saida.append(item)
    if not saida or falhas == len(saida):
        aviso("nenhum gasto lido; o arquivo antigo fica como está")
        return 1
    ARQ.write_text(json.dumps({"uf": UF, "fonte": "Câmara dos Deputados", "deputados": saida}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
