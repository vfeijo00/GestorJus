"""Dados do onboarding (1º acesso): as opções que aparecem para escolher, a validação e o
pacote salvo no banco. Fica separado da tela para dar para testar sem o Streamlit.

As faixas são gravadas por código estável (ex.: "2-5"), não pelo texto mostrado, para o texto
poder mudar sem bagunçar o que já está salvo.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Optional

CARGOS = {
    "socio": "Sócio(a)",
    "advogado": "Advogado(a)",
    "estagiario": "Estagiário(a)",
    "administrativo": "Administrativo",
}

FAIXAS_ADVOGADOS = {
    "1": "Só eu",
    "2-5": "2 a 5",
    "6-15": "6 a 15",
    "16-50": "16 a 50",
    "50+": "Mais de 50",
}

FAIXAS_FUNCIONARIOS = {
    "1-5": "1 a 5",
    "6-20": "6 a 20",
    "21-50": "21 a 50",
    "51-200": "51 a 200",
    "200+": "Mais de 200",
}

FAIXAS_CLIENTES = {
    "ate-20": "Até 20",
    "21-100": "21 a 100",
    "101-500": "101 a 500",
    "501-2000": "501 a 2.000",
    "2000+": "Mais de 2.000",
}

AREAS_ATUACAO = (
    "Administrativo",
    "Ambiental",
    "Cível",
    "Consumidor",
    "Criminal",
    "Empresarial",
    "Esportivo",
    "Família e Sucessões",
    "Imobiliário",
    "Previdenciário",
    "Trabalhista",
    "Tributário",
)

# Sistemas que o escritório usa no dia a dia. Os que o gestorjus acompanha aparecem primeiro
# na lista de primeiros passos da Home.
SISTEMAS = {
    "dje": "DJe",
    "pje": "PJe",
    "eproc": "eproc",
    "esaj": "e-SAJ",
    "projudi": "Projudi",
    "sei": "SEI",
    "tcu": "Conecta TCU",
    "det": "DET",
}
# Sistema escolhido -> conector do gestorjus que cuida dele.
CONECTOR_DO_SISTEMA = {"sei": "SEI", "tcu": "TCU", "det": "DET", "dje": "DJe", "pje": "DJe", "eproc": "DJe",
                       "esaj": "DJe", "projudi": "DJe"}

# Tribunais e órgãos onde o escritório tem processos. A lista ajuda a buscar; quem não achar o
# seu escreve o nome (o campo aceita texto livre). Guardados como texto, na ordem escolhida.
_UFS_TRIBUNAIS = ("AC", "AL", "AP", "AM", "BA", "CE", "DFT", "ES", "GO", "MA", "MT", "MS", "MG", "PA",
                  "PB", "PR", "PE", "PI", "RJ", "RN", "RS", "RO", "RR", "SC", "SP", "SE", "TO")
_REGIOES_TRF = ("DF, Norte, Centro-Oeste, BA, MA e PI", "RJ e ES", "SP e MS", "RS, SC e PR", "Nordeste", "MG")
_REGIOES_TRT = ("RJ", "SP capital", "MG", "RS", "BA", "PE", "CE", "PA e AP", "PR", "DF e TO", "AM e RR", "SC",
                "PB", "RO e AC", "Campinas/SP", "MA", "ES", "GO", "AL", "SE", "RN", "PI", "MT", "MS")
ORGAOS_SUGERIDOS = (
    "STF", "STJ", "TST", "TSE", "STM",
    *(f"TRF-{n} ({regiao})" for n, regiao in enumerate(_REGIOES_TRF, start=1)),
    *(f"TJ{uf}" for uf in _UFS_TRIBUNAIS),
    *(f"TRT-{n} ({regiao})" for n, regiao in enumerate(_REGIOES_TRT, start=1)),
    "TCU", *("TCDF" if uf == "DFT" else f"TCE-{uf}" for uf in _UFS_TRIBUNAIS),
    "CARF", "Receita Federal", "PGFN", "INSS", "AGU", "CGU", "CADE", "Ministério do Trabalho (MTE)",
    "ANAC", "ANATEL", "ANEEL", "ANP", "ANS", "ANTT", "ANVISA", "IBAMA", "Procon",
    "Secretaria da Fazenda (estadual)", "Prefeitura (municipal)",
)
MAX_ORGAOS = 60
MAX_TAMANHO_ORGAO = 80

MAX_CONVITES = 20
LOGO_MAX_BYTES = 2 * 1024 * 1024

UFS = (
    "AC", "AL", "AP", "AM", "BA", "CE", "DF", "ES", "GO", "MA", "MT", "MS", "MG", "PA",
    "PB", "PR", "PE", "PI", "RJ", "RN", "RS", "RO", "RR", "SC", "SP", "SE", "TO",
)

# O que a pessoa quer resolver primeiro -> (texto, módulo do app onde ela começa). Uma opção por
# etapa da jornada principal (cadastrar a carteira, configurar os acessos, obter os dados, consultar
# o painel, responder aos alertas, comprovar as consultas), na mesma ordem, para não puxar a escolha:
# a resposta indica onde está o maior gargalo do escritório hoje.
PRIORIDADES = {
    "carteira": ("Reunir os processos num só lugar", "Cadastro"),
    "acessos": ("Organizar senhas e certificados", "Autenticações"),
    "monitoramento": ("Acompanhar processos e publicações", "Monitoramento"),
    "painel": ("Visualizar tudo num painel", "Painel Geral"),
    "alertas": ("Não deixar links de acesso vencerem", "Links e E-mails"),
    "comprovante": ("Comprovar as consultas feitas", "Painel Geral"),
}


def apenas_digitos(texto: Optional[str]) -> str:
    return re.sub(r"\D", "", texto or "")


def cnpj_valido(cnpj: str) -> bool:
    """Confere os dois dígitos verificadores do CNPJ (aceita com ou sem pontuação)."""
    digitos = apenas_digitos(cnpj)
    if len(digitos) != 14 or digitos == digitos[0] * 14:
        return False
    numeros = [int(d) for d in digitos]
    for posicao in (12, 13):
        pesos = list(range(posicao - 7, 1, -1)) + list(range(9, 1, -1))
        soma = sum(n * p for n, p in zip(numeros[:posicao], pesos))
        resto = soma % 11
        if numeros[posicao] != (0 if resto < 2 else 11 - resto):
            return False
    return True


def formatar_cnpj(cnpj: str) -> str:
    d = apenas_digitos(cnpj)
    if len(d) != 14:
        return cnpj.strip()
    return f"{d[:2]}.{d[2:5]}.{d[5:8]}/{d[8:12]}-{d[12:]}"


def oab_valida(numero: str) -> bool:
    return 1 <= len(apenas_digitos(numero)) <= 7


_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def email_valido(email: str) -> bool:
    return bool(_EMAIL.match((email or "").strip()))


def ler_emails(texto: str) -> tuple[list[str], list[str]]:
    """Separa e-mails digitados (por vírgula, ponto e vírgula, espaço ou linha) em válidos e
    inválidos. Os válidos vêm em minúsculas, sem repetição e na ordem digitada."""
    validos, invalidos = [], []
    for parte in re.split(r"[\s,;]+", texto or ""):
        parte = parte.strip().strip("<>").lower()
        if not parte:
            continue
        destino = validos if email_valido(parte) else invalidos
        if parte not in destino:
            destino.append(parte)
    return validos, invalidos


def nome_padrao_escritorio(nome_usuario: str) -> str:
    """Nome usado quando a pessoa pula o onboarding sem dar nome ao escritório."""
    primeiro = (nome_usuario or "").strip().split(" ")[0]
    return f"Escritório de {primeiro}" if primeiro else "Meu escritório"


@dataclass
class DadosOnboarding:
    nome_escritorio: str = ""
    nome_usuario: str = ""
    cargo: Optional[str] = None
    faixa_advogados: Optional[str] = None
    faixa_funcionarios: Optional[str] = None
    faixa_clientes: Optional[str] = None
    areas_atuacao: list[str] = field(default_factory=list)
    uf: Optional[str] = None
    cnpj: str = ""
    oab_numero: str = ""
    oab_uf: Optional[str] = None
    sistemas: list[str] = field(default_factory=list)
    orgaos: list[str] = field(default_factory=list)  # tribunais e órgãos (texto livre ou da lista)
    prioridade: Optional[str] = None
    convites: str = ""  # e-mails digitados na etapa Equipe

    # Campos que contam para a barra de progresso. CNPJ, OAB, logo e convites são extras: ficam
    # de fora para o perfil chegar a 100% sem eles.
    CAMPOS_PROGRESSO = (
        "nome_escritorio", "nome_usuario", "cargo", "faixa_advogados", "faixa_funcionarios",
        "faixa_clientes", "areas_atuacao", "uf", "sistemas", "orgaos", "prioridade",
    )

    def progresso(self) -> float:
        preenchidos = sum(1 for campo in self.CAMPOS_PROGRESSO if _preenchido(getattr(self, campo)))
        return preenchidos / len(self.CAMPOS_PROGRESSO)

    def problemas(self) -> dict[str, str]:
        """Campos preenchidos de um jeito que não dá para salvar (campo -> mensagem).
        Campo vazio nunca é problema: nada além do nome do escritório é obrigatório."""
        erros = {}
        if self.cnpj.strip() and not cnpj_valido(self.cnpj):
            erros["cnpj"] = "CNPJ inválido. Confira os números ou deixe em branco."
        if self.oab_numero.strip() and not oab_valida(self.oab_numero):
            erros["oab_numero"] = "Número da OAB inválido."
        elif self.oab_numero.strip() and not self.oab_uf:
            erros["oab_uf"] = "Informe a UF da OAB."
        validos, invalidos = ler_emails(self.convites)
        if invalidos:
            erros["convites"] = "E-mail inválido: " + ", ".join(invalidos[:3]) + ("…" if len(invalidos) > 3 else "")
        elif len(validos) > MAX_CONVITES:
            erros["convites"] = f"Convide até {MAX_CONVITES} pessoas por vez."
        return erros

    def para_salvar(self, *, pulado: bool) -> dict:
        """Valores limpos para o banco. O que estiver inválido vai vazio em vez de travar quem
        está pulando o onboarding."""
        erros = self.problemas()
        nome_usuario = self.nome_usuario.strip()
        oab_ok = bool(self.oab_numero.strip()) and "oab_numero" not in erros and "oab_uf" not in erros
        return {
            "nome_escritorio": self.nome_escritorio.strip() or nome_padrao_escritorio(nome_usuario),
            "nome_usuario": nome_usuario,
            "cargo": self.cargo if self.cargo in CARGOS else None,
            "faixa_advogados": self.faixa_advogados if self.faixa_advogados in FAIXAS_ADVOGADOS else None,
            "faixa_funcionarios": (
                self.faixa_funcionarios if self.faixa_funcionarios in FAIXAS_FUNCIONARIOS else None
            ),
            "faixa_clientes": self.faixa_clientes if self.faixa_clientes in FAIXAS_CLIENTES else None,
            "areas_atuacao": [area for area in AREAS_ATUACAO if area in self.areas_atuacao],
            "uf": self.uf if self.uf in UFS else None,
            "cnpj": apenas_digitos(self.cnpj) if self.cnpj.strip() and "cnpj" not in erros else None,
            "oab_numero": apenas_digitos(self.oab_numero) if oab_ok else None,
            "oab_uf": self.oab_uf if oab_ok else None,
            "sistemas": [codigo for codigo in SISTEMAS if codigo in self.sistemas],
            "orgaos": limpar_orgaos(self.orgaos),
            "prioridade": self.prioridade if self.prioridade in PRIORIDADES else None,
            "convites": [] if "convites" in erros else ler_emails(self.convites)[0],
            "pulado": pulado,
        }


def limpar_orgaos(orgaos) -> list[str]:
    """Tira espaços extras, vazios e repetidos (sem diferenciar maiúsculas) e limita tamanho e quantidade."""
    limpos, vistos = [], set()
    for orgao in orgaos or []:
        texto = " ".join(str(orgao).split())[:MAX_TAMANHO_ORGAO]
        if texto and texto.casefold() not in vistos:
            vistos.add(texto.casefold())
            limpos.append(texto)
    return limpos[:MAX_ORGAOS]


def _preenchido(valor) -> bool:
    if isinstance(valor, str):
        return bool(valor.strip())
    if isinstance(valor, (list, tuple, set)):
        return bool(valor)
    return valor is not None
