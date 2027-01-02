# Carcará — mapa base do Brasil por estado, para uso offline

[![gerar](https://github.com/Murkiriel/carcara/actions/workflows/gerar.yml/badge.svg)](https://github.com/Murkiriel/carcara/actions/workflows/gerar.yml)
[![testes](https://github.com/Murkiriel/carcara/actions/workflows/testes.yml/badge.svg)](https://github.com/Murkiriel/carcara/actions/workflows/testes.yml)
**[Release mais recente](https://github.com/Murkiriel/carcara/releases/latest)** · dados [ODbL 1.0](LICENSE) · código [MIT](gerador/LICENSE)

**O mapa do Brasil em arquivos prontos, um por estado, para usar sem internet.** Ruas, rodovias, água, prédios e
pontos de interesse do OpenStreetMap, em [PMTiles](https://docs.protomaps.com/pmtiles/), com estilos para dirigir de
dia e de noite. É para quem está fazendo um aplicativo ou um site de mapa e não quer montar a própria geração. Sai de
novo todo domingo, sem conta, sem chave e sem cobrança.

![O mesmo trecho da Asa Sul, em Brasília, nos estilos para dirigir de dia e de noite, com os postos](docs/img/mapa.png)

<sub>Brasília, com os estilos `dirigir-dia` e `dirigir-noite` (no pacote de recursos a partir da primeira geração depois
de 2027-01-02). Dados © colaboradores do OpenStreetMap e © ESA WorldCover.</sub>

> **Aviso.** Os dados vêm do OpenStreetMap e podem estar incompletos ou errados.

## Baixar e usar

**Ver um estado no navegador**, no seu computador (Python 3, sem instalar nada):

```
curl -LO https://raw.githubusercontent.com/Murkiriel/carcara/main/exemplos/view_map.py
python3 view_map.py DF
```

Baixa o pacote do Distrito Federal, a base e os recursos (cerca de 99 MB), confere o sha256 de cada um e abre
`http://127.0.0.1:8000`. Depois da primeira vez, funciona sem internet.

| Quero | Como |
|---|---|
| Um estado num arquivo | `https://github.com/Murkiriel/carcara/releases/latest/download/carcara-DF.pmtiles` (troque a sigla; `carcara-DF-leve.pmtiles` é o pequeno) |
| O país em zoom baixo, as fontes, ícones e estilos | `carcara-base.pmtiles` e `carcara-recursos.tar.gz`, no mesmo endereço |
| Num aplicativo Android | [`exemplos/android`](exemplos/android/OfflineMapActivity.kt) (compila; não foi rodado num aparelho) e [`docs/CONSUMO.md`](docs/CONSUMO.md) |
| No Project N.O.M.A.D. | [`docs/NOMAD.md`](docs/NOMAD.md) |
| Um aplicativo que se atualiza sozinho | o [`catalogo.json`](catalogo.json), com o endereço, o tamanho e o sha256 de cada arquivo |
| Escolher o estado à mão | a [tabela abaixo](#baixar-por-estado) |

**Num site, o endereço da release não serve.** O GitHub não manda o cabeçalho que permite a uma página de outro
endereço ler o arquivo (CORS, conferido em 2027-01-02): o navegador bloqueia. Baixe o arquivo e sirva do seu servidor
ou de um armazenamento que aceite pedidos por faixa (`Range`) e CORS. Aplicativo, script e linha de comando baixam
direto, sem esse limite.

### Usar

1. Leia o `catalogo.json` e escolha os pacotes pelo `bbox`: os estados por onde vai passar, a base para o resto do
   país, e os recursos.
2. Confira que a versão maior de `tileset.version` é uma que os seus estilos conhecem (hoje, a 4).
3. Baixe cada arquivo de `release_url` + `file` e confira o `sha256`. Num programa, use o `release_url` do
   catálogo: o endereço `releases/latest` serve para baixar à mão, mas pode trocar de geração entre um arquivo e
   outro.
4. Use o `.pmtiles` como veio, sem extrair nada. No MapLibre (Android desde a versão 11.7.0, e na web com a
   biblioteca `pmtiles`), basta prefixar o endereço da fonte:

   ```json
   { "sources": { "mapa": { "type": "vector", "url": "pmtiles://file:///caminho/para/carcara-GO.pmtiles" } } }
   ```

5. Mostre o crédito do campo `attribution`.

Mais de um estado ao mesmo tempo (um servidor local é o caminho recomendado), zooms, estilos, ícones e fontes:
[`docs/CONSUMO.md`](docs/CONSUMO.md).

### Baixar por estado

<!-- downloads:start -->
Geração **2026-12-27-2ad27f3b**: build da Protomaps de 2026-12-27, com dados do OpenStreetMap de 2026-12-27, no esquema 4.15.2. Confira o sha256 de cada arquivo pelo [`catalogo.json`](catalogo.json).

Ícones e fontes: [carcara-recursos.tar.gz](https://github.com/murkiriel/carcara/releases/download/2026-12-27-2ad27f3b/carcara-recursos.tar.gz) (6,3 MB).

| Pacote | Completo (até o zoom 15) | Tamanho | Leve (até o zoom 13) | Tamanho |
|---|---|---:|---|---:|
| **Base** (o país até o zoom 9) | [carcara-base.pmtiles](https://github.com/murkiriel/carcara/releases/download/2026-12-27-2ad27f3b/carcara-base.pmtiles) | 44,4 MB |  |  |
| Acre (AC) | [carcara-AC.pmtiles](https://github.com/murkiriel/carcara/releases/download/2026-12-27-2ad27f3b/carcara-AC.pmtiles) | 62,6 MB | [carcara-AC-leve.pmtiles](https://github.com/murkiriel/carcara/releases/download/2026-12-27-2ad27f3b/carcara-AC-leve.pmtiles) | 20,2 MB |
| Alagoas (AL) | [carcara-AL.pmtiles](https://github.com/murkiriel/carcara/releases/download/2026-12-27-2ad27f3b/carcara-AL.pmtiles) | 35,8 MB | [carcara-AL-leve.pmtiles](https://github.com/murkiriel/carcara/releases/download/2026-12-27-2ad27f3b/carcara-AL-leve.pmtiles) | 10,2 MB |
| Amapá (AP) | [carcara-AP.pmtiles](https://github.com/murkiriel/carcara/releases/download/2026-12-27-2ad27f3b/carcara-AP.pmtiles) | 23,8 MB | [carcara-AP-leve.pmtiles](https://github.com/murkiriel/carcara/releases/download/2026-12-27-2ad27f3b/carcara-AP-leve.pmtiles) | 7,7 MB |
| Amazonas (AM) | [carcara-AM.pmtiles](https://github.com/murkiriel/carcara/releases/download/2026-12-27-2ad27f3b/carcara-AM.pmtiles) | 214,8 MB | [carcara-AM-leve.pmtiles](https://github.com/murkiriel/carcara/releases/download/2026-12-27-2ad27f3b/carcara-AM-leve.pmtiles) | 64,7 MB |
| Bahia (BA) | [carcara-BA.pmtiles](https://github.com/murkiriel/carcara/releases/download/2026-12-27-2ad27f3b/carcara-BA.pmtiles) | 297,2 MB | [carcara-BA-leve.pmtiles](https://github.com/murkiriel/carcara/releases/download/2026-12-27-2ad27f3b/carcara-BA-leve.pmtiles) | 77,4 MB |
| Ceará (CE) | [carcara-CE.pmtiles](https://github.com/murkiriel/carcara/releases/download/2026-12-27-2ad27f3b/carcara-CE.pmtiles) | 160,8 MB | [carcara-CE-leve.pmtiles](https://github.com/murkiriel/carcara/releases/download/2026-12-27-2ad27f3b/carcara-CE-leve.pmtiles) | 32,0 MB |
| Distrito Federal (DF) | [carcara-DF.pmtiles](https://github.com/murkiriel/carcara/releases/download/2026-12-27-2ad27f3b/carcara-DF.pmtiles) | 48,3 MB | [carcara-DF-leve.pmtiles](https://github.com/murkiriel/carcara/releases/download/2026-12-27-2ad27f3b/carcara-DF-leve.pmtiles) | 7,2 MB |
| Espírito Santo (ES) | [carcara-ES.pmtiles](https://github.com/murkiriel/carcara/releases/download/2026-12-27-2ad27f3b/carcara-ES.pmtiles) | 364,6 MB | [carcara-ES-leve.pmtiles](https://github.com/murkiriel/carcara/releases/download/2026-12-27-2ad27f3b/carcara-ES-leve.pmtiles) | 124,9 MB |
| Goiás (GO) | [carcara-GO.pmtiles](https://github.com/murkiriel/carcara/releases/download/2026-12-27-2ad27f3b/carcara-GO.pmtiles) | 186,6 MB | [carcara-GO-leve.pmtiles](https://github.com/murkiriel/carcara/releases/download/2026-12-27-2ad27f3b/carcara-GO-leve.pmtiles) | 51,6 MB |
| Maranhão (MA) | [carcara-MA.pmtiles](https://github.com/murkiriel/carcara/releases/download/2026-12-27-2ad27f3b/carcara-MA.pmtiles) | 113,7 MB | [carcara-MA-leve.pmtiles](https://github.com/murkiriel/carcara/releases/download/2026-12-27-2ad27f3b/carcara-MA-leve.pmtiles) | 28,3 MB |
| Mato Grosso (MT) | [carcara-MT.pmtiles](https://github.com/murkiriel/carcara/releases/download/2026-12-27-2ad27f3b/carcara-MT.pmtiles) | 235,3 MB | [carcara-MT-leve.pmtiles](https://github.com/murkiriel/carcara/releases/download/2026-12-27-2ad27f3b/carcara-MT-leve.pmtiles) | 60,1 MB |
| Mato Grosso do Sul (MS) | [carcara-MS.pmtiles](https://github.com/murkiriel/carcara/releases/download/2026-12-27-2ad27f3b/carcara-MS.pmtiles) | 112,1 MB | [carcara-MS-leve.pmtiles](https://github.com/murkiriel/carcara/releases/download/2026-12-27-2ad27f3b/carcara-MS-leve.pmtiles) | 29,7 MB |
| Minas Gerais (MG) | [carcara-MG.pmtiles](https://github.com/murkiriel/carcara/releases/download/2026-12-27-2ad27f3b/carcara-MG.pmtiles) | 599,3 MB | [carcara-MG-leve.pmtiles](https://github.com/murkiriel/carcara/releases/download/2026-12-27-2ad27f3b/carcara-MG-leve.pmtiles) | 184,6 MB |
| Pará (PA) | [carcara-PA.pmtiles](https://github.com/murkiriel/carcara/releases/download/2026-12-27-2ad27f3b/carcara-PA.pmtiles) | 207,3 MB | [carcara-PA-leve.pmtiles](https://github.com/murkiriel/carcara/releases/download/2026-12-27-2ad27f3b/carcara-PA-leve.pmtiles) | 56,3 MB |
| Paraíba (PB) | [carcara-PB.pmtiles](https://github.com/murkiriel/carcara/releases/download/2026-12-27-2ad27f3b/carcara-PB.pmtiles) | 76,8 MB | [carcara-PB-leve.pmtiles](https://github.com/murkiriel/carcara/releases/download/2026-12-27-2ad27f3b/carcara-PB-leve.pmtiles) | 21,5 MB |
| Paraná (PR) | [carcara-PR.pmtiles](https://github.com/murkiriel/carcara/releases/download/2026-12-27-2ad27f3b/carcara-PR.pmtiles) | 333,1 MB | [carcara-PR-leve.pmtiles](https://github.com/murkiriel/carcara/releases/download/2026-12-27-2ad27f3b/carcara-PR-leve.pmtiles) | 101,2 MB |
| Pernambuco (PE) | [carcara-PE.pmtiles](https://github.com/murkiriel/carcara/releases/download/2026-12-27-2ad27f3b/carcara-PE.pmtiles) | 106,3 MB | [carcara-PE-leve.pmtiles](https://github.com/murkiriel/carcara/releases/download/2026-12-27-2ad27f3b/carcara-PE-leve.pmtiles) | 26,6 MB |
| Piauí (PI) | [carcara-PI.pmtiles](https://github.com/murkiriel/carcara/releases/download/2026-12-27-2ad27f3b/carcara-PI.pmtiles) | 116,3 MB | [carcara-PI-leve.pmtiles](https://github.com/murkiriel/carcara/releases/download/2026-12-27-2ad27f3b/carcara-PI-leve.pmtiles) | 25,3 MB |
| Rio de Janeiro (RJ) | [carcara-RJ.pmtiles](https://github.com/murkiriel/carcara/releases/download/2026-12-27-2ad27f3b/carcara-RJ.pmtiles) | 117,5 MB | [carcara-RJ-leve.pmtiles](https://github.com/murkiriel/carcara/releases/download/2026-12-27-2ad27f3b/carcara-RJ-leve.pmtiles) | 32,1 MB |
| Rio Grande do Norte (RN) | [carcara-RN.pmtiles](https://github.com/murkiriel/carcara/releases/download/2026-12-27-2ad27f3b/carcara-RN.pmtiles) | 44,0 MB | [carcara-RN-leve.pmtiles](https://github.com/murkiriel/carcara/releases/download/2026-12-27-2ad27f3b/carcara-RN-leve.pmtiles) | 12,4 MB |
| Rio Grande do Sul (RS) | [carcara-RS.pmtiles](https://github.com/murkiriel/carcara/releases/download/2026-12-27-2ad27f3b/carcara-RS.pmtiles) | 288,9 MB | [carcara-RS-leve.pmtiles](https://github.com/murkiriel/carcara/releases/download/2026-12-27-2ad27f3b/carcara-RS-leve.pmtiles) | 69,0 MB |
| Rondônia (RO) | [carcara-RO.pmtiles](https://github.com/murkiriel/carcara/releases/download/2026-12-27-2ad27f3b/carcara-RO.pmtiles) | 53,7 MB | [carcara-RO-leve.pmtiles](https://github.com/murkiriel/carcara/releases/download/2026-12-27-2ad27f3b/carcara-RO-leve.pmtiles) | 15,3 MB |
| Roraima (RR) | [carcara-RR.pmtiles](https://github.com/murkiriel/carcara/releases/download/2026-12-27-2ad27f3b/carcara-RR.pmtiles) | 39,1 MB | [carcara-RR-leve.pmtiles](https://github.com/murkiriel/carcara/releases/download/2026-12-27-2ad27f3b/carcara-RR-leve.pmtiles) | 11,8 MB |
| Santa Catarina (SC) | [carcara-SC.pmtiles](https://github.com/murkiriel/carcara/releases/download/2026-12-27-2ad27f3b/carcara-SC.pmtiles) | 229,6 MB | [carcara-SC-leve.pmtiles](https://github.com/murkiriel/carcara/releases/download/2026-12-27-2ad27f3b/carcara-SC-leve.pmtiles) | 58,1 MB |
| São Paulo (SP) | [carcara-SP.pmtiles](https://github.com/murkiriel/carcara/releases/download/2026-12-27-2ad27f3b/carcara-SP.pmtiles) | 500,0 MB | [carcara-SP-leve.pmtiles](https://github.com/murkiriel/carcara/releases/download/2026-12-27-2ad27f3b/carcara-SP-leve.pmtiles) | 127,2 MB |
| Sergipe (SE) | [carcara-SE.pmtiles](https://github.com/murkiriel/carcara/releases/download/2026-12-27-2ad27f3b/carcara-SE.pmtiles) | 29,6 MB | [carcara-SE-leve.pmtiles](https://github.com/murkiriel/carcara/releases/download/2026-12-27-2ad27f3b/carcara-SE-leve.pmtiles) | 7,9 MB |
| Tocantins (TO) | [carcara-TO.pmtiles](https://github.com/murkiriel/carcara/releases/download/2026-12-27-2ad27f3b/carcara-TO.pmtiles) | 69,1 MB | [carcara-TO-leve.pmtiles](https://github.com/murkiriel/carcara/releases/download/2026-12-27-2ad27f3b/carcara-TO-leve.pmtiles) | 17,4 MB |
<!-- downloads:end -->

## Situação

<!-- situacao:start -->
| Item | Como está |
|---|---|
| Geração publicada | `2026-12-27-2ad27f3b`: build da Protomaps de 2026-12-27, dados do OpenStreetMap de 2026-12-27, esquema 4.15.2. A mais recente está sempre em [Baixar e usar](#baixar-e-usar) e no `built_at` do [`catalogo.json`](catalogo.json) |
| Próxima geração | Domingo, 2027-01-03: uma por semana ([Geração e reprodutibilidade](#geração-e-reprodutibilidade)) |
| Pacotes | 56 arquivos por geração, cerca de 6,0 GB com os leves, mais o `LICENCA-DADOS.txt` com a licença e a atribuição; os 27 completos somam cerca de 4,7 GB, o maior (MG) 599 MB |
| Gerações no ar | As 12 mais recentes (uma por semana, cerca de 3 meses) |
| Formato | PMTiles, esquema Protomaps v4; catálogo no `schema` 1 |
| Repositório | Público desde 2026-10-05 |
<!-- situacao:end -->

## Estilos prontos

Vão dentro do `carcara-recursos.tar.gz`, em `styles/`, com rótulos em português. **Para dirigir:** `dirigir-dia` e
`dirigir-noite`, com as vias em destaque, o número das rodovias, os postos e os prédios planos (contraste das vias
contra o chão de 3,8 a 8,7; nos outros, de 1,1 a 1,8). **Para desenhar dados por cima:** `light`, `dark`, `white`,
`grayscale` e `black`, discretos, com prédios em 3D. Como usar: [`docs/ESTILOS.md`](docs/ESTILOS.md).

## Formato

| Pacote | Conteúdo | Zoom |
|---|---|---|
| `carcara-base.pmtiles` | O Brasil inteiro em zoom baixo, para onde não há estado instalado | 0 a 9 |
| `carcara-<UF>.pmtiles` | Um por estado e o DF: todos os tiles que tocam o polígono da UF no IBGE, com ~5 km de margem; funciona sozinho | 0 a 15 |
| `carcara-<UF>-leve.pmtiles` | O mesmo estado sem os zooms 14 e 15 (cerca de 27% do tamanho do completo) | 0 a 13 |
| `carcara-recursos.tar.gz` | Ícones (`sprites/v4/`) e fontes (`fonts/`) da mesma versão do esquema, no formato que o MapLibre procura; estilos prontos (`styles/`) e as folhas de ícones deles, com os de posto de combustível e de prefeitura (`sprites/carcara-v4/`) | — |

Os tiles são MVT compactados com gzip, no esquema do basemap da Protomaps, versão 4 (nove camadas: `earth`,
`landcover`, `landuse`, `water`, `buildings`, `boundaries`, `roads`, `places` e `pois`). Servem os estilos prontos
da Protomaps (`@protomaps/basemaps` 4.x) e qualquer estilo escrito contra essas camadas.

O `catalogo.json` (`"schema": 1`) traz a geração (`build_id`, `built_at`, `generator_commit`), o esquema dos tiles
(`tileset.version`), a origem (`source`, com o b3sum do build), o `release_url`, a `attribution` e, para a base, cada
estado e os recursos, o `file`, os `bytes` e o `sha256`. Todas as chaves estão em
[`docs/ARQUITETURA.md`](docs/ARQUITETURA.md#catalogojson).

**Coordenadas e ordem do `bbox`.** O `bbox` e o `bbox_tiles` de cada pacote vêm em graus decimais no WGS84
(EPSG:4326), com a **latitude primeiro**: `[lat_min, lon_min, lat_max, lon_max]` (no DF,
`[-16.05, -48.29, -15.5, -47.3]`). É o contrário do GeoJSON e do cabeçalho do PMTiles, que põem a longitude
primeiro: não passe o `bbox` direto para uma biblioteca de GeoJSON. A ordem fica assim no `schema` 1
([`docs/DECISOES.md`](docs/DECISOES.md), D13).

## Cobertura e limitações

- **O Brasil inteiro**: as 27 UFs, recortadas pela malha oficial do IBGE, e a base com o país até o zoom 9. O tile
  de divisa vem inteiro nos dois pacotes vizinhos.
- **Nada acima do zoom 15**: quem desenha amplia o tile do 15. Com o pacote leve, o detalhe de rua para no zoom 13.
- **Só o que a Protomaps publica.** Os pacotes não acrescentam nada ao esquema: não há atributo de superfície da via
  (pavimentada ou não), e a documentação cita camadas (`transit`, `physical_point`) que não aparecem nos tiles desta
  versão.
- **Recursos incompletos na origem:** só as fontes Noto Sans Regular, Medium e Italic (um estilo que peça outra fica
  sem rótulos), e as folhas de ícones da origem (`sprites/v4/`) não têm posto de combustível nem prefeitura
  (`townhall`). Esses dois, desenhados pelo projeto, estão nas folhas de `sprites/carcara-v4/`.
- **Os dados são os do OpenStreetMap do dia do build**, com as lacunas e os erros dele.
- **Um pacote por estado, não por cidade**: o menor completo (AP) tem cerca de 24 MB; o maior (MG), cerca de
  600 MB.

## Geração e reprodutibilidade

| Item | Como é |
|---|---|
| Gerador | Python, em [`gerador/`](gerador/README.md): recorta o build da Protomaps por estado, passa a geração pelas nove travas de validação, monta o catálogo e publica ([`docs/GERACAO.md`](docs/GERACAO.md)) |
| Origem dos tiles | Só o recorte do build da Protomaps (etapa A; a geração própria, etapa B, não está planejada: [`docs/DECISOES.md`](docs/DECISOES.md), D6) |
| Cadência | Uma geração nova toda semana, no domingo, pelo GitHub Actions (disparos às 03:17 e 09:17 de Brasília); se o domingo falhar, os dias seguintes tentam de novo |
| Se a geração falhar | A geração publicada continua no ar e fica aberta uma [issue](https://github.com/Murkiriel/carcara/issues) "Geração falhando" até a próxima dar certo; se a publicada passar de 9 dias por qualquer motivo, abre também a "Publicação parada"; e, se um arquivo dela sumir ou mudar, a "Release diferente do catálogo" |
| Gerações guardadas | As 12 mais recentes, como releases; as anteriores são apagadas, e os links delas deixam de funcionar |

**Só a geração corrente é reproduzível.** Refazer uma geração exige o mesmo build da Protomaps, que guarda os builds
por cerca de 7 dias; o projeto não os arquiva. Ficam registrados, para conferir: o b3sum e o endereço do build
(`source` do catálogo), o `generator_commit` e o sha256 de cada pacote. O resto é fixo no repositório: o Python 3.12,
as dependências travadas com hash (`gerador/requirements.in` → `gerador/requirements.txt`, instaladas com
`pip install --require-hashes`), as actions fixadas pelo SHA do commit, a ferramenta `pmtiles` com o sha256 conferido,
a malha do IBGE versionada e a imagem `ubuntu-24.04`. Com o mesmo build, o recorte sai idêntico byte a byte
([`docs/GERACAO.md`](docs/GERACAO.md#reprodutibilidade)).

## Licença e atribuição

Os **pacotes** são uma base derivada do OpenStreetMap, distribuída sob a **Open Database License (ODbL) 1.0** (texto
em [`LICENSE`](LICENSE)). Os tiles vêm do build da Protomaps, que também é ODbL.

- Cite "© colaboradores do OpenStreetMap".
- Se você publicar uma base derivada destes pacotes, ela precisa manter a ODbL.
- A camada `landcover` (zooms 0 a 7) é derivada do ESA WorldCover, sob **CC BY 4.0**: cite "© ESA WorldCover project
  2020 / Contains modified Copernicus Sentinel data (2020) processed by ESA WorldCover consortium".
- Pacote de recursos: fontes Noto Sans sob a SIL Open Font License; ícones derivados de um conjunto MIT; estilos
  prontos gerados pelo `@protomaps/basemaps` (código BSD-3, desenho CC0), com os ícones próprios sob MIT.
- Recorte por estado: malha das UFs do IBGE, que ele publica sob licença compatível com a **CC BY 4.0**
  ([nota metodológica](https://biblioteca.ibge.gov.br/visualizacao/livros/liv102169.pdf), p. 8). A cópia do repositório
  (`gerador/ibge_malha_uf.json`) é a da API de malhas, sem mudança; os pacotes não levam os limites dela.

O texto completo do crédito está no `attribution` do `catalogo.json`, e cada release leva também um
`LICENCA-DADOS.txt`, com a licença e a atribuição. Detalhes em
[`docs/ARQUITETURA.md`](docs/ARQUITETURA.md#licenças-e-crédito).

O **código** (pasta `gerador/`) é **MIT** ([`gerador/LICENSE`](gerador/LICENSE)).

## Por que existe

A Protomaps publica todo dia o mapa do planeta num arquivo só, de mais de 100 GB. Para ter um estado sem internet é
preciso recortar esse arquivo (ou gerar tudo de novo) e repetir a cada atualização. Aqui o recorte já está feito:

| Tile a tile, direto do build público | Com os pacotes |
|---|---|
| Centenas de milhares de pedidos por estado | Um arquivo por estado |
| Estado inteiro só até o zoom 13, na prática | Zoom 15 no estado inteiro |
| Depende de um endereço público sem garantia | Arquivo de release, com sha256 |
| Ícones e fontes vêm de outro servidor, no primeiro uso | Pacote de recursos da mesma geração |

Como ele se compara com outras formas de ter um mapa offline: [`docs/QUALIDADE.md`](docs/QUALIDADE.md).

## Documentos

| Documento | O que tem |
|---|---|
| [`docs/CONSUMO.md`](docs/CONSUMO.md) | Como um aplicativo ou site lê os pacotes |
| [`docs/ESTILOS.md`](docs/ESTILOS.md) | Os estilos prontos: qual usar, como trocar os endereços e como combinar a base com os estados |
| [`docs/QUALIDADE.md`](docs/QUALIDADE.md) | Tamanhos por estado, o que é conferido, onde o mapa fica devendo e a comparação com outras opções |
| [`docs/NOMAD.md`](docs/NOMAD.md) | Os pacotes no Project N.O.M.A.D. |
| [`exemplos/`](exemplos) | O visualizador no navegador e o trecho para Android |
| [`docs/ARQUITETURA.md`](docs/ARQUITETURA.md) | Pacotes, zooms, recorte por estado, `catalogo.json`, releases, estrutura do repositório, licenças |
| [`docs/CATALOGO.md`](docs/CATALOGO.md#carcara) | O contrato de catálogo comum aos quatro geradores irmãos (v1), com o esquema JSON |
| [`docs/GERACAO.md`](docs/GERACAO.md) | Como os pacotes são gerados, validação, agendamento, publicação e reprodutibilidade |
| [`docs/DECISOES.md`](docs/DECISOES.md) | O que foi decidido, o que é só proposta, e as alternativas descartadas |
| [`gerador/FONTES.md`](gerador/FONTES.md) | Fontes externas: o que foi conferido, quando e onde |
| [`gerador/PENDENCIAS.md`](gerador/PENDENCIAS.md) | O que está em aberto, o que não foi conferido e os riscos |
| [`gerador/MEDICOES.md`](gerador/MEDICOES.md) | As medições que decidiram o desenho |
| [`CONTRIBUTING.md`](CONTRIBUTING.md) · [`SECURITY.md`](SECURITY.md) | Como ajudar, as convenções do código e como avisar de uma falha |

## Projetos irmãos

Quatro geradores independentes de dados abertos do Brasil para uso offline, um pacote por UF:

- **Carcará** (este): o mapa base, em PMTiles.
- [**Andorinha**](https://github.com/Murkiriel/andorinha): as rotas, em tiles do Valhalla.
- [**Sabiá**](https://github.com/Murkiriel/sabia): a busca de lugares e endereços, em SQLite.
- [**Pardal**](https://github.com/Murkiriel/pardal): os radares e os limites de velocidade, em CSV, GeoJSON, KML, GPX
  e SQLite.

Os quatro dividem o país nas mesmas 27 UFs, pelos limites do IBGE, e publicam um `catalogo.json` com o `sha256` de
cada arquivo e o `bbox` de cada UF em `[lat_min, lon_min, lat_max, lon_max]`, no WGS84. Carcará, Andorinha e Sabiá
seguem o mesmo molde de catálogo e de release (`schema` 1, `build_id` como etiqueta da release, `release_url`,
`base` e `states`) e dão o mesmo `bbox` para cada UF; o catálogo do Pardal tem formato próprio (`ufs`).

## English

**Carcará** publishes an **offline vector basemap of Brazil** as [PMTiles](https://docs.protomaps.com/pmtiles/) in the
Protomaps basemap schema (v4): a base pack (the whole country up to zoom 9), one pack per state (up to zoom 15, plus a
light version up to zoom 13) and a resources pack (sprites, fonts and ready MapLibre styles, including day and night
driving styles). The packs are cut every week, on Sunday, from the daily Protomaps build of OpenStreetMap and published
as GitHub release assets, indexed by [`catalogo.json`](catalogo.json) (sizes, sha256 and a `bbox` per pack, WGS84,
latitude first: `[lat_min, lon_min, lat_max, lon_max]`, unlike GeoJSON). Permanent links:
`releases/latest/download/carcara-<UF>.pmtiles`. Try it: `python3 view_map.py DF`
([`exemplos/view_map.py`](exemplos/view_map.py)). Release assets send no CORS header, so a web page cannot read them
straight from GitHub: host a copy. Only the current generation is reproducible: dependencies are locked with hashes and
actions pinned by commit SHA, but Protomaps keeps its builds for about 7 days. Data under the ODbL 1.0
(© OpenStreetMap contributors; land cover © ESA WorldCover, CC BY 4.0); generator code under MIT. Sister projects:
routing ([Andorinha](https://github.com/Murkiriel/andorinha)), search ([Sabiá](https://github.com/Murkiriel/sabia)) and
speed cameras and limits ([Pardal](https://github.com/Murkiriel/pardal)).

<sub>Palavras-chave: mapa offline Brasil, mapa base vetorial, PMTiles Brasil, tiles vetoriais, Protomaps,
OpenStreetMap Brasil, MapLibre offline, mapa por estado, mapa sem internet.</sub>
