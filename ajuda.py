"""Documentação da aba Ajuda: o guia de cada ferramenta do app. Os tutoriais ficam em tutoriais.py."""

from __future__ import annotations

from typing import NamedTuple, Optional


class Recurso(NamedTuple):
    titulo: str
    como: str
    conector: Optional[str] = None  # só aparece com este conector ativo


class Ferramenta(NamedTuple):
    nome: str
    icone: str
    resumo: str
    abrir: str  # módulo do app, ou "perfil" e "equipe", que são janelas
    recursos: tuple[Recurso, ...]


FERRAMENTAS = (
    Ferramenta("Painel Geral", ":material/space_dashboard:", "Todos os processos numa tabela só.", "Painel Geral", (
        Recurso("Buscar", "Digite número, interessado, sistema ou órgão."),
        Recurso("Filtrar", "Use o funil para escolher sistema e responsável."),
        Recurso("Ver o histórico", "Selecione uma linha e clique em **Consultar**."),
        Recurso("Consultar todos de uma vez", "Clique nas setas circulares acima da tabela.", "DJe"),
    )),
    Ferramenta("Monitoramento", ":material/monitoring:", "As movimentações de cada processo.", "Monitoramento", (
        Recurso("Abrir o processo no SEI", "Escolha o órgão e o processo e clique em **Consultar movimentações**.",
                "SEI"),
        Recurso("Atualizar as movimentações",
                "Copie a Lista de Andamentos do SEI e cole em **Atualizar movimentações**.", "SEI"),
        Recurso("Informar as movimentações", "Em **Informar por e-mail**, escolha um e-mail da lista, revise e envie.", "SEI"),
        Recurso("Consultar processos e CNPJs",
                "Na aba DJe, escolha o item e o período e clique em **Consultar movimentações**.", "DJe"),
        Recurso("Acompanhar processos do TCU",
                "Na aba TCU, sincronize os e-mails de push ou cole o histórico do Conecta TCU.", "TCU"),
    )),
    Ferramenta("Cadastro", ":material/app_registration:", "O que o gestorjus deve monitorar.", "Cadastro", (
        Recurso("Adicionar um órgão", "Escolha SEI, abra a aba **+** e clique em **Adicionar órgão**.", "SEI"),
        Recurso("Adicionar um processo", "Escolha o sistema e clique em **+** acima da tabela."),
        Recurso("Monitorar um CNPJ", "Escolha DJe, abra a aba CNPJ e clique em **+**.", "DJe"),
        Recurso("Editar ou excluir", "Selecione uma linha e use o lápis ou a lixeira."),
    )),
    Ferramenta("Links e E-mails", ":material/mail:", "Os links de acesso e os pedidos de novos.", "Links e E-mails", (
        Recurso("Guardar um link", "Clique em **+** e informe o prazo e o e-mail do órgão."),
        Recurso("Pedir um novo link", "Clique em **Solicitar novo link**, escolha o link e o e-mail padrão e envie."),
        Recurso("Trocar um link vencido", "Selecione o link, clique no lápis e cole o novo endereço e prazo."),
        Recurso("Criar e-mails padrão", "Em **E-mails padrão**, clique em **+**. Há uma lista para pedir links e outra "
                "para avisar movimentações."),
        Recurso("Enviar direto pelo app", "Conecte a conta Google e marque **Enviar e-mails automáticos**."),
    )),
    Ferramenta("Notificações", ":material/notifications:", "O sino que avisa sobre links vencendo.", "Configurações", (
        Recurso("Ver os avisos", "Clique no sino, no alto da tela. Ele só aparece quando há link vencido ou perto "
                "de vencer."),
        Recurso("Mudar a antecedência", "Em **Configurações**, na aba **Alertas**, defina quantos dias antes quer ser avisado."),
    )),
    Ferramenta("Configurações", ":material/settings:", "A sua conta, os dados, os alertas e a aparência.", "Configurações", (
        Recurso("Trocar a senha", "Na aba **Conta**, informe a senha atual e a nova."),
        Recurso("Baixar os dados", "Na aba **Escritório**, clique em **Baixar planilha**."),
        Recurso("Destacar processos sem consulta", "Na aba **Alertas**, escolha depois de quantos dias o processo fica "
                "vermelho no Painel Geral."),
        Recurso("Trocar as cores", "Na aba **Aparência**, clique em **Usar** na paleta que preferir."),
        Recurso("Excluir a conta", "Na aba **Conta**. Só quem administra pode excluir o escritório."),
        Recurso("Mostrar os primeiros passos", "Ligue ou desligue a lista que aparece na Home."),
    )),
    Ferramenta("Perfil do escritório", ":material/badge:", "Seus dados e os do escritório.", "perfil", (
        Recurso("Editar os dados", "Na Home, clique em **Editar perfil do escritório**. Seu nome e o do escritório "
                "assinam os e-mails."),
    )),
    Ferramenta("Equipe", ":material/group:", "Quem usa o gestorjus com você.", "equipe", (
        Recurso("Convidar um colega", "Na Home, clique em **Equipe do escritório** e informe o e-mail. Só quem "
                "administra o escritório convida."),
    )),
)
