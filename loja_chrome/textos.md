# Textos da Chrome Web Store

Para colar no painel do desenvolvedor. O título e o resumo vêm do `manifest.json` do pacote.

## Descrição

```
Leve os andamentos de um processo do SEI para o gestorjus com um clique. Se o processo ainda não estiver no seu painel, cadastre ali mesmo.

Como funciona
1. Conecte a extensão ao seu escritório, uma vez só: gere um código no gestorjus, em Configurações › Extensão do SEI, e digite na extensão.
2. Abra o processo no SEI do órgão (link de acesso externo, pesquisa pública ou SEI interno) e clique no ícone da extensão.
3. Clique em Enviar ao gestorjus. Com o gestorjus aberto, os andamentos e o link do processo aparecem em até 30 segundos.

Processo novo
Se o processo não estiver no seu painel, a extensão mostra um formulário curto, já preenchido com o que a página informa: órgão, tipo, interessado, forma de acesso e link. Confira os dados e clique em Cadastrar e enviar andamentos.

Prefere colar?
Para um processo que já está no painel, o botão Copiar para colar continua disponível.

Privacidade
A extensão lê só a aba aberta, e só quando você clica no ícone. Conectada, ela consulta o gestorjus com o número do processo, para saber se ele já está no seu painel. Os andamentos e os dados do processo só são enviados quando você clica em Enviar ou Cadastrar, e vão apenas para o escritório que você conectou. A conexão fica guardada neste navegador, e você pode desconectar quando quiser. A extensão não guarda o seu histórico de navegação e não pede a sua senha.

É preciso ter uma conta no gestorjus.
Esta extensão não é um produto oficial do SEI nem de nenhum órgão público.
```

## Imagens (1280 x 800), nesta ordem

1. `1-enviar.png`
2. `2-enviado.png`
3. `3-cadastro-rapido.png` (nova, no lugar de `3-nao-cadastrado.png`)
4. `4-conectar.png`

## Práticas de privacidade

**Finalidade única**

```
Enviar ao gestorjus os andamentos e os dados de um processo aberto no SEI, quando a pessoa clica na extensão.
```

**activeTab**

```
Ler a página do processo do SEI na aba aberta, só depois que a pessoa clica no ícone da extensão.
```

**scripting**

```
Executar, na aba em que a pessoa clicou, o script do próprio pacote que lê a Lista de Andamentos e o cabeçalho do processo.
```

**storage**

```
Guardar neste navegador a conexão com o escritório da pessoa no gestorjus, para ela não digitar o código a cada uso.
```

**Código remoto:** não usa. Todo o código está no pacote.

**Dados coletados:** confira se estão marcados:

- Informações de identificação pessoal: o nome do interessado, da parte contrária e do responsável pode ir no cadastro.
- Informações de autenticação: o código de conexão e o token do escritório.
- Conteúdo do site: andamentos, dados e link do processo.
