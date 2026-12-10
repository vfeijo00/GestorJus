# gestorjus

Piloto do gestorjus: acompanhamento de processos (SEI, TCU, DJe) e CNPJs para escritórios de advocacia,
feito em Streamlit, com banco Postgres no Supabase.

## Rodar

```
pip install -r requirements.txt
streamlit run streamlit_app.py
```

Os segredos ficam em `.streamlit/secrets.toml` (modelo em `secrets.toml.example`). Para atualizar o banco:
`python migrar.py --status` mostra o que falta e `python migrar.py` aplica.

## Pastas

```
streamlit_app.py      a entrada do app: login, menu e as páginas internas
migrar.py             aplica as migrações do banco
gestorjus/
  identidade.py       cores, fontes e a logo
  dados/              banco (db), configuração, login (autenticacao) e o estado salvo (persistencia)
  integracoes/        serviços de fora: DataJud, Comunica (DJEN), Gmail
  regras/             o que o app faz, sem tela: fontes dos itens, extrato em PDF, e-mails padrão,
                      andamentos do SEI, novidades, onboarding, exportação
  paginas/            telas e textos: site público, login, ajuda, tutoriais
assets/               CSS, JS e imagens usados pelas telas
conteudo/             matérias da newsletter (materias/) e Termos e Privacidade (legal/)
migracoes/            os SQL do banco, em ordem
extensao_sei/         extensão do navegador que copia os andamentos do SEI
tests/                testes (python -m pytest)
DESIGN.md             a identidade visual e onde cada coisa mora no código
```
