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
        Recurso("Resumo do dia", "No alto, as movimentações novas que ninguém do escritório viu e o que precisa ser feito. "
                "Clique numa pendência para ver só os itens dela; clique de novo para voltar a todos."),
        Recurso("Buscar", "Digite número, interessado, sistema ou órgão."),
        Recurso("Filtrar", "Clique no funil e marque órgão, sistema e responsável (dá para marcar mais de um de cada) "
                "e a última atualização: hoje, ontem, 1 semana, 1 mês ou 1 ano. No órgão, digite parte do nome para "
                "achar na lista."),
        Recurso("Abrir um processo", "Clique no número do processo (ou no CNPJ): abre a página dele, em Processos e "
                "CNPJ. O botão de voltar, no alto, traz de volta ao Painel Geral."),
        Recurso("Atualizar", "Selecione uma linha e clique em **Atualizar**: o processo abre direto no sistema de origem, em "
                "outra aba. Os do DJe são consultados na hora, sem sair do painel. No DJe e no TCU dá para marcar vários e "
                "atualizar todos de uma vez; no SEI é um por vez."),
        Recurso("Ver as movimentações", "Selecione uma linha e clique em **Ver**. Na janela, além da tabela, dá para colar os "
                "andamentos do SEI ou cadastrar um andamento."),
        Recurso("Consultar todos de uma vez", "Clique nas setas circulares acima da tabela.", "DJe"),
        Recurso("Excluir", "Marque uma ou mais linhas (ou todas, no botão ao lado da lixeira) e clique na lixeira "
                "acima da tabela. Uma janela mostra o que vai sair e pede a confirmação. Não dá para desfazer."),
    )),
    Ferramenta("Processos e CNPJ", ":material/folder_open:", "O cadastro e a página de cada item monitorado.",
               "Processos e CNPJ", (
        Recurso("Adicionar um órgão", "Em **Cadastro**, escolha SEI e clique em **Adicionar órgão**, acima da tabela.",
                "SEI"),
        Recurso("Adicionar um processo", "Em **Cadastro**, escolha o sistema e clique em **+** acima da tabela."),
        Recurso("Monitorar um CNPJ", "Em **Cadastro**, escolha DJe, abra a aba CNPJ e clique em **+**.", "DJe"),
        Recurso("Editar ou excluir", "Em **Cadastro**, selecione uma linha e use o lápis ou a lixeira."),
        Recurso("Encontrar um item", "Em **Itens monitorados**, busque pelo número ou nome, ou clique no funil e marque "
                "item, sistema, órgão, responsável e última atualização. Quem se mexeu por último vem primeiro."),
        Recurso("Abrir um item", "Clique no card do item. A página é só dele: à esquerda ficam o título, a descrição e "
                "as movimentações; à direita, a caixa de **Fontes**, com os ícones das ações logo acima dela."),
        Recurso("Descrever o item", "Clique no título ou no texto logo abaixo e escreva ali mesmo. Clique fora para "
                "salvar; **Esc** desfaz."),
        Recurso("Ver as movimentações", "Ao lado do título **Movimentações**, clique em **Abrir tabela**. Na mesma "
                "janela dá para consultar a fonte e atualizar. O **?** no canto explica cada parte."),
        Recurso("Ver dados e estatísticas", "Acima da caixa de Fontes, clique no ícone de gráfico: abrem os números de "
                "movimentações, a última consulta e os dados do item."),
        Recurso("Preencher os dados do processo", "Na janela de dados e estatísticas, clique em **Editar** ao lado de "
                "**Dados do processo**: cliente, parte contrária, vara/turma, matéria, classe, andamentos, observações, "
                "resumo, valor da causa atualizado e distribuição. Nenhum é obrigatório; em branco, vale o valor que o "
                "gestorjus já conhece (aparece apagado dentro do campo). O resumo é a descrição abaixo do título."),
        Recurso("Adicionar fontes", "Clique no clipe, na caixa de Fontes, e escolha os PDFs (peças, decisões, "
                "contratos). Só PDF é aceito. Ficam guardados com o item, para toda a equipe."),
        Recurso("Ver uma fonte", "Clique no nome dela, na caixa de Fontes: o PDF abre na tela, com os botões para "
                "baixar e excluir."),
        Recurso("Excluir fontes", "Na caixa de Fontes, marque as fontes ao lado do nome e clique na lixeira, no alto "
                "da caixa. Antes de excluir, a janela mostra quais são."),
        Recurso("Trazer os andamentos do SEI",
                "Com a extensão do gestorjus no Chrome, abra o processo no SEI, clique no ícone do gestorjus e em "
                "**Enviar ao gestorjus**: os andamentos entram sozinhos no processo de mesmo número, em até 10 "
                "segundos. Para instalar e conectar, vá em **Configurações › Extensão do SEI**.", "SEI"),
        Recurso("Cadastrar um processo pela extensão",
                "Se o processo aberto no SEI ainda não está no painel, a extensão mostra um formulário curto, já "
                "preenchido com o órgão, o tipo, o interessado e a forma de acesso da página. Confira, preencha se "
                "quiser cliente, parte contrária e responsável, e clique em **Cadastrar e enviar andamentos**: o "
                "processo entra no painel em até 10 segundos, já com os andamentos.", "SEI"),
        Recurso("Trazer os andamentos sem a extensão",
                "Copie a Lista de Andamentos do SEI e, na janela das movimentações (**Abrir tabela**), cole em **Colar "
                "andamentos** e clique em **Importar**. Para registrar um só, use **Cadastrar andamento**.", "SEI"),
        Recurso("Acompanhar processos do TCU",
                "Na janela das movimentações (**Abrir tabela**), sincronize os e-mails de push ou cole o histórico do "
                "Conecta TCU.", "TCU"),
        Recurso("Ver o que é novo", "Depois de cada consulta, a frase acima da tabela diz se veio movimentação nova. "
                "As novas ficam em verde, com o status **Nova**, e passam a **Visto** depois de abertas; na lista, o item ganha o selo de novas "
                "até alguém do escritório abrir a tabela."),
        Recurso("Informar as movimentações", "Acima da caixa de Fontes, clique no ícone de envelope, escolha um e-mail da "
                "lista, revise e envie."),
        Recurso("Baixar o extrato", "Acima da caixa de Fontes, clique no ícone de download: sai o comprovante da checagem, "
                "em PDF, com a data, os dados do item, o resumo e todas as movimentações registradas."),
    )),
    Ferramenta("Links e E-mails", ":material/mail:", "Os links de acesso e os pedidos de novos.", "Links e E-mails", (
        Recurso("Guardar um link", "Em **Links de acesso**, clique em **+** e informe o prazo e o e-mail do órgão. "
                "Dá também para cadastrar o link direto no cadastro do processo."),
        Recurso("Pedir um novo link", "Em **Links de acesso**, clique em **Solicitar novos links**, abaixo da tabela: sai um "
                "pedido para cada link vencido ou perto de vencer (sem nenhum, você escolhe qual)."),
        Recurso("Trocar um link vencido", "Selecione o link, clique no lápis e cole o novo endereço e prazo."),
        Recurso("Criar e-mails padrão", "Em **E-mails padrão**, clique em **+**. Há uma lista para pedir links e outra "
                "para avisar movimentações."),
        Recurso("Enviar direto pelo app", "Em **E-mails padrão**, conecte a conta Google e marque **Enviar e-mails "
                "automáticos**."),
    )),
    Ferramenta("Notificações", ":material/notifications:", "O sino com as últimas atualizações e os links vencendo.",
               "Configurações", (
        Recurso("Ver os avisos", "Clique no sino, no alto da tela. O número nele é o de links vencidos ou perto de "
                "vencer."),
        Recurso("Últimas atualizações", "No alto do balão ficam os processos e CNPJs consultados por último, com quantas "
                "movimentações novas ninguém do escritório viu ainda. Embaixo, os links vencidos e a vencer."),
        Recurso("Abrir um aviso", "A tabela de movimentações do processo ou CNPJ abre sobre o **Painel Geral**. Um link "
                "vencendo sem processo vinculado abre **Links e E-mails**."),
        Recurso("Andamentos que acabaram de chegar", "Quando a extensão do SEI manda andamentos, um aviso aparece no alto à "
                "direita por alguns segundos. Clique nele para abrir a tabela do processo.", "SEI"),
        Recurso("Ver todas", "No pé do balão, **Ver todas** abre a lista com todas as atualizações e todos os links."),
        Recurso("Mudar a antecedência", "Em **Configurações**, na aba **Alertas**, defina quantos dias antes quer ser avisado."),
    )),
    Ferramenta("Configurações", ":material/settings:", "A sua conta, os dados, os alertas e a aparência.", "Configurações", (
        Recurso("Trocar a senha", "Na aba **Conta**, informe a senha atual e a nova."),
        Recurso("Baixar os dados", "Na aba **Escritório**, clique em **Baixar planilha**."),
        Recurso("Destacar processos sem consulta", "Na aba **Alertas**, escolha depois de quantos dias o processo fica "
                "vermelho no Painel Geral."),
        Recurso("Trocar as cores", "Na aba **Aparência**, clique em **Usar** na paleta que preferir."),
        Recurso("Conectar a extensão do SEI", "Na aba **Extensão do SEI**, clique em **Gerar código de conexão** e digite "
                "o código (ex.: K7MQ-3XPD) na extensão, em **Conectar ao gestorjus**. Ele vale por 60 segundos. Para "
                "parar, clique em **Desconectar**.",
                "SEI"),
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
