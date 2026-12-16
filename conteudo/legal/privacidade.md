O gestorjus usa seus dados só para prestar o serviço de acompanhamento processual. Não vendemos dados, não exibimos anúncios e acessamos o Gmail apenas para enviar os e-mails que você pede.

## 1. Quem somos

O gestorjus é uma plataforma de gestão e acompanhamento processual para escritórios de advocacia, mantida por **Vinícius Silva Feijó**.

- Para os dados da sua conta, o gestorjus é o **controlador**, nos termos da Lei nº 13.709/2018 (LGPD).
- Para os dados de clientes e processos que o escritório cadastra, o escritório é o controlador e o gestorjus atua como **operador**, tratando esses dados só conforme as instruções do escritório.

## 2. Dados que coletamos

| Categoria | Exemplos | Origem |
| --- | --- | --- |
| Conta | Nome, e-mail, identificador da conta | Você, ou o login com Google |
| Escritório | Nome, CNPJ, áreas de atuação, logotipo, membros da equipe | Você |
| Processos | Números de processos, links de acesso, prazos, e-mails de destinatários | Você e fontes públicas (CNJ/DataJud, DJEN, TCU) |
| Credenciais de sistemas | Logins e senhas de sistemas que você decide guardar (ex.: SEI) | Você |
| Gmail | Token de autorização e e-mail da conta conectada | Google, após sua autorização |
| Andamentos do SEI | Número, órgão, link de acesso e Lista de Andamentos dos processos que você envia e, no cadastro rápido, os dados do processo que você confere no formulário (tipo, interessado, forma e link de acesso, cliente, parte contrária e responsável) | Você, pela extensão do Chrome |
| Uso técnico | Registros de erro e de acesso necessários ao funcionamento | Gerados automaticamente |

**Extensão do Chrome (Captura do SEI).** A extensão só lê a aba em que você clica no ícone dela, e só a Lista de Andamentos e o cabeçalho do processo. Ela envia os andamentos e o link do processo ao gestorjus apenas quando você clica em **Enviar ao gestorjus** ou, se o processo ainda não estiver no seu painel, em **Cadastrar e enviar andamentos** (aí vão também os dados do formulário de cadastro, que você confere antes), e somente para o escritório ao qual você a conectou com um código gerado no app. Quando está conectada, ao abrir num processo ela consulta o gestorjus só com o número do processo, para saber se ele já está cadastrado no seu painel; a resposta traz a lista de órgãos que o escritório cadastrou, para sugerir o órgão no formulário. A conexão fica guardada só no seu navegador; desconectar no app (Configurações › Extensão do SEI) a invalida. A extensão não lê outras páginas, não guarda o seu histórico de navegação e não pede senha. Os andamentos enviados ficam numa caixa de entrada do escritório até o app importá-los, e são apagados 30 dias depois de importados.

Não coletamos dados sensíveis (art. 5º, II, da LGPD) de forma intencional. Não insira esse tipo de dado em campos livres.

## 3. Como usamos os dados

Usamos os dados só para:

- criar e manter sua conta e a do escritório;
- consultar e organizar movimentações e prazos dos processos cadastrados;
- avisar sobre links e prazos a vencer;
- enviar, quando você pedir, os e-mails preparados pelo app;
- manter a segurança e corrigir falhas.

As bases legais são a execução do contrato (art. 7º, V, da LGPD), o legítimo interesse para segurança e melhoria do serviço (art. 7º, IX) e o cumprimento de obrigação legal (art. 7º, II). Não usamos seus dados para publicidade nem os vendemos.

## 4. Dados do Google (Gmail)

A conexão com o Gmail é opcional e só acontece depois da sua autorização na tela do Google.

- **Envio (`gmail.send`):** o gestorjus envia, em seu nome, só os e-mails que você confirma no app. Não lê, não apaga e não altera e-mails da sua caixa.
- **Leitura (`gmail.readonly`), só se você ativar a opção do TCU:** o app busca apenas os e-mails com o assunto "[TCU] Acompanhamento Processual" para importar as movimentações. Os demais e-mails não são lidos nem guardados.
- **Identificação (`openid`, `userinfo.email`):** usamos o e-mail da conta Google para mostrar qual conta está conectada e para definir o remetente.

O uso de informações recebidas das APIs do Google segue a [Política de Dados do Usuário dos Serviços de API do Google](https://developers.google.com/terms/api-services-user-data-policy), incluindo os requisitos de Uso Limitado. Em especial, os dados do Google:

- são usados só para oferecer as funções descritas acima, visíveis para você no app;
- não são transferidos a terceiros, exceto quando necessário para essas funções, por exigência legal ou com seu consentimento;
- não são usados para publicidade nem para treinar modelos de inteligência artificial;
- não são lidos por pessoas, exceto com seu consentimento, por segurança ou por exigência legal.

Você pode desconectar a conta a qualquer momento em **Autenticações → Desconectar conta Google**, ou em [myaccount.google.com/permissions](https://myaccount.google.com/permissions). Ao desconectar, o token é revogado e apagado.

## 5. Compartilhamento e onde os dados ficam

Só compartilhamos dados com os fornecedores que fazem o serviço funcionar, dentro do necessário:

| Fornecedor | Para quê |
| --- | --- |
| Supabase | Banco de dados e login |
| Streamlit Community Cloud (Snowflake) | Hospedagem do app |
| Google | Login com Google e envio pelo Gmail, quando você conecta |
| Fontes públicas (CNJ/DataJud, DJEN, TCU) | Consulta de processos; recebem só o número consultado |

Alguns desses fornecedores podem guardar dados fora do Brasil. Nesses casos, a transferência segue o art. 33 da LGPD. Também podemos compartilhar dados por ordem judicial ou exigência legal.

## 6. Segurança e retenção

- Senhas de sistemas e o token do Gmail ficam **criptografados** no banco, com uma chave guardada fora dele.
- A comunicação com o app usa conexão segura (HTTPS).
- Cada escritório só acessa os próprios dados.

Guardamos os dados enquanto a conta estiver ativa. Ao excluir a conta no app (Configurações › Conta), os dados são apagados na hora. Pedidos de exclusão feitos por e-mail são atendidos em até **15 dias**. Fica só o que a lei exigir manter. Nenhum sistema é totalmente imune a incidentes. Se houver um incidente relevante, avisaremos os afetados e a ANPD, como manda a LGPD.

## 7. Seus direitos

Pela LGPD (art. 18), você pode pedir a qualquer momento:

- confirmação de que tratamos seus dados e acesso a eles;
- correção de dados incompletos ou errados;
- exclusão, anonimização ou bloqueio de dados desnecessários;
- portabilidade dos dados;
- informação sobre com quem compartilhamos;
- revogação do consentimento, quando ele for a base legal.

Se você é cliente de um escritório que usa o gestorjus, fale primeiro com o escritório, que é o controlador dos seus dados. Você também pode reclamar à Autoridade Nacional de Proteção de Dados (ANPD).

O gestorjus é destinado a profissionais e não é voltado a menores de 18 anos.

## 8. Alterações e contato

Podemos atualizar esta política. Mudanças relevantes serão avisadas no app ou por e-mail antes de valer.

Encarregado de dados (DPO) e contato: **Vinícius Silva Feijó**, gestorjussuporte@gmail.com.
