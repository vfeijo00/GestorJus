# Captura do SEI (extensão do Chrome)

Lê a Lista de Andamentos do processo aberto no SEI e copia no formato que o campo
**Colar andamentos do SEI → Importar** do gestorjus já aceita (`gestorjus/regras/andamentos_sei.py`).
Não envia nada para lugar nenhum: só lê a aba quando a pessoa clica no ícone (`activeTab`).

## Instalar para testar

1. `chrome://extensions` → ligue o **Modo do desenvolvedor**.
2. **Carregar sem compactação** → escolha esta pasta (`extensao_sei/`).
3. Abra um processo no SEI (link de acesso externo), clique no ícone da extensão e em **Copiar andamentos**.
4. No gestorjus, abra o processo, clique em **Abrir tabela**, cole em *Colar andamentos do SEI* e clique em **Importar**.

Depois de mudar um arquivo, clique em ↻ no cartão da extensão em `chrome://extensions`.

## Arquivos

- `ler_sei.js`: `lerSei(document)` lê a página; `formatarParaColar(dados)` monta o texto. Sem dependências.
- `popup.*`: a janelinha do ícone. Injeta `ler_sei.js` na aba ativa (em todos os frames, porque o SEI
  interno abre o processo dentro de iframes) e copia o texto.
- `icones/`: o símbolo do gestorjus em 16, 32, 48 e 128 px, gerado de
  `assets/logo/gestorjus-simbolo-transparente-512.png` (recortado e centralizado num quadrado).

## Como a leitura foi conferida

- `tests/fixtures/sei/unb_acesso_externo.html`: HTML original de uma página de acesso externo do SEI
  da UnB, anonimizado. `tests/fixtures/sei/unb_acesso_externo.txt` é o texto que a extensão gera para ela.
- `tests/test_andamentos_sei.py::test_le_o_texto_copiado_pela_extensao` confere que o gestorjus lê esse texto.
- `lerSei` + `formatarParaColar` foram rodados pelo Claude in Chrome na fixture e na página real
  (com o SEI Pro instalado, que mexe no DOM), e o resultado bateu com o `.txt`.

Para conferir de novo na fixture: `python -m http.server 8799` na raiz do projeto, abra
`http://127.0.0.1:8799/tests/fixtures/sei/unb_acesso_externo.html` e, no console, rode o conteúdo de
`ler_sei.js` seguido de `formatarParaColar(lerSei(document))`.

Também conferido (07/12/2026) na pesquisa pública do CADE (SEI 5.0.6, `md_pesq_processo_exibir.php`),
processo 08700.005684/2026-06: os 176 andamentos vêm numa página só e todos saem no formato do `.txt`.
Lá o cabeçalho é `table#tblCabecalho` e não traz o órgão.

## Ainda não verificado

- SEI interno (usuário logado, histórico do processo).
- Órgãos onde a lista de andamentos seja paginada: aí só a página aberta seria lida.
