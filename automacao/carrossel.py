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
VERDE = "#b23a1e"  # cor principal: urucum (o nome antigo ficou para não mexer no resto)
SOL = "#ffd23f"
TINTA = "#121614"
CLARO = "#fbe6da"
CINZA = "#56605b"

# cor do selo sobre fundo verde (bolinha) e sobre fundo branco (texto do selo)
SELO_CLARO = {"Planalto": "#ffd45c", "Economia": "#67d3ea", "Trabalho": "#ffb3d3", "Câmara": "#9be8c0",
              "Senado": "#b5d3ff", "STF": "#ffc2d6", "STJ": "#d9ccff", "Amapá": "#ffbe99", "Cultura": "#f9a8d4",
              "Saúde": "#bef264", "Mundo": "#c7d2fe"}
SELO_ESCURO = {"Planalto": "#8a6400", "Economia": "#0e7490", "Trabalho": "#be185d", "Câmara": "#1f7a4d",
               "Senado": "#1d4e89", "STF": "#7a1f3d", "STJ": "#5b3fb5", "Amapá": "#c2410c", "Cultura": "#9d174d",
               "Saúde": "#3f6212", "Mundo": "#3730a3"}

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
    """Logotipo Marco Zero News no canto (arte/logo_branco.png)."""
    logo = Image.open(Path(__file__).parent / "arte" / "logo_branco.png").convert("RGBA")
    logo = logo.resize((round(logo.width * 66 / logo.height), 66), Image.LANCZOS)
    d._image.paste(logo, (x - 6, y - 12), logo)


def a_direita(d, txt, f, x_dir, y, cor):
    d.text((x_dir - largura(txt, f), y), txt, font=f, fill=cor)


def data_longa(iso: str) -> tuple[str, str]:
    d = dt.date.fromisoformat(iso)
    return DIAS[d.weekday()] + ",", f"{d.day} de {MESES[d.month - 1]}"


def host(cfg: dict) -> str:
    u = (cfg.get("site_url") or "").strip()
    return u.replace("https://", "").replace("http://", "").strip("/") or "marcozeronews.com.br"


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
    # lista longa (edição especial): aperta o espaço entre os itens para não passar do rodapé
    vao = min(30, max(8, (limite_y - y - sum(alturas)) // max(1, len(itens) - 1)))
    for p in itens:
        cor = SELO_CLARO.get(p["selo"], SOL)
        d.ellipse((PAD, y + 14, PAD + 16, y + 30), fill=cor)
        d.text((PAD + 26, y + 6), p["selo"].upper(), font=fonte("semi", 24), fill="#ffffff")
        linhas = quebrar(p["titulo"], ft, larg_txt)
        y = escrever(d, (PAD + 192, y), linhas, ft, int(tam * 1.25), "#ffffff") + vao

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
                  "Salve este post e siga o Marco Zero News"]:
        d.ellipse((PAD, y + 18, PAD + 18, y + 36), fill=SOL)
        y = escrever(d, (PAD + 44, y), quebrar(linha, fi, W - 2 * PAD - 44), fi, 56, "#ffffff") + 26
    d.text((PAD, H - 116), host(cfg), font=fonte("semi", 28), fill=CLARO)
    fb = fonte("semi", 28)
    bw = largura("Link na bio", fb) + 60
    d.rounded_rectangle((W - PAD - bw, H - 140, W - PAD, H - 78), radius=31, fill="#25d366")
    d.text((W - PAD - bw + 30, H - 125), "Link na bio", font=fb, fill="#06301a")
    return im


# ------------------------------------------------------------------ Bom dia (Status)
SW, SH = 1080, 1920


def _idx_manha(f: dict) -> list[int]:
    ps = f["pilulas"]
    idx = [i for i in (f.get("manha") or [0, 1, 2]) if 0 <= i < len(ps)][:3]
    if idx and not any(ps[i]["selo"] == "Amapá" for i in idx):
        ap = next((i for i, p in enumerate(ps) if p["selo"] == "Amapá"), None)
        if ap is not None:
            idx = (idx[:2] + [ap]) if len(idx) >= 3 else idx + [ap]
    return idx


def dia_da_manha(f: dict) -> dt.date:
    """Edição especial sai de manhã no próprio dia; as pílulas da noite viram a seleção do dia seguinte."""
    d = dt.date.fromisoformat(f["data"])
    return d if (f.get("edicao") or f.get("de_manha")) else d + dt.timedelta(days=1)


def nota_sem_agenda(d: dt.date) -> str:
    if _recesso(d):
        return "Congresso e STF em recesso. Os trabalhos voltam em fevereiro."
    if d.weekday() >= 5:
        return "Fim de semana, sem sessão no Congresso. Boa leitura!"
    return "Sem sessão marcada no plenário. Acompanhe as pílulas da noite."


def _recesso(d: dt.date) -> bool:
    return (d.month == 12 and d.day >= 23) or d.month == 1 or (d.month == 7 and 18 <= d.day <= 31)


def sol(d: ImageDraw.ImageDraw, cx: int, cy: int, r: int):
    import math
    for k in range(8):
        a = k * math.pi / 4
        d.line((cx + math.cos(a) * (r + 10), cy + math.sin(a) * (r + 10),
                cx + math.cos(a) * (r + 26), cy + math.sin(a) * (r + 26)), fill=SOL, width=8)
    d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=SOL)


def lua(d: ImageDraw.ImageDraw, cx: int, cy: int, r: int):
    d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=SOL)
    d.ellipse((cx - r + 30, cy - r - 14, cx + r + 30, cy + r - 14), fill=NOITE)


NOITE = "#14244a"
SAUDACAO = {False: ("Bom dia,", "Passa o café que as notícias já chegaram"),
            True: ("Boa noite,", "Antes de dormir, 3 notícias pra você")}


def bom_dia(f: dict, cfg: dict, noite: bool = False) -> Image.Image:
    """Imagem vertical do "Bom dia, grupo!" (ou "Boa noite, grupo!"): 3 destaques (um do Amapá) e a agenda de hoje."""
    im = Image.new("RGB", (SW, SH), NOITE if noite else VERDE)
    d = ImageDraw.Draw(im)
    marca(d, PAD, 96)
    lua(d, SW - PAD - 50, 124, 46) if noite else sol(d, SW - PAD - 40, 120, 30)
    amanha = dia_da_manha(f)
    saud, papo = SAUDACAO[noite]
    papo = f.get("papo") or (f.get("edicao") or {}).get("papo") or papo  # edição com recado próprio, como o Natal
    l1, l2 = data_longa(f["data"] if noite else amanha.isoformat())
    d.text((PAD, 196), f"{l1} {l2}", font=fonte("med", 34), fill=CLARO)
    y = escrever(d, (PAD, 246), [saud, "grupo!"], fonte("black", 116), 116, "#ffffff") + 18
    fp, linhas_p, lhp = caber(papo, "semi", 38, 30, SW - 2 * PAD, 100, 1.24)  # recado comprido quebra em até 3 linhas
    y = max(y + 72, escrever(d, (PAD, y), linhas_p, fp, lhp, SOL) + 24)
    d.rectangle((0, y, SW, y + 10), fill=SOL)
    y += 60
    ps = f["pilulas"]
    for n, i in enumerate(_idx_manha(f), 1):
        p = ps[i]
        d.ellipse((PAD, y, PAD + 76, y + 76), fill=SOL)
        fn = fonte("black", 46)
        d.text((PAD + 38 - largura(str(n), fn) / 2, y + 10), str(n), font=fn, fill=TINTA)
        x = PAD + 104
        cor = SELO_CLARO.get(p["selo"], SOL)
        selo = p["selo"].upper()
        fs = fonte("semi", 26)
        wsel = largura(selo, fs) + 32
        d.rounded_rectangle((x, y + 2, x + wsel, y + 44), radius=21, outline=cor, width=3)
        d.text((x + 16, y + 9), selo, font=fs, fill=cor)
        ft, linhas, lh = caber(p["titulo"], "xbold", 46, 34, SW - x - PAD, 168, 1.18)
        y2 = escrever(d, (x, y + 60), linhas, ft, lh, "#ffffff")
        y = max(y + 90, y2) + 44
    # Hoje em Brasília
    ag = f.get("agenda") or []
    caixa_y = max(y + 10, SH - 560)
    d.rounded_rectangle((PAD - 24, caixa_y, SW - PAD + 24, SH - 210), radius=36, fill="#22365f" if noite else "#8f2c15")
    d.text((PAD + 8, caixa_y + 34), "AMANHÃ EM BRASÍLIA" if noite and amanha.isoformat() != f["data"] else "HOJE EM BRASÍLIA", font=fonte("semi", 30), fill=SOL)
    yy = caixa_y + 92
    fa = fonte("med", 34)
    if ag:
        for it in ag[:4]:
            txt = (f"{it['hora']} · " if it.get("hora") else "") + it["texto"]
            for ln in quebrar(txt, fa, SW - 2 * PAD - 40)[:2]:
                d.text((PAD + 8, yy), ln, font=fa, fill="#ffffff")
                yy += 46
            yy += 10
    else:
        nota = nota_sem_agenda(amanha)
        for ln in quebrar(nota, fa, SW - 2 * PAD - 40):
            d.text((PAD + 8, yy), ln, font=fa, fill="#ffffff")
            yy += 48
    d.text((PAD, SH - 150), "Leia tudo em", font=fonte("med", 30), fill=CLARO)
    d.text((PAD, SH - 108), host(cfg), font=fonte("xbold", 40), fill="#ffffff")
    return im


# ------------------------------------------------ cartões do link (WhatsApp, X, Google)
OW, OH = 1200, 630


def _base_cartao(cfg: dict):
    im = Image.new("RGB", (OW, OH), VERDE)
    d = ImageDraw.Draw(im)
    logo = Image.open(Path(__file__).parent / "arte" / "logo_branco.png").convert("RGBA")
    logo = logo.resize((round(logo.width * 88 / logo.height), 88), Image.LANCZOS)
    im.paste(logo, (55, 28), logo)
    d.rectangle((0, OH - 96, OW, OH - 88), fill=SOL)
    d.text((64, OH - 66), host(cfg), font=fonte("semi", 32), fill="#ffffff")
    return im, d


def cartao_pilula(p: dict, cfg: dict) -> Image.Image:
    """Imagem que aparece quando alguém manda o link de uma pílula."""
    im, d = _base_cartao(cfg)
    borda = OW - 128
    if p.get("foto"):  # a imagem da notícia ocupa a direita do cartão
        ft_im = Image.open(RAIZ / p["foto"]["arquivo"]).convert("RGB")
        lado = 480
        e = max(lado / ft_im.width, OH / ft_im.height)
        ft_im = ft_im.resize((round(ft_im.width * e), round(ft_im.height * e)), Image.LANCZOS)
        x0, y0 = (ft_im.width - lado) // 2, (ft_im.height - OH) // 2
        im.paste(ft_im.crop((x0, y0, x0 + lado, y0 + OH)), (OW - lado, 0))
        d.rectangle((OW - lado - 8, 0, OW - lado, OH), fill=SOL)
        borda -= lado - 20
    fs = fonte("semi", 32)
    selo = p["selo"].upper()
    w = largura(selo, fs) + 44
    d.rounded_rectangle((64, 146, 64 + w, 202), radius=28, fill=SELO_CLARO.get(p["selo"], SOL))
    d.text((86, 154), selo, font=fs, fill=TINTA)
    if p.get("urgente"):  # com data e hora, para a imagem não enganar quem abrir depois
        u = p["urgente"]
        t = f"URGENTE · {u[8:10]}/{u[5:7]}, {u[11:16].replace(':', 'h')}"
        x = 64 + w + 16
        while 64 + w + 16 + largura(t, fs) + 44 > 64 + borda and fs.size > 24:  # não encosta na foto
            fs = fonte("semi", fs.size - 1)
        d.rounded_rectangle((x, 146, x + largura(t, fs) + 44, 202), radius=28, fill="#ffffff")
        d.text((x + 22, 154), t, font=fs, fill="#b3001b")
    ft, linhas, lh = caber(p["titulo"], "black", 88, 40, borda, 296, 1.06)
    escrever(d, (64, 224), linhas, ft, lh, "#ffffff")
    return im


def cartao_dia(f: dict, cfg: dict) -> Image.Image:
    """Imagem que aparece quando alguém manda o link da página do dia."""
    im, d = _base_cartao(cfg)
    esp = f.get("edicao") or {}
    l1, l2 = data_longa(f["data"])
    d.text((64, 150), (esp.get("rotulo") or "Pílulas do dia").upper(), font=fonte("semi", 30), fill=SOL)
    ft, linhas, lh = caber(esp.get("titulo") or f"{l1} {l2}", "black", 84, 48, OW - 128, 170, 1.04)
    y = escrever(d, (64, 190), linhas, ft, lh, "#ffffff") + 22
    fi = fonte("semi", 32)
    for i in _idx_manha(f):
        p = f["pilulas"][i]
        ls = quebrar(p["titulo"], fi, OW - 128 - 40)
        t = ls[0] + ("…" if len(ls) > 1 else "")
        if y + 44 > OH - 104:
            break
        d.ellipse((64, y + 12, 82, y + 30), fill=SELO_CLARO.get(p["selo"], SOL))
        d.text((100, y), t, font=fi, fill="#ffffff")
        y += 50
    return im


def cartao_video(v: dict, cfg: dict) -> Image.Image:
    """Imagem que aparece quando alguém manda o link de um vídeo: a capa à esquerda e o título à direita."""
    im = Image.new("RGB", (OW, OH), "#0f4a38")
    d = ImageDraw.Draw(im)
    cp = Image.open(RAIZ / v["capa"]).convert("RGB")
    larg = 480  # a capa em pé entra larga, cortada em cima e embaixo, onde só há margem
    cp = cp.resize((larg, round(cp.height * larg / cp.width)), Image.LANCZOS)
    y0 = min(35, max(0, cp.height - OH))
    im.paste(cp.crop((0, y0, larg, y0 + OH)), (0, 0))
    d.rectangle((larg, 0, larg + 8, OH), fill=SOL)
    x = larg + 56
    d.ellipse((x, 56, x + 104, 160), fill=SOL)
    d.polygon([(x + 40, 80), (x + 40, 136), (x + 82, 108)], fill=TINTA)
    d.text((x + 128, 86), "Assista ao vídeo", font=fonte("semi", 36), fill="#ffffff")
    ft, linhas, lh = caber(v["titulo"], "black", 68, 40, OW - x - 48, 330, 1.08)
    escrever(d, (x, 198), linhas, ft, lh, "#ffffff")
    d.text((x, OH - 74), host(cfg), font=fonte("semi", 30), fill=SOL)
    return im


def gerar(f: dict, cfg: dict | None = None, raiz: Path = RAIZ) -> int:
    """Gera as imagens do dia `f` e devolve quantas foram feitas."""
    cfg = cfg or {}
    if f.get("frente"):
        f = {**f, "pilulas": f["pilulas"][: f["frente"]]}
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
        nome = f"{i:02d}-{p['selo'].lower().replace('á', 'a').replace('â', 'a').replace('ú', 'u')}.png"
        pilula(f, p, i, total, cfg).save(pasta / nome)
        nomes.append(nome)
    nome = f"{total:02d}-final.png"
    final(total, cfg).save(pasta / nome)
    nomes.append(nome)
    try:  # imagem da Seleção da manhã para o Status (não entra no carrossel)
        bom_dia(f, cfg).save(raiz / "carrossel" / f"{f['data']}-bom-dia.png", optimize=True)
        bom_dia(f, cfg, noite=True).save(raiz / "carrossel" / f"{f['data']}-boa-noite.png", optimize=True)
    except Exception as e:  # noqa: BLE001
        print(f"aviso: imagem do Bom dia não gerada ({e})")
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
