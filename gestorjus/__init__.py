"""O código do gestorjus, fora a entrada (streamlit_app.py, na raiz do projeto).

- dados/: banco, configuração, login e o estado salvo de cada escritório.
- integracoes/: serviços de fora (DataJud, Comunica/DJEN, Gmail).
- regras/: o que o app faz, sem depender da tela (documentos, extrato, e-mails, SEI...).
- paginas/: telas e textos que o app mostra (site público, login, ajuda, tutoriais).
- identidade.py: cores, fontes e a logo.
"""

from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent  # a pasta do projeto
ASSETS = RAIZ / "assets"  # CSS, JS e imagens
CONTEUDO = RAIZ / "conteudo"  # matérias da newsletter e textos legais
