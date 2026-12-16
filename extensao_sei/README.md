# Captura do SEI (extensão do Chrome)

Lê a Lista de Andamentos do processo aberto no SEI e, com um clique em **Enviar ao gestorjus**, manda
para o app. Os andamentos entram sozinhos no processo de mesmo número, em até 30 segundos.
O botão **Copiar para colar** continua como alternativa: copia no formato que o campo
**Colar andamentos do SEI → Importar** aceita (`gestorjus/regras/andamentos_sei.py`).

Se o processo ainda não está no painel, o popup oferece o **cadastro rápido**: um formulário curto, já
preenchido com o que a página diz (órgão, tipo, interessado, forma de acesso), e o botão **Cadastrar e
enviar andamentos**, que cadastra o processo e manda os andamentos de uma vez.

A extensão só lê a aba quando a pessoa clica no ícone (`activeTab`) e só envia os andamentos quando ela
clica em **Enviar ao gestorjus** (ou em **Cadastrar e enviar andamentos**). Conectada, ao abrir ela manda só o número do processo, para saber se
ele está cadastrado no painel.

## Como o envio funciona

O app (Streamlit) não recebe chamadas de fora, então a extensão grava numa caixa de entrada no banco
e o app busca de lá:

1. No app, **Configurações › Extensão do SEI › Gerar código de conexão**. O código é curto
   (ex.: `K7MQ-3XPD`, 8 letras e números sem 0/O, 1/I/L e U), vale por 60 segundos e uma vez; o banco
   guarda só o sha256 dele, em `public.codigos_extensao`.
2. Na extensão, **Conectar ao gestorjus** e digite o código. A extensão gera um token aleatório no
   navegador e chama `extensao.parear(codigo, token)`, que confere o código e cria a conexão com o
   sha256 do token. A extensão guarda a conexão em `chrome.storage.local`. O endereço do Supabase e a
   chave pública vêm de `config.js` (os mesmos `SUPABASE_URL` e `SUPABASE_PUBLISHABLE_KEY` do app).
3. Ao abrir num processo, a extensão pergunta a `extensao.verificar_processo` se o número está
   cadastrado no painel do escritório (lista de processos do SEI, comparando só os dígitos). A resposta
   traz também os órgãos do escritório e se já há um cadastro rápido esperando (`pendente`). Se o
   processo não estiver cadastrado, o popup mostra o cadastro rápido no lugar do envio (veja abaixo). A resposta de
   `receber_andamentos` traz o mesmo `cadastrado`. Se a conferência falhar (sem rede, gestorjus fora do
   ar, mais de 8 s), o popup diz que a conexão com o gestorjus falhou e oferece **Tentar de novo**, sem envio.
4. **Enviar ao gestorjus** chama `extensao.receber_andamentos` (Data API do Supabase, esquema `extensao`),
   que confere o token e grava em `public.capturas_sei`. O texto enviado é o mesmo do **Copiar**.
5. O app confere a caixa a cada 30 s (`gestorjus/regras/caixa_entrada.py`) e importa no processo de
   mesmo número (comparando só os dígitos). Sem processo cadastrado, a captura espera: entra quando o
   processo for cadastrado, ou é descartada em Configurações › Extensão do SEI.

### Cadastro rápido (migração 0010)

A extensão não grava na lista de processos do app (uma sessão aberta gravaria a lista dela por cima).
**Cadastrar e enviar andamentos** chama `extensao.cadastrar_processo`, que guarda a captura na mesma
caixa de entrada, com os dados do formulário na coluna `cadastro` (só as chaves conhecidas, texto curto;
o órgão é obrigatório). Ao conferir a caixa, o app vê que o número não está no painel, cria o processo
(`capturas_sei.processo_da_captura`), põe o órgão na lista se for novo e importa os andamentos. O id do
processo vem do id da captura: cada sessão aberta cria o mesmo processo e todas gravam a mesma lista.
Se ninguém estiver com o app aberto, o processo entra quando alguém abrir.

Com o processo **já no painel**, **Enviar ao gestorjus** usa a mesma função, só com órgão, forma de acesso e
link: o app importa os andamentos e guarda o link se o processo ainda não tiver um (`capturas_sei.completar_link`).

As sugestões do formulário estão em `cadastro.js` (testadas em `tests/test_extensao_cadastro.py`):
- **Forma de acesso**, pelo endereço: pesquisa pública (`md_pesq_…`) é Consulta pública; acesso externo
  é Restrito. Nos dois, o endereço da página fica como link de acesso. No SEI interno é Restrito, e o link é
  montado com o `id_procedimento`, sem o `infra_hash` da sessão: abre para quem tem login no SEI. A pessoa
  pode mudar o link no formulário.
- **Órgão**, de preferência como o escritório já cadastrou: o da página, se estiver na lista; senão o da
  lista que aparece no endereço (`sei.unb.br` → UnB); senão o da página; senão a sigla do endereço
  (`sei.cade.gov.br` → CADE).

As tabelas e funções estão em `migracoes/0007_captura_do_sei.sql`,
`migracoes/0008_extensao_codigo_curto_e_cadastro.sql`, `migracoes/0009_extensao_desconectar.sql` e
`migracoes/0010_extensao_cadastro_rapido.sql`
(**Desconectar** na extensão chama `extensao.desconectar`, que revoga a conexão no banco).

### Para ligar no Supabase (uma vez por projeto)

1. `python migrar.py` (aplica da 0007 à 0011). Aplique a 0011 **antes** de publicar o app novo: ele lê as
   colunas que ela cria na caixa de entrada. A extensão instalada não muda.
2. **Project Settings › Data API**: ligue a Data API e deixe em **Exposed schemas** só `extensao`
   (tire o `public`). As tabelas não ficam acessíveis de qualquer jeito (RLS sem políticas e sem
   permissão para `anon`), mas assim só as funções da extensão aparecem.

## Instalar para testar

1. `chrome://extensions` → ligue o **Modo do desenvolvedor**.
2. **Carregar sem compactação** → escolha esta pasta (`extensao_sei/`).
3. No gestorjus, gere o código em Configurações › Extensão do SEI.
4. Abra um processo no SEI (link de acesso externo), clique no ícone da extensão, em
   **Conectar ao gestorjus** (digite o código) e depois em **Enviar ao gestorjus**.

Depois de mudar um arquivo, clique em ↻ no cartão da extensão em `chrome://extensions`.

## Arquivos

- `ler_sei.js`: `lerSei(document)` lê a página; `formatarParaColar(dados)` monta o texto. Sem dependências.
- `config.js`: endereço do Supabase e chave pública do gestorjus (para testar com outro projeto, troque aqui).
- `conexao.js`: o pareamento pelo código curto (`conectar`) e as chamadas ao banco (`verificarProcesso`,
  `enviarAndamentos`, `cadastrarProcesso`).
- `cadastro.js`: o que o cadastro rápido sugere (órgão, forma de acesso e link) a partir da página.
- `popup.*`: a janelinha do ícone. Injeta `ler_sei.js` na aba ativa (em todos os frames, porque o SEI
  interno abre o processo dentro de iframes), mostra o processo e os botões Enviar e Copiar.
- `icones/`: o símbolo do gestorjus em 16, 32, 48 e 128 px, gerado de
  `assets/logo/gestorjus-simbolo-transparente-512.png` (recortado e centralizado num quadrado).

## Permissões (para a Chrome Web Store)

- `activeTab` e `scripting`: ler a aba do SEI quando a pessoa clica no ícone.
- `storage`: guardar a conexão com o escritório neste navegador.
- Sem `host_permissions`: o envio vai para a Data API do Supabase, que aceita chamadas de outras
  origens (CORS). A política de privacidade (`conteudo/legal/privacidade.md`) descreve o envio.

## Como a leitura foi conferida

- `tests/fixtures/sei/unb_acesso_externo.html`: HTML original de uma página de acesso externo do SEI
  da UnB, anonimizado. `tests/fixtures/sei/unb_acesso_externo.txt` é o texto que a extensão gera para ela.
- `tests/test_andamentos_sei.py::test_le_o_texto_copiado_pela_extensao` confere que o gestorjus lê esse texto,
  e `tests/test_capturas_sei.py` confere a importação do mesmo texto quando ele chega pelo envio.
- `lerSei` + `formatarParaColar` foram rodados pelo Claude in Chrome na fixture e na página real
  (com o SEI Pro instalado, que mexe no DOM), e o resultado bateu com o `.txt`.

Para conferir de novo na fixture: `python -m http.server 8799` na raiz do projeto, abra
`http://127.0.0.1:8799/tests/fixtures/sei/unb_acesso_externo.html` e, no console, rode o conteúdo de
`ler_sei.js` seguido de `formatarParaColar(lerSei(document))`.

Também conferido (07/12/2026) na pesquisa pública do CADE (SEI 5.0.6, `md_pesq_processo_exibir.php`),
processo 08700.005684/2026-06: os 176 andamentos vêm numa página só e todos saem no formato do `.txt`.
Lá o cabeçalho é `table#tblCabecalho` e não traz o órgão.

## Ainda não verificado

- O envio de ponta a ponta (extensão → Supabase → app), que depende da 0007 aplicada e da Data API
  ligada com o esquema `extensao`.
- SEI interno (usuário logado, histórico do processo).
- Órgãos onde a lista de andamentos seja paginada: aí só a página aberta seria lida.
