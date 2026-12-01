"""Identidade visual do gestorjus, num lugar só: cores, fontes e a logo em SVG.

O site público (site_publico.py), as telas de acesso (telas_acesso.py) e o app (streamlit_app.py)
leem daqui. As regras de uso (quando usar cada cor, tamanhos, componentes) estão em DESIGN.md.
"""

from __future__ import annotations

import functools
import json
import re
from pathlib import Path
from urllib.parse import quote

# --------------------------------------------------------------------------- cores

CORES = {
    "chumbo": "#2F342F",  # logo, nome e textos sobre o sálvia: cinza-chumbo puxado para o verde
    "papel": "#F7F2EA",  # fundo das páginas
    "papel_claro": "#FCFAF5",  # superfícies sobre o papel (painéis, campos, janelas)
    "tinta": "#4B4138",  # texto corrido do site
    "destaque": "#5E6B43",  # verde-oliva: rótulos, índices, botão principal, foco
    "destaque_escuro": "#46512F",  # destaque com o mouse em cima / texto sobre o claro do destaque
    "destaque_claro": "#ECEEDF",  # fundo de item selecionado, chips de sucesso
    "linha": "rgba(75, 65, 56, .24)",  # linhas finas
    "salvia": "#D3D8D1",  # fundo da 1ª tela do site e da barra lateral do app
    "salvia_escuro": "#CDD3CB",
    "escuro": "#283026",  # rodapé do site
    "claro": "#F2ECE1",  # texto sobre o escuro
    "atencao": "#C99A2E",  # vence em breve
    "alerta": "#C26B55",  # vencido / erro
}

# --------------------------------------------------------------------------- fontes

FONTE_SERIFA = "'Newsreader', Georgia, serif"  # frases grandes, títulos, a palavra "gestorjus"
FONTE_SANS = "'Inter', 'Helvetica Neue', Arial, sans-serif"  # texto corrido, botões, rótulos
URL_FONTES = (
    "https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600"
    "&family=Newsreader:ital,opsz,wght@0,6..72,200;0,6..72,300;0,6..72,400;0,6..72,500;"
    "1,6..72,300;1,6..72,400;1,6..72,500&display=swap"
)

# --------------------------------------------------------------------------- logo

SCRIPT_ABERTURA = Path(__file__).parent / "assets" / "gestorjus-intro.js"


def uri_svg(svg: str) -> str:
    return "data:image/svg+xml," + quote(svg, safe="")


@functools.lru_cache(maxsize=1)
def desenho_logo() -> dict:
    """Os contornos da logo, lidos do próprio script da animação (a marca mora num arquivo só)."""
    js = SCRIPT_ABERTURA.read_text(encoding="utf-8")
    return json.loads(re.search(r"const D = (\{.*?\});\n", js).group(1))


def caixa_svg(*caminhos: str, folga: float = 2) -> tuple[float, float, float, float]:
    """Retângulo (x, y, largura, altura) que contém os caminhos SVG (só comandos M/L/Z absolutos)."""
    nums = [float(n) for c in caminhos for n in re.findall(r"-?\d+(?:\.\d+)?", c)]
    xs, ys = nums[0::2], nums[1::2]
    x0, y0 = min(xs) - folga, min(ys) - folga
    return x0, y0, max(xs) + folga - x0, max(ys) + folga - y0


def imagem_svg(caminhos: list[str], caixa: tuple[float, float, float, float], cor: str) -> str:
    x, y, w, h = caixa
    corpo = "".join(f'<path fill="{cor}" fill-rule="evenodd" d="{d}"/>' for d in caminhos)
    return uri_svg(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{x:.2f} {y:.2f} {w:.2f} {h:.2f}">{corpo}</svg>')


def _caminhos_simbolo() -> list[str]:
    d = desenho_logo()
    return [d["tres"], d["cee"], d["ponto"]]


@functools.lru_cache(maxsize=8)
def simbolo_uri(cor: str = CORES["chumbo"]) -> str:
    """O símbolo da logo (sem o nome) como imagem data:, na cor pedida."""
    caminhos = _caminhos_simbolo()
    return imagem_svg(caminhos, caixa_svg(*caminhos, folga=4), cor)


def caixa_simbolo() -> tuple[float, float, float, float]:
    return caixa_svg(*_caminhos_simbolo(), folga=4)
