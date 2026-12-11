---
titulo: "IA sem sair do escritório: modelos abertos já rodam no próprio computador"
resumo: O Qwen4-35B-A3B, lançado em 4 de dezembro com licença livre, é o exemplo mais recente. Para quem lida com processos sigilosos, a vantagem é que os documentos não precisam ir para a nuvem.
tema: tecnologia
fonte: Hugging Face · Qwen 4
link: https://huggingface.co/blog/qwen4
legenda: Teclado iluminado de um notebook.
credito: Foto de Markus Petritz, em domínio público (CC0), via Wikimedia Commons
---
A equipe do **Qwen**, da Alibaba, publicou em **4 de dezembro de 2026** o **Qwen4-35B-A3B**, um modelo de inteligência artificial de **pesos abertos**: qualquer pessoa pode baixá-lo e rodá-lo no próprio computador, sem depender de um serviço na nuvem. A licença é a **Apache 2.0**, que permite uso comercial.

O nome explica a ideia. O modelo tem 35 bilhões de parâmetros, mas só cerca de 3 bilhões trabalham a cada palavra gerada. Por isso ele é bem mais leve do que o tamanho sugere. Ele lê textos, imagens e vídeos, e aceita textos muito longos: até cerca de um milhão de *tokens*, o bastante para um processo inteiro.

Na estreia, já havia versões compactadas para o **llama.cpp**, e a página do modelo indica o **Ollama**, dois programas gratuitos que rodam IA localmente.

## Não é o único

O **Gemma 4**, do Google, também tem licença Apache 2.0 e vem em vários tamanhos. Os menores foram pensados para rodar em notebooks e celulares, e o modelo atende mais de 35 idiomas. A escolha entre um modelo grande e um pequeno é uma troca entre qualidade da resposta e o computador necessário.

## Por que interessa ao escritório

- **Sigilo.** Rodando na máquina do escritório, petições, contratos e documentos de clientes não saem dali. É o ponto que a OAB tem destacado ao tratar do uso de IA na advocacia.
- **Custo previsível.** Não há assinatura por usuário nem cobrança por uso: o custo é o do computador.
- **Funciona sem internet.** O modelo continua respondendo mesmo fora do ar.

## O que ainda pesa

- **O computador.** Os fabricantes não publicam um requisito mínimo oficial. Testes publicados indicam que a versão compactada do Qwen4 pede 32 GB de memória ou mais. Modelos menores rodam em notebooks comuns, com respostas mais simples.
- **O português jurídico.** As páginas dos dois modelos não citam o português nominalmente entre os idiomas atendidos. Vale experimentar com documentos reais antes de confiar.
- **Os erros.** Um modelo local erra e inventa citações como qualquer outro. A revisão de um advogado continua obrigatória.

## Como começar

- **Instale um programa de IA local**, como o Ollama, e baixe um modelo pequeno para testar no computador que você já tem.
- **Comece por tarefas de baixo risco:** resumir documentos longos, organizar andamentos, fazer um primeiro rascunho.
- **Defina regras internas:** quais documentos podem ir para ferramentas na nuvem e quais só podem ser tratados na máquina do escritório.
