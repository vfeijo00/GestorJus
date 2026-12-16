"""Site público do gestorjus: a página que aparece para quem ainda não entrou na conta.

Estrutura, de cima para baixo (cada parte é uma função, para crescer aos poucos):

    _abertura   1ª tela, do tamanho da janela, sobre um fundo sálvia parado, com manchas bem claras.
                A logo se forma grande no centro (assets/gestorjus-intro.js), diminui e vai para a
                esquerda; aí aparecem o nome ao lado, "Bem-vindo ao gestorjus. Conheça →" embaixo
                e, por último, a barra do topo (_topo). O nome depois vai se digitando sozinho,
                apagando e trocando pelos apelidos de HEROI["nomes"], com uma barrinha de digitação piscando.
    _topo       barra só da 1ª tela: a logo (volta ao início), o menu com painéis (de ponta a ponta
                da tela) e os botões Criar conta e Entrar. Ao descer, ela some e fica só um botão fixo no canto (logo + nome).
    _produto    2ª tela: o que é o gestorjus, botões de acesso e a linha do tempo de um processo,
                que anda com a rolagem                                                 #produto
    _recursos   funcionalidades: 4 cartões numerados, com desenho, espalhados numa tela
                só; ao descer aparecem (esquerda, direita...), ao subir somem       #recursos
    _ultimas    newsletter: as 4 últimas notícias numa grade 2 × 2 (foto e título) e o link para a
                página da newsletter (?pagina=newsletter: _pagina_newsletter, mais abaixo)  #newsletter
    _planos     planos de uso: Teste (30 dias grátis), Individual e Equipe, sem preço #planos
    _rodape     sua foto com a frase ao lado, convite final, menu, contato e um
                formulário (ainda sem envio)                                       #contato

A partir da 2ª tela, a estética é editorial: fundo papel, serifa fina para as frases grandes,
rótulos em itálico, sans leve para o texto corrido, linhas finas separando as partes e botões
retangulares com contorno. A rolagem é a do navegador; os links internos só deslizam suave.

Os textos ficam nas constantes logo abaixo: dá para mudar o conteúdo sem mexer no layout.
Um trecho entre *asteriscos* sai em itálico. Para uma seção nova, crie uma função
`_minha_secao()` e chame-a em `render()`.

O login não mora aqui: os botões só chamam `abrir_acesso("entrar")` ou `abrir_acesso("criar")`,
e a janela de acesso é montada em telas_acesso.py.

Cuidado ao editar o HTML e o CSS deste arquivo: o st.html passa tudo pelo DOMPurify, que descarta
um bloco <style> ou <script> inteiro se o texto dele tiver um "menor que" seguido de letra, "/" ou
"!" (mesmo dentro de comentário). Por isso as imagens SVG vão codificadas em URLs data:.
"""

from __future__ import annotations

import base64
import datetime
import functools
import html
import json
import random
import re
import unicodedata
from pathlib import Path
from typing import Callable

import streamlit as st

from gestorjus import ASSETS, CONTEUDO, RAIZ, identidade
from gestorjus.dados.config import ler_config

# --------------------------------------------------------------------------- conteúdo

HEROI = {
    "boas_vindas": "Bem-vindo ao gestorjus.",
    "conheca": "Conheça",  # o link leva à 2ª tela
    # O nome ao lado da logo se digita sozinho: apaga tudo e escreve o próximo, em ciclo. O
    # primeiro é o que aparece de início (e sem animação) e fica mais tempo.
    "nomes": ("gestorjus", "gestor", "gj", "gjus"),
}

# Tempos da digitação do nome, em milissegundos.
_DIGITACAO = {
    "tecla": (130, 260),    # entre um caractere e outro ao escrever (sorteado nessa faixa)
    "apagar": 40,           # entre um caractere e outro ao apagar (ritmo constante)
    "respiro": 380,         # depois de apagar, antes de começar a escrever
    "parado": 1700,         # tempo que cada nome fica escrito
    "parado_primeiro": 4500,  # tempo que o primeiro nome (gestorjus) fica escrito
}

# Menu da barra do topo: (nome, âncora, painel). O painel abre ao passar o mouse; sem painel, o
# item é só um link. Cada item do painel é (título, texto, âncora).
NAVEGACAO = (
    ("Sobre", "produto", {
        "titulo": "Sobre",
        "texto": "O que é o gestorjus e como ele organiza o dia do escritório.",
        "itens": (
            ("O gestorjus", "Processos, prazos e acessos acompanhados num lugar.", "produto"),
            ("Funcionalidades", "Publicações, prazos, senhas, certificados e avisos.", "recursos"),
        ),
    }),
    # Plataformas e bases de dados: só citadas (nome, descrição), sem link. O painel tem um botão
    # no canto que leva às últimas atualizações do gestorjus, na newsletter.
    ("Plataformas", "recursos", {
        "titulo": "Plataformas",
        "texto": "Os sistemas e as bases de dados que o gestorjus acompanha e vai acompanhar.",
        "colunas": 4,
        "botao": ("Ver atualizações", "?pagina=newsletter#atualizacoes"),
        "itens": (
            ("SEI", "Processos administrativos nos órgãos públicos, pelo acesso externo de cada órgão e pela "
                    "extensão do gestorjus para o Chrome."),
            ("DataJud", "Base nacional do CNJ com as movimentações dos processos judiciais."),
            ("DJEN", "Diário de Justiça Eletrônico Nacional: publicações e intimações dos tribunais."),
            ("PJe, eproc, e-SAJ e Projudi", "Processos judiciais desses sistemas, pelo DataJud e pelo DJEN."),
            ("DJe", "Diários de Justiça Eletrônicos dos tribunais."),
            ("Conecta TCU", "Processos no Tribunal de Contas da União, com o login GOV.br."),
            ("TCEs", "Tribunais de Contas dos Estados."),
            ("DET", "Domicílio Eletrônico Trabalhista: comunicações da Inspeção do Trabalho."),
        ),
    }),
    ("Planos", "planos", {
        "titulo": "Planos",
        "texto": "Comece pelo teste grátis e escolha o plano depois.",
        "itens": (
            ("Teste", "Grátis por 30 dias, com todos os recursos.", "planos"),
            ("Individual", "Para quem advoga sozinho.", "planos"),
            ("Equipe", "Multiusuário, para o escritório todo.", "planos"),
        ),
    }),
    # Newsletter: uma página só, com duas partes; o painel leva a cada uma (?pagina=newsletter#parte).
    ("Newsletter", "?pagina=newsletter", {
        "titulo": "Newsletter",
        "texto": "Notícias de tecnologia, prazos e gestão pública, e o que mudou no gestorjus.",
        "colunas": 2,
        "itens": (
            ("Notícias", "IA, plataformas jurídicas, prazos, processos e gestão pública.", "?pagina=newsletter#noticias"),
            ("Últimas atualizações", "O que há de novo no gestorjus, como a extensão do SEI.",
             "?pagina=newsletter#atualizacoes"),
        ),
    }),
    ("Contato", "contato", None),
)

PRODUTO = {
    "rotulo": "O gestorjus",
    "abertura": (
        "O gestorjus acompanha os processos, as publicações e os prazos do escritório nos tribunais "
        "e sistemas que ele usa, e mostra à equipe, todos os dias, *o que precisa de atenção*."
    ),
    "texto": (
        "Em vez de conferir sistema por sistema, o escritório passa a ter uma visão única de todos os seus "
        "processos, judiciais e administrativos, sempre atualizada. O que mudou aparece primeiro, o histórico "
        "fica guardado e a equipe inteira trabalha a partir da mesma informação: menos tempo procurando, "
        "mais tempo para o trabalho jurídico."
    ),
}

# Linha do tempo de um processo (exemplo), na 2ª tela: anda com a rolagem. (data, etapa)
LINHA_DO_TEMPO = {
    "rotulo": "Do começo ao fim",
    "frase": "Cada movimentação do processo, *no dia em que acontece*.",
    "etapas": (
        ("03 fev", "Distribuição"),
        ("21 fev", "Citação"),
        ("14 mar", "Contestação"),
        ("09 abr", "Audiência"),
        ("02 jun", "Sentença"),
        ("18 jul", "Recurso"),
    ),
}

RECURSOS = {
    "rotulo": "Funcionalidades",
    "titulo": "Quatro rotinas, *uma leitura*.",
    "abertura": (
        "Conferir processos, contar prazos, cuidar de senhas e certificados e avisar clientes: o que "
        "costumava tomar a manhã inteira passa a caber numa única leitura do painel."
    ),
    # (título, frase do pé, cor da barra lateral). Os cartões descem em escada, do mais alto ao mais baixo.
    "itens": (
        ("Processos e publicações",
         "Movimentações e publicações dos tribunais e do SEI, reunidas por processo.", "#5E6B43"),
        ("Prazos e o painel do dia",
         "O que mudou, o que vence e o que pede atenção hoje, igual para a equipe inteira.", "#B9C497"),
        ("Senhas e certificados",
         "Acessos guardados com criptografia e aviso antes de uma senha ou um certificado vencer.", "#4B4138"),
        ("Avisos aos clientes",
         "A cada movimentação, o aviso ao cliente já vem redigido, pronto para revisar e enviar.", "#D3CABB"),
    ),
}

# Newsletter: uma página só (?pagina=newsletter), montada por _pagina_newsletter(), aberta pelo item
# "Newsletter" do menu do topo. Primeiro as últimas notícias: as quatro mais recentes na vitrine (a foto
# inteira com o título por cima) e as demais em grade; depois as novidades do gestorjus; no fim, a
# inscrição por e-mail. Os cartões mostram só a foto e o título; o resto fica na página da matéria. A pauta
# reveza os temas de TEMAS: tecnologia (IA, modelos locais, plataformas jurídicas), prazos e processos,
# e gestão pública.
#
# Matérias: cada uma é um arquivo em conteudo/materias/, chamado AAAA-MM-DD-assunto.md, com um cabeçalho e o
# texto em Markdown (## para intertítulos, **negrito**, listas com -). O cabeçalho:
#   ---
#   titulo: ...            (entre aspas se tiver dois-pontos)
#   resumo: ...            (o lide: aparece no cartão e abaixo do título)
#   tema: tecnologia       (uma das chaves de TEMAS; aparece acima do título)
#   fonte: STF · Informativo 1.237   (quem publicou a notícia original)
#   link: https://...      (a fonte oficial, citada no fim da matéria)
#   legenda: ...           (da foto)
#   credito: ...           (autor e licença da foto)
#   ---
# A foto é o arquivo de mesmo nome com .jpg (use imagens de domínio público/CC0). O cartão leva à
# página da matéria (?materia=assunto), montada por _pagina_materia().
#
# Novidades do gestorjus: na lista "novidades" abaixo, a mais recente primeiro. Na newsletter, cada uma é
# só um cartão (o primeiro print e o título); o texto, o botão e os prints ficam na página dela
# (?novidade=slug), montada por _pagina_novidade(). "botao" é opcional: (texto, nome da configuração com
# o link), e só aparece quando a configuração existe. "prints": (caminho a partir da raiz do projeto, legenda).
TEMAS = {
    "tecnologia": "Tecnologia",
    "processos": "Prazos e processos",
    "gestao-publica": "Gestão pública",
}
NEWSLETTER = {
    "rotulo": "gestorjus",
    "titulo": "Newsletter",
    "noticias": "Notícias",
    "vitrine": 4,  # quantas notícias vão para a vitrine do alto (as demais, na grade de 3 colunas)
    "novidades_titulo": "Últimas atualizações",
    "inscricao": "Receba as matérias *no seu e-mail*.",
    # Na página inicial: as últimas notícias numa grade 2 × 2, com o link para a página da newsletter.
    "inicio_rotulo": "Newsletter",
    "inicio_titulo": "Últimas notícias",
    "inicio_quantas": 4,
    "inicio_link": "Ver todas as notícias",
    "novidades": (
        {
            "slug": "extensao-sei",  # endereço da página: ?novidade=extensao-sei
            "data": "2026-12-10",
            "titulo": "Extensão do SEI para o Chrome",
            "resumo": ("Com um clique, os andamentos de um processo aberto no SEI vão para o painel do escritório. "
                       "A extensão também está no app, em Configurações › Extensão do SEI."),
            "botao": ("Instalar a extensão", "EXTENSAO_SEI_URL"),
            "prints": (
                ("loja_chrome/1-enviar.png", "No processo aberto no SEI, um clique envia os andamentos."),
                ("loja_chrome/2-enviado.png", "Pronto: sem copiar e colar, em até 30 segundos."),
                ("loja_chrome/3-nao-cadastrado.png", "Avisa quando o processo ainda não está no painel."),
                ("loja_chrome/4-conectar.png", "A conexão com o escritório é feita uma vez, com um código curto."),
            ),
        },
    ),
}
_PASTA_MATERIAS = CONTEUDO / "materias"

PLANOS = {
    "rotulo": "Planos de uso",
    "abertura": "Comece testando por *30 dias*. Depois, escolha o plano que cabe no escritório.",
    "itens": (
        {
            "chave": "teste", "para": "Para conhecer", "nome": "Teste", "sub": "Grátis por 30 dias",
            "vantagens": (
                "Todos os recursos liberados desde o primeiro dia",
                "Acompanhamento dos processos e publicações do escritório",
                "Painel do dia com prazos e vencimentos",
                "Sem cartão de crédito para começar",
            ),
            "nota": "Ao fim do teste, escolha um plano.",
            "botao": ("Testar grátis", None),
        },
        {
            "chave": "individual", "para": "Para quem advoga sozinho", "nome": "Individual", "sub": "Um acesso",
            "vantagens": (
                "Monitoramento dos processos e publicações",
                "Alertas de prazos e do vencimento de senhas e certificados",
                "Senhas dos sistemas guardadas com criptografia",
                "Avisos aos clientes já redigidos a cada movimentação",
            ),
            "nota": "Valor sob cotação.",
            "botao": ("Fazer cotação", "Individual"),
        },
        {
            "chave": "equipe", "para": "Para o escritório todo", "nome": "Equipe", "sub": "Multiusuário",
            "vantagens": (
                "Tudo do plano Individual",
                "Vários acessos no mesmo escritório, cada pessoa com o próprio login",
                "Painel e processos compartilhados pela equipe",
                "Convites para os colegas entrarem no escritório",
            ),
            "nota": "Valor sob cotação.",
            "botao": ("Fazer cotação", "Equipe"),
        },
    ),
}

RODAPE = {
    "chamada": "Pronto para *organizar* o escritório?",
    "texto": "Teste grátis por 30 dias e cadastre o escritório em poucos minutos.",
    # Formulário de contato: ainda não envia nada (o botão não faz nada).
    # Bloco no começo do rodapé: a foto (assets/contato.jpg) com a frase ao lado, o nome e a profissão.
    "pessoa": "Vinícius Feijó",
    "profissao": "Engenheiro, desenvolvedor do gestorjus",
    "frase": ("Com o gestorjus, busco garantir a praticidade e produtividade da engenharia "
              "como diferencial estratégico para os escritórios que querem um operacional eficiente."),
    # Coluna "Contato": (texto que aparece, link). O e-mail abre o programa de e-mail; o telefone, a discagem.
    # Embaixo dos dois quadros de fotos do rodapé (assets/rodape_brasilia.png e assets/rodape_ponte.png).
    "local": ("Brasília - DF", "Lago Paranoá e Ponte JK"),
    "contatos": (
        ("viniciusfeijo360@gmail.com", "mailto:viniciusfeijo360@gmail.com"),
        ("(61) 99996-0088", "tel:+5561999960088"),
    ),
    "contato": "Preencha o formulário e entraremos em contato.",
    "campos": (  # (rótulo, nome do campo, tipo, ocupa a linha toda?)
        ("Nome*", "nome", "text", False),
        ("Sobrenome*", "sobrenome", "text", False),
        ("E-mail*", "email", "email", False),
        ("Escritório", "escritorio", "text", False),
        ("Plano de interesse", "plano", "select", True),
        ("Mensagem*", "mensagem", "textarea", True),
    ),
    "planos_opcoes": ("Teste", "Individual", "Equipe"),  # do campo "Plano de interesse"
    # Link externo no fim da coluna "Menu", só quando EXTENSAO_SEI_URL está configurado (a extensão é
    # "não listada" na Chrome Web Store: quem não tem o link não a encontra).
    "extensao": "Extensão do SEI para o Chrome",
    "menu": (
        ("O gestorjus", "produto"),
        ("Funcionalidades", "recursos"),
        ("Newsletter", "?pagina=newsletter"),
        ("Planos de uso", "planos"),
        ("Contato", "contato"),
    ),
    # Linha de baixo do rodapé: (texto, ?pagina=...). Ver PAGINAS_LEGAIS.
    "legais": (
        ("Termos de Uso", "termos"),
        ("Política de Privacidade", "privacidade"),
    ),
}

# Páginas legais (?pagina=termos | privacidade): o texto mora em conteudo/legal/<slug>.md. Estes endereços
# vão na tela de consentimento do Google (Branding), então não mude os slugs sem atualizar lá.
PAGINAS_LEGAIS = {
    "termos": {"titulo": "Termos de Uso", "atualizado": datetime.date(2026, 12, 16)},
    "privacidade": {"titulo": "Política de Privacidade", "atualizado": datetime.date(2026, 12, 16)},
}

# --------------------------------------------------------------------------- aparência

CORES = identidade.CORES  # chumbo, papel, tinta, destaque, linha, escuro, claro... (veja DESIGN.md)

# Fundo da 1ª tela: sálvia claro, parado, com manchas bem claras e suaves espalhadas em pontos
# sorteados (a mesma `semente` dá sempre o mesmo desenho; troque o número para outro arranjo).
FUNDO = {
    "base": "linear-gradient(180deg, #CDD3CB 0%, #D3D8D1 55%, #D8DCD5 100%)",
    "manchas": 9,
    "semente": 4,
}

# Ritmo: quantas vezes mais rápido que o original o desenho da logo roda, e quanto a rolagem
# anda por quadro em direção ao destino (menor = mais amortecida).
_VELOCIDADE = 1.7
_AMORTECIMENTO = .1

_SCRIPT_ABERTURA = identidade.SCRIPT_ABERTURA


# --------------------------------------------------------------------------- utilidades

def _texto(s: str) -> str:
    """Escapa o texto para HTML; trechos entre *asteriscos* viram itálico."""
    return re.sub(r"\*(.+?)\*", r"<em>\1</em>", html.escape(s))


_uri_svg = identidade.uri_svg


@functools.lru_cache(maxsize=1)
def _marca() -> dict:
    """O símbolo como imagem na cor chumbo, mais as medidas que o layout usa. (O nome "gestorjus"
    ao lado é texto, na Newsreader.)"""
    caixa = identidade.caixa_simbolo()
    return {
        "simbolo": identidade.simbolo_uri(CORES["chumbo"]),
        "caixa_simbolo": " ".join(f"{v:.2f}" for v in caixa),
        "simbolo_proporcao": caixa[2] / caixa[3],
    }


# --------------------------------------------------------------------------- fundo da 1ª tela

def _manchas() -> str:
    """Manchas claras e suaves em pontos sorteados, como camadas de degradê radial do CSS."""
    r = random.Random(FUNDO["semente"])
    camadas = []
    for _ in range(FUNDO["manchas"]):
        x, y = r.uniform(4, 96), r.uniform(4, 96)
        larg, alt = r.uniform(16, 38), r.uniform(14, 32)  # raios, em % da tela
        forca = r.uniform(.28, .55)
        camadas.append(f"radial-gradient({larg:.0f}% {alt:.0f}% at {x:.0f}% {y:.0f}%, "
                       f"rgba(255,255,255,{forca:.2f}) 0%, rgba(255,255,255,0) 100%)")
    return ", ".join(camadas)


def _grao() -> str:
    """Textura fininha de papel, repetida por cima do fundo."""
    return _uri_svg(
        '<svg xmlns="http://www.w3.org/2000/svg" width="220" height="220"><filter id="g">'
        '<feTurbulence type="fractalNoise" baseFrequency=".85" numOctaves="2" stitchTiles="stitch"/>'
        '<feColorMatrix type="saturate" values="0"/></filter><rect width="100%" height="100%" filter="url(#g)"/></svg>'
    )


# Usado na 1ª tela e na faixa do rodapé.
_FUNDO_HTML = '<div class="gj-fundo" aria-hidden="true"><div class="gj-grao"></div></div>'


@functools.lru_cache(maxsize=1)
def _estilo_fundo() -> str:
    return f"""
    .gj-fundo {{ position:absolute; inset:0; z-index:0; overflow:hidden; background:{_manchas()}, {FUNDO["base"]}; }}
    .gj-grao {{ position:absolute; inset:0; background-image:url("{_grao()}"); opacity:.09; mix-blend-mode:multiply; }}
    """


# --------------------------------------------------------------------------- estilo

def _estilo() -> None:
    c = CORES
    m = _marca()
    # st.html com só <style> vai para fora do fluxo da página, sem deixar espaço em branco.
    seta = _uri_svg('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 12 8"><path d="M1 1.5l5 5 5-5" fill="none" '
                    f'stroke="{c["claro"]}" stroke-width="1.2"/></svg>')  # setinha do campo de escolha
    seta_tinta = _uri_svg('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 12 8"><path d="M1 1.5l5 5 5-5" '
                          f'fill="none" stroke="{c["tinta"]}" stroke-width="1.2"/></svg>')  # o mesmo, no papel
    st.html(f"""<style>
    @import url('{identidade.URL_FONTES}');

    .stApp:has(.st-key-site_abertura, .st-key-site_materia, .st-key-site_newsletter) {{ background:{c["papel"]}; }}
    .block-container:has(.st-key-site_abertura, .st-key-site_materia, .st-key-site_newsletter) {{
        --gj-chumbo:{c["chumbo"]}; --gj-papel:{c["papel"]}; --gj-tinta:{c["tinta"]}; --gj-destaque:{c["destaque"]};
        --gj-linha:{c["linha"]}; --gj-escuro:{c["escuro"]}; --gj-claro:{c["claro"]}; --gj-margem:3rem;
        --gj-serifa:'Newsreader', Georgia, serif; --gj-sans:'Inter', 'Helvetica Neue', Arial, sans-serif;
        max-width:1440px; padding:0 var(--gj-margem) 0; color:var(--gj-tinta); }}
    /* A rolagem com amortecimento é feita pelo script da 1ª tela; o CSS não pode suavizar por cima. */
    .stMain:has(.st-key-site_abertura) {{ overflow-x:hidden; scroll-behavior:auto; }}
    /* Os blocos de estilo feitos com st.markdown (streamlit_app.py, telas_acesso.py) não têm altura,
       mas cada um soma o espaçamento entre elementos e empurraria a 1ª tela para baixo.
       Escondidos, os estilos continuam valendo. */
    .block-container:has(.st-key-site_abertura, .st-key-site_materia, .st-key-site_newsletter) .stElementContainer:has(> .stMarkdown
        [data-testid="stMarkdownContainer"] > style:only-child) {{ display:none; }}

    /* Partes que vão de ponta a ponta da janela, mesmo dentro da coluna central. */
    .st-key-site_abertura, .st-key-site_rodape {{ box-sizing:border-box; width:100vw !important;
        max-width:none; margin-left:calc(50% - 50vw); }}

    /* ---------- 1ª tela */
    .st-key-site_abertura {{ --gj-faixa:clamp(150px, 31vh, 360px); position:relative; overflow:hidden; min-height:100vh;
        min-height:100svh; padding:0 var(--gj-margem) var(--gj-faixa); gap:0; color:var(--gj-chumbo); }}
    /* O Streamlit posiciona os contêineres dos elementos; soltos, o fundo e os painéis do menu se
       medem pela 1ª tela e pela barra inteiras. */
    .st-key-site_abertura .stElementContainer:has(.gj-heroi),
    .st-key-site_abertura .stElementContainer:has(.gj-heroi) > *,
    .st-key-site_topo .stElementContainer:has(.gj-barra),
    .st-key-site_topo .stElementContainer:has(.gj-barra) > * {{ position:static !important; }}
    .gj-ancora-topo {{ position:absolute; top:0; left:0; }}
    .st-key-site_abertura .stElementContainer:has(.gj-heroi) {{ flex:1; display:flex; align-items:flex-end; }}
    .gj-heroi {{ position:relative; z-index:1; width:100%; padding:2rem 0 clamp(1.8rem, 5vh, 3.2rem);
        --gj-simbolo-alt:clamp(96px, 17vh, 168px); }}
    .gj-heroi-marca {{ display:flex; align-items:center; gap:clamp(1rem, 2vw, 1.8rem); }}

    /* Paisagem (assets/paisagem.png, foto aérea em duas cores): aparece só em duas faixas de ponta a
       ponta, o pé da 1ª tela e o fundo dos cartões de "Funcionalidades". Fica presa à janela
       (background-attachment: fixed), então as duas faixas são janelas para a mesma imagem. */
    .gj-paisagem {{ background:#1C231A url("{_paisagem()}") center / cover no-repeat fixed; }}
    .gj-paisagem-heroi {{ position:absolute; left:0; right:0; bottom:0; height:var(--gj-faixa); z-index:0; }}
    /* Na abertura, a 1ª tela fica inteira em sálvia enquanto a logo se forma e vai para a esquerda; só
       depois (0,8s após gj-movida, o tempo do deslocamento) a faixa se abre de baixo para cima, como uma
       janela. Num novo carregamento do app a classe já está no body e a faixa aparece aberta. */
    .gj-paisagem-heroi {{ clip-path:inset(100% 0 0 0); }}
    body.gj-movida .gj-paisagem-heroi {{ clip-path:inset(0 0 0 0); transition:clip-path 1.1s cubic-bezier(.7,0,.2,1) .8s; }}
    @media (prefers-reduced-motion: reduce) {{ body.gj-movida .gj-paisagem-heroi {{ transition:none; }} }}
    /* telas de toque (o iOS ignora o "fixed") e celular: a imagem rola com a faixa */
    @media (hover:none), (max-width:900px) {{ .gj-paisagem {{ background-attachment:scroll; }} }}
    .gj-heroi-simbolo {{ flex:none; height:var(--gj-simbolo-alt); width:calc(var(--gj-simbolo-alt) * {m["simbolo_proporcao"]:.4f});
        visibility:hidden; transform:var(--gj-ini, none); transform-origin:50% 50%; }}
    .gj-heroi-simbolo svg {{ display:block; width:100%; height:100%; }}
    .gj-heroi-simbolo [id$="-texto"] {{ display:none; }}  /* o nome entra depois, ao lado */
    body.gj-abertura-iniciada .gj-heroi-simbolo {{ visibility:visible; }}
    body.gj-movida .gj-heroi-simbolo {{ transform:none; transition:transform .8s cubic-bezier(.7,0,.2,1); }}
    .gj-heroi-nome {{ font:400 calc(var(--gj-simbolo-alt) * .92)/1 var(--gj-serifa); letter-spacing:-.025em;
        color:var(--gj-chumbo); white-space:nowrap; font-variation-settings:'opsz' 72; opacity:0; transform:translateX(-14px);
        filter:blur(6px); transition:opacity .5s ease, transform .6s cubic-bezier(.2,.7,.2,1), filter .5s ease; }}
    body.gj-nome-visivel .gj-heroi-nome {{ opacity:1; transform:none; filter:none; }}
    /* Barrinha de digitação depois do nome: pisca parada e fica acesa enquanto digita ou apaga. */
    .gj-heroi-cursor {{ display:inline-block; width:.05em; height:.8em; margin-left:.06em; vertical-align:-.06em;
        background:currentColor; animation:gj-piscar 1.06s steps(1) infinite; }}
    .gj-digitando .gj-heroi-cursor {{ animation:none; }}
    @keyframes gj-piscar {{ 50% {{ opacity:0; }} }}
    @media (prefers-reduced-motion: reduce) {{ .gj-heroi-cursor {{ animation:none; }} }}
    .gj-heroi-boasvindas {{ margin:clamp(1.6rem, 4vh, 2.6rem) 0 0; font:300 clamp(22px, 2.3vw, 34px)/1.25 var(--gj-serifa);
        letter-spacing:-.015em; color:var(--gj-chumbo); opacity:0; transform:translateY(10px);
        transition:opacity .5s ease, transform .6s cubic-bezier(.2,.7,.2,1); }}
    body.gj-boasvindas-visivel .gj-heroi-boasvindas {{ opacity:1; transform:none; }}
    .gj-heroi-boasvindas a {{ color:var(--gj-chumbo) !important; font-style:italic; text-decoration:underline !important;
        text-decoration-thickness:1px !important; text-underline-offset:.22em; white-space:nowrap; }}
    .gj-heroi-boasvindas a span {{ display:inline-block; font-style:normal; transition:transform .3s ease; }}
    .gj-heroi-boasvindas a:hover span {{ transform:translateX(5px); }}
    {_estilo_fundo()}

    /* Barra do topo: logo à esquerda, menu e acesso à direita, uma linha fina embaixo. */
    .st-key-site_topo {{ position:relative; z-index:5; padding:1.5rem 0 1.25rem; border-bottom:1px solid rgba(47,52,47,.22);
        opacity:0; visibility:hidden; transition:opacity .45s ease, visibility 0s linear .45s; }}
    body.gj-abertura-pronta .st-key-site_topo {{ opacity:1; visibility:visible; transition:opacity .45s ease; }}
    .gj-barra {{ display:flex; align-items:center; gap:2rem; }}
    .gj-marca {{ display:block; line-height:0; }}
    .gj-marca img {{ height:44px; width:auto; }}
    /* Cada item do menu tem uma área de clique folgada (o espaço entre eles virou preenchimento) e
       fica por cima da "ponte" dos painéis, para um painel aberto não roubar o mouse do vizinho. */
    .gj-nav {{ display:flex; align-items:center; gap:clamp(0rem, 1vw, 1rem); margin-left:auto; }}
    .gj-nav-item > a {{ position:relative; z-index:2; display:block; padding:1rem clamp(.6rem, .7vw, .7rem);
        font:400 12.5px/1 var(--gj-sans); letter-spacing:.07em; text-transform:uppercase;
        color:var(--gj-chumbo) !important; text-decoration:none !important; white-space:nowrap; }}
    .gj-nav-item > a:hover {{ opacity:.65; }}
    .gj-nav-item.tem-painel > a::after {{ content:''; display:inline-block; width:5px; height:5px; margin-left:.55rem;
        border-right:1px solid currentColor; border-bottom:1px solid currentColor; transform:translateY(-3px) rotate(45deg); }}
    /* O painel vai de ponta a ponta da tela (a barra fica dentro da margem) e o texto começa com folga. */
    .gj-painel {{ position:absolute; left:calc(-1 * var(--gj-margem)); right:calc(-1 * var(--gj-margem)); top:100%;
        padding:2.4rem calc(var(--gj-margem) + 2.5rem) 2.6rem; background:rgba(214,219,211,.95);
        backdrop-filter:blur(16px); border-bottom:1px solid rgba(47,52,47,.22); opacity:0; visibility:hidden;
        pointer-events:none;  /* enquanto some, não segura o mouse */
        transform:translateY(-6px); transition:opacity .25s ease, transform .25s ease, visibility 0s linear .25s; }}
    .gj-painel::before {{ content:''; position:absolute; left:0; right:0; bottom:100%; height:2.4rem; }}  /* ponte para o mouse */
    .gj-nav-item:hover .gj-painel, .gj-nav-item:focus-within .gj-painel {{ opacity:1; visibility:visible; transform:none;
        pointer-events:auto; transition:opacity .25s ease, transform .25s ease; }}
    .gj-painel-grade {{ display:grid; grid-template-columns:minmax(15rem, 1.2fr) 3fr; gap:2.5rem; }}
    .gj-painel-itens {{ display:grid; grid-template-columns:repeat(var(--gj-cols, 3), 1fr); row-gap:1.6rem; }}
    .gj-painel-intro {{ display:flex; flex-direction:column; align-items:flex-start; }}
    .gj-painel-intro .gj-botao {{ margin-top:1.6rem; }}
    div.gj-painel-item:hover b {{ text-decoration:none; }}  /* plataformas: só citadas, sem link */
    .gj-painel-intro b {{ display:block; font:300 30px/1.1 var(--gj-serifa); color:var(--gj-chumbo); margin-bottom:.7rem; }}
    .gj-painel-intro span {{ display:block; font:300 15px/1.45 var(--gj-sans); color:var(--gj-chumbo); max-width:22em; }}
    .gj-painel-item {{ border-left:1px solid rgba(47,52,47,.22); padding:0 1.4rem; text-decoration:none !important; }}
    .gj-painel-item b {{ display:block; font:italic 400 23px/1.15 var(--gj-serifa); color:var(--gj-destaque); margin-bottom:.45rem; }}
    .gj-painel-item span {{ display:block; font:300 14px/1.45 var(--gj-sans); color:var(--gj-chumbo); }}
    .gj-painel-item:hover b {{ text-decoration:underline; text-underline-offset:.18em; text-decoration-thickness:1px; }}

    /* Botão fixo (canto superior direito) que aparece depois de descer: o ícone com "gj" ao lado, sem caixa. Em repouso fica
       meio transparente e levemente desfocada; com o mouse em cima, nítida e opaca. Sobre o rodapé
       escuro, logo e nome ficam claros. */
    #gj-voltar {{ position:fixed; top:1.1rem; right:1.4rem; z-index:1000; display:flex; align-items:center; gap:.55rem;
        padding:0; border:0; background:none; text-decoration:none !important; opacity:0; visibility:hidden;
        transform:translateY(-8px); transition:opacity .3s ease, transform .3s ease, visibility 0s linear .3s; }}
    #gj-voltar img, #gj-voltar span {{ opacity:.5; filter:blur(.7px); transition:opacity .2s ease, filter .2s ease, color .2s ease; }}
    #gj-voltar:hover img, #gj-voltar:hover span, #gj-voltar:focus-visible img, #gj-voltar:focus-visible span {{
        opacity:1; filter:none; }}
    #gj-voltar img {{ height:28px; width:auto; }}
    /* O botão fica direto no body da página, fora da coluna onde as variáveis --gj-* valem: cores e fonte por extenso. */
    #gj-voltar span {{ font:400 21px/1 'Newsreader', Georgia, serif; letter-spacing:-.025em; color:{c["chumbo"]}; }}
    #gj-voltar.gj-sobre-escuro img {{ filter:brightness(0) invert(.92) blur(.7px); }}
    #gj-voltar.gj-sobre-escuro:hover img {{ filter:brightness(0) invert(.92); }}
    #gj-voltar.gj-sobre-escuro span {{ color:{c["claro"]}; }}
    body.gj-rolou #gj-voltar {{ opacity:1; visibility:visible; transform:none;
        transition:opacity .3s ease, transform .3s ease; }}
    body:not(:has(.st-key-site_abertura)) #gj-voltar {{ display:none !important; }}

    /* ---------- botões: retângulo com contorno, caixa alta pequena e uma seta */
    [class*="st-key-site_"] .stButton > button {{ border-radius:0 !important; min-height:2.75rem; padding:.55rem 1.15rem;
        background:transparent; border:1px solid var(--gj-destaque); box-shadow:none; transition:background .2s, color .2s; }}
    [class*="st-key-site_"] .stButton > button p {{ font:400 12px/1.4 var(--gj-sans) !important; letter-spacing:.09em;
        text-transform:uppercase; color:var(--gj-destaque) !important; }}
    /* O texto do botão fica numa caixa com a altura de linha do app; sem isso ele assenta abaixo do centro. */
    [class*="st-key-site_"] .stButton > button div:has(> p) {{ display:flex; align-items:center; line-height:1.4 !important; }}
    /* (altura de linha 1.4: com menos, o acento das maiúsculas — GRÁTIS, JÁ — sai cortado) */
    [class*="st-key-site_"] .stButton > button::after {{ content:'›'; font:300 18px/1 var(--gj-sans); margin-left:1.1rem;
        color:var(--gj-destaque); transform:translateY(-1px); }}
    [class*="st-key-site_"] .stButton > button[kind="primary"] {{ background:var(--gj-destaque); }}
    [class*="st-key-site_"] .stButton > button[kind="primary"] p,
    [class*="st-key-site_"] .stButton > button[kind="primary"]::after {{ color:var(--gj-papel) !important; }}
    [class*="st-key-site_"] .stButton > button:hover {{ background:var(--gj-tinta); border-color:var(--gj-tinta); }}
    [class*="st-key-site_"] .stButton > button:hover p,
    [class*="st-key-site_"] .stButton > button:hover::after {{ color:var(--gj-papel) !important; }}
    /* na barra do topo: "Entrar" como item do menu, "Criar conta" com contorno chumbo */
    .st-key-site_topo .stButton > button {{ min-height:2.4rem; border-color:var(--gj-chumbo); }}
    .st-key-site_topo .stButton > button p, .st-key-site_topo .stButton > button::after {{ color:var(--gj-chumbo) !important; }}
    .st-key-site_topo .stButton > button p {{ font-size:12.5px !important; letter-spacing:.07em; }}
    .st-key-site_topo .stButton > button[kind="primary"] {{ background:transparent; border-color:transparent; padding:.55rem .4rem; }}
    .st-key-site_topo .stButton > button[kind="primary"]::after {{ content:none; }}
    .st-key-site_topo .stButton > button[kind="primary"]:hover {{ background:transparent; border-color:transparent; opacity:.65; }}
    .st-key-site_topo .stButton > button[kind="primary"] p,
    .st-key-site_topo .stButton > button[kind="primary"]:hover p {{ color:var(--gj-chumbo) !important; }}
    .st-key-site_topo .stButton > button p {{ margin:0 !important; line-height:1.4 !important; }}
    .st-key-site_topo .stButton > button[kind="secondary"]:hover {{ background:var(--gj-chumbo); border-color:var(--gj-chumbo); }}
    .st-key-site_topo .stButton > button[kind="secondary"]:hover p,
    .st-key-site_topo .stButton > button[kind="secondary"]:hover::after {{ color:#fff !important; }}
    /* "Entrar" é o botão cheio do topo, em chumbo */
    .st-key-site_topo .st-key-site_topo_entrar .stButton > button[kind] {{ background:var(--gj-chumbo);
        border-color:var(--gj-chumbo); padding:.55rem 1.15rem; opacity:1; }}
    .st-key-site_topo .st-key-site_topo_entrar .stButton > button[kind]:hover {{ background:var(--gj-destaque);
        border-color:var(--gj-destaque); opacity:1; }}
    .st-key-site_topo .st-key-site_topo_entrar .stButton > button[kind]::after {{ content:'›'; }}
    .st-key-site_topo .st-key-site_topo_entrar .stButton > button[kind] p,
    .st-key-site_topo .st-key-site_topo_entrar .stButton > button[kind]::after,
    .st-key-site_topo .st-key-site_topo_entrar .stButton > button[kind]:hover p,
    .st-key-site_topo .st-key-site_topo_entrar .stButton > button[kind]:hover::after {{ color:var(--gj-papel) !important; }}
    /* no rodapé escuro */
    .st-key-site_rodape .stButton > button {{ border-color:var(--gj-claro); }}
    .st-key-site_rodape .stButton > button p, .st-key-site_rodape .stButton > button::after {{ color:var(--gj-claro) !important; }}
    .st-key-site_rodape .stButton > button[kind="primary"] {{ background:var(--gj-claro); }}
    .st-key-site_rodape .stButton > button[kind="primary"] p,
    .st-key-site_rodape .stButton > button[kind="primary"]::after {{ color:var(--gj-escuro) !important; }}
    .st-key-site_rodape .stButton > button:hover {{ background:var(--gj-claro); border-color:var(--gj-claro); }}
    .st-key-site_rodape .stButton > button:hover p, .st-key-site_rodape .stButton > button:hover::after {{ color:var(--gj-escuro) !important; }}

    /* ---------- tipografia das telas seguintes */
    .gj-rotulo {{ font:italic 500 20px/1.2 var(--gj-serifa); color:var(--gj-destaque); margin:0 0 1.4rem; }}
    .gj-frase {{ font-family:var(--gj-serifa); font-weight:200; font-size:clamp(32px, 3.7vw, 56px); line-height:1.08;
        letter-spacing:-.012em; color:var(--gj-tinta); margin:0; font-variation-settings:'opsz' 72; }}
    .gj-frase em {{ font-style:italic; font-weight:300; }}
    .gj-corpo {{ font:300 18px/1.42 var(--gj-sans); color:var(--gj-tinta); margin:0; max-width:34em; }}

    /* 2ª tela */
    .st-key-site_produto {{ min-height:100vh; min-height:100svh; padding-top:clamp(5rem, 12vh, 7.5rem); gap:0; }}
    .gj-produto {{ scroll-margin-top:clamp(5rem, 12vh, 7.5rem); }}
    .gj-produto .gj-frase {{ max-width:17.5em; }}
    .st-key-site_produto [data-testid="stHorizontalBlock"] {{ margin-top:clamp(2.5rem, 7vh, 5rem); }}
    .st-key-site_produto_acoes {{ margin-top:2rem; }}
    /* Linha do tempo de um processo: a linha anda com a rolagem (--p, de 0 a 1, posto pelo script),
       o símbolo vai na ponta e cada etapa acende quando a linha passa por ela. Ao subir, ela recua. */
    .gj-tempo {{ margin-top:clamp(3.5rem, 10vh, 6.5rem); padding-bottom:2.6rem; --p:0; }}
    .gj-tempo-cabeca {{ display:flex; align-items:baseline; gap:1.4rem; flex-wrap:wrap; margin-bottom:2.4rem; }}
    .gj-tempo-cabeca .gj-rotulo {{ margin:0; }}
    .gj-tempo-frase {{ margin:0; font:300 clamp(20px, 1.8vw, 26px)/1.25 var(--gj-serifa); color:var(--gj-tinta); }}
    .gj-tempo-frase em {{ font-style:italic; }}
    .gj-tempo-trilho {{ position:relative; height:118px; }}
    .gj-tempo-linha, .gj-tempo-feita {{ position:absolute; left:0; top:50%; height:1px; }}
    .gj-tempo-linha {{ right:0; background:var(--gj-linha); }}
    .gj-tempo-feita {{ width:calc(var(--p) * 100%); height:2px; margin-top:-.5px; background:var(--gj-destaque); }}
    .gj-tempo-marca {{ position:absolute; z-index:2; top:50%; left:calc(var(--p) * 100%); height:30px; width:auto;
        padding:0 6px; background:var(--gj-papel); transform:translate(-50%, -50%); }}
    .gj-etapa {{ position:absolute; top:0; bottom:0; left:calc(var(--pos) * 100%); width:10rem; margin-left:-5rem;
        text-align:center; opacity:.4; transition:opacity .45s ease; }}
    .gj-etapa time {{ position:absolute; top:0; left:0; right:0; font:400 11px/1 var(--gj-sans); letter-spacing:.08em;
        text-transform:uppercase; color:var(--gj-tinta); transition:color .4s ease; }}
    .gj-etapa i {{ position:absolute; top:50%; left:50%; width:10px; height:10px; border:1px solid var(--gj-tinta);
        background:var(--gj-papel); transform:translate(-50%, -50%) rotate(45deg);
        transition:background .4s ease, border-color .4s ease; }}
    .gj-etapa b {{ position:absolute; bottom:0; left:0; right:0; font:300 20px/1.1 var(--gj-serifa); color:var(--gj-tinta); }}
    .gj-etapa.ativa {{ opacity:1; }}
    .gj-etapa.ativa i {{ background:var(--gj-destaque); border-color:var(--gj-destaque); }}
    .gj-etapa.ativa time {{ color:var(--gj-destaque); }}
    .gj-regua {{ border:0; border-top:1px solid var(--gj-linha); margin:0; }}

    /* Seções com rótulo à esquerda e frase à direita */
    .gj-secao {{ padding-top:clamp(5rem, 14vh, 9rem); scroll-margin-top:1rem; }}
    .gj-cabeca {{ display:grid; grid-template-columns:1fr 3fr; gap:2rem; margin-bottom:clamp(3rem, 8vh, 5rem); }}
    .gj-cabeca .gj-frase {{ font-size:clamp(30px, 3.2vw, 48px); max-width:19em; }}

    /* Funcionalidades: o título grande à esquerda e o texto à direita; embaixo, quatro cartões altos,
       lado a lado, que descem em escada (os pés alinhados, os topos cada vez mais baixos). Cada um tem uma
       barra de cor à esquerda, uma cantoneira fina no canto de cima, o título grande no alto e a frase no pé. */
    .gj-secao.gj-rotinas {{ padding-top:clamp(4rem, 9vh, 6rem); }}
    .gj-rotinas-cabeca {{ display:grid; grid-template-columns:minmax(0, 1.55fr) minmax(0, 1fr); gap:2rem 4rem;
        align-items:start; margin-bottom:clamp(3rem, 9vh, 6.5rem); }}
    .gj-rotinas-cabeca .gj-rotulo {{ margin:0 0 .9rem; }}
    .gj-rotinas-cabeca h2 {{ font:200 clamp(48px, 6.4vw, 96px)/.98 var(--gj-serifa) !important; letter-spacing:-.025em;
        color:var(--gj-tinta) !important; margin:0 !important; padding:0 !important; }}
    .gj-rotinas-cabeca h2 em {{ font-style:italic; font-weight:300; }}
    .gj-rotinas-cabeca > p.gj-corpo {{ font-size:clamp(16px, 1.25vw, 18.5px); line-height:1.5; margin:clamp(1.9rem, 4.2vw, 3.6rem) 0 0;
        max-width:30em; }}
    .gj-cartoes {{ position:relative; z-index:0; display:grid; grid-template-columns:repeat(4, minmax(0, 1fr));
        gap:clamp(1rem, 2vw, 1.9rem); align-items:end; padding:clamp(2.5rem, 6vh, 4rem) 0; }}
    .gj-cartoes > .gj-paisagem {{ position:absolute; z-index:-1; top:0; bottom:0; left:calc(50% - 50vw); width:100vw; }}
    .gj-cartao {{ --i:0; position:relative; display:flex; flex-direction:column; justify-content:space-between; gap:2.4rem;
        min-height:var(--alt); padding:clamp(1.6rem, 2.2vw, 2.2rem) clamp(1.3rem, 2vw, 2rem) clamp(1.5rem, 2vw, 2rem) calc(clamp(1.3rem, 2vw, 2rem) + 6px);
        background:{c["papel_claro"]}; box-shadow:inset 6px 0 0 var(--barra); }}
    .gj-cartao::after {{ content:''; position:absolute; top:1.3rem; right:1.3rem; width:14px; height:14px;
        border-top:1px solid var(--gj-linha); border-right:1px solid var(--gj-linha); }}
    .gj-cartao h3 {{ font:300 clamp(30px, 2.7vw, 44px)/1.04 var(--gj-serifa) !important; letter-spacing:-.02em;
        color:var(--gj-tinta) !important; margin:0 !important; padding:0 1.2rem 0 0 !important; }}
    .gj-cartao p {{ font:300 15px/1.45 var(--gj-sans); color:var(--gj-tinta); margin:0; }}
    .gj-cartao:nth-of-type(1) {{ --alt:31rem; }}
    .gj-cartao:nth-of-type(2) {{ --alt:26.5rem; --i:1; }}
    .gj-cartao:nth-of-type(3) {{ --alt:22rem; --i:2; }}
    .gj-cartao:nth-of-type(4) {{ --alt:17.5rem; --i:3; }}
    @media (max-width:1200px) {{
        .gj-cartoes {{ grid-template-columns:repeat(2, minmax(0, 1fr)); align-items:start; }}
        .gj-cartao {{ --alt:19rem !important; }}
        .gj-cartao:nth-of-type(even) {{ margin-top:4rem; }}
        .gj-cartao:nth-of-type(n+3) {{ margin-top:-2rem; }}
        .gj-cartao:nth-of-type(4) {{ margin-top:2rem; }} }}

    /* Ao descer, cada cartão sobe e esmaece, um pouco depois do anterior; ao subir, ele some. Só com o
       script rodando (body.gj-js); sem ele, tudo já aparece. */
    body.gj-js .gj-revelar {{ opacity:0; transform:translateY(40px); transition:opacity .45s ease, transform .45s ease; }}
    body.gj-js .gj-revelar.gj-visivel {{ opacity:1; transform:none;
        transition:opacity .8s ease calc(var(--i, 0) * .12s), transform 1s cubic-bezier(.2,.7,.2,1) calc(var(--i, 0) * .12s); }}
    @media (prefers-reduced-motion: reduce) {{
        body.gj-js .gj-revelar, body.gj-js .gj-revelar * {{ transition:none !important; }} }}

    /* Newsletter: carrossel de notícias que corre na horizontal, com as pontas desfocadas. */
    .gj-carrossel {{ position:relative; width:100vw; margin-left:calc(50% - 50vw); }}
    .gj-carrossel-trilho {{ display:flex; gap:1.4rem; overflow-x:auto; scroll-snap-type:x mandatory;
        --gj-inicio:max(var(--gj-margem), calc((100vw - 1440px) / 2 + var(--gj-margem)));
        padding:.4rem var(--gj-inicio) 1.2rem; scroll-padding:0 var(--gj-inicio); scrollbar-width:none;
        overscroll-behavior-x:contain; scroll-behavior:smooth; }}
    .gj-carrossel-trilho::-webkit-scrollbar {{ display:none; }}
    .gj-carrossel::before, .gj-carrossel::after {{ content:''; position:absolute; top:0; bottom:0; width:9vw; z-index:2;
        pointer-events:none; -webkit-backdrop-filter:blur(5px); backdrop-filter:blur(5px); }}
    .gj-carrossel::before {{ left:0; background:linear-gradient(90deg, var(--gj-papel), rgba(247,242,234,0));
        -webkit-mask-image:linear-gradient(90deg, #000, transparent); mask-image:linear-gradient(90deg, #000, transparent); }}
    .gj-carrossel::after {{ right:0; background:linear-gradient(270deg, var(--gj-papel), rgba(247,242,234,0));
        -webkit-mask-image:linear-gradient(270deg, #000, transparent); mask-image:linear-gradient(270deg, #000, transparent); }}
    .gj-noticia {{ flex:0 0 clamp(300px, 30vw, 440px); scroll-snap-align:start; display:flex; flex-direction:column;
        min-height:360px; box-sizing:border-box; padding:1.8rem 1.9rem 1.6rem; background:{c["papel_claro"]};
        border:1px solid var(--gj-linha); }}
    .gj-noticia-topo {{ display:flex; justify-content:space-between; align-items:center; gap:1rem; margin-bottom:1.8rem;
        font:400 11.5px/1 var(--gj-sans); letter-spacing:.08em; text-transform:uppercase; color:var(--gj-tinta); }}
    .gj-noticia-topo time {{ opacity:.7; white-space:nowrap; }}
    .gj-noticia-selo {{ display:inline-flex; align-items:center; gap:.5rem; font-weight:500; }}
    .gj-noticia h3 {{ font:300 clamp(24px, 2.1vw, 30px)/1.15 var(--gj-serifa) !important; letter-spacing:-.01em;
        color:var(--gj-tinta) !important; margin:0 0 1rem !important; padding:0 !important; }}
    .gj-noticia p {{ font:300 16px/1.5 var(--gj-sans); color:var(--gj-tinta); margin:0 0 1.4rem; }}
    .gj-noticia a {{ margin-top:auto; font:400 11.5px/1 var(--gj-sans); letter-spacing:.09em; text-transform:uppercase;
        color:var(--gj-destaque) !important; text-decoration:none !important; }}
    .gj-noticia a::after {{ content:' ›'; }}
    a.gj-noticia {{ color:var(--gj-tinta) !important; text-decoration:none !important; overflow:hidden;
        transition:border-color .2s ease, box-shadow .2s ease; }}
    a.gj-noticia:hover {{ border-color:var(--gj-tinta); box-shadow:0 10px 30px -18px rgba(47,52,47,.45); }}
    a.gj-noticia:hover h3 {{ text-decoration:underline; text-underline-offset:.15em; text-decoration-thickness:1px; }}
    .gj-noticia-foto {{ display:block; width:calc(100% + 3.8rem); max-width:none; margin:-1.8rem -1.9rem 1.5rem;
        aspect-ratio:16 / 9; object-fit:cover; }}
    .gj-noticia-ler {{ margin-top:auto; font:400 11.5px/1 var(--gj-sans); letter-spacing:.09em; text-transform:uppercase;
        color:var(--gj-destaque); }}
    .gj-noticia-ler::after {{ content:' ›'; }}

    /* Página de matéria: coluna estreita de leitura, foto larga, texto em sans leve. */
    .st-key-site_materia {{ width:100%; max-width:46rem; margin:0 auto; padding-bottom:6rem; gap:0; }}
    .gj-materia-barra {{ display:flex; justify-content:space-between; align-items:center; padding:1.5rem 0 1.25rem;
        border-bottom:1px solid var(--gj-linha); margin-bottom:clamp(2.5rem, 7vh, 4.5rem); }}
    .gj-materia-voltar {{ font:400 12.5px/1 var(--gj-sans); letter-spacing:.07em; text-transform:uppercase; padding:1rem 0;
        color:var(--gj-chumbo) !important; text-decoration:none !important; }}
    .gj-materia-voltar:hover {{ opacity:.65; }}
    .gj-materia-cabeca h1 {{ font:300 clamp(34px, 4.2vw, 54px)/1.08 var(--gj-serifa) !important; letter-spacing:-.015em;
        color:var(--gj-tinta) !important; margin:0 0 1.2rem !important; padding:0 !important; }}
    .gj-materia-resumo {{ font:300 clamp(19px, 1.7vw, 23px)/1.4 var(--gj-serifa); color:var(--gj-tinta); margin:0 0 1.4rem; }}
    .gj-materia-cabeca time {{ font:400 11.5px/1 var(--gj-sans); letter-spacing:.08em; text-transform:uppercase; opacity:.7; }}
    .gj-materia-foto {{ margin:2.4rem 0 2.6rem; }}
    .gj-materia-foto img {{ display:block; width:100%; aspect-ratio:16 / 9; object-fit:cover; }}
    .gj-materia-foto figcaption {{ font:300 13px/1.45 var(--gj-sans); color:var(--gj-tinta); opacity:.7; margin-top:.7rem; }}
    .st-key-site_materia [data-testid="stMarkdownContainer"] p,
    .st-key-site_materia [data-testid="stMarkdownContainer"] li {{ font:300 18px/1.65 var(--gj-sans); color:var(--gj-tinta); }}
    .st-key-site_materia [data-testid="stMarkdownContainer"] p {{ margin:0 0 1.2rem; }}
    .st-key-site_materia [data-testid="stMarkdownContainer"] li {{ margin-bottom:.45rem; }}
    .st-key-site_materia [data-testid="stMarkdownContainer"] strong {{ font-weight:500; }}
    .st-key-site_materia [data-testid="stMarkdownContainer"] h2 {{ font:400 clamp(24px, 2.2vw, 30px)/1.2 var(--gj-serifa) !important;
        color:var(--gj-tinta) !important; margin:2.6rem 0 1rem !important; padding:0 !important; }}
    .st-key-site_materia [data-testid="stHeaderActionElements"] {{ display:none; }}
    .gj-materia-fonte {{ font:300 15px/1.5 var(--gj-sans); color:var(--gj-tinta); margin:2.2rem 0 0; padding-top:1.4rem;
        border-top:1px solid var(--gj-linha); }}
    .gj-materia-fonte a {{ color:var(--gj-destaque) !important; font-weight:500; text-decoration:none !important; }}
    .gj-materia-mais {{ margin-top:clamp(4rem, 10vh, 6rem); }}

    /* Novidade do gestorjus: o mesmo cartão, em verde claro, com o selo do gestorjus no alto. */
    .gj-noticia.gj-novidade {{ background:{c["destaque_claro"]}; border-color:rgba(94,107,67,.3); }}
    .gj-novidade .gj-noticia-selo {{ color:var(--gj-destaque); }}
    .gj-novidade .gj-noticia-selo img {{ height:15px; width:auto; }}
    .gj-carrossel-pe {{ display:flex; justify-content:space-between; align-items:flex-end; gap:1.5rem; flex-wrap:wrap;
        margin-top:1.4rem; }}
    .gj-carrossel-setas {{ display:flex; gap:.5rem; }}
    .gj-carrossel-seta {{ width:44px; height:44px; border:1px solid var(--gj-tinta); border-radius:0; background:transparent;
        color:var(--gj-tinta); font:300 22px/1 var(--gj-sans); cursor:pointer; transition:background .2s ease, color .2s ease; }}
    .gj-carrossel-seta:hover {{ background:var(--gj-tinta); color:var(--gj-papel); }}
    .gj-newsletter-aviso {{ font:300 12.5px/1.4 var(--gj-sans); color:var(--gj-tinta); opacity:.6; margin:1.2rem 0 0; }}
    .gj-inscricao {{ display:flex; align-items:flex-end; gap:1rem; flex-wrap:wrap; }}
    .gj-inscricao label {{ display:flex; flex-direction:column; gap:.25rem; min-width:17rem; margin:0; }}
    .gj-inscricao span {{ font:300 13px/1.2 var(--gj-sans); color:var(--gj-tinta); opacity:.8; }}
    .gj-inscricao input {{ background:transparent; border:0; border-bottom:1px solid rgba(75,65,56,.35); border-radius:0;
        padding:.45rem 0; font:300 15px/1.4 var(--gj-sans); color:var(--gj-tinta); outline:none; box-shadow:none; }}
    .gj-inscricao input:focus {{ border-bottom-color:var(--gj-tinta); }}
    .gj-inscricao .gj-botao {{ background:transparent; cursor:pointer; border-radius:0; }}

    /* Página da newsletter (?pagina=newsletter): uma página só, no formato das páginas de "insights"
       dos grandes escritórios. Primeiro as últimas notícias: a vitrine com as quatro mais recentes (a foto
       inteira, com o título por cima) e um tracinho por notícia embaixo; depois as demais, em grade. Em seguida
       as novidades do gestorjus, também em cartões, e, no fim, a inscrição por e-mail. Em todo cartão,
       só a foto e o título: o resto fica na página da matéria ou da novidade. */
    .st-key-site_newsletter {{ width:100%; padding-bottom:0; gap:0; }}
    .gj-jornal-cabeca {{ margin-bottom:clamp(2.2rem, 6vh, 3.6rem); }}
    .gj-jornal-cabeca .gj-rotulo {{ margin-bottom:.6rem; }}
    .gj-jornal-cabeca h1 {{ font:200 clamp(52px, 7.5vw, 104px)/1 var(--gj-serifa) !important; letter-spacing:-.025em;
        color:var(--gj-tinta) !important; margin:0 !important; padding:0 !important; }}
    .gj-jornal-titulo {{ display:flex; justify-content:space-between; align-items:baseline; gap:1rem; margin:0 0 1.6rem;
        padding-top:1.1rem; border-top:1px solid var(--gj-linha); }}
    .gj-jornal-titulo h2 {{ font:italic 400 clamp(26px, 2.4vw, 34px)/1.1 var(--gj-serifa) !important;
        color:var(--gj-tinta) !important; margin:0 !important; padding:0 !important; }}
    .gj-jornal-titulo span {{ font:400 11.5px/1 var(--gj-sans); letter-spacing:.08em; text-transform:uppercase; opacity:.7; }}
    .gj-meta {{ display:flex; flex-wrap:wrap; gap:.3rem .7rem; margin:0 0 .9rem; font:400 11.5px/1.2 var(--gj-sans);
        letter-spacing:.08em; text-transform:uppercase; color:var(--gj-tinta); }}
    .gj-meta b {{ display:inline-flex; align-items:center; gap:.5rem; font-weight:500; color:var(--gj-destaque); }}
    .gj-meta b img {{ height:15px; width:auto; }}
    .gj-meta time {{ opacity:.7; }}
    /* Página inicial: as últimas notícias numa grade 2 × 2, cada uma só com a foto e o título por cima
       (com um traço curto embaixo), separadas por um fio; o link para a newsletter fica centrado embaixo. */
    .gj-ultimas-cabeca {{ margin:0 0 1.8rem; }}
    .gj-ultimas-cabeca .gj-rotulo {{ margin-bottom:.5rem; }}
    .gj-ultimas-cabeca h2 {{ font:300 clamp(30px, 3vw, 44px)/1.1 var(--gj-serifa) !important; letter-spacing:-.012em;
        color:var(--gj-tinta) !important; margin:0 !important; padding:0 !important; }}
    .gj-ultimas-grade {{ display:grid; grid-template-columns:repeat(2, minmax(0, 1fr)); gap:3px; }}
    a.gj-ultima {{ position:relative; display:flex; align-items:flex-end; aspect-ratio:16 / 9; overflow:hidden;
        background:var(--gj-escuro); color:var(--gj-claro) !important; text-decoration:none !important; }}
    .gj-ultima img {{ position:absolute; inset:0; width:100%; height:100%; object-fit:cover; transition:transform .9s ease; }}
    a.gj-ultima:hover img {{ transform:scale(1.04); }}
    .gj-ultima::after {{ content:''; position:absolute; inset:0; pointer-events:none;
        background:linear-gradient(0deg, rgba(40,48,38,.9) 0%, rgba(40,48,38,.45) 38%, rgba(40,48,38,.05) 70%); }}
    .gj-ultima h3 {{ position:relative; z-index:1; max-width:30em; margin:0 !important;
        padding:0 clamp(1.2rem, 2.4vw, 2rem) clamp(1.3rem, 2.6vw, 2.1rem) !important;
        font:400 clamp(19px, 1.6vw, 24px)/1.2 var(--gj-serifa) !important; color:var(--gj-claro) !important; }}
    .gj-ultima h3::after {{ content:''; display:block; width:28px; height:2px; margin-top:.75rem; background:#B9C497;
        transition:width .3s ease; }}
    a.gj-ultima:hover h3::after {{ width:56px; }}
    .gj-ultimas-pe {{ text-align:center; margin-top:1.8rem; }}
    .gj-ultimas-pe a {{ font:500 12px/1 var(--gj-sans); letter-spacing:.09em; text-transform:uppercase;
        color:var(--gj-destaque) !important; text-decoration:none !important; }}
    .gj-ultimas-pe a::after {{ content:' ›'; font-size:15px; }}
    .gj-ultimas-pe a:hover {{ text-decoration:underline !important; text-underline-offset:4px; }}
    /* busca e filtros das notícias: campo de texto, temas como abas e período; com algum filtro ligado,
       a vitrine e a grade dão lugar à grade de resultados */
    .gj-busca {{ display:grid; grid-template-columns:minmax(14rem, 1.1fr) auto minmax(10rem, .5fr); gap:1.2rem 2.4rem;
        align-items:end; margin:0 0 2.2rem; }}
    .gj-busca label {{ display:flex; flex-direction:column; gap:.35rem; margin:0; }}
    .gj-busca label > span, .gj-busca-temas > span {{ font:400 11px/1 var(--gj-sans); letter-spacing:.08em;
        text-transform:uppercase; color:var(--gj-tinta); opacity:.65; }}
    .gj-busca input, .gj-busca select {{ box-sizing:border-box; width:100%; background:transparent; border:0; border-radius:0;
        border-bottom:1px solid rgba(75,65,56,.35); padding:.5rem 0; font:300 16px/1.4 var(--gj-sans);
        color:var(--gj-tinta); outline:none; box-shadow:none; }}
    .gj-busca input:focus, .gj-busca select:focus {{ border-bottom-color:var(--gj-destaque); }}
    .gj-busca input::placeholder {{ color:var(--gj-tinta); opacity:.45; }}
    .gj-busca select {{ appearance:none; -webkit-appearance:none; cursor:pointer; padding-right:1.4rem;
        background:url("{seta_tinta}") no-repeat right .1rem center / 11px 8px; }}
    .gj-busca-temas {{ display:flex; flex-direction:column; gap:.35rem; }}
    .gj-busca-temas div {{ display:flex; flex-wrap:wrap; gap:.2rem 1.4rem; }}
    .gj-busca-temas button {{ all:unset; cursor:pointer; padding:.55rem 0 .5rem; border-bottom:2px solid transparent;
        font:400 12.5px/1.2 var(--gj-sans); letter-spacing:.06em; text-transform:uppercase; color:var(--gj-tinta);
        opacity:.6; transition:opacity .2s ease, border-color .2s ease; white-space:nowrap; }}
    .gj-busca-temas button:hover {{ opacity:1; }}
    .gj-busca-temas button.ativo {{ opacity:1; font-weight:500; border-bottom-color:var(--gj-destaque); }}
    .gj-busca-resultado[hidden], .gj-jornal-padrao[hidden], .gj-busca-vazio[hidden] {{ display:none !important; }}
    .gj-busca-conta {{ display:flex; justify-content:space-between; align-items:baseline; gap:1rem; margin:0 0 1.6rem;
        font:400 11.5px/1 var(--gj-sans); letter-spacing:.08em; text-transform:uppercase; color:var(--gj-tinta); }}
    .gj-busca-conta button {{ all:unset; cursor:pointer; color:var(--gj-destaque); font-weight:500; }}
    .gj-busca-conta button:hover {{ text-decoration:underline; text-underline-offset:3px; }}
    .gj-busca-resultado .gj-jornal-grade {{ margin-top:0; }}
    .gj-busca-resultado .gj-jornal-cartao[hidden] {{ display:none; }}
    .gj-busca-vazio {{ font:300 clamp(22px, 2vw, 28px)/1.3 var(--gj-serifa); color:var(--gj-tinta); opacity:.8; margin:1rem 0 0; }}
    /* vitrine: um destaque por vez, de largura inteira, que corre para o lado */
    .gj-vitrine-trilho {{ display:flex; overflow-x:auto; scroll-snap-type:x mandatory; scroll-behavior:smooth;
        scrollbar-width:none; overscroll-behavior-x:contain; }}
    .gj-vitrine-trilho::-webkit-scrollbar {{ display:none; }}
    a.gj-slide {{ position:relative; flex:0 0 100%; scroll-snap-align:start; display:flex; align-items:flex-end;
        aspect-ratio:21 / 9; min-height:420px; overflow:hidden; background:var(--gj-escuro);
        color:var(--gj-claro) !important; text-decoration:none !important; }}
    .gj-slide img {{ position:absolute; inset:0; width:100%; height:100%; object-fit:cover; transition:transform .9s ease; }}
    a.gj-slide:hover img {{ transform:scale(1.025); }}
    .gj-slide::after {{ content:''; position:absolute; inset:0; pointer-events:none;
        background:linear-gradient(0deg, rgba(40,48,38,.93) 0%, rgba(40,48,38,.6) 36%, rgba(40,48,38,0) 72%); }}
    .gj-slide-texto {{ position:relative; z-index:1; max-width:50rem; padding:clamp(1.6rem, 4vw, 3.4rem); }}
    .gj-slide .gj-meta, .gj-slide .gj-meta b {{ color:var(--gj-claro); }}
    .gj-slide h2 {{ font:300 clamp(30px, 3.6vw, 54px)/1.06 var(--gj-serifa) !important; letter-spacing:-.015em;
        color:var(--gj-claro) !important; margin:0 0 1rem !important; padding:0 !important; }}
    .gj-slide p:not(.gj-meta) {{ font:300 clamp(16px, 1.3vw, 19px)/1.5 var(--gj-sans); color:var(--gj-claro);
        opacity:.9; margin:0; max-width:40em; }}
    a.gj-slide:hover h2, a.gj-jornal-cartao:hover h3 {{ text-decoration:underline; text-underline-offset:.15em;
        text-decoration-thickness:1px; }}
    /* seletores da vitrine: só um tracinho por notícia, sem número nem título; o da vista fica verde-oliva */
    .gj-vitrine-indice {{ display:flex; gap:.55rem; margin-top:.9rem; }}
    .gj-vitrine-indice button {{ all:unset; box-sizing:border-box; cursor:pointer; width:2.6rem; padding:.6rem 0; }}
    .gj-vitrine-indice button::before {{ content:''; display:block; height:2px; background:rgba(75,65,56,.22);
        transition:background-color .25s ease; }}
    .gj-vitrine-indice button:hover::before {{ background:rgba(75,65,56,.5); }}
    .gj-vitrine-indice button.ativo::before {{ background:var(--gj-destaque); }}
    .gj-vitrine-indice button:focus-visible {{ outline:1px solid var(--gj-destaque); outline-offset:2px; }}
    /* as demais notícias, em grade: foto e lide */
    .gj-jornal-grade {{ display:grid; grid-template-columns:repeat(3, minmax(0, 1fr)); gap:2.8rem 1.8rem;
        margin-top:clamp(3rem, 7vh, 4.5rem); }}
    a.gj-jornal-cartao {{ display:flex; flex-direction:column; color:var(--gj-tinta) !important; text-decoration:none !important; }}
    .gj-jornal-cartao img {{ display:block; width:100%; aspect-ratio:3 / 2; object-fit:cover; margin-bottom:1.1rem;
        transition:opacity .25s ease; }}
    a.gj-jornal-cartao:hover img {{ opacity:.88; }}
    .gj-jornal-cartao h3 {{ font:300 clamp(22px, 1.85vw, 28px)/1.18 var(--gj-serifa) !important; letter-spacing:-.01em;
        color:var(--gj-tinta) !important; margin:0 0 .65rem !important; padding:0 !important; }}
    .gj-jornal-novidades {{ margin-top:clamp(4.5rem, 11vh, 7rem); }}
    .gj-jornal-noticias, .gj-jornal-novidades {{ scroll-margin-top:1.5rem; }}
    .gj-jornal-novidades .gj-jornal-grade {{ margin-top:0; }}
    .gj-jornal-novidades .gj-jornal-cartao img {{ aspect-ratio:16 / 10; border:1px solid var(--gj-linha); }}
    /* página de uma novidade: os prints um embaixo do outro, com legenda */
    .gj-novidade-prints figure {{ margin:0 0 2.4rem; }}
    .gj-novidade-prints img {{ display:block; width:100%; height:auto; border:1px solid var(--gj-linha);
        box-shadow:0 14px 30px -24px rgba(47,52,47,.55); }}
    .gj-novidade-prints figcaption {{ font:300 14px/1.45 var(--gj-sans); color:var(--gj-tinta); opacity:.8; margin-top:.7rem; }}
    .gj-novidade-acao {{ margin:2.2rem 0 0; }}
    .gj-novidade-prints {{ margin-top:2.6rem; }}
    .gj-jornal-faixa {{ margin-top:clamp(4.5rem, 11vh, 7rem); width:100vw; margin-left:calc(50% - 50vw);
        background:var(--gj-escuro); color:var(--gj-claro); }}
    .gj-jornal-faixa-dentro {{ box-sizing:border-box; max-width:1440px; margin:0 auto; display:flex; flex-wrap:wrap;
        justify-content:space-between; align-items:flex-end; gap:2rem; padding:clamp(3rem, 9vh, 5rem) var(--gj-margem); }}
    .gj-jornal-faixa .gj-frase {{ font-size:clamp(28px, 2.8vw, 42px); max-width:15em; color:var(--gj-claro); }}
    .gj-jornal-faixa .gj-inscricao span {{ color:var(--gj-claro); }}
    .gj-jornal-faixa .gj-inscricao input {{ color:var(--gj-claro); border-bottom-color:rgba(242,236,225,.45); }}
    .gj-jornal-faixa .gj-inscricao .gj-botao {{ color:var(--gj-claro) !important; border-color:var(--gj-claro); }}
    .gj-jornal-faixa .gj-inscricao .gj-botao:hover {{ background:var(--gj-claro); color:var(--gj-escuro) !important; }}
    .gj-materia-mais .gj-rotulo a {{ float:right; font:400 11.5px/1.6 var(--gj-sans); font-style:normal; letter-spacing:.08em;
        text-transform:uppercase; color:var(--gj-destaque) !important; text-decoration:none !important; }}

    /* Planos de uso: três cartões lado a lado, sem preço; o Teste vem com fundo oliva claro. */
    .gj-planos {{ display:grid; grid-template-columns:repeat(3, 1fr); gap:1.5rem; }}
    .gj-plano {{ display:flex; flex-direction:column; padding:1.8rem 1.7rem 1.7rem; background:{c["papel_claro"]};
        border:1px solid var(--gj-linha); }}
    .gj-plano-teste {{ background:{c["destaque_claro"]}; border-color:rgba(94,107,67,.35); }}
    .gj-plano-para {{ font:italic 400 17px/1.3 var(--gj-serifa); color:var(--gj-destaque); margin:0 0 .5rem; }}
    .gj-plano-nome {{ font:300 clamp(34px, 3vw, 44px)/1 var(--gj-serifa) !important; letter-spacing:-.015em;
        color:var(--gj-tinta) !important; margin:0 0 .6rem !important; padding:0 !important; }}
    .gj-plano-sub {{ font:400 11.5px/1.3 var(--gj-sans); letter-spacing:.08em; text-transform:uppercase;
        color:var(--gj-tinta); margin:0; }}
    .gj-plano-lista {{ list-style:none; margin:1.5rem 0 1.4rem; padding:0; border-top:1px solid var(--gj-linha); }}
    .gj-plano-lista li {{ position:relative; margin:0; padding:.7rem 0 .7rem 1.4rem; border-bottom:1px solid var(--gj-linha);
        font:300 15px/1.45 var(--gj-sans); color:var(--gj-tinta); }}
    .gj-plano-lista li::before {{ content:''; position:absolute; left:0; top:1.45em; width:.65rem; height:1px;
        background:var(--gj-destaque); }}
    .gj-plano-nota {{ font:italic 400 15px/1.4 var(--gj-serifa); color:var(--gj-tinta); opacity:.75; margin:0 0 1.3rem; }}
    .gj-plano .gj-botao {{ margin-top:auto; align-self:flex-start; }}
    /* Botão feito de link (nos cartões de plano), igual aos botões do site */
    a.gj-botao, button.gj-botao {{ display:inline-flex; align-items:center; min-height:2.75rem; box-sizing:border-box; padding:.55rem 1.15rem;
        border:1px solid var(--gj-destaque); color:var(--gj-destaque) !important; text-decoration:none !important;
        font:400 12px/1 var(--gj-sans); letter-spacing:.09em; text-transform:uppercase;
        transition:background .2s ease, color .2s ease, border-color .2s ease; }}
    a.gj-botao::after, button.gj-botao::after {{ content:'›'; margin-left:1.1rem; font:300 18px/1 var(--gj-sans); }}
    a.gj-botao.principal {{ background:var(--gj-destaque); color:var(--gj-papel) !important; }}
    a.gj-botao:hover, button.gj-botao:hover {{ background:var(--gj-tinta); border-color:var(--gj-tinta); color:var(--gj-papel) !important; }}

    /* ---------- rodapé */
    .st-key-site_rodape {{ margin-top:clamp(6rem, 16vh, 10rem); background:var(--gj-escuro); color:var(--gj-claro);
        padding:clamp(4rem, 11vh, 7rem) var(--gj-margem) 2.2rem; gap:0; }}
    .gj-rodape-frase {{ font-family:var(--gj-serifa); font-weight:200; font-size:clamp(34px, 4.2vw, 64px); line-height:1.05;
        letter-spacing:-.015em; color:var(--gj-claro); margin:0 0 1rem; scroll-margin-top:4rem; }}
    .gj-rodape-frase em {{ font-style:italic; font-weight:300; }}
    .st-key-site_rodape .gj-corpo {{ color:rgba(242,236,225,.75); }}
    .st-key-site_rodape_acoes {{ margin-top:2rem; }}
    .gj-rodape-colunas {{ display:grid; grid-template-columns:1fr 1fr 2fr; gap:2rem; margin-top:clamp(4rem, 10vh, 6rem); }}
    .gj-rodape-colunas > .gj-coluna {{ border-top:1px solid rgba(242,236,225,.22); padding-top:1.4rem; }}
    .gj-rodape-colunas h4 {{ font:italic 500 19px/1.2 var(--gj-serifa) !important; color:var(--gj-claro) !important;
        margin:0 0 1.3rem !important; padding:0 !important; }}
    .gj-rodape-colunas a, .gj-rodape-colunas p {{ display:block; font:300 15px/1.65 var(--gj-sans); color:var(--gj-claro) !important;
        text-decoration:none !important; margin:0; }}
    .gj-rodape-colunas a:hover {{ text-decoration:underline !important; text-underline-offset:3px; }}
    /* A paisagem ocupa o vão sob Menu e Contato, até o pé do formulário, ao lado. */
    .gj-rodape-menu {{ grid-column:1; grid-row:1; }}
    .gj-rodape-contato {{ grid-column:2; grid-row:1; }}
    #contato.gj-coluna {{ grid-column:3; grid-row:1 / span 2; }}
    /* Sob Menu e Contato, até o pé do formulário: dois quadros com fotos paradas, enquadradas. O da
       esquerda, maior, ocupa a altura toda; o da direita, a metade de cima, com o lugar escrito embaixo.
       As fotos ficam soltas (position:absolute) para não esticarem a linha da grade. */
    .gj-rodape-fotos {{ grid-column:1 / 3; grid-row:2; margin-top:1rem; min-height:14rem; display:grid;
        grid-template-columns:minmax(0, 1.87fr) minmax(0, 1fr); grid-template-rows:minmax(0, 1.05fr) minmax(0, 1fr); column-gap:1rem; }}
    .gj-rodape-foto {{ position:relative; overflow:hidden; }}
    .gj-rodape-foto img {{ position:absolute; inset:0; width:100%; height:100%; object-fit:cover; display:block; }}
    .gj-rodape-foto.grande {{ grid-column:1; grid-row:1 / 3; }}
    .gj-rodape-foto.ponte {{ grid-column:2; grid-row:1; }}
    .gj-rodape-colunas p.gj-rodape-local {{ grid-column:2; grid-row:2; padding-top:1rem; }}
    .gj-rodape-local b {{ display:block; font:italic 500 19px/1.2 var(--gj-serifa); color:var(--gj-claro); margin-bottom:.3rem; }}
    .gj-rodape-local span {{ display:block; font:300 13.5px/1.45 var(--gj-sans); color:rgba(242,236,225,.68); }}
    /* No começo do rodapé: a foto grande e, ao lado, a frase em itálico, com o nome e a profissão no pé. */
    .gj-pessoa {{ display:grid; grid-template-columns:minmax(170px, 17%) 1fr; gap:clamp(2rem, 4.5vw, 4.5rem); align-items:center;
        padding-bottom:clamp(3rem, 7vh, 4.5rem); margin-bottom:clamp(3rem, 7vh, 4.5rem);
        border-bottom:1px solid rgba(242,236,225,.22); }}
    .gj-pessoa-foto {{ display:block; width:100%; aspect-ratio:4 / 5; object-fit:cover; object-position:center 25%;
        filter:saturate(.9); }}
    .gj-pessoa-texto {{ display:flex; flex-direction:column; justify-content:center; }}
    .gj-pessoa blockquote {{ margin:0; padding:0; border:0; max-width:26em; font:italic 300 clamp(20px, 2vw, 29px)/1.32 var(--gj-serifa);
        letter-spacing:-.01em; color:var(--gj-claro); }}
    .gj-pessoa-assinatura {{ padding-top:1.4rem; }}
    .gj-pessoa-assinatura b {{ display:block; font:400 23px/1.15 var(--gj-serifa); color:var(--gj-claro); margin:0 0 .35rem; }}
    .gj-pessoa-assinatura span {{ display:block; font:300 15px/1.4 var(--gj-sans); letter-spacing:.02em;
        color:rgba(242,236,225,.68); }}
    /* Formulário de contato (ainda sem envio): campos só com a linha de baixo. */
    .gj-rodape-colunas p.gj-contato-intro {{ margin-bottom:1.2rem; color:rgba(242,236,225,.78) !important; }}
    .gj-contato {{ display:grid; grid-template-columns:1fr 1fr; gap:1.15rem 1.6rem; }}
    .gj-campo {{ display:flex; flex-direction:column; gap:.25rem; margin:0; }}
    .gj-campo.largo {{ grid-column:1 / -1; }}
    .gj-campo span {{ font:300 13px/1.2 var(--gj-sans); color:rgba(242,236,225,.72); }}
    .gj-campo input, .gj-campo textarea {{ background:transparent; border:0; border-bottom:1px solid rgba(242,236,225,.32);
        border-radius:0; padding:.45rem 0; font:300 15px/1.4 var(--gj-sans); color:{c["claro"]}; outline:none;
        box-shadow:none; transition:border-color .2s ease; }}
    .gj-campo textarea {{ min-height:5.5rem; resize:vertical; }}
    .gj-campo select {{ -webkit-appearance:none; appearance:none; background:transparent url("{seta}") no-repeat right .15rem center / 12px 8px;
        border:0; border-bottom:1px solid rgba(242,236,225,.32); border-radius:0; padding:.45rem 1.6rem .45rem 0;
        font:300 15px/1.4 var(--gj-sans); color:{c["claro"]}; outline:none; cursor:pointer; }}
    .gj-campo select:focus {{ border-bottom-color:{c["claro"]}; }}
    .gj-campo select option {{ background:{c["escuro"]}; color:{c["claro"]}; }}
    #contato {{ scroll-margin-top:3rem; }}
    .gj-campo input:focus, .gj-campo textarea:focus {{ border-bottom-color:{c["claro"]}; }}
    .gj-contato-fim {{ grid-column:1 / -1; display:flex; justify-content:space-between; align-items:center; gap:1rem;
        margin-top:.3rem; }}
    .gj-contato-fim small {{ font:300 11px/1.3 var(--gj-sans); letter-spacing:.04em; color:rgba(242,236,225,.6); }}
    .gj-contato-enviar {{ display:inline-flex; align-items:center; background:transparent; border:1px solid {c["claro"]};
        border-radius:0; color:{c["claro"]}; padding:.75rem 1.15rem; font:400 12px/1 var(--gj-sans); letter-spacing:.09em;
        text-transform:uppercase; cursor:pointer; transition:background .2s ease, color .2s ease; }}
    .gj-contato-enviar::after {{ content:'›'; margin-left:1.1rem; font:300 18px/1 var(--gj-sans); }}
    .gj-contato-enviar:hover {{ background:{c["claro"]}; color:{c["escuro"]}; }}
    .gj-legal {{ display:flex; justify-content:space-between; flex-wrap:wrap; gap:.6rem; margin:clamp(3rem, 8vh, 5rem) 0 0;
        font:300 11px/1.4 var(--gj-sans); letter-spacing:.04em; color:rgba(242,236,225,.7); }}
    .gj-legal-links {{ display:flex; gap:1.4rem; }}
    .gj-legal a {{ color:inherit !important; text-decoration:none !important; }}
    .gj-legal a:hover {{ color:var(--gj-claro) !important; text-decoration:underline !important; text-underline-offset:3px; }}

    @media (max-width:1200px) {{ .gj-jornal-grade {{ grid-template-columns:repeat(2, minmax(0, 1fr)); }} }}
    @media (max-width:900px) {{
        .block-container:has(.st-key-site_abertura, .st-key-site_materia, .st-key-site_newsletter) {{ --gj-margem:1.25rem; }}
        .gj-nav {{ display:none; }}
        .gj-barra {{ gap:1rem; }}
        .gj-marca img {{ height:36px; }}
        .gj-heroi {{ --gj-simbolo-alt:clamp(80px, 13vh, 120px); }}
        /* No celular o nome grande não cabe ao lado do símbolo: vai embaixo, do maior tamanho que cabe. */
        .gj-heroi-marca {{ flex-direction:column; align-items:flex-start; gap:.7rem; }}
        .gj-heroi-nome {{ font-size:min(calc(var(--gj-simbolo-alt) * .92), 23vw); }}
        .st-key-site_produto [data-testid="stHorizontalBlock"] {{ margin-top:1rem; gap:0; }}
        .gj-cabeca {{ grid-template-columns:1fr; gap:.8rem; }}
        .st-key-site_topo_criar {{ display:none !important; }}  /* no topo do celular: Entrar e Testar */
        .gj-planos {{ grid-template-columns:1fr; }}
        .gj-noticia {{ flex-basis:82vw; min-height:320px; }}
        a.gj-slide {{ aspect-ratio:auto; min-height:480px; }}
        .gj-slide::after {{ background:linear-gradient(0deg, rgba(40,48,38,.95) 0%, rgba(40,48,38,.75) 55%, rgba(40,48,38,.2) 100%); }}
        .gj-jornal-grade {{ grid-template-columns:1fr; }}
        .gj-busca {{ grid-template-columns:1fr; gap:1.4rem; }}
        .gj-ultimas-grade {{ grid-template-columns:1fr; }}
        .gj-painel-itens {{ --gj-cols:2; }}
        .gj-carrossel::before, .gj-carrossel::after {{ width:6vw; }}
        .gj-tempo-trilho {{ height:auto; display:flex; flex-direction:column; gap:1.3rem; padding-left:2.4rem; }}
        .gj-tempo-linha {{ left:.6rem; right:auto; top:0; bottom:0; width:1px; height:auto; }}
        .gj-tempo-feita {{ left:.6rem; top:0; width:2px; height:calc(var(--p) * 100%); margin:0 0 0 -.5px; }}
        .gj-tempo-marca {{ left:.6rem; top:calc(var(--p) * 100%); height:24px; padding:5px 0; }}
        .gj-etapa {{ position:relative; top:auto; bottom:auto; left:auto; width:auto; margin:0; text-align:left;
            display:flex; align-items:baseline; gap:.9rem; }}
        .gj-etapa time, .gj-etapa b {{ position:static; }}
        .gj-etapa time {{ width:4.2rem; flex:none; }}
        .gj-etapa i {{ left:-1.8rem; top:.55rem; }}
        .st-key-site_abertura {{ --gj-faixa:clamp(120px, 24vh, 220px); }}
        .gj-rotinas-cabeca {{ grid-template-columns:1fr; gap:1.4rem; }}
        .gj-rotinas-cabeca > p.gj-corpo {{ margin:0; }}
        .gj-cartoes {{ grid-template-columns:1fr; gap:1rem; }}
        .gj-cartao, .gj-cartao:nth-of-type(n) {{ --alt:13rem !important; margin-top:0 !important; }}
        body.gj-js .gj-revelar {{ transform:translateY(24px); }}
        body.gj-js .gj-revelar.gj-visivel {{ transform:none; }}
        .gj-contato {{ grid-template-columns:1fr; }}
        .gj-rodape-colunas {{ grid-template-columns:1fr; }}
        .gj-rodape-colunas > * {{ grid-column:1 !important; grid-row:auto !important; }}
        .gj-rodape-fotos {{ min-height:13rem; margin-top:0; }}
        .gj-pessoa {{ grid-template-columns:1fr; gap:1.8rem; }}
        .gj-pessoa-foto {{ max-width:320px; }}
    }}
    </style>""")


# --------------------------------------------------------------------------- 1ª tela

@functools.lru_cache(maxsize=1)
def _abertura_html() -> str:
    """Fundo, logo animada, nome, boas-vindas e o script que conduz a abertura.

    A animação toca a cada carregamento da página. O script vai pondo classes no <body>, que o CSS
    usa para cada etapa: `gj-abertura-iniciada` (a logo começa grande no centro), `gj-movida` (ela
    diminui e vai para a esquerda), `gj-nome-visivel`, `gj-boasvindas-visivel` e, por último,
    `gj-abertura-pronta` (a barra do topo aparece). As classes ficam no <body> enquanto a página
    estiver aberta: se o Streamlit montar o elemento de novo (um clique que reexecuta o app), tudo
    já aparece no lugar final; recarregar a página cria um <body> novo e a animação toca outra vez.

    O mesmo script instala, uma vez por página: a rolagem com amortecimento da roda do mouse e dos
    links internos, os cartões de "Funcionalidades" que aparecem ao descer, e o botão fixo
    de voltar ao início, que aparece depois que a 1ª tela sai de vista.
    """
    m = _marca()
    h = HEROI
    script = f"""
{_SCRIPT_ABERTURA.read_text(encoding="utf-8")}
(function () {{
  var el = document.getElementById('gj-abertura-logo');
  if (!el) return;
  var corpo = document.body;
  var reduzido = !!(window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches);
  var intro = GestorJusIntro.mount(el, {{ color: '{CORES["chumbo"]}' }});
  el.querySelector('svg').setAttribute('viewBox', '{m["caixa_simbolo"]}');

  // O desenho da logo roda no nosso relógio, {_VELOCIDADE}x mais rápido que o original. No tempo do
  // desenho, o símbolo fica pronto em 3,4 s (depois disso o original só fazia o nome aparecer).
  var VEL = {_VELOCIDADE}, PRONTA = 3.4;
  var primeira = !window.__gjAberturaVista;
  window.__gjAberturaVista = true;
  setTimeout(function () {{
    if (!primeira || reduzido) {{ intro.seek(intro.duration); return; }}
    intro.seek(0);  // para o relógio da própria animação, que o mount() acabou de agendar
    var t0 = null;
    var quadro = function (ts) {{
      if (t0 === null) t0 = ts;
      var t = (ts - t0) / 1000 * VEL;
      if (t >= PRONTA) {{ intro.seek(intro.duration); return; }}
      intro.seek(t);
      requestAnimationFrame(quadro);
    }};
    requestAnimationFrame(quadro);
  }}, 0);

  if (primeira) {{
    // A logo nasce grande, no centro da 1ª tela: um deslocamento e uma escala sobre o lugar final.
    var posicionar = function () {{
      if (corpo.classList.contains('gj-movida')) return;
      var tela = el.closest('.st-key-site_abertura');
      if (!tela) return;
      el.style.setProperty('--gj-ini', 'none');
      var r = el.getBoundingClientRect(), s = tela.getBoundingClientRect();
      var k = Math.min(s.height * .42, 380) / r.height;
      var dx = s.left + s.width / 2 - (r.left + r.width / 2);
      var dy = s.top + s.height / 2 - (r.top + r.height / 2);
      el.style.setProperty('--gj-ini', 'translate(' + dx + 'px, ' + dy + 'px) scale(' + k + ')');
    }};
    if (!reduzido) {{ posicionar(); window.addEventListener('resize', posicionar); }}
    corpo.classList.add('gj-abertura-iniciada');
    var fim = PRONTA / VEL * 1000;
    [[fim, 'gj-movida'], [fim + 450, 'gj-nome-visivel'], [fim + 650, 'gj-boasvindas-visivel'],
     [fim + 900, 'gj-abertura-pronta']].forEach(function (e) {{
      setTimeout(function () {{ corpo.classList.add(e[1]); }}, reduzido ? 0 : e[0]);
    }});
  }}

  // ----- o nome ao lado da logo se digita sozinho, em ciclo: apaga o nome escrito inteiro, num
  // ritmo rápido e constante, e escreve o próximo, mais devagar. Começa depois que o nome aparece;
  // para sozinho se o Streamlit trocar o elemento (o script da montagem nova assume).
  var txt = el.parentNode.querySelector('.gj-heroi-texto');
  if (txt && !reduzido && !txt.__gjDigita) {{
    txt.__gjDigita = true;
    var caixaNome = txt.parentNode, NOMES = {json.dumps(list(h["nomes"]))}, T = {json.dumps(_DIGITACAO)}, n = 0;
    var sorteio = function (faixa) {{ return faixa[0] + Math.random() * (faixa[1] - faixa[0]); }};
    var depois = function (ms, f) {{ setTimeout(function () {{ if (document.body.contains(txt)) f(); }}, ms); }};
    var apagar = function (pronto) {{
      var t = txt.textContent;
      if (!t) {{ depois(T.respiro, pronto); return; }}
      txt.textContent = t.slice(0, -1);
      depois(T.apagar, function () {{ apagar(pronto); }});
    }};
    var escrever = function (alvo, pronto) {{
      var t = txt.textContent;
      if (t === alvo) {{ caixaNome.classList.remove('gj-digitando'); pronto(); return; }}
      txt.textContent = alvo.slice(0, t.length + 1);
      depois(sorteio(T.tecla), function () {{ escrever(alvo, pronto); }});
    }};
    var proximo = function () {{
      depois(n === 0 ? T.parado_primeiro : T.parado, function () {{
        n = (n + 1) % NOMES.length;
        caixaNome.classList.add('gj-digitando');
        apagar(function () {{ escrever(NOMES[n], proximo); }});
      }});
    }};
    depois(primeira ? PRONTA / VEL * 1000 + 450 : 0, proximo);
  }}

  // =============== instalado uma vez por página ===============
  if (window.__gjInstalado) return;
  window.__gjInstalado = true;
  var principal = function () {{ return document.querySelector('.stMain'); }};
  var temSite = function () {{ return !!document.querySelector('.st-key-site_abertura'); }};

  // ----- rolagem com amortecimento: a roda do mouse define um destino e a página chega nele
  // desacelerando. Teclado, barra de rolagem e toque continuam como o navegador faz.
  var alvo = 0, atual = 0, rolando = false, ultimo = 0;
  var passo = function (agora) {{
    var mn = principal();
    if (!mn || !temSite()) {{ rolando = false; return; }}
    var dt = Math.min(64, agora - ultimo);
    ultimo = agora;
    atual += (alvo - atual) * (1 - Math.pow(1 - {_AMORTECIMENTO}, dt / 16.7));
    if (Math.abs(alvo - atual) < .5) {{ atual = alvo; rolando = false; }}
    mn.scrollTop = atual;
    if (rolando) requestAnimationFrame(passo);
  }};
  var irPara = function (y) {{
    var mn = principal();
    if (!mn) return;
    alvo = Math.max(0, Math.min(mn.scrollHeight - mn.clientHeight, y));
    if (!rolando) {{ atual = mn.scrollTop; rolando = true; ultimo = performance.now(); requestAnimationFrame(passo); }}
  }};
  document.addEventListener('wheel', function (ev) {{
    var mn = principal();
    if (!mn || !temSite() || ev.ctrlKey || !mn.contains(ev.target)) return;
    if (Math.abs(ev.deltaX) > Math.abs(ev.deltaY)) return;  // gesto de lado (carrossel): deixa o navegador
    if (ev.target.closest && ev.target.closest('[role="dialog"]')) return;
    var d = ev.deltaY * (ev.deltaMode === 1 ? 16 : ev.deltaMode === 2 ? mn.clientHeight : 1);
    if (!d) return;
    ev.preventDefault();
    irPara((rolando ? alvo : mn.scrollTop) + d);
  }}, {{ passive: false }});
  document.addEventListener('click', function (ev) {{
    // Setas do carrossel: andam um cartão para o lado.
    var seta = ev.target.closest ? ev.target.closest('.gj-carrossel-seta') : null;
    if (seta) {{
      var bloco = seta.closest('[data-carrossel]');
      var trilho = bloco ? bloco.querySelector('.gj-carrossel-trilho') : null;
      if (trilho) {{
        var cartao = trilho.firstElementChild;
        var passo = cartao ? cartao.getBoundingClientRect().width + 20 : 320;
        var sinal = seta.classList.contains('ant') ? -1 : 1;
        trilho.scrollBy({{ left: sinal * passo, behavior: 'smooth' }});
      }}
      return;
    }}
    // "Testar grátis" dos cartões de plano: aperta o botão de mesmo papel que fica no topo.
    var acesso = ev.target.closest ? ev.target.closest('[data-acesso]') : null;
    if (acesso) {{
      var botao = document.querySelector('.st-key-site_topo_' + acesso.getAttribute('data-acesso') + ' button');
      if (botao) {{ ev.preventDefault(); botao.click(); return; }}
    }}
    var a = ev.target.closest ? ev.target.closest('a[href^="#"]') : null;
    var mn = principal();
    if (!a || !mn || !temSite()) return;
    var id = a.getAttribute('href').slice(1);
    var destino = id === 'topo' ? null : document.getElementById(id);
    if (id !== 'topo' && !destino) return;
    ev.preventDefault();
    var y = 0;
    if (destino) {{
      y = destino.getBoundingClientRect().top - mn.getBoundingClientRect().top + mn.scrollTop
        - (parseFloat(getComputedStyle(destino).scrollMarginTop) || 0);
    }}
    var plano = a.getAttribute('data-plano');  // "Fazer cotação": já escolhe o plano no formulário
    if (plano) {{
      var campo = document.querySelector('select[name="plano"]');
      if (campo) campo.value = plano;
    }}
    irPara(y);
    if (document.activeElement && document.activeElement.blur) document.activeElement.blur();  // fecha o painel
  }});

  // ----- cartões de "Funcionalidades": aparecem ao descer (quando 30% de cada um entra na tela) e
  // somem ao subir (quando ele sai por baixo).
  corpo.classList.add('gj-js');
  var vigia = ('IntersectionObserver' in window && !reduzido) ? new IntersectionObserver(function (es) {{
    es.forEach(function (e) {{
      if (e.intersectionRatio >= .3) e.target.classList.add('gj-visivel');
      else if (!e.isIntersecting && e.boundingClientRect.top > 0) e.target.classList.remove('gj-visivel');
    }});
  }}, {{ threshold: [0, .3] }}) : null;
  var procurarCartoes = function () {{
    document.querySelectorAll('.gj-revelar:not(.gj-vigiado)').forEach(function (c) {{
      c.classList.add('gj-vigiado');
      if (vigia) vigia.observe(c); else c.classList.add('gj-visivel');
    }});
  }};
  // ----- linha do tempo da 2ª tela: --p vai de 0 a 1 ao longo de 1,1 tela de rolagem, desde que ela
  // entra por baixo até chegar ao topo (devagar: duas rolagens para cada passo); cada etapa acende
  // quando a linha passa por ela.
  var atualizarTempo = function () {{
    var alt = window.innerHeight;
    document.querySelectorAll('.gj-tempo').forEach(function (t) {{
      var p = reduzido ? 1 : Math.max(0, Math.min(1, (alt - t.getBoundingClientRect().top) / (alt * 1.1)));
      t.style.setProperty('--p', p.toFixed(4));
      t.querySelectorAll('.gj-etapa').forEach(function (e) {{
        e.classList.toggle('ativa', p >= parseFloat(e.getAttribute('data-pos')) - .001);
      }});
    }});
  }};
  window.addEventListener('resize', atualizarTempo);
  procurarCartoes();
  setInterval(function () {{ procurarCartoes(); atualizarTempo(); }}, 700);  // as seções chegam depois deste script; reexecuções trocam os elementos

  // ----- endereço com âncora vindo de outra página (o "‹ Newsletter" da página de uma matéria):
  // espera a seção chegar e rola até ela.
  var ancora = location.hash.slice(1);
  if (ancora) {{
    var tentativas = 0;
    var irAncora = function () {{
      var destino = document.getElementById(ancora), mn = principal();
      if (destino && mn) {{
        irPara(destino.getBoundingClientRect().top - mn.getBoundingClientRect().top + mn.scrollTop
          - (parseFloat(getComputedStyle(destino).scrollMarginTop) || 0));
      }} else if (++tentativas < 30) setTimeout(irAncora, 300);
    }};
    setTimeout(irAncora, 300);
  }}

  // ----- botão fixo de voltar ao início
  var voltar = document.createElement('a');
  voltar.id = 'gj-voltar';
  voltar.href = '#topo';
  voltar.setAttribute('aria-label', 'Voltar ao início');
  voltar.innerHTML = '<img src="{m["simbolo"]}" alt=""><span>gj</span>';
  corpo.appendChild(voltar);
  document.addEventListener('scroll', function (ev) {{
    var mn = principal(), tela = document.querySelector('.st-key-site_abertura');
    if (!mn || !tela || ev.target !== mn) return;
    atualizarTempo();
    corpo.classList.toggle('gj-rolou', mn.scrollTop > tela.offsetHeight * .7);
    var rodape = document.querySelector('.st-key-site_rodape'), b = voltar.getBoundingClientRect(), escuro = false;
    if (rodape) {{ var rr = rodape.getBoundingClientRect(); escuro = rr.top < b.bottom && rr.bottom > b.top; }}
    voltar.classList.toggle('gj-sobre-escuro', escuro);
  }}, true);
}})();
"""
    # Todo "<" seguido de letra, "/" ou "!" no script está dentro de texto ou comentário, então vira
    # "\x3C", que é o mesmo caractere para o JavaScript (veja o aviso no começo do arquivo).
    return (
        '<span id="topo" class="gj-ancora-topo"></span>'
        + _FUNDO_HTML
        + '<div class="gj-paisagem gj-paisagem-heroi" aria-hidden="true"></div>'
        + '<div class="gj-heroi"><div class="gj-heroi-marca">'
        + '<div id="gj-abertura-logo" class="gj-heroi-simbolo"></div>'
        + f'<span class="gj-heroi-nome"><span class="gj-heroi-texto">{html.escape(h["nomes"][0])}</span>'
        + '<span class="gj-heroi-cursor" aria-hidden="true"></span></span></div>'
        + f'<p class="gj-heroi-boasvindas">{_texto(h["boas_vindas"])} '
        + f'<a href="#produto">{_texto(h["conheca"])} <span>→</span></a></p></div>'
        + "<script>" + re.sub(r"<(?=[\w/!])", r"\\x3C", script) + "</script>"
    )


def _abertura(abrir_acesso: Callable[[str], None]) -> None:
    with st.container(key="site_abertura"):
        _topo(abrir_acesso)
        st.html(_abertura_html(), unsafe_allow_javascript=True)


def _href(destino: str) -> str:
    """Destino de um link do menu: "?pagina=..." leva a outra página; o resto é âncora (#...) da página inicial."""
    return html.escape(destino) if destino.startswith("?") else f"#{destino}"


@functools.lru_cache(maxsize=1)
def _barra_html() -> str:
    itens = []
    for nome, ancora, painel in NAVEGACAO:
        if not painel:
            itens.append(f'<div class="gj-nav-item"><a href="{_href(ancora)}">{html.escape(nome)}</a></div>')
            continue
        colunas = "".join(
            (f'<a class="gj-painel-item" href="{_href(destino[0])}">' if destino else '<div class="gj-painel-item">')
            + f'<b>{_texto(titulo)}</b><span>{_texto(texto)}</span>' + ('</a>' if destino else '</div>')
            for titulo, texto, *destino in painel["itens"]
        )
        botao = (f'<a class="gj-botao" href="{_href(painel["botao"][1])}">{html.escape(painel["botao"][0])}</a>'
                 if painel.get("botao") else '')
        itens.append(
            f'<div class="gj-nav-item tem-painel"><a href="{_href(ancora)}">{html.escape(nome)}</a>'
            f'<div class="gj-painel"><div class="gj-painel-grade"><div class="gj-painel-intro">'
            f'<b>{_texto(painel["titulo"])}</b><span>{_texto(painel["texto"])}</span>{botao}</div>'
            f'<div class="gj-painel-itens" style="--gj-cols:{painel.get("colunas", 3)}">{colunas}</div></div></div></div>'
        )
    return (f'<div class="gj-barra"><a class="gj-marca" href="#topo" aria-label="gestorjus, início">'
            f'<img src="{_marca()["simbolo"]}" alt="gestorjus" /></a><nav class="gj-nav">{"".join(itens)}</nav></div>')


def _topo(abrir_acesso: Callable[[str], None]) -> None:
    with st.container(key="site_topo", horizontal=True, vertical_alignment="center", gap="small"):
        st.html(_barra_html(), width="stretch")
        st.button("Criar conta", key="site_topo_criar", on_click=abrir_acesso, args=("criar",))
        st.button("Entrar", key="site_topo_entrar", type="primary", on_click=abrir_acesso, args=("entrar",))


# --------------------------------------------------------------------------- telas seguintes

def _cabeca(rotulo: str, frase: str) -> str:
    frase = f'<p class="gj-frase">{_texto(frase)}</p>' if frase else ""
    return f'<div class="gj-cabeca"><p class="gj-rotulo">{_texto(rotulo)}</p>{frase}</div>'


def _produto(abrir_acesso: Callable[[str], None]) -> None:
    p = PRODUTO
    with st.container(key="site_produto"):
        st.html(f'<section id="produto" class="gj-produto"><p class="gj-rotulo">{_texto(p["rotulo"])}</p>'
                f'<p class="gj-frase">{_texto(p["abertura"])}</p></section>')
        _, direita = st.columns([1.3, 1], gap="large")
        with direita:
            st.html(f'<p class="gj-corpo">{_texto(p["texto"])}</p>')
            with st.container(key="site_produto_acoes", horizontal=True, gap="small"):
                st.button("Testar grátis", key="site_produto_testar", type="primary", on_click=abrir_acesso,
                          args=("criar",))
                st.button("Já tenho conta", key="site_produto_entrar", on_click=abrir_acesso, args=("entrar",))
        st.html(_linha_do_tempo())


@functools.lru_cache(maxsize=1)
def _linha_do_tempo() -> str:
    t = LINHA_DO_TEMPO
    n = len(t["etapas"])
    etapas = "".join(
        f'<div class="gj-etapa" data-pos="{pos:.3f}" style="--pos:{pos:.3f}"><time>{html.escape(data)}</time><i></i>'
        f'<b>{html.escape(nome)}</b></div>'
        for k, (data, nome) in enumerate(t["etapas"])
        for pos in [.05 + .9 * k / (n - 1)]
    )
    return (f'<div class="gj-tempo"><div class="gj-tempo-cabeca"><p class="gj-rotulo">{_texto(t["rotulo"])}</p>'
            f'<p class="gj-tempo-frase">{_texto(t["frase"])}</p></div>'
            f'<div class="gj-tempo-trilho" aria-hidden="true"><span class="gj-tempo-linha"></span>'
            f'<span class="gj-tempo-feita"></span>{etapas}<img class="gj-tempo-marca" src="{_marca()["simbolo"]}" alt="" />'
            '</div></div><hr class="gj-regua" />')


def _recursos() -> None:
    r = RECURSOS
    cartoes = "".join(
        f'<article class="gj-cartao gj-revelar" style="--barra:{cor}"><h3>{_texto(titulo)}</h3>'
        f'<p>{_texto(texto)}</p></article>'
        for titulo, texto, cor in r["itens"]
    )
    st.html(f'<section id="recursos" class="gj-secao gj-rotinas"><div class="gj-rotinas-cabeca"><div>'
            f'<p class="gj-rotulo">{_texto(r["rotulo"])}</p><h2>{_texto(r["titulo"])}</h2></div>'
            f'<p class="gj-corpo">{_texto(r["abertura"])}</p></div><div class="gj-cartoes">'
            f'<div class="gj-paisagem" aria-hidden="true"></div>{cartoes}</div></section>')


_MESES = ("jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez")


def _data_curta(d: datetime.date) -> str:
    return f"{d.day} {_MESES[d.month - 1]} {d.year}"


def _imagem_uri(caminho: Path, largura: int | None = None) -> str:
    """A foto como data URI em JPEG; com `largura`, reduzida (as miniaturas dos cartões)."""
    if not largura:
        return "data:image/jpeg;base64," + base64.b64encode(caminho.read_bytes()).decode("ascii")
    import io
    from PIL import Image  # vem com o Streamlit
    im = Image.open(caminho).convert("RGB")
    im.thumbnail((largura, largura * 2))
    saida = io.BytesIO()
    im.save(saida, "JPEG", quality=72, optimize=True)
    return "data:image/jpeg;base64," + base64.b64encode(saida.getvalue()).decode("ascii")


@functools.lru_cache(maxsize=4)
def _ler_materias(_assinatura: tuple) -> tuple[dict, ...]:
    materias = []
    for arq in sorted(_PASTA_MATERIAS.glob("*.md")):
        texto = arq.read_text(encoding="utf-8")
        cab, corpo = {}, texto
        if texto.startswith("---"):
            _, bruto, corpo = texto.split("---", 2)
            for linha in bruto.strip().splitlines():
                chave, _, valor = linha.partition(":")
                valor = valor.strip()
                if len(valor) >= 2 and valor[0] == valor[-1] and valor[0] in "\"'":
                    valor = valor[1:-1]
                cab[chave.strip()] = valor
        foto = arq.with_suffix(".jpg")
        materias.append({
            "slug": arq.stem[11:], "data": datetime.date.fromisoformat(arq.stem[:10]),
            "titulo": cab.get("titulo", arq.stem), "resumo": cab.get("resumo", ""), "fonte": cab.get("fonte", ""),
            "link": cab.get("link", ""), "legenda": cab.get("legenda", ""), "credito": cab.get("credito", ""),
            "tema": cab.get("tema", "") if cab.get("tema", "") in TEMAS else "",
            "corpo": corpo.strip(), "foto": foto if foto.exists() else None,
        })
    return tuple(sorted(materias, key=lambda m: m["data"], reverse=True))


def _materias() -> tuple[dict, ...]:
    """As matérias de conteudo/materias/, da mais recente para a mais antiga. Relidas quando um arquivo muda."""
    arquivos = sorted(_PASTA_MATERIAS.glob("*")) if _PASTA_MATERIAS.exists() else []
    return _ler_materias(tuple((a.name, a.stat().st_mtime_ns) for a in arquivos))


@functools.lru_cache(maxsize=128)
def _miniatura(foto: Path, _mtime: int, largura: int = 600) -> str:
    return _imagem_uri(foto, largura)


def _foto_materia(m: dict, largura: int = 600) -> str:
    """O src da foto da matéria, reduzida para `largura` (vazio quando a matéria não tem foto)."""
    return _miniatura(m["foto"], m["foto"].stat().st_mtime_ns, largura) if m["foto"] else ""


def _cartao_materia(m: dict) -> str:
    """Cartão de matéria: foto, fonte e data no alto, título e resumo; o cartão todo leva à matéria."""
    foto = (f'<img class="gj-noticia-foto" src="{_miniatura(m["foto"], m["foto"].stat().st_mtime_ns)}" alt="" />'
            if m["foto"] else "")
    return (f'<a class="gj-noticia gj-materia" href="?materia={html.escape(m["slug"])}">{foto}'
            f'<div class="gj-noticia-topo"><span class="gj-noticia-selo">{html.escape(m["fonte"])}</span>'
            f'<time datetime="{m["data"].isoformat()}">{_data_curta(m["data"])}</time></div>'
            f'<h3>{html.escape(m["titulo"])}</h3><p>{html.escape(m["resumo"])}</p>'
            '<span class="gj-noticia-ler">Ler a matéria</span></a>')


def _ultimas() -> None:
    """Na página inicial: as últimas notícias da newsletter, em grade 2 × 2, e o link para a página dela."""
    n = NEWSLETTER
    materias = _materias()[:n["inicio_quantas"]]
    if not materias:
        return
    blocos = "".join(
        f'<a class="gj-ultima" href="?materia={html.escape(m["slug"])}">'
        + (f'<img src="{_foto_materia(m, 1000)}" alt="" />' if m["foto"] else "")
        + f'<h3>{html.escape(m["titulo"])}</h3></a>'
        for m in materias
    )
    st.html(f'<section id="newsletter" class="gj-secao gj-ultimas"><div class="gj-ultimas-cabeca">'
            f'<p class="gj-rotulo">{_texto(n["inicio_rotulo"])}</p><h2>{_texto(n["inicio_titulo"])}</h2></div>'
            f'<div class="gj-ultimas-grade">{blocos}</div>'
            f'<p class="gj-ultimas-pe"><a href="?pagina=newsletter">{html.escape(n["inicio_link"])}</a></p></section>')


# --------------------------------------------------------------------------- página da newsletter

def _slide(m: dict) -> str:
    """Um destaque da vitrine: a foto inteira, com o título por cima."""
    foto = f'<img src="{_foto_materia(m, 1600)}" alt="" />' if m["foto"] else ""
    return (f'<a class="gj-slide" href="?materia={html.escape(m["slug"])}">{foto}<div class="gj-slide-texto">'
            f'<h2>{html.escape(m["titulo"])}</h2></div></a>')


def _sem_acento(texto: str) -> str:
    return "".join(ch for ch in unicodedata.normalize("NFD", texto.lower()) if not unicodedata.combining(ch))


def _jornal_cartao(m: dict, busca: bool = False) -> str:
    """Cartão da grade: só a foto e o título. Com `busca`, leva o tema, a data e o texto (sem acentos)
    para o filtro da página achar a matéria."""
    foto = f'<img src="{_foto_materia(m, 700)}" alt="" />' if m["foto"] else ""
    dados = ""
    if busca:
        texto = " ".join((m["titulo"], m["resumo"], m["fonte"], TEMAS.get(m["tema"], ""), m["corpo"]))
        dados = (f' data-tema="{html.escape(m["tema"])}" data-data="{m["data"].isoformat()}"'
                 f' data-texto="{html.escape(_sem_acento(" ".join(texto.split())))}"')
    return (f'<a class="gj-jornal-cartao" href="?materia={html.escape(m["slug"])}"{dados}>{foto}'
            f'<h3>{html.escape(m["titulo"])}</h3></a>')


@functools.lru_cache(maxsize=16)
def _print_uri(caminho: str, _mtime: int, largura: int = 1100) -> str:
    return _imagem_uri(RAIZ / caminho, largura)


def _prints(nv: dict) -> list[tuple[str, str]]:
    """Os prints da novidade que existem no disco: (caminho, legenda)."""
    return [(c, legenda) for c, legenda in nv.get("prints", ()) if (RAIZ / c).exists()]


def _novidade_cartao(nv: dict) -> str:
    """Cartão de novidade: o primeiro print e o título; o cartão leva à página da novidade."""
    prints = _prints(nv)
    foto = (f'<img src="{_print_uri(prints[0][0], (RAIZ / prints[0][0]).stat().st_mtime_ns, 700)}" alt="" />'
            if prints else "")
    return (f'<a class="gj-jornal-cartao" href="?novidade={html.escape(nv["slug"])}">{foto}'
            f'<h3>{_texto(nv["titulo"])}</h3></a>')


# Vitrine: cada tracinho leva ao seu destaque e acende conforme a vitrine corre para o lado.
_SCRIPT_VITRINE = """<script>
(function () {
  var trilho = document.querySelector('.gj-vitrine-trilho');
  if (!trilho || trilho.getAttribute('data-pronto')) return;
  trilho.setAttribute('data-pronto', '1');
  var botoes = Array.prototype.slice.call(document.querySelectorAll('.gj-vitrine-indice button'));
  botoes.forEach(function (botao, i) {
    botao.addEventListener('click', function () { trilho.scrollTo({ left: i * trilho.clientWidth, behavior: 'smooth' }); });
  });
  var marcar = function () {
    var atual = Math.round(trilho.scrollLeft / Math.max(1, trilho.clientWidth));
    botoes.forEach(function (botao, i) { botao.classList.toggle('ativo', i === atual); });
  };
  trilho.addEventListener('scroll', marcar, { passive: true });
  marcar();
  // Vindo do menu (?pagina=newsletter#atualizacoes): rola até a parte pedida.
  var parte = location.hash ? document.getElementById(location.hash.slice(1)) : null;
  if (parte) setTimeout(function () { parte.scrollIntoView({ behavior: 'smooth', block: 'start' }); }, 400);
})();
</script>"""


# Busca e filtros das notícias: tudo no navegador. Sem filtro, a página fica como sempre (vitrine e
# grade); com texto, tema ou período, mostra a grade de resultados com a contagem.
_SCRIPT_BUSCA = """<script>
(function () {
  var busca = document.querySelector('.gj-busca');
  if (!busca || busca.getAttribute('data-pronto')) return;
  busca.setAttribute('data-pronto', '1');
  var campo = busca.querySelector('input'), periodo = busca.querySelector('select');
  var temas = Array.prototype.slice.call(busca.querySelectorAll('.gj-busca-temas button'));
  var padrao = document.querySelector('.gj-jornal-padrao'), resultado = document.querySelector('.gj-busca-resultado');
  var cartoes = Array.prototype.slice.call(resultado.querySelectorAll('.gj-jornal-cartao'));
  var conta = resultado.querySelector('.gj-busca-conta span'), vazio = resultado.querySelector('.gj-busca-vazio');
  var tema = '';
  var limpo = function (s) { return s.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, ''); };
  var filtrar = function () {
    var palavras = limpo(campo.value).split(/\\s+/).filter(Boolean);
    var dias = parseInt(periodo.value || '0', 10);
    var desde = dias ? new Date(Date.now() - dias * 864e5).toISOString().slice(0, 10) : '';
    var ligado = palavras.length || tema || dias;
    padrao.hidden = !!ligado;
    resultado.hidden = !ligado;
    var achadas = 0;
    cartoes.forEach(function (cartao) {
      var texto = cartao.getAttribute('data-texto') || '';
      var ok = (!tema || cartao.getAttribute('data-tema') === tema)
        && (!desde || (cartao.getAttribute('data-data') || '') >= desde)
        && palavras.every(function (p) { return texto.indexOf(p) !== -1; });
      cartao.hidden = !ok;
      if (ok) achadas += 1;
    });
    conta.textContent = achadas === 1 ? '1 notícia encontrada' : achadas + ' notícias encontradas';
    vazio.hidden = achadas !== 0;
  };
  temas.forEach(function (botao) {
    botao.addEventListener('click', function () {
      tema = botao.getAttribute('data-tema');
      temas.forEach(function (b) { b.classList.toggle('ativo', b === botao); });
      filtrar();
    });
  });
  campo.addEventListener('input', filtrar);
  periodo.addEventListener('change', filtrar);
  resultado.querySelector('.gj-busca-conta button').addEventListener('click', function () {
    campo.value = ''; periodo.value = ''; tema = '';
    temas.forEach(function (b, i) { b.classList.toggle('ativo', i === 0); });
    filtrar();
  });
})();
</script>"""

# (rótulo, dias) do campo de período da busca; 0 é "qualquer data".
_PERIODOS = (("Qualquer data", 0), ("Últimos 30 dias", 30), ("Últimos 90 dias", 90), ("Último ano", 365))


def _busca_html() -> str:
    temas = "".join(f'<button type="button" data-tema="{html.escape(chave)}"{' class="ativo"' if not chave else ""}>'
                    f'{html.escape(nome)}</button>'
                    for chave, nome in (("", "Todos"), *TEMAS.items()))
    periodos = "".join(f'<option value="{dias or ""}">{html.escape(nome)}</option>' for nome, dias in _PERIODOS)
    return ('<div class="gj-busca" role="search">'
            '<label><span>Buscar</span><input type="search" placeholder="Palavra, tribunal, assunto..." '
            'autocomplete="off" aria-label="Buscar nas notícias" /></label>'
            f'<div class="gj-busca-temas"><span>Tema</span><div>{temas}</div></div>'
            f'<label><span>Período</span><select aria-label="Período">{periodos}</select></label></div>')


def _pagina_newsletter() -> None:
    """A newsletter, numa página só (?pagina=newsletter): últimas notícias, novidades do gestorjus, inscrição."""
    n = NEWSLETTER
    materias = _materias()
    vitrine, demais = materias[:n["vitrine"]], materias[n["vitrine"]:]
    partes = [
        f'<div class="gj-materia-barra"><a class="gj-marca" href="./" aria-label="gestorjus, início">'
        f'<img src="{_marca()["simbolo"]}" alt="gestorjus" /></a>'
        '<a class="gj-materia-voltar" href="./">‹ Início</a></div>'
        f'<header class="gj-jornal-cabeca"><p class="gj-rotulo">{_texto(n["rotulo"])}</p>'
        f'<h1>{html.escape(n["titulo"])}</h1></header>',
        f'<section id="noticias" class="gj-jornal-noticias"><div class="gj-jornal-titulo"><h2>{_texto(n["noticias"])}</h2>'
        f'<span>{len(materias)} matérias</span></div>{_busca_html()}<div class="gj-jornal-padrao">',
    ]
    if vitrine:
        indice = "".join(f'<button type="button" aria-label="Notícia {i} de {len(vitrine)}: {html.escape(m["titulo"])}"></button>'
                         for i, m in enumerate(vitrine, 1))
        partes.append(f'<div class="gj-vitrine" style="--n:{len(vitrine)}"><div class="gj-vitrine-trilho">{"".join(_slide(m) for m in vitrine)}</div>'
                      + (f'<div class="gj-vitrine-indice">{indice}</div>' if len(vitrine) > 1 else "") + '</div>')
    if demais:
        partes.append(f'<div class="gj-jornal-grade">{"".join(_jornal_cartao(m) for m in demais)}</div>')
    partes.append('</div><div class="gj-busca-resultado" hidden><p class="gj-busca-conta"><span></span>'
                  '<button type="button">Limpar filtros</button></p>'
                  f'<div class="gj-jornal-grade">{"".join(_jornal_cartao(m, busca=True) for m in materias)}</div>'
                  '<p class="gj-busca-vazio" hidden>Nenhuma notícia encontrada. Tente outra palavra ou outro tema.</p>'
                  '</div></section>')
    if n["novidades"]:
        partes.append(f'<section id="atualizacoes" class="gj-jornal-novidades"><div class="gj-jornal-titulo">'
                      f'<h2>{_texto(n["novidades_titulo"])}</h2></div>'
                      f'<div class="gj-jornal-grade">{"".join(_novidade_cartao(nv) for nv in n["novidades"])}</div></section>')
    partes.append('<section class="gj-jornal-faixa"><div class="gj-jornal-faixa-dentro">'
                  f'<p class="gj-frase">{_texto(n["inscricao"])}</p><div class="gj-inscricao">'
                  '<label><span>Seu e-mail</span><input type="email" name="newsletter" autocomplete="off" /></label>'
                  '<button type="button" class="gj-botao">Inscrever</button></div></div></section>')
    with st.container(key="site_newsletter"):
        st.html("".join(partes) + _SCRIPT_VITRINE + _SCRIPT_BUSCA, unsafe_allow_javascript=True)


# --------------------------------------------------------------------------- página de matéria

def _pagina_materia(m: dict) -> None:
    """A matéria inteira, em página própria (?materia=assunto): cabeçalho, foto, texto e fonte."""
    foto = ""
    if m["foto"]:
        legenda = " ".join(html.escape(t) for t in (m["legenda"], m["credito"] and f'({m["credito"]})') if t)
        foto = (f'<figure class="gj-materia-foto"><img src="{_imagem_uri(m["foto"])}" alt="{html.escape(m["legenda"])}" />'
                + (f'<figcaption>{legenda}</figcaption>' if legenda else "") + '</figure>')
    with st.container(key="site_materia"):
        st.html(
            f'<div class="gj-materia-barra"><a class="gj-marca" href="./" aria-label="gestorjus, início">'
            f'<img src="{_marca()["simbolo"]}" alt="gestorjus" /></a>'
            '<a class="gj-materia-voltar" href="?pagina=newsletter">‹ Newsletter</a></div>'
            f'<header class="gj-materia-cabeca"><p class="gj-rotulo">Newsletter · {html.escape(m["fonte"])}</p>'
            f'<h1>{html.escape(m["titulo"])}</h1><p class="gj-materia-resumo">{html.escape(m["resumo"])}</p>'
            f'<time datetime="{m["data"].isoformat()}">{_data_curta(m["data"])}</time></header>{foto}'
        )
        # "$" no Markdown do Streamlit abre fórmula matemática; escapado, sai como cifrão (R$).
        st.markdown(m["corpo"].replace("$", r"\$"))
        fonte = (f'<p class="gj-materia-fonte">Fonte oficial: <a href="{html.escape(m["link"])}" target="_blank" '
                 f'rel="noopener noreferrer">{html.escape(m["fonte"])} ›</a></p>' if m["link"].startswith("http") else "")
        outras = "".join(_cartao_materia(o) for o in _materias() if o["slug"] != m["slug"])
        st.html(
            f'{fonte}<section class="gj-materia-mais"><p class="gj-rotulo">Mais na newsletter'
            '<a href="?pagina=newsletter">Ver todas ›</a></p>'
            f'<div class="gj-carrossel"><div class="gj-carrossel-trilho">{outras}</div></div></section>'
        )


def _pagina_legal(slug: str) -> None:
    """Termos de Uso ou Política de Privacidade, em página própria, no visual das matérias."""
    pagina = PAGINAS_LEGAIS[slug]
    texto = (CONTEUDO / "legal" / f"{slug}.md").read_text(encoding="utf-8")
    with st.container(key="site_materia"):  # mesma página das matérias (estilos de .st-key-site_materia)
        st.html(
            f'<div class="gj-materia-barra"><a class="gj-marca" href="./" aria-label="gestorjus, início">'
            f'<img src="{_marca()["simbolo"]}" alt="gestorjus" /></a>'
            '<a class="gj-materia-voltar" href="./">‹ Início</a></div>'
            f'<header class="gj-materia-cabeca"><p class="gj-rotulo">gestorjus</p>'
            f'<h1>{html.escape(pagina["titulo"])}</h1>'
            f'<time datetime="{pagina["atualizado"].isoformat()}">Atualizado em {_data_curta(pagina["atualizado"])}</time>'
            '</header>'
        )
        st.markdown(texto.replace("$", r"\$"))


def _pagina_novidade(nv: dict) -> None:
    """Uma novidade do gestorjus em página própria (?novidade=slug): texto, botão e prints."""
    d = datetime.date.fromisoformat(nv["data"])
    botao = ""
    if nv.get("botao") and (link := ler_config(nv["botao"][1])):
        botao = (f'<p class="gj-novidade-acao"><a class="gj-botao" href="{html.escape(link)}" target="_blank" '
                 f'rel="noopener noreferrer">{html.escape(nv["botao"][0])}</a></p>')
    prints = "".join(
        f'<figure><img src="{_print_uri(c, (RAIZ / c).stat().st_mtime_ns, 1280)}" alt="{html.escape(legenda)}" />'
        f'<figcaption>{html.escape(legenda)}</figcaption></figure>'
        for c, legenda in _prints(nv)
    )
    with st.container(key="site_materia"):  # mesma página das matérias (estilos de .st-key-site_materia)
        st.html(
            f'<div class="gj-materia-barra"><a class="gj-marca" href="./" aria-label="gestorjus, início">'
            f'<img src="{_marca()["simbolo"]}" alt="gestorjus" /></a>'
            '<a class="gj-materia-voltar" href="?pagina=newsletter#atualizacoes">‹ Newsletter</a></div>'
            f'<header class="gj-materia-cabeca"><p class="gj-rotulo">{_texto(NEWSLETTER["novidades_titulo"])}</p>'
            f'<h1>{_texto(nv["titulo"])}</h1><p class="gj-materia-resumo">{_texto(nv["resumo"])}</p>'
            f'<time datetime="{d.isoformat()}">{_data_curta(d)}</time></header>'
            f'{botao}<div class="gj-novidade-prints">{prints}</div>'
        )


@functools.lru_cache(maxsize=4)
def _imagem_png(nome: str) -> str:
    """Uma imagem PNG de assets/ como data URI (as fotos aéreas, em 1 bit e duas cores)."""
    return "data:image/png;base64," + base64.b64encode((ASSETS / nome).read_bytes()).decode("ascii")


def _paisagem() -> str:
    """A paisagem de fundo das faixas da página inicial."""
    return _imagem_png("paisagem.png")


@functools.lru_cache(maxsize=1)
def _foto_contato() -> str:
    foto = ASSETS / "contato.jpg"
    return "data:image/jpeg;base64," + base64.b64encode(foto.read_bytes()).decode("ascii")


def _planos() -> None:
    p = PLANOS
    cartoes = []
    for plano in p["itens"]:
        texto_botao, plano_cotacao = plano["botao"]
        if plano_cotacao is None:  # Teste: abre a criação de conta (botão do topo)
            botao = f'<a class="gj-botao principal" href="#planos" data-acesso="criar">{html.escape(texto_botao)}</a>'
        else:
            botao = (f'<a class="gj-botao" href="#contato" data-plano="{html.escape(plano_cotacao)}">'
                     f'{html.escape(texto_botao)}</a>')
        vantagens = "".join(f"<li>{_texto(v)}</li>" for v in plano["vantagens"])
        cartoes.append(
            f'<article class="gj-plano gj-plano-{plano["chave"]}"><p class="gj-plano-para">{_texto(plano["para"])}</p>'
            f'<h3 class="gj-plano-nome">{_texto(plano["nome"])}</h3><p class="gj-plano-sub">{_texto(plano["sub"])}</p>'
            f'<ul class="gj-plano-lista">{vantagens}</ul><p class="gj-plano-nota">{_texto(plano["nota"])}</p>{botao}</article>'
        )
    st.html(f'<section id="planos" class="gj-secao">{_cabeca(p["rotulo"], p["abertura"])}'
            f'<div class="gj-planos">{"".join(cartoes)}</div></section>')


def _formulario_contato() -> str:
    """Campos do contato, prontos para preencher. Ainda não envia: não há <form> (o Enter não
    recarrega a página) e o botão é do tipo "button"."""
    campos = []
    for rotulo, nome, tipo, largo in RODAPE["campos"]:
        if tipo == "textarea":
            entrada = f'<textarea name="{nome}" rows="4"></textarea>'
        elif tipo == "select":
            opcoes = "".join(f"<option>{html.escape(o)}</option>" for o in RODAPE["planos_opcoes"])
            entrada = f'<select name="{nome}"><option value="">Ainda não sei</option>{opcoes}</select>'
        else:
            entrada = f'<input type="{tipo}" name="{nome}" autocomplete="off" />'
        campos.append(f'<label class="gj-campo{" largo" if largo else ""}"><span>{html.escape(rotulo)}</span>{entrada}</label>')
    return (f'<div class="gj-contato">{"".join(campos)}<div class="gj-contato-fim"><small>*Campos obrigatórios</small>'
            '<button type="button" class="gj-contato-enviar">Enviar mensagem</button></div></div>')


def _rodape(abrir_acesso: Callable[[str], None]) -> None:
    r = RODAPE
    menu = "".join(f'<a href="{_href(ancora)}">{html.escape(nome)}</a>' for nome, ancora in r["menu"])
    if loja := ler_config("EXTENSAO_SEI_URL"):
        menu += (f'<a href="{html.escape(loja)}" target="_blank" rel="noopener noreferrer">'
                 f'{html.escape(r["extensao"])} ↗</a>')
    contatos = "".join(
        (f'<a href="{html.escape(link)}"{' target="_blank" rel="noopener noreferrer"' if link.startswith("http") else ""}>'
         f'{html.escape(texto)}</a>') if link else f'<p>{html.escape(texto)}</p>'
        for texto, link in r["contatos"]
    )
    legais = "".join(f'<a href="?pagina={html.escape(slug)}">{html.escape(texto)}</a>' for texto, slug in r["legais"])
    with st.container(key="site_rodape"):
        st.html(
            f'<div class="gj-pessoa"><img class="gj-pessoa-foto" src="{_foto_contato()}" alt="{html.escape(r["pessoa"])}" />'
            f'<div class="gj-pessoa-texto"><blockquote>“{html.escape(r["frase"])}”</blockquote>'
            f'<div class="gj-pessoa-assinatura"><b>{html.escape(r["pessoa"])}</b><span>{html.escape(r["profissao"])}</span>'
            '</div></div></div>'
        )
        st.html(f'<p id="comece" class="gj-rodape-frase">{_texto(r["chamada"])}</p>'
                f'<p class="gj-corpo">{_texto(r["texto"])}</p>')
        with st.container(key="site_rodape_acoes", horizontal=True, gap="small"):
            st.button("Testar grátis", key="site_rodape_testar", type="primary", on_click=abrir_acesso,
                      args=("criar",))
            st.button("Entrar", key="site_rodape_entrar", on_click=abrir_acesso, args=("entrar",))
        st.html(
            '<div class="gj-rodape-colunas">'
            f'<div class="gj-coluna gj-rodape-menu"><h4>Menu</h4>{menu}</div>'
            f'<div class="gj-coluna gj-rodape-contato"><h4>Contato</h4>{contatos}</div>'
            f'<div id="contato" class="gj-coluna"><h4>Fale conosco</h4><p class="gj-contato-intro">{_texto(r["contato"])}</p>{_formulario_contato()}</div>'
            '<div class="gj-rodape-fotos">'
            f'<div class="gj-rodape-foto grande"><img src="{_imagem_png("rodape_brasilia.png")}" alt="Vista aérea de Brasília" /></div>'
            f'<div class="gj-rodape-foto ponte"><img src="{_imagem_png("rodape_ponte.png")}" alt="Ponte JK, no Lago Paranoá" /></div>'
            f'<p class="gj-rodape-local"><b>{html.escape(r["local"][0])}</b><span>{html.escape(r["local"][1])}</span></p>'
            '</div></div>'
            f'<p class="gj-legal"><span>© {datetime.date.today().year} gestorjus</span>'
            f'<span class="gj-legal-links">{legais}</span>'
            '<span>Feito para escritórios de advocacia</span></p>'
        )


# --------------------------------------------------------------------------- página

def render(logo_uri: str, abrir_acesso: Callable[[str], None]) -> None:
    # logo_uri não é mais usado aqui: a marca do site agora é a logo desenhada da 1ª tela.
    _estilo()
    # ?pagina=termos | privacidade: só o texto legal.
    if st.query_params.get("pagina") in PAGINAS_LEGAIS:
        _pagina_legal(st.query_params["pagina"])
        return
    # ?pagina=newsletter: a newsletter, em página própria.
    if st.query_params.get("pagina") == "newsletter":
        _pagina_newsletter()
        return
    # ?novidade=slug (o cartão de uma novidade do gestorjus): só a página da novidade.
    novidade = next((nv for nv in NEWSLETTER["novidades"] if nv["slug"] == st.query_params.get("novidade")), None)
    if novidade:
        _pagina_novidade(novidade)
        return
    # ?materia=assunto (o link de um cartão da newsletter): só a página da matéria.
    pedida = st.query_params.get("materia")
    materia = next((m for m in _materias() if m["slug"] == pedida), None) if pedida else None
    if materia:
        _pagina_materia(materia)
        return
    _abertura(abrir_acesso)
    _produto(abrir_acesso)
    _recursos()
    _ultimas()
    _planos()
    _rodape(abrir_acesso)
