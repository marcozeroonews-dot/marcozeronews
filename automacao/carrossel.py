"""Gera as imagens do carrossel do Instagram (1080×1350) a partir de um dia de pílulas.

Uso direto:  python carrossel.py --data 2026-12-16
Normalmente é chamado pelo `fechamento.py aprovar`, depois que você aprova o dia.

Saída (na raiz do site):  carrossel/AAAA-MM-DD/01-capa.png, 02-...png, ..., NN-final.png
                          carrossel/AAAA-MM-DD.zip  (todas juntas, para baixar de uma vez)
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import zipfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

RAIZ = Path(__file__).resolve().parent.parent
FONTES = Path(__file__).resolve().parent / "fontes"

W, H = 1080, 1350
PAD = 88
VERDE = "#007a5e"
SOL = "#ffd23f"
TINTA = "#121614"
CLARO = "#d9f2ea"
CINZA = "#56605b"

# cor do selo sobre fundo verde (bolinha) e sobre fundo branco (texto do selo)
SELO_CLARO = {"Planalto": "#ffd45c", "Economia": "#67d3ea", "Trabalho": "#f78fbd", "Câmara": "#62d39a",
              "Senado": "#86b6f2", "STF": "#f08fb0", "STJ": "#c9b8ff", "Amapá": "#ff9a62", "Cultura": "#f9a8d4"}
SELO_ESCURO = {"Planalto": "#8a6400", "Economia": "#0e7490", "Trabalho": "#be185d", "Câmara": "#1f7a4d",
               "Senado": "#1d4e89", "STF": "#7a1f3d", "STJ": "#5b3fb5", "Amapá": "#c2410c", "Cultura": "#9d174d"}

DIAS = ["Segunda", "Terça", "Quarta", "Quinta", "Sexta", "Sábado", "Domingo"]
MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto",
         "setembro", "outubro", "novembro", "dezembro"]

_cache: dict = {}


def fonte(nome: str, tam: int) -> ImageFont.FreeTypeFont:
    arq = {"black": "Archivo-Black.ttf", "xbold": "Archivo-ExtraBold.ttf", "reg": "Inter-Regular.otf",
           "med": "Inter-Medium.otf", "semi": "Inter-SemiBold.otf"}[nome]
    chave = (arq, tam)
    if chave not in _cache:
        _cache[chave] = ImageFont.truetype(str(FONTES / arq), tam)
    return _cache[chave]


def largura(txt: str, f) -> float:
    return f.getlength(txt)


def quebrar(txt: str, f, larg: int) -> list[str]:
    linhas, atual = [], ""
    for palavra in txt.split():
        teste = (atual + " " + palavra).strip()
        if largura(teste, f) <= larg or not atual:
            atual = teste
        else:
            linhas.append(atual)
            atual = palavra
    if atual:
        linhas.append(atual)
    return linhas


def caber(txt: str, nome: str, tam: int, minimo: int, larg: int, alt: int, entre: float):
    """Diminui a letra até o texto caber em larg × alt. Devolve (fonte, linhas, altura da linha)."""
    while True:
        f = fonte(nome, tam)
        linhas = quebrar(txt, f, larg)
        lh = int(tam * entre)
        if len(linhas) * lh <= alt or tam <= minimo:
            return f, linhas, lh
        tam -= 2


def escrever(d: ImageDraw.ImageDraw, xy, linhas, f, lh, cor):
    x, y = xy
    for ln in linhas:
        d.text((x, y), ln, font=f, fill=cor)
        y += lh
    return y


def marca(d: ImageDraw.ImageDraw, x: int, y: int, cor="#ffffff"):
    f = fonte("xbold", 40)
    d.text((x, y), "Marco Zero", font=f, fill=cor)
    d.text((x + largura("Marco Zero", f) + 10, y + 2), "0°", font=fonte("xbold", 26), fill=SOL)


def a_direita(d, txt, f, x_dir, y, cor):
    d.text((x_dir - largura(txt, f), y), txt, font=f, fill=cor)


def data_longa(iso: str) -> tuple[str, str]:
    d = dt.date.fromisoformat(iso)
    return DIAS[d.weekday()] + ",", f"{d.day} de {MESES[d.month - 1]}"


def host(cfg: dict) -> str:
    u = (cfg.get("site_url") or "").strip()
    return u.replace("https://", "").replace("http://", "").strip("/") or "marcozeronews.netlify.app"


def balao(d: ImageDraw.ImageDraw, cx: int, cy: int, r: int, cor: str, larg: int = 4):
    d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=cor, width=larg)
    d.polygon([(cx - r + 2, cy + r - 10), (cx - r - 6, cy + r + 6), (cx - r + 14, cy + r - 2)], fill=cor)


# ------------------------------------------------------------------ slides
def capa(f: dict, total: int, cfg: dict) -> Image.Image:
    im = Image.new("RGB", (W, H), VERDE)
    d = ImageDraw.Draw(im)
    marca(d, PAD, 88)
    a_direita(d, f"1/{total}", fonte("semi", 26), W - PAD, 96, CLARO)

    esp = f.get("edicao") or {}
    rotulo = (esp.get("rotulo") or "Pílulas do dia").upper()
    d.text((PAD, 196), rotulo, font=fonte("semi", 32), fill=SOL)
    if esp.get("titulo"):
        fl, linhas, lh = caber(esp["titulo"], "black", 112, 72, W - 2 * PAD, 230, 1.0)
    else:
        l1, l2 = data_longa(f["data"])
        fl, _, lh = caber(l2, "black", 112, 72, W - 2 * PAD, 120, 1.0)
        linhas = [l1, l2]
    y = escrever(d, (PAD, 250), linhas, fl, lh, "#ffffff") + 30
    d.rectangle((0, y, W, y + 10), fill=SOL)
    y += 50

    itens = f["pilulas"]
    limite_y = H - 170
    tam = 40
    while True:  # diminui a letra da lista até tudo caber
        ft = fonte("semi", tam)
        larg_txt = W - 2 * PAD - 192
        alturas = [len(quebrar(p["titulo"], ft, larg_txt)) * int(tam * 1.25) for p in itens]
        if sum(alturas) + 30 * (len(itens) - 1) <= limite_y - y or tam <= 26:
            break
        tam -= 2
    for p in itens:
        cor = SELO_CLARO.get(p["selo"], SOL)
        d.ellipse((PAD, y + 14, PAD + 16, y + 30), fill=cor)
        d.text((PAD + 26, y + 6), p["selo"].upper(), font=fonte("semi", 24), fill="#ffffff")
        linhas = quebrar(p["titulo"], ft, larg_txt)
        y = escrever(d, (PAD + 192, y), linhas, ft, int(tam * 1.25), "#ffffff") + 30

    d.text((PAD, H - 108), host(cfg), font=fonte("semi", 28), fill=CLARO)
    fa = fonte("semi", 30)
    a_direita(d, "Arraste  →", fa, W - PAD, H - 110, "#ffffff")
    return im


def pilula(f: dict, p: dict, n: int, total: int, cfg: dict) -> Image.Image:
    im = Image.new("RGB", (W, H), "#ffffff")
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0, W, 150), fill=VERDE)
    d.rectangle((0, 150, W, 160), fill=SOL)
    marca(d, PAD, 54)
    dd = dt.date.fromisoformat(f["data"])
    a_direita(d, f"{dd.day:02d}/{dd.month:02d} · {n}/{total}", fonte("semi", 26), W - PAD, 62, CLARO)

    # selo
    cor = SELO_ESCURO.get(p["selo"], "#1f7a4d")
    fs = fonte("semi", 28)
    txt = p["selo"].upper()
    lw = largura(txt, fs)
    y = 228
    d.rounded_rectangle((PAD, y, PAD + lw + 52, y + 58), radius=29, outline=cor, width=3)
    d.text((PAD + 26, y + 12), txt, font=fs, fill=cor)
    y += 100

    rodape_y = H - 104
    fonte_y = rodape_y - 70
    ft, lt, lht = caber(p["titulo"], "xbold", 84, 56, W - 2 * PAD, 360, 1.05)
    y = escrever(d, (PAD, y), lt, ft, lht, TINTA) + 34
    fx, lx, lhx = caber(p["texto"], "reg", 44, 30, W - 2 * PAD, fonte_y - 30 - y, 1.4)
    escrever(d, (PAD, y), lx, fx, lhx, "#2b3430")
    d.text((PAD, fonte_y), "Fonte: " + p.get("fonte_nome", ""), font=fonte("reg", 26), fill=CINZA)

    d.rectangle((0, rodape_y, W, H), fill="#f3f6f4")
    d.line((0, rodape_y, W, rodape_y), fill="#e2e6e3", width=2)
    balao(d, PAD + 16, rodape_y + 52, 15, "#1a9e4f")
    d.text((PAD + 48, rodape_y + 34), "Encaminhe no WhatsApp", font=fonte("semi", 28), fill="#06301a")
    a_direita(d, host(cfg), fonte("semi", 26), W - PAD, rodape_y + 36, CINZA)
    return im


def final(total: int, cfg: dict) -> Image.Image:
    im = Image.new("RGB", (W, H), VERDE)
    d = ImageDraw.Draw(im)
    marca(d, PAD, 88)
    a_direita(d, f"{total}/{total}", fonte("semi", 26), W - PAD, 96, CLARO)
    ft, lt, lh = caber("Mande para quem precisa saber", "black", 116, 80, W - 2 * PAD, 400, 1.0)
    y = escrever(d, (PAD, 230), lt, ft, lh, "#ffffff") + 40
    d.rectangle((0, y, W, y + 10), fill=SOL)
    y += 60
    fi = fonte("med", 42)
    for linha in ["Todas as pílulas, prontas para o WhatsApp: link na bio",
                  "Newsletter toda sexta, de graça",
                  "Salve este post e siga o Marco Zero"]:
        d.ellipse((PAD, y + 18, PAD + 18, y + 36), fill=SOL)
        y = escrever(d, (PAD + 44, y), quebrar(linha, fi, W - 2 * PAD - 44), fi, 56, "#ffffff") + 26
    d.text((PAD, H - 116), host(cfg), font=fonte("semi", 28), fill=CLARO)
    fb = fonte("semi", 28)
    bw = largura("Link na bio", fb) + 60
    d.rounded_rectangle((W - PAD - bw, H - 140, W - PAD, H - 78), radius=31, fill="#25d366")
    d.text((W - PAD - bw + 30, H - 125), "Link na bio", font=fb, fill="#06301a")
    return im


def gerar(f: dict, cfg: dict | None = None, raiz: Path = RAIZ) -> int:
    """Gera as imagens do dia `f` e devolve quantas foram feitas."""
    cfg = cfg or {}
    pilulas = f["pilulas"]
    total = len(pilulas) + 2
    pasta = raiz / "carrossel" / f["data"]
    pasta.mkdir(parents=True, exist_ok=True)
    for velho in pasta.glob("*.png"):
        velho.unlink()
    nomes = []
    capa(f, total, cfg).save(pasta / "01-capa.png")
    nomes.append("01-capa.png")
    for i, p in enumerate(pilulas, start=2):
        nome = f"{i:02d}-{p['selo'].lower().replace('á', 'a').replace('â', 'a')}.png"
        pilula(f, p, i, total, cfg).save(pasta / nome)
        nomes.append(nome)
    nome = f"{total:02d}-final.png"
    final(total, cfg).save(pasta / nome)
    nomes.append(nome)
    with zipfile.ZipFile(raiz / "carrossel" / f"{f['data']}.zip", "w", zipfile.ZIP_STORED) as z:
        for n in nomes:
            z.write(pasta / n, f"marco-zero-{f['data']}/{n}")
    return len(nomes)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", help="AAAA-MM-DD de um dia já publicado")
    ap.add_argument("--arquivo", help="ou um rascunho .json")
    a = ap.parse_args()
    cfg_arq = RAIZ / "data" / "config.json"
    cfg = json.loads(cfg_arq.read_text(encoding="utf-8")) if cfg_arq.exists() else {}
    if a.arquivo:
        dia = json.loads(Path(a.arquivo).read_text(encoding="utf-8"))
    else:
        todos = json.loads((RAIZ / "data" / "fechamentos.json").read_text(encoding="utf-8"))
        dia = next(x for x in todos if x["data"] == a.data)
    print(f"{gerar(dia, cfg)} imagens em carrossel/{dia['data']}/")
