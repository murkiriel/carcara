# Qualidade e medidas

O que dá para esperar dos pacotes, com números. A primeira tabela é escrita pela própria publicação, a cada geração. O
resto é medido à mão e tem a data da medida.

## A geração publicada

<!-- medidas:start -->
Geração **2026-12-27-2ad27f3b**, feita em 2026-12-27 com dados do OpenStreetMap de 2026-12-27 (idade dos dados na geração: menos de um dia). A última coluna é a mudança no tamanho do pacote completo desde a geração anterior (`2026-12-20-50db748c`); uma queda de mais de 5% nos bytes ou nos tiles barra a publicação.

| Pacote | Completo | Leve | Tiles | Desde a anterior |
|---|---:|---:|---:|---:|
| Base (o país) | 44,4 MB |  | 2.295 | +0,1% |
| Acre (AC) | 62,6 MB | 20,2 MB | 165.980 | +0,3% |
| Alagoas (AL) | 35,8 MB | 10,2 MB | 31.765 | +0,1% |
| Amazonas (AM) | 214,8 MB | 64,7 MB | 1.455.690 | -0,5% |
| Amapá (AP) | 23,8 MB | 7,7 MB | 141.635 | -0,1% |
| Bahia (BA) | 297,2 MB | 77,4 MB | 562.894 | 0,0% |
| Ceará (CE) | 160,8 MB | 32,0 MB | 146.423 | +0,1% |
| Distrito Federal (DF) | 48,3 MB | 7,2 MB | 7.868 | 0,0% |
| Espírito Santo (ES) | 364,6 MB | 124,9 MB | 54.797 | 0,0% |
| Goiás (GO) | 186,6 MB | 51,6 MB | 355.106 | +0,2% |
| Maranhão (MA) | 113,7 MB | 28,3 MB | 324.222 | 0,0% |
| Minas Gerais (MG) | 599,3 MB | 184,6 MB | 616.660 | +0,2% |
| Mato Grosso do Sul (MS) | 112,1 MB | 29,7 MB | 385.183 | +0,1% |
| Mato Grosso (MT) | 235,3 MB | 60,1 MB | 886.897 | +0,3% |
| Pará (PA) | 207,3 MB | 56,3 MB | 1.165.728 | -0,1% |
| Paraíba (PB) | 76,8 MB | 21,5 MB | 62.521 | +0,7% |
| Pernambuco (PE) | 106,3 MB | 26,6 MB | 105.303 | +0,1% |
| Piauí (PI) | 116,3 MB | 25,3 MB | 248.897 | 0,0% |
| Paraná (PR) | 333,1 MB | 101,2 MB | 231.867 | +0,2% |
| Rio de Janeiro (RJ) | 117,5 MB | 32,1 MB | 57.532 | +0,1% |
| Rio Grande do Norte (RN) | 44,0 MB | 12,4 MB | 56.411 | +0,2% |
| Rondônia (RO) | 53,7 MB | 15,3 MB | 239.663 | 0,0% |
| Roraima (RR) | 39,1 MB | 11,8 MB | 220.303 | +0,1% |
| Rio Grande do Sul (RS) | 288,9 MB | 69,0 MB | 347.690 | 0,0% |
| Santa Catarina (SC) | 229,6 MB | 58,1 MB | 123.775 | 0,0% |
| Sergipe (SE) | 29,6 MB | 7,9 MB | 25.376 | 0,0% |
| São Paulo (SP) | 500,0 MB | 127,2 MB | 283.071 | +0,2% |
| Tocantins (TO) | 69,1 MB | 17,4 MB | 279.025 | 0,0% |
| **Soma dos 27** | 4,67 GB | 1,28 GB | | |
<!-- medidas:end -->

## O que é conferido antes de publicar

Se qualquer um destes falha, nada sai, e a geração anterior continua no ar:

- cada pacote é um PMTiles v3 válido, com o esquema e os zooms esperados, e a área do estado está coberta;
- os tiles abrem e têm as camadas do esquema;
- nenhum pacote perdeu mais de 5% dos tiles ou dos bytes em relação à geração publicada;
- o pacote de recursos tem todas as fontes e ícones, e cada estilo pronto só pede o que está nele;
- cada arquivo na release tem o tamanho e o sha256 que o catálogo diz.

Os detalhes estão em [`GERACAO.md`](GERACAO.md).

## Postos de combustível no mapa

Contados nos pacotes da geração `2026-12-27-2ad27f3b`, dentro do limite de cada unidade (2027-01-02):

| Unidade | Postos | Com nome |
|---|---:|---:|
| Distrito Federal | 313 | 217 |
| Sergipe | 266 | 227 |

São os postos que alguém desenhou no OpenStreetMap. **Não foram comparados com o cadastro da ANP**: não dá para
dizer quantos faltam.

## Leitura da tela

O contraste de cada estilo pronto está em [`ESTILOS.md`](ESTILOS.md#qual-usar).

## Onde o mapa fica devendo

- **Número de casa:** não está no mapa, por decisão.
- **Asfalto ou terra:** os tiles não dizem a superfície da via.
- **Relevo:** não há sombreamento nem curvas de nível.
- **Zoom:** os dados vão até o 15 (13 nos leves); dali em diante o mapa só é ampliado.
- **Atualidade:** os dados são os do OpenStreetMap no dia do build, e a geração é semanal. Obra recente pode não ter
  sido desenhada ainda.

## Comparado com outras formas de ter um mapa do Brasil sem internet

Consultado em 2027-01-02, nas páginas de cada projeto. Cada um resolve um problema diferente.

| Opção | Para o Brasil, o que se baixa | Relevo | Serve para |
|---|---|---|---|
| Carcará | um PMTiles por estado, pronto, em duas versões; 4,7 GB os 27 completos e 1,3 GB os leves | não | pôr o mapa dentro do seu aplicativo ou site |
| [Protomaps](https://docs.protomaps.com/basemaps/downloads) (a origem daqui) | o planeta inteiro, cerca de 120 GB ou mais; recortar o seu pedaço com a ferramenta `pmtiles` | à parte ([Mapterhorn](https://protomaps.com/blog/mapterhorn-terrain/)) | quem quer recortar outra área |
| [OpenFreeMap](https://github.com/hyperknot/openfreemap) | o planeta inteiro, para um servidor próprio (a partir de 300 GB de disco) | não | servir mapa na internet |
| [VersaTiles](https://download.versatiles.org/) | o planeta inteiro (vetor 62 GB, sombreamento 268 GB, curvas 24 GB); recortar pela ferramenta deles | sim | montar o próprio serviço, com relevo |
| [OpenAndroMaps](https://www.openandromaps.org/en/downloads/south-and-middle-america) | 4 regiões do Brasil em Mapsforge, de 0,4 a 1,7 GB cada | curvas de nível | aplicativos que leem Mapsforge (Locus Map, c:geo, OruxMaps e outros) |
| [Organic Maps](https://organicmaps.app/) | o mapa é baixado dentro do aplicativo, por região | sim | usar o mapa pronto, sem programar |

Quem só quer um aplicativo de mapa para a viagem, sem programar nada, está melhor servido pelo Organic Maps ou
parecido. O Carcará é para quem está montando o próprio aplicativo ou site.
