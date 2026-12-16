O gestorjus usa seus dados só para prestar o serviço de acompanhamento processual. Não vendemos dados, não exibimos anúncios e só acessamos o Gmail se você autorizar, para as funções descritas na seção 4.

## 1. Quem somos

O gestorjus é uma plataforma de gestão e acompanhamento processual para escritórios de advocacia, mantida por **Vinícius Silva Feijó**.

- Para os dados da sua conta, o gestorjus é o **controlador**, nos termos da Lei nº 13.709/2018 (LGPD).
- Para os dados de clientes e processos que o escritório cadastra, o escritório é o controlador e o gestorjus atua como **operador**, tratando esses dados só conforme as instruções do escritório.

## 2. Dados que coletamos

| Categoria | Exemplos | Origem |
| --- | --- | --- |
| Conta | Nome, e-mail, identificador da conta, cargo e número da OAB (opcionais) | Você, ou o login com Google |
| Escritório | Nome, CNPJ, endereço, telefone, áreas de atuação, porte, logotipo, membros da equipe e e-mails convidados | Você |
| Processos e CNPJs | Números, interessados, clientes, partes contrárias, responsáveis, valor da causa, observações e movimentações | Você e fontes públicas (CNJ/DataJud, DJEN, TCU) |
| Links e e-mails | Links de acesso, validade, e-mails de destinatários e modelos de e-mail | Você |
| Documentos | Arquivos PDF que você anexa a um processo ou CNPJ e o texto lido deles | Você |
| Gmail | Token de autorização e e-mail da conta conectada | Google, após sua autorização |
| Andamentos do SEI | Número, órgão, link de acesso e Lista de Andamentos dos processos que você envia e, no cadastro rápido, os dados do processo que você confere no formulário (tipo, interessado, forma e link de acesso, cliente, parte contrária e responsável) | Você, pela extensão do Chrome |
| Uso técnico | Registros de erro e de acesso necessários ao funcionamento | Gerados automaticamente |

**Links de acesso.** Um link de acesso externo do SEI pode abrir o processo sem senha. Ele fica visível para toda a equipe do escritório. O gestorjus não pede nem guarda as senhas dos sistemas dos órgãos.

**Extensão do Chrome (Captura do SEI).** O uso da extensão é opcional.

- **O que ela lê:** só a aba em que você clica no ícone dela. Dessa aba, lê a Lista de Andamentos, o cabeçalho e o endereço da página do processo.
- **O que ela consulta:** conectada, ao abrir num processo ela manda ao gestorjus o número dele, para saber se já está no painel. A resposta traz a lista de órgãos cadastrados pelo escritório, para sugerir o órgão no formulário.
- **O que ela envia:** os andamentos e o link do processo, só quando você clica em **Enviar ao gestorjus**. Se o processo ainda não estiver no painel, o botão é **Cadastrar e enviar andamentos**, e vão também os dados do formulário, que você confere antes.
- **Para onde vai:** só para o escritório ao qual você a conectou, com um código gerado no app. Os envios ficam numa caixa de entrada do escritório até o app importá-los, e são apagados na primeira importação feita depois de 30 dias. O que foi importado continua no processo.
- **O que fica no seu navegador:** só a conexão com o escritório. Desconectar na extensão ou no app (Configurações › Extensão do SEI) a invalida.

A extensão não guarda o seu histórico de navegação, não lê outras páginas e não pede senha. O uso das informações que ela recebe segue a [Política de Dados do Usuário da Chrome Web Store](https://developer.chrome.com/docs/webstore/program-policies/limited-use), incluindo os requisitos de Uso Limitado: servem só para as funções descritas aqui, não são vendidas nem usadas para publicidade ou análise de crédito, e não são lidas por pessoas, exceto com seu consentimento, por segurança ou por exigência legal.

Não coletamos dados sensíveis (art. 5º, II, da LGPD) de forma intencional. Não insira esse tipo de dado em campos livres e avalie, antes de anexar um documento, se ele precisa estar no gestorjus.

## 3. Como usamos os dados

Usamos os dados só para:

- criar e manter sua conta e a do escritório;
- consultar e organizar movimentações e prazos dos processos cadastrados;
- guardar os documentos que você anexa e gerar extratos e planilhas, quando você pedir;
- mostrar à equipe quais movimentações ainda não foram vistas por ninguém do escritório;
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

Você pode desconectar a conta a qualquer momento em **Links e E-mails › E-mails padrão › Desconectar**, ou em [myaccount.google.com/permissions](https://myaccount.google.com/permissions). Ao desconectar no app, o token é apagado e pedimos ao Google que o revogue.

## 5. Compartilhamento e onde os dados ficam

Só compartilhamos dados com os fornecedores que fazem o serviço funcionar, dentro do necessário:

| Fornecedor | Para quê |
| --- | --- |
| Supabase | Banco de dados e login |
| Streamlit Community Cloud (Snowflake) | Hospedagem do app |
| Google | Login com Google e Gmail, quando você conecta; fontes do site e do app (Google Fonts), que recebem o endereço IP do seu navegador |
| Fontes públicas (CNJ/DataJud, DJEN, TCU) | Consulta de processos e publicações; recebem só o número do processo ou o CNPJ consultado |

Alguns desses fornecedores podem guardar dados fora do Brasil. Nesses casos, a transferência segue o art. 33 da LGPD. Também podemos compartilhar dados por ordem judicial ou exigência legal.

## 6. Segurança e retenção

- O token do Gmail e os documentos anexados (o PDF e o texto lido dele) ficam **criptografados** no banco, com uma chave guardada fora dele.
- Da conexão da extensão, o banco guarda só um resumo criptográfico (hash), e não a chave que fica no seu navegador.
- A comunicação com o app usa conexão segura (HTTPS).
- Cada escritório só acessa os próprios dados. Dentro dele, toda a equipe vê os processos, links e documentos.

Guardamos os dados enquanto a conta estiver ativa. Ao excluir um processo ou CNPJ, os documentos anexados a ele também são apagados.

Você pode excluir a conta no app, em **Configurações › Conta**, e a exclusão acontece na hora:

- **Quem administra o escritório** apaga a própria conta e o escritório inteiro, com todos os dados, para toda a equipe.
- **Os demais membros** apagam só a própria conta. Os dados do escritório continuam com a equipe.

Pedidos de exclusão feitos por e-mail são atendidos em até **15 dias**. Fica só o que a lei exigir manter. Nenhum sistema é totalmente imune a incidentes. Se houver um incidente relevante, avisaremos os afetados e a ANPD, como manda a LGPD.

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
