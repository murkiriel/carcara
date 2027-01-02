# Geração

Como os pacotes são gerados, validados e publicados. Desenho de 2026-10-01, em funcionamento: o recorte, as
travas, o catálogo e a publicação existem no gerador, e o GitHub Actions publica gerações desde 2026-10-05. O
projeto usa só a etapa A. As opções do `pmtiles` foram conferidas na documentação e no código-fonte da
ferramenta (ver [`FONTES.md`](../gerador/FONTES.md)).

## Etapa A: recorte do build da Protomaps

A Protomaps publica todo dia um arquivo PMTiles do mundo inteiro, do zoom 0 ao 15. O `pmtiles extract` lê esse
arquivo pela internet e copia para um arquivo local só os tiles de uma região, baixando apenas as faixas de
bytes necessárias.

### Passo a passo

1. **Escolher o build.** Ler `https://build-metadata.protomaps.dev/builds.json` e pegar a entrada mais recente.
   Cada entrada tem `key` (nome do arquivo), `size`, `md5sum`, `b3sum`, `uploaded` e `version`. Recusar se a versão
   maior não for a esperada (4). Antes de baixar qualquer coisa:
   - se o build tem mais de 4 dias (`MAX_BUILD_AGE_DAYS`), a geração **falha**: "o build mais novo da Protomaps é de
     AAAA-MM-DD; a Protomaps parou?". O job fica vermelho e a issue "Geração falhando" avisa;
   - se o catálogo publicado já é feito deste build (mesmo `build_id` ou mesmo `b3sum`), a geração diz "nada novo",
     termina com sucesso, sem baixar nada, e o workflow pula a publicação. Geração parcial (`--states`) não pula;
   - se há o que gerar, os metadados do próprio build são lidos pela internet (só o começo do arquivo): a versão tem de
     ser a do índice, as nove camadas do esquema têm de estar lá, e os dados do OpenStreetMap têm de ter no máximo 5
     dias (`MAX_OSM_AGE_DAYS`). O índice só sabe quando o arquivo **subiu**: um build refeito hoje com o planeta do mês
     passado passaria pela conferência de cima. Data no futuro, no índice ou nos metadados, também falha.
2. **Ler a malha das UFs** do IBGE, a cópia versionada em `gerador/ibge_malha_uf.json`, e conferir as 27 unidades e o
   sha256 do `config.py`. Nada é baixado do IBGE, como no Andorinha: a API deixou de responder ao Actions em
   2026-11-04.
3. **Montar os polígonos:** cada UF com a margem de 0,05°, gravada como GeoJSON; o Brasil para a base.
4. **Recortar cada estado:**

   ```
   pmtiles extract https://build.protomaps.com/<key> carcara-GO.pmtiles \
       --region=GO.geojson --maxzoom=15 --download-threads=4
   ```

   O arquivo é gravado com um nome provisório e só recebe o nome final quando está inteiro. Depois do crédito e antes do
   sha256, **todo tile é aberto** (`carcara/archive.py`): cada um é um gzip, que leva o CRC-32 do que guarda. É a única
   conferência dos bytes que vieram da rede: o `pmtiles` aceita uma resposta 200 a um pedido de pedaço, não nota um build
   trocado no meio do recorte, e o `verify` dele não olha o conteúdo dos tiles. Se o `pmtiles extract` falhar (em geral,
   a rede), passar de 20 minutos (`CUT_TIMEOUT`: o cliente HTTP dele não tem limite) ou um tile vier estragado, o
   recorte do build é tentado mais uma vez, do zero, depois de 30 s. O **pacote leve** do estado sai do arquivo completo
   já no disco, sem nenhum pedido ao build:

   ```
   pmtiles extract carcara-GO.pmtiles carcara-GO-leve.pmtiles --maxzoom=13
   ```

   Cada recorte por polígono tem de sair com **todos os tiles da área**. O build tem um tile em todo endereço do mundo,
   do zoom 0 ao 15; a ferramenta escreve quantos a área tem, e o cabeçalho, quantos o arquivo atende. Um a menos seria
   um buraco no mapa: a geração para ali, sem baixar os outros estados.

5. **Recortar a base:**

   ```
   pmtiles extract https://build.protomaps.com/<key> carcara-base.pmtiles \
       --region=brasil.geojson --maxzoom=9
   ```

6. **Montar o pacote de recursos:** ícones e fontes da versão do esquema usada, em `carcara-recursos.tar.gz`.
7. **Validar** (seção "Travas antes de publicar").
8. **Calcular** tamanho e sha256 de cada arquivo, ler o número de tiles e os zooms do cabeçalho
   (`pmtiles show`) e montar o `catalogo.json`.
9. **Publicar** (seção "Publicação").

### Opções do `pmtiles extract`

| Opção | O que faz | Padrão |
|---|---|---|
| `--region` | Arquivo GeoJSON local (Polygon ou MultiPolygon) com a área de interesse | |
| `--bbox` | Retângulo: `lon mín, lat mín, lon máx, lat máx` (longitude primeiro, ao contrário do `bbox` do catálogo) | |
| `--maxzoom` | Zoom máximo, inclusive | o do arquivo |
| `--minzoom` | Zoom mínimo, inclusive. Maior que zero "pode exigir muito mais pedidos" | 0 |
| `--download-threads` | Pedidos em paralelo | 4 |
| `--overfetch` | Quanto baixar a mais para juntar pedidos pequenos (0,05 = 5%) | 0,05 |
| `--dry-run` | Calcula os tiles do recorte sem baixar. Está no código-fonte, não na página de documentação | desligado |

O arquivo de origem precisa estar "clustered" (tiles ordenados no arquivo); os builds da Protomaps estão.

### O que a etapa A exige da máquina

Pouca memória e pouco processamento: é cópia de bytes, mais a abertura de todos os tiles (70 a 100 MB/s num núcleo,
medidos em 2026-12-28 com os pacotes publicados: 1 a 2 minutos para os 6 GB de uma geração). O gargalo é a rede e o disco
para os arquivos de saída.
O total baixado da Protomaps por geração é, mais ou menos, a soma dos tamanhos dos pacotes. Tempo e tamanho
reais são a medição M3.

### Convivência com a Protomaps

A página de downloads desaconselha apontar aplicativos para o endereço dos builds e recomenda copiar o tileset
para armazenamento próprio. Um recorte por semana é exatamente essa cópia. Cuidados:

- manter os 4 pedidos em paralelo do padrão, sem acelerar;
- ler sempre o `builds.json` em vez de montar o endereço na mão ("os endereços podem mudar");
- a Protomaps guarda todos os builds da última semana e o mais recente de cada versão: um build escolhido hoje
  pode não existir daqui a um mês, então a geração nunca depende de um build antigo.

## Etapa B: geração própria

> **Não planejada.** Em 2026-10-01 o dono decidiu ficar na etapa A ([`DECISOES.md`](DECISOES.md), D6). Esta
> seção fica como registro do que a etapa B seria; nada dela entra no gerador.

O basemap da Protomaps é gerado por um perfil aberto do Planetiler (Java 21 ou mais novo). O mesmo perfil,
aplicado ao extrato do Brasil, produz tiles no mesmo esquema.

### Passo a passo

Baixar o extrato do Brasil, gerar o Brasil inteiro com o perfil numa versão fixada, recortar por estado do arquivo
local e validar e publicar como na etapa A. Os endereços, as versões, o comando e a conta de tempo, memória e disco,
conferidos em 2026-12-24, estão em [`PENDENCIAS.md`](../gerador/PENDENCIAS.md), "Plano B": é a saída se a Protomaps
parar.

### Regras da etapa B

- **Versão do perfil fixada** no gerador, como a versão do motor é fixada nos tiles de roteamento. Subir a versão
  é mudança deliberada, com nota na release.
- **Brasil inteiro antes do recorte** (decisão D7), para o tile de divisa sair completo.
- **Acréscimos próprios só como acréscimo.** Atributo ou camada nova pode entrar; nada do esquema original é
  removido nem renomeado, para os estilos prontos continuarem funcionando. Cada acréscimo entra em
  `tileset.extensions` no catálogo e na documentação.
- **Mesmo extrato dos tiles de roteamento, quando possível.** O catálogo registra a data e o md5 do extrato; se
  os dois projetos gerarem no mesmo dia, ficam com o mesmo `build_id`.

### O que a etapa B exige da máquina

Não medido. Pela conta do "Plano B", a memória e o tempo cabem na máquina gratuita do GitHub Actions; o disco, não
num job só. Medir seria a M6, que não será feita enquanto a etapa B não tiver data.

## Travas antes de publicar

Rodam no fim de toda geração (`carcara/validation.py`). Se qualquer uma falhar, o `generate.py` termina com
código 1, lista os problemas e deixa a marca `GERACAO_EM_ANDAMENTO`; nada é publicado. A única trava que pode ser
passada por cima é a de queda, com `--accept-drop`, e isso fica escrito no log.

| Trava | O que confere |
|---|---|
| Estrutura | `pmtiles verify` em cada arquivo: os completos, os leves e a base. Uma linha `Invalid:` na saída dele também barra: a ferramenta escreve algumas e termina com código 0. O conteúdo dos tiles já foi conferido no recorte, um por um |
| Cabeçalho | Tiles MVT, compressão gzip, "clustered", zoom mínimo 0 e zoom máximo do tipo do pacote (15, 13 no leve, 9 na base); a área do arquivo cobre o retângulo da UF (na base, o de todas as UFs) |
| Conteúdo | Sobre a capital de cada UF, o tile existe, descompacta, decodifica e tem feições em cada uma destas camadas: no zoom 15 do completo, `earth`, `landuse`, `buildings`, `roads` e `pois`; no 13 do leve, `earth`, `landuse` e `roads`; no 12 dos dois, `earth`, `landuse`, `water`, `roads` e `places`. Na base, sobre as 27 capitais: as cinco do 12 no zoom 9, e `landcover`, `boundaries` e `places` no 6. São as camadas que toda capital tinha nas gerações de outubro a dezembro de 2026; as nove do esquema são conferidas em algum lugar |
| Divisa | Para cada par de UFs vizinhas (51 pares no país), o tile sobre um ponto da divisa, nos zooms 15 e 12, existe nos dois pacotes e é idêntico byte a byte |
| Tamanho | Nenhum arquivo chega a 1,9 GB (o limite de um arquivo de release é 2 GiB) |
| Queda | Nenhum pacote, completo ou leve, perde mais de 5% dos tiles ou dos bytes em relação ao catálogo publicado (um build truncado ou uma malha errada passariam despercebidos sem isso). Na primeira geração não há com o que comparar, e o log diz |
| Versão | Os metadados de cada pacote trazem a versão do esquema e a data dos dados do OpenStreetMap do build desta geração, e a versão maior é a 4 |
| Completude | Cada UF pedida, o leve de cada uma, a base e os recursos existem no disco, do tamanho anotado. Uma geração de só algumas UFs passa nas travas, mas é marcada como parcial e não é publicável |
| Recursos | O pacote de recursos abre; tem as 256 faixas das três fontes, as 20 folhas de ícones, as licenças e o `LEIAME.md`; cada folha tem os ícones que o estilo de referência pede, e nenhum ícone do índice fica fora da imagem |

Os ícones exigidos saem da fonte dos estilos de referência (`protomaps/basemaps`, `styles/src/base_layers.ts`, na
revisão `42ffaaa` de 2026-09-11): a seta de mão única, o ponto de cidade e o de capital, os escudos de rodovia de 1
a 5 caracteres e, nas variações `light` e `dark`, 35 ícones de pontos de interesse. O estilo de referência pede
ainda `townhall`, que a folha de origem não tem; isso é uma falha de lá, e a trava não o exige.

## Agendamento

O workflow `gerar.yml` roda todo dia às 06:17 e às 12:17 UTC (03:17 e 09:17 em Brasília, fora do minuto zero), como
nos projetos irmãos, e pode ser disparado à mão. São dois por dia porque um disparo pulado não avisa ninguém: o segundo
cobre o primeiro e, se o primeiro já publicou, só confere a data e para. A regra fica em `carcara/schedule.py`, e o
workflow a consulta por `scripts/due.py`.

- Job `interval`: lê o `built_at` do `catalogo.json` da raiz e só deixa gerar se ele for de antes do último
  domingo, 00:00 em Brasília (toda semana, como no Andorinha). Num domingo normal, gera às 03:17 e o disparo das
  09:17 só confere a data; se o domingo falhar, segunda tenta de novo, e assim por diante até sair. Uma geração à
  mão no meio da semana não adia o domingo seguinte.
- Até 2026-11-09 a regra era "29 dias ou mais", com uma geração extra marcada por data (`GENERATE_FROM`); as duas
  saíram com a mudança para semanal.
- **Sem `catalogo.json` na raiz, o agendamento não gera.** A primeira geração é sempre disparada à mão, para a
  primeira release nunca sair sozinha. Nisto o projeto difere dos irmãos, de propósito.
- Catálogo que não dá para ler, ou sem a data: o agendamento não gera, e o job termina com erro, para alguém ver.
- Disparo à mão sempre gera, com ou sem catálogo.
- O catálogo é lido do checkout, e no agendamento o checkout é o da ponta do `main`: um disparo que esperou na
  fila atrás de uma publicação vê o catálogo novo.
- Job `generate`: só roda se o `interval` liberou. Publica no agendamento; à mão, só com a opção `publish` marcada.
  Sem ela, gera e valida, e o relatório fica nos artefatos do run por 14 dias (também quando a geração falha).
- As outras opções do disparo à mão: `states` (só algumas UFs; geração parcial não é publicada) e `accept_drop`
  (passa por cima da trava de queda). O que é digitado chega aos comandos por variável de ambiente.
- Uma geração por vez: um disparo que chega com outra em curso espera, não cancela.
- Se a geração falhar, tenta de novo no disparo seguinte: o `built_at` publicado continua velho.
- No agendamento, só roda no repositório oficial: um fork não gera sozinho.
- Job `alert`, como no Andorinha e no Pardal: no agendamento, se o `interval` ou o `generate` falhar ou for
  cancelado (é como termina o job que passa do `timeout-minutes`, e o aviso não saía até 2026-12-26), abre a issue
  "Geração falhando", com o link do run; cada falha seguinte comenta nela em vez de abrir outra, e a primeira geração
  que dá certo a fecha (`scripts/alert.py`, lógica em `carcara/alert.py`). Só tem permissão de ler o repositório e
  mexer em issues. Disparo à mão não avisa: quem disparou já está olhando. As issues dos avisos, esta e as do vigia, só
  contam se foi o próprio robô que as abriu: num repositório público, qualquer pessoa pode abrir uma com o mesmo título.
- O token do run só lê o repositório. Escreve nele apenas o job `generate`, e nas issues, só o `alert` e o `vigia`, cada
  um com a permissão declarada no próprio job. Nenhum checkout deixa o token no disco do executor: o passo "Publicar"
  o entrega ao git por variáveis de ambiente, só para `github.com`. Todo job tem limite de tempo. Os testes de
  `test_workflows.py` cobram os três.
- **Selo de origem:** depois de publicar, o mesmo job pede ao GitHub um atestado
  (`actions/attest-build-provenance`) dos arquivos do `SHA256SUMS.txt`. Quem baixa confere com
  `gh attestation verify`. Se o selo falhar, a geração continua publicada, só sem ele.

### Vigia: a publicação que para ou se estraga em silêncio

O job `alert` só fala quando o `gerar` roda. Se o workflow for desligado, se o arquivo dele tiver um erro, se o
agendamento não disparar ou se a regra da data errar, nada falha e a geração publicada só envelhece. Para isso existe o
workflow `vigia.yml`, separado, todo dia às 20:43 UTC (17:43 em Brasília):

- lê o `built_at` do `catalogo.json` da ponta do `main`. Com mais de **9 dias** (7 do ciclo e 2 de folga para um
  agendamento atrasado ou uma nova tentativa), abre a issue "Publicação parada", com o que conferir. O silêncio aparece
  entre o 9º e o 10º dia depois da última geração, dois dias depois do domingo que faltou;
- enquanto seguir parada, comenta na issue uma vez por semana; quando sai uma geração nova, comenta e fecha;
- sem `catalogo.json`, ou com um que não dá para ler, também abre: nesses casos o agendamento não gera, e no primeiro ele
  nem fica vermelho;
- confere também se a release do catálogo está no ar com os 56 arquivos que ele cita, do tamanho e com o sha256 que ele
  diz, pelo que o GitHub informa (nada é baixado). A publicação já confere isso, mas só na hora: um arquivo apagado ou
  trocado depois só apareceria para quem tentasse baixar aquele estado. Abre a issue "Release diferente do catálogo", com
  os arquivos e o conserto, no mesmo ritmo da outra. Se o GitHub não responder, o job fica vermelho e nenhuma issue abre;
- a linha de comando é `scripts/watch.py`, com a lógica em `carcara/alert.py`, a mesma da "Geração falhando". Só tem
  permissão de ler o repositório e mexer em issues, com o token que o próprio Actions dá.

**O desligamento dos 60 dias.** Num repositório público sem atividade por 60 dias, o GitHub desliga todos os
agendamentos, inclusive o do vigia. Cada geração publicada é um commit do robô, e commit conta como atividade
([`FONTES.md`](../gerador/FONTES.md), "Agendamento do GitHub"): com a geração em dia, isso nunca acontece. Para chegar lá,
a publicação teria de ficar 60 dias parada, com a issue aberta desde o 10º dizendo a data do desligamento e como religar
(o botão "Enable workflow", ou `gh workflow enable gerar.yml` e `gh workflow enable vigia.yml`). O projeto não usa as
actions que fabricam atividade para o agendamento não ser desligado: o GitHub bloqueou uma das mais usadas por violar os
termos de uso.

## Publicação

`python scripts/publish.py --release --commit --push`, com a lógica em `carcara/publishing.py`. Antes de
qualquer coisa, as travas da publicação: a geração é completa (as 27 UFs), não tem a marca de geração caída, e
cada arquivo no disco tem o tamanho e o sha256 que o catálogo diz. O que pode impedir a gravação do catálogo no fim
também é conferido aqui: o envio é ensaiado (`git pull --rebase` e `git push --dry-run`, que mostra a falta de
credencial ou de permissão), e o README da ponta do branch tem de ter os marcadores das tabelas. Depois, com a release já
no ar, qualquer um dos dois deixaria a publicação pela metade, e uma release nova sem catálogo a cada tentativa.

1. Criar a release em rascunho, com a etiqueta `build_id`. Um rascunho é retomado. Uma release já publicada com essa
   etiqueta e **os mesmos arquivos** (tamanho e sha256 do catálogo novo: a publicação anterior caiu entre a release e
   o push do catálogo) é aproveitada, e o fluxo segue direto para o passo 5; se qualquer arquivo difere, barra tudo.
2. Enviar os 56 arquivos, o `LICENCA-DADOS.txt`, o próprio `catalogo.json` e, por último, o `SHA256SUMS.txt` (o
   sha256 de cada um dos outros, no formato do `sha256sum -c`). O que já está na release com
   o tamanho e o sha256 certos não sobe de novo. Um envio que cai ou passa de 20 minutos (`UPLOAD_TIMEOUT`) é tentado
   de novo, três vezes ao todo, substituindo o que tiver ficado pela metade; ler e publicar a release também. Só criar a
   release não se repete: a resposta que se perde deixaria duas.
3. Conferir na release o tamanho e o sha256 de cada arquivo, pelo que o GitHub informa (`digest`). Se o GitHub
   não informar o sha256 de algum, ou se algum não bater, a release continua rascunho.
4. Publicar a release.
5. Gravar o `catalogo.json`, as tabelas de situação (a próxima geração, calculada pela regra do domingo, e o que o
   catálogo diz) e de downloads do README, e a tabela de [`QUALIDADE.md`](QUALIDADE.md), em um commit só desses
   arquivos. A de QUALIDADE é enfeite: se não der para escrever, vira aviso e o commit sai sem ela. O mesmo vale para
   o "o que mudou desde a anterior" no texto da release. O checkout é da ponta do `main` no
   começo do job, e a geração leva uns 20 minutos: antes do push, `git pull --rebase origin <branch>` (os commits do
   robô só mexem nesses arquivos). Um push recusado, ou uma queda de rede num dos dois, é tentado de novo do
   começo, três vezes ao todo. Se nem assim, o log diz que a release está no ar e o catálogo não, e o disparo seguinte
   completa.
6. Só depois do push, apagar as releases além das 12 mais recentes (`CARCARA_KEEP_GENERATIONS`), e os rascunhos órfãos. A limpeza nunca apaga a release do
   catálogo publicado nem etiqueta fora do formato do `build_id`, e falha na limpeza vira aviso, não derruba a
   publicação.

## Reprodutibilidade

**Só a geração corrente é reproduzível** (decisão D14, de 2026-11-11). Refazer uma geração exige o mesmo build da
Protomaps, e a Protomaps guarda os builds por cerca de 7 dias (todos os da última semana e o mais recente de cada
versão). Passado isso, a geração não pode mais ser refeita: o projeto não arquiva os builds, e as releases antigas
ficam como foram publicadas, até a limpeza.

O que fica registrado de cada geração, para conferir o que ela usou:

- o **b3sum do build**, como o índice da Protomaps o informa: inteiro em `source.checksum` do catálogo, e os 8
  primeiros caracteres no `build_id`; junto, o endereço (`source.url`), a data do build e a dos dados do
  OpenStreetMap;
- o `generator_commit`, o commit do gerador que fez a geração;
- o tamanho e o sha256 de cada pacote.

Com o mesmo build, o recorte sai idêntico byte a byte (medição M3). O resto do que entra na geração fica fixo no
repositório, para o mesmo commit fazer a mesma coisa dentro da janela do build:

| Entrada | Como fica fixa |
|---|---|
| Ferramenta `pmtiles` | Versão e sha256 de cada arquivo em `config.py`; o instalador confere |
| Malha das UFs | `gerador/ibge_malha_uf.json`, conferida pelo sha256 do `config.py` |
| Ícones e fontes | Revisão fixa da origem, com o conteúdo conferido pelo sha256 do `config.py` |
| Dependências Python | `gerador/requirements.in` tem as diretas; `gerador/requirements.txt`, gerado dele, trava todas, transitivas incluídas, com versão exata e hash, e os workflows instalam com `pip install --require-hashes`. O comando que o gera está no topo dele |
| Actions do GitHub | Pelo SHA de 40 caracteres do commit, com a tag em comentário (`uses: actions/checkout@<sha> # v7.0.1`); subir uma versão é trocar o SHA e o comentário em todos os workflows juntos |
| Máquina | Imagem `ubuntu-24.04`, nunca a `-latest` |

Os testes de `gerador/tests/test_workflows.py` e `test_repository.py` barram action sem SHA, `pip install` sem
`--require-hashes` e pacote sem hash no `requirements.txt`.

## Lições herdadas dos projetos irmãos

Coisas que já deram problema e que o gerador deve nascer sabendo:

| Lição | O que fazer |
|---|---|
| O IBGE manda a malha compactada com gzip para os executores do GitHub, mesmo sem o pedido aceitar compressão | O download detecta e descompacta (vale para qualquer download) |
| A API de malhas do IBGE deixou de responder aos executores do GitHub (desde 2026-11-04; de um endereço no Brasil, responde) | A malha vai versionada no repositório, com o sha256 no config, como no Andorinha; a geração não acessa o IBGE |
| O `ubuntu-latest` muda de versão com o tempo | Fixar a imagem (`ubuntu-24.04`) e as actions, pelo SHA do commit (seção "Reprodutibilidade") |
| O agendamento do GitHub atrasa horas e pode pular disparos, sobretudo em repositório novo e no minuto zero | Dois disparos por dia, e a regra "publicada de antes do último domingo" tenta de novo nos dias seguintes; o cron fica no minuto 17 |
| Um aviso que roda dentro do workflow da geração cala junto com ele | O vigia da idade do catálogo é um workflow separado (seção "Vigia") |
| Um run agendado que espera na fila lê o catálogo de antes da publicação e tenta gerar de novo | O job `interval` lê o catálogo do `main` atual, não o do commit que disparou |
| `raw.githubusercontent.com` responde 404 em repositório privado | A data vem do arquivo no checkout; ficou assim depois que o repositório ficou público, porque o checkout da ponta do `main` também resolve a fila (linha acima) |
| O extrato do Brasil troca uma vez por dia, por volta de 01:00 UTC; um download nessa hora pode pegar meio arquivo | Conferir o md5 publicado ao lado, antes e depois do download |
| Downloads grandes caem | Download com retomada e novas tentativas |
| Apagar release é irreversível | As travas da limpeza descritas em "Publicação" |
| Nos tiles de roteamento, a mesma geração não sai idêntica byte a byte em outra máquina | Não presumir que sai idêntica aqui: comparar contagens e tamanhos com tolerância. Na etapa A, o recorte do mesmo build sai idêntico: conferido na medição M3 (o DF recortado duas vezes deu o mesmo arquivo, byte a byte) |
