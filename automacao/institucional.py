"""Páginas institucionais (sobre/, contato/, privacidade/, linha-editorial/ e correcoes/).

Os textos ficam aqui. As correções ficam em data/correcoes.json: acrescente um item no começo da lista.
São geradas de novo por `python3 fechamento.py paginas` e a cada publicação.
"""
import datetime as dt
import html
import json
from pathlib import Path

e = html.escape
MENU = [("sobre", "Sobre"), ("linha-editorial", "Linha editorial"), ("correcoes", "Correções"), ("privacidade", "Privacidade"), ("contato", "Contato")]
ATUALIZADA = "29 de dezembro de 2026"
NOMES = {"canal_whatsapp": "Canal no WhatsApp", "instagram": "Instagram", "x": "X", "bluesky": "Bluesky", "tiktok": "TikTok"}

CSS = """<style>.inst{display:flex;gap:8px;flex-wrap:wrap;margin:0 0 26px}.inst a{font-size:14px;font-weight:600;text-decoration:none;color:var(--ink);border:1px solid var(--line);border-radius:999px;padding:9px 15px}.inst a[aria-current]{background:var(--ink);color:var(--bg);border-color:var(--ink)}
.txt h2{margin:32px 0 8px}.txt p{margin:0 0 14px}.txt ul{padding-left:1.15em;margin:0 0 14px}.txt li{margin:0 0 9px}.txt a{color:var(--acc)}.lead{font-size:calc(var(--lfs) + 3px)}
.mail{display:inline-block;font:800 clamp(19px,5vw,28px)/1.25 Arial,sans-serif;overflow-wrap:anywhere}</style>"""


def sobre(cfg):
    return "Sobre o Marco Zero News", "O que é o Marco Zero News, quem faz, como funciona e como se mantém.", """
<p class="lead">O Marco Zero News é um site de notícias curtas sobre o governo federal, o Congresso, a Justiça e o Amapá em Brasília. As notícias já saem prontas para mandar no WhatsApp.</p>
<h2>De onde vem o nome</h2>
<p>O Marco Zero é o monumento de Macapá por onde passa a linha do Equador. Daqui olhamos para Brasília e contamos o que ela decide para o Amapá e para o resto do país.</p>
<h2>O que você encontra aqui</h2>
<ul><li><b>Pílulas do dia:</b> notícias em poucas linhas, cada uma com o link da fonte.</li>
<li><b>Amapá em Brasília:</b> como os deputados do estado votaram e quanto cada um gastou no ano.</li>
<li><b>Vídeos curtos:</b> explicações rápidas, com legenda.</li>
<li><b>Checagem de boatos:</b> o que é fato e o que não é, com a fonte ao lado.</li>
<li><b>Linha do Equador:</b> a coluna de opinião, com estreia em 10 de janeiro de 2027.</li>
<li><b>Cultura:</b> dicas de música, filmes e entrevistas da Amazônia.</li></ul>
<h2>Quem faz</h2>
<p>O editor é <b>Thomaz Tavares</b>, amapaense, formado em Direito e em Gestão Ambiental. Ele trabalha com projetos sociais e ambientais no terceiro setor. É ele quem escolhe os assuntos e aprova o que é publicado.</p>
<h2>Como o site se mantém</h2>
<p>A leitura é gratuita. O site recebe apoio dos leitores por Pix e divulga os e-books do editor, sempre com o aviso "Publicidade". No futuro, também pode exibir anúncios do Google.</p>
<p>Quem apoia ou anuncia não escolhe as notícias.</p>
<p>Quer entender como decidimos o que publicar? Leia a <a href="../linha-editorial/">linha editorial</a>. Para falar com a gente, vá em <a href="../contato/">Contato</a>.</p>"""


def linha(cfg):
    return "Linha editorial", "Como o Marco Zero News escolhe, escreve, confere e corrige as notícias.", """
<p class="lead">Aqui você vê como as notícias são escolhidas, escritas e conferidas.</p>
<h2>Nosso ponto de vista</h2>
<p>Damos destaque às ações do governo federal e ao que o Amapá conquista em Brasília. Temos um olhar favorável a políticas públicas que melhoram a vida das pessoas, e preferimos dizer isso com clareza.</p>
<p>Ter um ponto de vista não muda os fatos. Números, datas e falas precisam ter fonte, também quando a notícia é ruim para o governo.</p>
<h2>Como escolhemos as notícias</h2>
<ul><li>O assunto mexe com a vida das pessoas ou com o Amapá.</li><li>Existe uma fonte que o leitor pode abrir e conferir.</li><li>Dá para explicar em poucas linhas sem distorcer.</li></ul>
<h2>Como conferimos</h2>
<ul><li><b>Toda pílula tem fonte.</b> Damos preferência a documentos oficiais, votações e veículos de imprensa conhecidos.</li>
<li><b>O que não foi confirmado é avisado.</b> Se uma nomeação ainda não foi anunciada, por exemplo, o texto diz isso.</li>
<li><b>"Urgente" é só para notícia que acabou de acontecer.</b> O selo mostra a hora e some depois de 12 horas.</li></ul>
<h2>Uso de inteligência artificial</h2>
<p>Usamos inteligência artificial para pesquisar, escrever os primeiros rascunhos e criar ilustrações. O editor lê e aprova as notícias antes de elas irem ao ar.</p>
<p>As ilustrações trazem a palavra "Ilustração" no crédito, para ninguém confundir com foto.</p>
<h2>Notícia e opinião</h2>
<p>As pílulas são notícia. A coluna Linha do Equador e os editoriais são opinião e aparecem com esse nome e com a assinatura do autor.</p>
<h2>Fotos e textos de outros veículos</h2>
<p>As pílulas são escritas por nós, com o link da matéria original. Só reproduzimos um texto inteiro quando ele é um documento público ou quando o veículo autoriza, sempre com o nome do autor e o link.</p>
<p>As fotos saem com o crédito do fotógrafo e do veículo. Se você é autor de algum conteúdo e quer pedir correção ou retirada, <a href="../contato/">fale com a gente</a>.</p>
<h2>Publicidade</h2>
<p>Todo anúncio aparece com a palavra "Publicidade". Os e-books divulgados aqui são do próprio editor.</p>
<h2>Quando erramos</h2>
<p>Corrigimos o texto e registramos o que mudou na página de <a href="../correcoes/">Correções</a>.</p>"""


def correcoes(cfg, raiz: Path, data_longa):
    itens = json.loads((raiz / "data" / "correcoes.json").read_text(encoding="utf-8"))
    lista = "".join(
        f'<article><div class="src">{e(data_longa(dt.date.fromisoformat(c["data"])).capitalize())}</div><h2 style="margin-top:4px">{e(c["titulo"])}</h2><p>{e(c["texto"])}</p>'
        + (f'<p><a href="../{e(c["link"])}">Ver a notícia corrigida</a></p>' if c.get("link") else "") + "</article>"
        for c in sorted(itens, key=lambda c: c["data"], reverse=True))
    return "Correções", "Os erros que o Marco Zero News já corrigiu, com a data e o que mudou.", f"""
<p class="lead">Quando erramos, corrigimos a notícia e contamos aqui o que mudou.</p>
<p>Encontrou um erro? Escreva para <a href="mailto:{e(cfg["contato_email"])}?subject=Corre%C3%A7%C3%A3o">{e(cfg["contato_email"])}</a> com o link da notícia e, se puder, a fonte certa.</p>
<h2>Correções feitas</h2>{lista}"""


def privacidade(cfg):
    m = e(cfg["contato_email"])
    return "Política de privacidade", "Que dados o Marco Zero News usa, para quê, e como pedir a exclusão.", f"""
<p class="src">Atualizada em {ATUALIZADA}.</p>
<p class="lead">Você pode ler tudo sem fazer cadastro e sem informar o seu nome. Esta página explica quais dados o site usa, para quê, e o que você pode pedir.</p>
<h2>Quem responde pelos dados</h2>
<p>O responsável é Thomaz Tavares, editor do Marco Zero News. Para qualquer pedido sobre os seus dados, escreva para <a href="mailto:{m}?subject=Privacidade">{m}</a>.</p>
<h2>Dados que você informa</h2>
<ul><li><b>Newsletter:</b> pedimos só o seu e-mail, usado apenas para enviar a newsletter. A lista fica no serviço Buttondown. A inscrição é confirmada por e-mail, e todo envio traz um link para sair.</li>
<li><b>Mensagens:</b> quando você escreve para nós, usamos o seu e-mail e o que você contou para responder. Perguntas de leitores só são publicadas com nome se a pessoa concordar.</li></ul>
<h2>Enquetes e reações</h2>
<p>Guardamos só a soma dos votos, sem registrar quem votou. O seu navegador lembra que você já votou.</p>
<h2>Contagem de visitas</h2>
<p>Usamos o GoatCounter para saber quantas pessoas leram cada página, de que país e por qual site chegaram. Ele não usa cookies e não identifica você.</p>
<p>O site fica hospedado na Cloudflare, que processa dados técnicos do acesso, como o endereço IP, para entregar as páginas e protegê-las de ataques.</p>
<h2>O que fica no seu navegador</h2>
<p>O navegador guarda as suas preferências: modo claro ou escuro, modo leitura, tamanho do texto, voto na enquete e escolha sobre anúncios. Para apagar, limpe os dados do site no navegador.</p>
<h2>Cookies e anúncios do Google</h2>
<p>O Marco Zero News pode exibir anúncios do Google AdSense. Quando eles estiverem no ar:</p>
<ul><li>o Google e outras empresas podem usar cookies para mostrar anúncios com base nas suas visitas a este e a outros sites;</li>
<li>um aviso na primeira visita à página inicial pergunta se você aceita anúncios personalizados ou só os não personalizados;</li>
<li>você pode desligar os anúncios personalizados nas <a href="https://adssettings.google.com" rel="noopener">Configurações de anúncios do Google</a>.</li></ul>
<p>Veja também <a href="https://policies.google.com/technologies/partner-sites?hl=pt-BR" rel="noopener">como o Google usa dados de sites parceiros</a>.</p>
<h2>Serviços de outras empresas</h2>
<p>As letras do site vêm do Google Fonts. Alguns vídeos e músicas usam o YouTube e o Spotify. Ao carregar esses recursos ou abrir links para WhatsApp, redes sociais e Hotmart, valem também as regras de privacidade dessas empresas.</p>
<h2>Os seus direitos</h2>
<p>A Lei Geral de Proteção de Dados (LGPD) permite que você peça para ver, corrigir ou apagar os seus dados e que retire a autorização que deu. É só escrever para <a href="mailto:{m}?subject=Privacidade">{m}</a>.</p>
<p>Não vendemos os seus dados.</p>
<h2>Mudanças nesta política</h2>
<p>Se algo mudar, atualizamos esta página e a data que aparece no começo.</p>"""


def contato(cfg):
    m = e(cfg["contato_email"])
    redes = "".join(f'<li><a href="{e(u)}" rel="noopener">{NOMES[k]}</a></li>' for k, u in cfg["redes"].items() if u and k in NOMES)
    return "Contato", "Fale com o Marco Zero News: sugestões de pauta, correções, dúvidas e parcerias.", f"""
<p class="lead">Mande sugestões, correções, dúvidas ou propostas de parceria. O e-mail chega direto ao editor.</p>
<p><a class="mail" href="mailto:{m}">{m}</a></p>
<h2>Sobre o que você quer falar?</h2>
<ul><li><a href="mailto:{m}?subject=Sugest%C3%A3o%20de%20pauta">Sugerir uma notícia</a>: conte o que aconteceu, onde e quando. Se tiver, mande o link ou o documento.</li>
<li><a href="mailto:{m}?subject=Corre%C3%A7%C3%A3o">Pedir uma correção</a>: mande o link da notícia e a informação certa.</li>
<li><a href="mailto:{m}?subject=Direitos%20autorais">Falar de fotos e textos</a>: se você é o autor, diga qual conteúdo quer corrigir ou retirar.</li>
<li><a href="mailto:{m}?subject=Parceria">Propor parceria ou anúncio</a>: conte quem você é e qual é a ideia.</li>
<li><a href="mailto:{m}?subject=Dica%20cultural">Mandar uma dica cultural</a>: música, filme, livro ou evento do Amapá.</li>
<li><a href="mailto:{m}?subject=Privacidade">Tratar dos seus dados</a>: veja antes a <a href="../privacidade/">política de privacidade</a>.</li></ul>
<h2>Nas redes</h2><ul>{redes}</ul>
<h2>Quem responde</h2><p>Thomaz Tavares, editor. O Marco Zero News é feito no Brasil, com foco em Macapá e Brasília.</p>"""


def gerar(cfg, raiz: Path, base: str, moldura, data_longa, v_og: str) -> list[str]:
    urls = []
    paginas = {"sobre": sobre(cfg), "linha-editorial": linha(cfg), "correcoes": correcoes(cfg, raiz, data_longa), "privacidade": privacidade(cfg), "contato": contato(cfg)}
    for pasta, (titulo, resumo, corpo) in paginas.items():
        menu = '<div class="inst" role="navigation" aria-label="Páginas institucionais">' + "".join(
            f'<a href="../{p}/"{" aria-current=page" if p == pasta else ""}>{n}</a>' for p, n in MENU) + "</div>"
        url = f"{base}{pasta}/" if base else ""
        t = titulo if "Marco Zero News" in titulo else f"{titulo} · Marco Zero News"
        (raiz / pasta).mkdir(exist_ok=True)
        (raiz / pasta / "index.html").write_text(
            moldura(t, resumo, url, f"{base}og-image.png{v_og}", f"<h1>{e(titulo)}</h1>{menu}", f'<div class="txt">{corpo}</div>',
                    '<a href="../index.html">Ver as notícias de hoje</a>', cfg, CSS).replace('content="article"', 'content="website"'), encoding="utf-8")
        urls.append(url)
    return urls
