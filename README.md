# Marco Zero News

Seu site de notícias para compartilhar no WhatsApp. Site, robô das pílulas e
publicação automática.

```
marco-zero/
├── index.html               o site (todas as seções)
├── og-image.png             imagem da prévia do link no WhatsApp e nas redes
├── data/
│   ├── config.json          TUDO o que você precisa preencher fica aqui
│   ├── fechamentos.json     as pílulas publicadas, um bloco por dia
│   └── cultura.json         as dicas da seção Cultura
├── dia/                     uma página por dia (gerada pelo robô)
├── automacao/
│   ├── fechamento.py        o robô: coletar, aprovar, paginas, manha, newsletter
│   └── requirements.txt
└── .github/workflows/
    ├── fechamento.yml       17h: coleta, rascunha e abre o pedido de revisão
    └── publicar.yml         depois do "Merge": publica o dia no site
```

---

## Checklist para o lançamento

### 1. Preencher `data/config.json`

| campo | o que colocar |
|---|---|
| `site_url` | o endereço com o domínio, ex.: `https://seudominio.com.br` |
| `contato_email` | o e-mail de contato |
| `pix.chave` / `pix.nome` / `pix.cidade` | chave Pix, nome e cidade (sem acento) de quem recebe. O site gera sozinho o QR Code e o Pix copia e cola com o valor escolhido. Faça um Pix de teste de R$ 1. |
| `pix.qr_imagem` | opcional: caminho de um QR Code gerado pelo banco, ex.: `data/pix-qrcode.png` |
| `redes.*` | links do canal do WhatsApp, Instagram, X, Bluesky e TikTok. O que ficar vazio aparece como "em breve". |
| `apoio_mensal_url` | link da página de apoio mensal (Apoia.se ou outra), quando tiver |
| `newsletter_buttondown_usuario` | o nome de usuário da sua newsletter no Buttondown (veja abaixo) |
| `contador_goatcounter` | o código da sua conta no GoatCounter (veja abaixo) |
| `adsense.*` | só depois da aprovação do Google (veja abaixo) |

Depois de preencher, rode `python automacao/fechamento.py paginas` para atualizar
as páginas dos dias, o `sitemap.xml`, o `robots.txt` e o `ads.txt`.

### 2. Contas

1. **Domínio** no registro.br.
2. **GitHub**: crie um repositório e suba esta pasta.
3. **Cloudflare Pages** (grátis): *Workers & Pages › Create › Pages › Import an
   existing Git repository*, escolha o repositório. Sem comando de build e com a
   pasta de saída vazia. O site fica em `marcozeronews.pages.dev` e no domínio `marcozeronews.com.br`.
4. **Segredos do robô**: no GitHub, *Settings › Secrets and variables › Actions*,
   crie `ANTHROPIC_API_KEY` e, para o Bluesky, `BLUESKY_HANDLE` e `BLUESKY_SENHA_APP`.
5. **Newsletter**: crie a conta no Buttondown (veja abaixo).

### 3. Conteúdo

- Apague ou mantenha as pílulas de exemplo de dezembro em `data/fechamentos.json`.
- Troque os links "Onde assistir" em `data/cultura.json`.
- Atualize o número da semana e a nota do governo estadual na seção Amapá do `index.html`.

---

## Rotina diária

| horário | quem | o quê |
|---|---|---|
| 17h | robô | coleta Câmara, Senado, votos da bancada do Amapá e notícias; escreve o rascunho; abre um pedido de alteração no GitHub |
| 18h–20h | você | abre o pedido no celular, edita o arquivo do rascunho se quiser, apaga os campos `"revisar"` conferidos e toca em **Merge** |
| na hora | robô | publica o dia, gera a página do dia, o sitemap e a seleção da manhã; o Cloudflare Pages atualiza o site |
| 21h–22h | você | no site: WhatsApp, Status, Instagram, X, Bluesky |
| manhã | você | na página inicial, **Bom dia, grupo! › Mandar no grupo** |
| sexta | você | `python automacao/fechamento.py newsletter` e envio pelo serviço de e-mail |

A seleção da manhã usa as três primeiras pílulas do dia. Para escolher outras,
coloque no rascunho, por exemplo, `"manha": [0, 2, 4]` (as posições começam em 0).

Sem a chave da IA, o robô faz um rascunho simples para você reescrever.

### Rodar o robô no seu computador

```bash
cd automacao
pip install -r requirements.txt
export ANTHROPIC_API_KEY="sua-chave"
python fechamento.py coletar --data 2027-01-05
python fechamento.py aprovar rascunhos/2027-01-05.json
```

---

## Compartilhamento

Cada pílula tem **WhatsApp** (texto completo), **Status** (imagem vertical
1080×1920, também serve para Stories e TikTok; ou 1080×1350 para o feed),
**Instagram** (abre a imagem para compartilhar no app), **X** e **Bluesky**
(post pronto com o título e o link da página do dia) e **Copiar**.

A página de cada dia (`dia/AAAA-MM-DD.html`) é o link que vai nas mensagens e
nos posts. Ela tem a prévia com imagem, que aparece no WhatsApp quando o
`site_url` está preenchido.

## Domínio marcozeronews.com.br

1. Em registro.br, pesquise `marcozeronews.com.br` › **Registrar**. Você entra
   com a sua conta (ou cria uma, com CPF) e paga R$ 40 por ano.
2. No Cloudflare, use *Add a domain* com `marcozeronews.com.br` (plano Free). Ele
   mostra dois servidores de DNS (algo como `xxx.ns.cloudflare.com`). Depois, no
   projeto **marcozeronews** do Pages, abra *Custom domains* e adicione o domínio.
3. No registro.br, em *DNS* do domínio, troque os servidores pelos do Cloudflare.
   A troca leva algumas horas; o cadeado (HTTPS) vem sozinho depois.
4. No `config.json`, coloque `"site_url": "https://marcozeronews.com.br"` e rode
   `python automacao/fechamento.py paginas`.

## Newsletter (Buttondown)

1. Crie a conta em buttondown.com. O plano gratuito vai até 100 inscritos.
2. Escolha o nome de usuário da newsletter (ex.: `marcozeronews`) e coloque em
   `newsletter_buttondown_usuario` no `config.json`.
3. Pronto: os formulários do site passam a inscrever direto no Buttondown,
   que manda o e-mail de confirmação (dupla confirmação, como pede a LGPD).
4. Toda sexta, rode `python automacao/fechamento.py newsletter`, abra o arquivo
   gerado em `automacao/newsletters/`, copie o conteúdo para um e-mail novo no
   Buttondown e envie. Com o `site_url` preenchido, o robô também gera o
   `feed.xml`, que o Buttondown pode usar para montar o e-mail sozinho
   (RSS-to-email), conforme o plano.

## Bluesky automático

1. Crie a conta do Marco Zero News no Bluesky.
2. Em *Configurações › Privacidade e segurança › Senhas de app*, crie uma
   senha de app (não use a senha principal).
3. No GitHub, crie os segredos `BLUESKY_HANDLE` (ex.: `marcozeronews.bsky.social`)
   e `BLUESKY_SENHA_APP` (a senha de app).
4. A cada Merge, o robô posta os três destaques do dia com o link da página do
   dia e o cartão com a imagem. Sem os segredos, ele simplesmente não posta.

## Páginas institucionais

Sobre, Linha editorial, Correções, Privacidade e Contato são páginas próprias. Os textos ficam em `automacao/institucional.py`. Para registrar uma correção, acrescente um item no começo de `data/correcoes.json` (campos `data`, `titulo`, `texto` e, se houver, `link`). As páginas saem com `python3 fechamento.py paginas`.

## Contador de visitas (GoatCounter)

1. Crie uma conta em goatcounter.com e escolha um código, ex.: `marcozero`.
2. Coloque esse código em `contador_goatcounter` no `config.json`.

Ele não usa cookies e conta as visitas de cada seção e de cada página de dia.
O plano gratuito é para uso não comercial. Quando o AdSense estiver ativo, o
site passa a ter fim comercial: aí vale migrar para o plano pago do GoatCounter
ou para outro contador.

## Google AdSense

O site já está preparado, com tudo desligado até você ativar.

1. Com o domínio no ar e algumas semanas de pílulas publicadas, inscreva-se no AdSense.
2. Quando aprovado, crie dois blocos de anúncio (um "entre as pílulas" e um "rodapé").
3. No `config.json`, preencha `adsense.cliente` (o código `ca-pub-…`),
   `bloco_entre_pilulas` e `bloco_rodape`, e mude `ativo` para `true`.
4. Rode `python automacao/fechamento.py paginas` para gerar o `ads.txt` e colocar o
   anúncio nas páginas dos dias.

Com o AdSense ativo, o site mostra na primeira visita um aviso de cookies para a
pessoa escolher entre anúncios personalizados e não personalizados. O texto de
privacidade da seção Sobre já menciona os anúncios e o contador; revise antes de ativar.

## Seção Cultura

Edite `data/cultura.json`. Campos: `tipo` (Música, Filme, Documentário, Vídeo,
Entrevista), `titulo`, `autor`, `texto`, `link`, `link_nome`, `youtube_id`
(opcional, toca o vídeo dentro do site) e `destaque: true` na dica da semana.

## O que ainda falta conferir

- **Senado:** a API de votações não respondeu nos testes feitos daqui. O robô
  segue sem ela se falhar; confira na primeira execução.
- **Diário Oficial e agenda do presidente:** por enquanto chegam pelas notícias
  da Agência Brasil. Para outro feed RSS, acrescente em `FEEDS` no `fechamento.py`.
- **Newsletter:** trocar `{{unsubscribe}}` pela etiqueta de descadastro do serviço escolhido.

## Carrossel do Instagram (automático)

Quando você aprova um dia (Merge), o robô também gera as imagens do carrossel do Instagram
(1080×1350): capa do dia, uma imagem por pílula e o fechamento. Elas ficam em
`carrossel/AAAA-MM-DD/` e num arquivo único `carrossel/AAAA-MM-DD.zip`. No site, o botão
**Imagens p/ Instagram** aparece em cada dia, e a página do dia tem o mesmo link.
Para refazer as imagens de um dia: `python fechamento.py carrossel --data AAAA-MM-DD`.
Edição especial: no rascunho, um campo `"edicao": {"rotulo": "Edição especial", "titulo": "Retrospectiva 2026"}`
troca a data da capa por esse título.

## Aprovação com data marcada

Tudo o que sai no site passa por você: o robô (ou eu) abre um pedido no GitHub e você aprova com **Merge**.
- Rascunho com a data de hoje (ou passada): vai ao ar na hora.
- Rascunho com data futura: fica guardado e sai sozinho às **06h30** (Brasília) do dia dele.
- Depois de publicado, o rascunho vai para `automacao/rascunhos/publicados/`.
- Pílula ou editorial com o campo `"revisar"` não sai: apague o campo quando tiver conferido.

## Editorial e resumo do mês

Todo dia 25, às 17h, o robô abre o pedido **"Resumo do mês"**: as 6 a 8 pílulas mais importantes do mês e
um rascunho de editorial, com data do último dia do mês. O editorial vem marcado com `"revisar"`: reescreva
com a sua voz, coloque sua assinatura em `"assinatura"`, apague o `"revisar"` e aprove. No site, o editorial
aparece na página inicial (até 40 dias) e no topo do dia, com botão para enviar no WhatsApp.
Comando manual: `python fechamento.py resumo-mes --mes AAAA-MM --assinatura "Seu nome"`.

## Trilha (playlist)

Em `data/config.json`, preencha `trilha.spotify` com o link de uma playlist do Spotify
(ou `trilha.youtube` com o link de uma playlist do YouTube). O tocador aparece na página inicial
e em Cultura. Ele só carrega quando o leitor aperta **Tocar aqui**, para o site continuar leve.


## "Bom dia, grupo!" e "Boa noite, grupo!"

O bloco da página inicial troca sozinho: das 18h às 5h (horário de Belém) vira "Boa noite, grupo!". Os textos ficam em `SAUDA` (index.html) e `SAUDACAO` (automacao/carrossel.py). Há também a imagem `carrossel/AAAA-MM-DD-boa-noite.png`.

Todo dia aprovado gera, além do carrossel, a imagem `carrossel/AAAA-MM-DD-bom-dia.png` (1080×1920, para o
Status e os Stories) com **3 notícias** e a caixa **Hoje em Brasília**.

- Os 3 destaques vêm do campo `"manha"` do rascunho (posições das pílulas, começando em 0). Se nenhum for
  do Amapá e o dia tiver pílula do Amapá, a 3ª vaga vai para ela automaticamente.
- "Hoje em Brasília" vem do campo `"agenda"` do rascunho, que o robô tenta preencher com as sessões do
  plenário da Câmara e do Senado do dia seguinte. Dá para editar à mão:
  `"agenda": [{"hora": "9h", "texto": "Câmara: sessão para votar o PL tal"}]`.
  Sem agenda, aparece uma nota (recesso, fim de semana ou dia sem sessão).
- Edição especial (com `"edicao"`) sai de manhã, então a seleção dela é do próprio dia; as pílulas da
  noite viram a seleção do dia seguinte.

## Selo da patinha (boatos)

Quando a notícia desmente um boato, a pílula em `data/fechamentos.json` leva `"boato": true`. O site mostra o selo preto e amarelo "É boato", com a patinha do Tucuju, ao lado do assunto. O título diz a verdade, nunca repete o boato, e a fonte precisa ser oficial ou citar quem desmentiu. Não usar em notícia triste.

## Selo Urgente

A pílula com `"urgente": "2026-12-26T21:30:00-03:00"` (hora da publicação) ganha o selo vermelho "Urgente", com a hora, no site e no texto do WhatsApp. O selo some sozinho 12 horas depois.

## Vídeo do dia

A página inicial mostra o primeiro item de `data/videos.json`. Para trocar, ponha o vídeo
(.mp4) e a capa (.jpg, 540×960) na pasta `video/` e acrescente um item no começo da lista.
O vídeo fica na página inicial no dia da `data` dele e no dia seguinte. Depois, aparece só na aba Vídeos (`#videos`), que mostra a lista inteira.
Para tirar um vídeo do ar de vez, apague o item da lista.
O link `/?v=id-do-video` abre o site com aquele vídeo pronto para tocar.
Cada vídeo da lista ganha a página `v/id-do-video.html`, que é o link dos botões de WhatsApp. A imagem
desse link mostra a capa do vídeo. O robô gera a página sozinho quando `data/videos.json` ou a pasta
`video/` muda (`videos.yml`). À mão: `cd automacao && python fechamento.py paginas`.
Se o vídeo sai da lista, o link dele passa a levar para a página inicial.

---

## Fotos, matérias reproduzidas, coluna, enquete e quiz

- **Foto** (campo `foto` da pílula): `{"arquivo": "fotos/nome.jpg", "alt": "...", "autor": "Nome do fotógrafo", "veiculo": "Agência Brasil", "url": "link original"}`.
  A foto da primeira pílula do dia aparece na página inicial, inteira e com o crédito.
- **Matéria reproduzida** (campo `reproducao`): `{"texto", "autor", "veiculo", "url"}`.
- O robô **não publica** foto ou matéria sem crédito. Fora de Agência Brasil, Agência Senado e Agência Câmara, exige o campo `autorizacao`.
- **Coluna**: rascunho `automacao/rascunhos/coluna-AAAA-MM-DD.json` com `{"tipo": "coluna", "data", "titulo", "resumo", "texto"}`. Sai às 06h30 do dia marcado.
- **Enquete e quiz**: `data/interativo.json`. Troque o `id` a cada semana.
- **Contador** da enquete e das reações: `functions/api/votos.js`, com um banco D1 ligado ao projeto do Cloudflare Pages com o nome `VOTOS`.
