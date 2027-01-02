# Como ajudar o Carcará

Duas coisas ajudam muito: dizer onde o mapa ou o desenho saem errados e mandar código. Escreva com respeito e fale do
problema, não da pessoa; quem cuida do projeto faz isso no tempo livre.

## Achei um dado errado no mapa

O Carcará não edita o mapa: ele recorta por estado o que a Protomaps monta todo dia a partir do **OpenStreetMap**. Rua
que falta, nome errado, posto que fechou, prédio no lugar errado: o conserto é lá, e vale para todo mundo que usa o
OpenStreetMap.

1. Veja o lugar em [openstreetmap.org](https://www.openstreetmap.org/). A ferramenta de consulta (o ponto de
   interrogação) mostra como cada coisa está marcada.
2. Se o mapa de lá está errado, conserte: [como consertar](https://www.openstreetmap.org/fixthemap). A correção chega
   aqui na geração semanal seguinte.

Abra uma issue [aqui](https://github.com/Murkiriel/carcara/issues/new/choose) quando o OpenStreetMap está certo e o
pacote não: um tile que falta, um estado que não abre, um rótulo, um ícone ou um estilo pronto que desenha errado.

## Quero mandar código

O gerador é Python 3.12, na pasta `gerador/`:

```
cd gerador
python3.12 -m venv .venv && . .venv/bin/activate
pip install --require-hashes -r requirements-dev.txt
export CARCARA_PMTILES="$(python scripts/install_pmtiles.py --dest data/ferramentas)"
python -m unittest discover -s tests -t .
python -m ruff check --config ruff.toml . ../exemplos
python -m mypy
```

Os estilos prontos saem de `gerador/estilos/gerar.mjs` (Node): `npm ci --ignore-scripts && node gerar.mjs`.

- Um conserto vem com um teste que falhava antes dele. Nenhum teste usa a internet.
- Número em documento é medido, com a data.
- Comentários, documentos e mensagens em português simples; nomes no código em inglês.
- Nenhum dado pessoal: nem no código, nem nos testes, nem nas amostras.
- Não edite o `catalogo.json` nem as partes do README entre marcadores: o gerador os escreve.

## O que não entra

- Mudança no nome, no formato ou no sentido de um arquivo já publicado: há aplicativos que os leem.
- Edição do conteúdo dos tiles: o mapa sai como a Protomaps o publica.
- Dado com licença que não combine com a ODbL, ou copiado de serviço fechado.

---

**English.** Bug reports and pull requests are welcome, in Portuguese or English. Wrong or missing map data comes from
OpenStreetMap: please [fix it there](https://www.openstreetmap.org/fixthemap); it reaches these packs in the next weekly
build. For code, run the commands above from `gerador/` (Python 3.12); every fix needs a test that failed before it. We
don't change the names, format or meaning of published files.
