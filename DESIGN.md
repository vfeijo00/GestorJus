# Design do gestorjus

Referência visual do site público, das telas de acesso e do app. Quando algo novo for desenhado,
comece por aqui. Os valores moram no código em `gestorjus/identidade.py` (cores, fontes, logo),
`.streamlit/config.toml` (tema dos componentes nativos do Streamlit) e na paleta `"gestorjus"` de
`COLOR_PALETTES` em `streamlit_app.py` (variáveis CSS do app).

## Princípios

- **Calma.** Fundos claros e quentes, pouco contraste entre superfícies, nada piscando. O produto
  promete tranquilidade; a interface não pode parecer urgente.
- **Editorial, não "app genérico".** Frases grandes em serifa fina, rótulos em itálico, linhas finas
  separando as partes. Nada de cartões com sombra, ícones em bolhas coloridas ou gradientes.
- **Reto.** Cantos retos (no máximo 2px), botões retangulares, linhas de 1px.
- **Uma cor de ação.** O verde-oliva marca o que é clicável ou importante. O resto é chumbo,
  papel e sálvia.

## Marca

- O nome é sempre **gestorjus**, em minúsculas, inclusive no começo de frase ("O gestorjus
  acompanha…") e em títulos. Nunca "GestorJus" nem "GESTORJUS". Por isso, nenhum texto com o nome
  pode ficar dentro de um elemento com `text-transform: uppercase`.
- **Símbolo:** o desenho da logo (o "3" com o "c" e o ponto), em SVG. Os contornos ficam em
  `assets/gestorjus-intro.js` (constante `D`), que também anima a abertura do site. Para usar o
  símbolo como imagem: `identidade.simbolo_uri(cor)`.
- **Nome ao lado do símbolo:** texto "gestorjus" em Newsreader 400, `letter-spacing: -.025em`, com
  altura de fonte de cerca de 92% da altura do símbolo (na 1ª tela do site).
- **Versões curtas:** só o símbolo (barra do topo do site, ícone da aba) ou o símbolo com "gj"
  (botão fixo do canto do site).
- **Cores da marca:** chumbo `#2F342F` sobre fundos claros; claro `#F2ECE1` sobre o rodapé escuro.
  O símbolo não leva outras cores.
- O monograma das iniciais sem foto (cartão de perfil) é "gj" em Newsreader sobre o verde-oliva.

## Cores

| Nome (`identidade.CORES`) | Valor | Uso |
|---|---|---|
| `chumbo` | `#2F342F` | Logo, textos sobre o sálvia, item selecionado da barra lateral, texto principal do app |
| `papel` | `#F7F2EA` | Fundo das páginas |
| `papel_claro` | `#FCFAF5` | Superfícies sobre o papel: painéis, campos, janelas, cartões do onboarding |
| `tinta` | `#4B4138` | Texto corrido do site |
| `destaque` | `#5E6B43` | Verde-oliva: rótulos, índices, botão principal, foco, barras de progresso |
| `destaque_escuro` | `#46512F` | Destaque com o mouse em cima |
| `destaque_claro` | `#ECEEDF` | Fundo de item selecionado e de avisos de sucesso; anel de foco |
| `linha` | `rgba(75,65,56,.24)` | Linhas finas do site (no app: `--line` `#E4DED3` e `--line-strong` `#D3CCBF`) |
| `salvia` | `#D3D8D1` | Fundo da 1ª tela do site e da barra lateral do app |
| `salvia_escuro` | `#CDD3CB` | Degradê do sálvia |
| `escuro` | `#283026` | Rodapé do site |
| `claro` | `#F2ECE1` | Texto sobre o escuro |
| `atencao` | `#C99A2E` | Vence em breve |
| `alerta` | `#C26B55` | Vencido, erro |

No app, os componentes usam as variáveis CSS da paleta (`--ink`, `--paper`, `--surface`, `--teal`
para o destaque, `--mint` para o destaque claro, `--sidebar-*`). Os nomes `teal` e `mint` vêm da
paleta antiga e foram mantidos para não mexer em todo o CSS. Na paleta `"gestorjus"`, eles valem
o verde-oliva e o oliva claro.

## Tipografia

Duas famílias, as duas do Google Fonts (`identidade.URL_FONTES`):

- **Newsreader** (serifa, eixo óptico): frases grandes, títulos, rótulos em itálico e a palavra
  "gestorjus". Pesos 200 a 500, com itálico.
- **Inter** (sans): texto corrido, botões, menus, campos e tabelas. Pesos 300 a 600.

O itálico da Newsreader é o único recurso de ênfase dentro das frases grandes: nos textos do site,
um trecho entre `*asteriscos*` sai em itálico ("com a *tranquilidade* de quem sabe…"). Negrito
pesado (700+) não se usa.

| Papel | Fonte | Tamanho | Peso / estilo |
|---|---|---|---|
| Frase grande do site | Newsreader | `clamp(32px, 3.7vw, 56px)`, entrelinha 1.08 | 200, itálico 300 na ênfase |
| Título de página do app (`.hero h1`) | Newsreader | `clamp(36px, 4.2vw, 60px)` | 200 |
| Título de seção / painel | Newsreader | 26–48px | 300 |
| Título de janela | Newsreader | 30px | 300 |
| Número de indicador (`.metric-value`) | Newsreader | 36px | 300 |
| Rótulo de seção | Newsreader itálico | 19–20px | 500, cor destaque |
| Rótulo pequeno / cabeçalho de tabela | Inter, caixa alta | 11px, `letter-spacing: .08em` | 400 |
| Botão, menu, aba | Inter, caixa alta | 12–12.5px, `letter-spacing: .07em` | 400 |
| Texto corrido | Inter | 16–18px, entrelinha 1.42 | 300 |
| Texto pequeno, legendas | Inter | 12–15px | 300–400 |

Caixa alta só em rótulos pequenos, botões, menus e abas, e nunca com o nome da marca.

## Espaço e grade

- Largura máxima do site: 1440px, com margem lateral de `3rem` (`1.25rem` no celular).
- Seções do site começam com `clamp(5rem, 14vh, 9rem)` de espaço acima.
- Cabeçalho de seção em grade 1:3: rótulo à esquerda, frase grande à direita.
- Separação por linhas de 1px; sombra só em camadas que flutuam (janelas, menus), e bem suave.

## Componentes

**Botões.** Retângulo, `border-radius: 0`, caixa alta pequena.
- *Principal:* fundo verde-oliva, texto papel. Com o mouse em cima, fundo tinta.
- *Secundário:* contorno verde-oliva de 1px, texto verde-oliva. No site, levam uma seta `›` depois
  do texto.
- *Sobre o escuro:* contorno e texto claros; o principal tem fundo claro e texto escuro.
- *Na barra do topo do site:* "Criar conta" tem contorno chumbo; "Entrar" é cheio, em chumbo
  (verde-oliva com o mouse em cima). No celular, o topo mostra só "Entrar".
- *"Testar grátis"* é a chamada principal fora do topo: aparece na 2ª tela, no plano Teste e no
  rodapé, e abre a criação de conta (o teste de 30 dias).
- *Botão feito de link ou de `<button>`* (`.gj-botao`): mesmo visual, para botões dentro de HTML
  (cartões de plano, inscrição na newsletter). Com `data-acesso="criar"`, ele aperta o botão do topo
  de mesmo papel.

**Links internos.** Texto com sublinhado fino (`text-underline-offset: .22em`); "Conheça →" com a
seta andando 5px quando o mouse passa em cima.

**Cartões em escada** ("Funcionalidades" no site). Em cima, o rótulo e o título bem grande à esquerda
("Quatro rotinas, *uma leitura*.", Newsreader 200 até 96px) e, à direita, um parágrafo curto em Inter.
Embaixo, quatro cartões altos lado a lado, sem desenho, que descem em escada: os pés ficam alinhados e
cada topo fica mais baixo que o anterior (31, 26,5, 22 e 17,5rem de altura). Cada cartão tem:
- fundo papel claro, sem borda, e uma barra de 6px à esquerda, de uma cor por cartão (verde-oliva,
  oliva claro, tinta e areia);
- uma cantoneira fina no canto de cima, à direita;
- o título no alto, em Newsreader 300 grande, e a frase no pé, em Inter 15px.

Ao descer, quando 30% do cartão entra na tela, ele sobe 40px e esmaece, um pouco depois do anterior;
ao subir, quando ele sai por baixo, some, pronto para tocar de novo. Abaixo de 1200px, os cartões
ficam em duas colunas, com a da direita um pouco mais baixa; no celular, numa coluna só. Os textos e
as cores ficam em `RECURSOS` (`gestorjus/paginas/site_publico.py`).

**Sino de avisos** (app). Retângulo de linha fina no alto à direita, com a quantidade de avisos. Aberto, fica
chumbo como o item selecionado do menu, e a lista desce presa a ele. Sem círculo e sem sombra.
Cada aviso é clicável na linha inteira; no pé, "Ver todas" abre a lista completa numa janela.

**Texto no meio da altura.** Em botões, itens e cartões, o conteúdo fica centralizado na vertical. As regras que
garantem isso ficam em "Texto no meio da altura", no CSS de `streamlit_app.py`.

**Tutoriais animados** (aba Ajuda do app). Cada tarefa é uma cena: uma miniatura do app no mesmo traço
fino dos cartões, que se desenha enquanto um cursor clica e preenche. Ao lado, os passos em texto, com o
atual em destaque e uma linha verde-oliva que mostra o tempo. As cenas ficam em `gestorjus/paginas/tutoriais.py` (palco de
640 × 384); o player, em `assets/tutorial.js` e `assets/tutorial.css`. Se um botão ou campo do app mudar de
nome ou de lugar, atualize a cena.

**Formulário de contato** (rodapé do site, ainda sem envio). Campos só com a linha de baixo, rótulo
pequeno em cima (com * nos obrigatórios), em duas colunas; "Plano de interesse" (uma lista de
escolha com setinha clara) e a mensagem ocupam a largura toda. Embaixo ficam "*Campos obrigatórios"
e o botão "Enviar mensagem ›" com contorno claro. Os campos ficam em `RODAPE["campos"]`. O rodapé tem
três colunas (Menu, Contato, Fale conosco). A foto (`assets/contato.jpg`, 4:5, levemente
dessaturada) abre o rodapé, antes do convite final, num bloco próprio: a foto ocupa cerca de 17%
da largura (no mínimo 170px) e, ao lado e centrada na altura dela, vem a frase em Newsreader 300 itálico
(`clamp(20px, 2vw, 29px)`), com o nome e a profissão logo abaixo. Uma linha fina separa esse bloco do
convite. Embaixo ficam as colunas Menu, Contato (e-mail e telefone) e Fale conosco. No celular,
tudo empilha.

**Newsletter na página inicial.** Entre os recursos e os planos, o rótulo *Newsletter* e "Últimas
notícias", e as quatro matérias mais recentes numa grade 2×2 de ponta a ponta da coluna (fendas de 3px).
Cada bloco é só a foto (16:9, com degradê escuro subindo do pé) e, por cima, o título em Newsreader claro
com um traço curto verde-oliva embaixo. Com o mouse, a foto cresce de leve. Embaixo, centrado, "Ver todas
as notícias ›" em caixa alta pequena, que leva à página da newsletter. No celular, uma coluna.

**Newsletter, numa página só** (`?pagina=newsletter`), no formato das páginas de *insights* dos
grandes escritórios. Abre pelo item "Newsletter" do menu do topo, igual aos demais: o painel tem
*Notícias* e *Últimas atualizações*, que levam às seções da página. De cima para baixo:
- a barra das matérias (logo e "‹ Início"), o rótulo *gestorjus* e "Newsletter" em Newsreader 200
  bem grande;
- *Notícias* (título em Newsreader itálico sobre uma linha fina, com a contagem à direita):
  - a busca: campo de texto (ignora acentos e procura no título, lide, fonte, tema e texto), os temas
    (Todos, Tecnologia, Prazos e processos, Gestão pública) como botões em caixa alta, com traço
    verde-oliva no escolhido, e o período num seletor. Com algum filtro, a vitrine e a grade dão lugar a
    uma grade só com o resultado, a contagem ("N notícias encontradas") e "Limpar filtros";
  - a vitrine com as quatro mais recentes, uma por vez, de largura inteira (21:9), só a foto e o título
    por cima, num degradê escuro que sobe do pé. Corre para o lado; embaixo, à esquerda, quatro
    tracinhos, um por notícia, sem número nem título: cada um leva ao seu destaque, e o que está à
    vista fica verde-oliva;
  - as demais em grade de três colunas (duas abaixo de 1200px): foto 3:2 e título. Sem borda.
- *Últimas atualizações*: cada novidade do gestorjus num cartão com o primeiro print e o título. O
  cartão abre a página da novidade (`?novidade=slug`), com o texto, o botão e os prints em largura
  inteira, com legenda;
- a inscrição por e-mail numa faixa escura de ponta a ponta (ainda sem envio).

Nos cartões, só a imagem e o título: o texto fica na página da matéria ou da novidade. No celular, tudo
vira uma coluna, a vitrine fica mais alta, com o degradê mais forte, e os tracinhos continuam iguais. A
página de cada matéria termina com "Mais na newsletter", num carrossel horizontal, e um "Ver todas ›".

**Linha do tempo de um processo** (2ª tela do site). Uma linha fina com seis etapas de exemplo
(Distribuição a Recurso), cada uma com a data em cima, em Inter caixa alta, um losango na linha e o
nome embaixo, em Newsreader. Conforme a página rola, a linha se preenche em verde-oliva da esquerda
para a direita, com o símbolo do gestorjus correndo na ponta. Cada etapa acende quando a linha
passa por ela (losango cheio, data verde) e apaga quando a página sobe. No celular, a linha fica
na vertical, à esquerda. As etapas ficam em `LINHA_DO_TEMPO`.

**Planos de uso.** Três cartões lado a lado: Teste, Individual e Equipe. Cada um tem:
- "para quem" em Newsreader itálico, cor destaque, e o nome em Newsreader 300 grande;
- um subtítulo em caixa alta pequena;
- as vantagens numa lista separada por linhas finas, com um tracinho verde-oliva no lugar do
  marcador;
- uma nota em itálico e o botão no pé.

O Teste tem fundo oliva claro e o botão "Testar grátis"; os outros dizem "Valor sob cotação" e têm
"Fazer cotação", que desce até o formulário com o plano já escolhido. Sem preços até eles existirem.

**Barra do topo do site** (só na 1ª tela). O símbolo à esquerda (volta ao início); à direita, o menu
em caixa alta pequena e os botões de acesso; uma linha fina embaixo. Itens com ▾ abrem, ao passar o
mouse, um painel de ponta a ponta da tela, com o texto recuado em relação à margem da página. À
esquerda fica o título do menu em Newsreader com uma frase. À direita, uma grade de 3 colunas
separadas por linhas verticais finas, com títulos em Newsreader itálico (cor destaque) e uma frase
curta. O painel "Plataformas" só cita as plataformas, sem link e sem situação, numa grade de 4
colunas, e tem um único botão "Ver atualizações ›" no canto, embaixo do texto de abertura.

**Botão fixo do canto (site).** Depois de descer da 1ª tela, aparece no canto superior direito: o
símbolo com "gj" ao lado, sem caixa. Em repouso fica a 50% de opacidade e levemente desfocado; com
o mouse em cima, nítido e opaco. Sobre o rodapé escuro, fica claro.

**Barra lateral do app.** Fundo sálvia, a marca (símbolo + "gestorjus" + "central jurídica" em
itálico) no alto, itens em caixa alta pequena; o item atual tem fundo chumbo e texto claro.

**Painéis, indicadores e formulários do app.** Fundo `papel_claro`, linha fina, cantos de 2px, sem
sombra.

**Campos.** Retos, fundo claro, contorno fino; no foco, contorno verde-oliva e um anel
`destaque_claro`.

**Abas.** Sem fundo; só um traço verde-oliva embaixo da selecionada.

**Avisos.** Atenção em amarelo quente com uma barra à esquerda; informação em sálvia; sucesso em
oliva claro. Cantos de 2px.

## Fundos

- **1ª tela do site:** sálvia (degradê de `#CDD3CB` a `#D8DCD5`), parado, com manchas bem claras e
  suaves em pontos sorteados (`FUNDO["manchas"]` e `FUNDO["semente"]` em `gestorjus/paginas/site_publico.py`) e um
  grão fininho por cima. Não se mexe nem segue o mouse.
- **Paisagem** (`assets/paisagem.png`): foto aérea em duas cores, verde-escuro `#1C231A` e areia
  `#A89C80`, em pontilhado (PNG de 1 bit, cerca de 150 KB). Aparece só em três lugares da página
  inicial:
  - o pé da 1ª tela, de ponta a ponta (31% da altura, entre 150 e 360px; no celular, 24%, entre 120
    e 220px), logo abaixo das boas-vindas. Na abertura ela começa fechada (a tela toda em sálvia) e,
    depois que a logo se forma e vai para a esquerda, se abre de baixo para cima em 1,1s;
  - o fundo dos cartões de "Funcionalidades", de ponta a ponta, com os cartões por cima;
  - o rodapé (com outras fotos, paradas e enquadradas): sob as colunas Menu e Contato, até o pé do
    formulário ao lado, dois quadros. O da esquerda, maior, ocupa a altura toda, com a vista aérea de
    Brasília (`assets/rodape_brasilia.png`); o da direita fica na metade de cima, com a Ponte JK
    centrada (`assets/rodape_ponte.png`), e embaixo dele vem o lugar: "Brasília - DF" em Newsreader
    itálico e "Lago Paranoá e Ponte JK" em Inter pequena. Os textos ficam em `RODAPE["local"]`. No
    celular, os quadros vêm depois do formulário.

  Nas duas faixas, a imagem fica presa à janela, então elas mostram partes da mesma paisagem conforme a
  página rola. Em telas de toque e no celular, ela rola junto com a faixa.
- **Demais telas:** papel liso.
- **Rodapé do site:** escuro, com o convite final, o menu, o contato, a paisagem e o formulário de
  contato.

## Movimento

- **Abertura do site** (a cada carregamento da página). A logo se forma grande no centro, num
  ritmo 1,7× o da animação original (pronta em cerca de 2s). Em 0,8s ela diminui e vai para a
  esquerda. O nome aparece ao lado (0,5s), depois "Bem-vindo ao gestorjus. Conheça →" e, por último,
  a barra do topo (cerca de 3s no total).
- **Linha do tempo:** anda junto com a rolagem, sem tempo próprio. Ela vai de 0 a 100% enquanto
  atravessa a tela (desde que entra por baixo até chegar ao topo, ao longo de 1,1 tela de
  rolagem), e as etapas acendem e apagam em 0,4s.
- **Cartões ao descer:** esmaecem em 0,8s e sobem 40px em 1s (`cubic-bezier(.2,.7,.2,1)`), cada um
  0,12s depois do anterior. Ao subir, somem em 0,45s.
- **Rolagem do site:** a roda do mouse anda até um destino e desacelera ao chegar
  (`_AMORTECIMENTO = .1`). Os links internos deslizam do mesmo jeito.
- **Transições:** 0,2–0,3s para mudanças com o mouse em cima; 0,45–0,6s para coisas que aparecem.
  Curva padrão `cubic-bezier(.2,.7,.2,1)` para entradas.
- Com "reduzir movimento" ligado no sistema, a logo já aparece pronta e nada corre.

## Tom de voz

- Direto, sobre o que o produto faz pelo escritório: "O gestorjus acompanha os processos, as
  publicações e os prazos do escritório…".
- Sem jargão de marketing ("revolucione", "solução completa"), sem exclamações em série, sem emoji.
- Frases grandes podem ser longas e calmas; o texto de apoio é concreto e curto.
- Não prometa o que o produto não faz. Se algo ainda não existe (como os planos), diga isso.

## Implementação

- **`gestorjus/identidade.py`:** cores, fontes, o símbolo como SVG. O site e o app leem daqui.
- **`.streamlit/config.toml`:** tema dos componentes nativos do Streamlit (cor principal, fundos,
  Inter e Newsreader, cantos de 2px).
- **`streamlit_app.py`:** paleta `"gestorjus"` (variáveis CSS) e um bloco "identidade gestorjus" no
  fim do CSS principal, que vale sobre as regras antigas.
- **`gestorjus/paginas/telas_acesso.py`:** estilo da janela de login e do onboarding.
- **`gestorjus/paginas/site_publico.py`:** o site; os textos ficam em constantes no começo do arquivo.
- **Cuidado com o `st.html`.** Ele passa tudo pelo DOMPurify, que descarta um bloco `<style>` ou
  `<script>` inteiro se o texto tiver um "menor que" seguido de letra, "/" ou "!", mesmo dentro de
  um comentário (por exemplo, escrever `<body>` num comentário de CSS apaga o estilo todo). Imagens
  SVG vão como URLs `data:`, e o script da abertura troca esses caracteres por `\x3C`.
- **`st.html` só com `<style>`** não ocupa espaço na página. Blocos de estilo feitos com
  `st.markdown` deixam um espaço vazio; o site os esconde por CSS.
