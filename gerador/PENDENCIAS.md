# Pendências

O que está em aberto, o que nunca foi conferido e o que pode dar errado. O gerador roda no GitHub Actions e publica uma
geração por semana desde 2026-10-05 (a mais recente é a do [`catalogo.json`](../catalogo.json)). As medições e as
decisões já fechadas estão em [`MEDICOES.md`](MEDICOES.md).

## Decisões em aberto

| ID | Decisão | Padrão proposto | Alternativa | Depende de |
|---|---|---|---|---|
| X13 | Como os estilos prontos saem | **Dentro do `carcara-recursos.tar.gz`, em `styles/`, proposto em 2026-11-11**, com as folhas de ícones próprias em `sprites/carcara-v4/` e nada do que já havia mudado de lugar ([`docs/ESTILOS.md`](../docs/ESTILOS.md)). Os estilos citam fontes e ícones do mesmo pacote, e quem já abre o pacote de recursos ganha os estilos sem baixar nada a mais; o catálogo e a lista de arquivos da release não mudam | Estilos como arquivos próprios da release (mais arquivos por geração e uma chave nova no catálogo) | Dono. Falta conferir os estilos no MapLibre para Android |
| X14 | Pacote "médio" por estado (até o zoom 14), além do leve e do completo | Não publicar | Publicar: o nome das ruas por metade do peso do completo, com 2,4 GB a mais por geração e uma entrada nova por estado no catálogo | Dono. Medição M7, feita |
| X16 | Relevo (sombreado ou curvas de nível) num arquivo opcional por estado | Não publicar por enquanto | Publicar o sombreado até o zoom 11 (3,4 GB os 27; DF 6,5 MB, MG 280 MB) ou só curvas de nível em vetor (a cada 20 m: 0,6 MB no DF, 7,4 MB no ES). Fonte: Mapterhorn (Copernicus GLO-30) | Dono. Medição M10 |
| X17 | Releases imutáveis no GitHub | Não ligar sem ensaiar | Ligar: o arquivo publicado não pode ser trocado nem apagado à mão. A publicação já sobe tudo no rascunho antes de publicar, mas a limpeza das antigas precisa ser ensaiada | Dono |

## O que nunca foi conferido

- **Aparelho de verdade (ARM).** A leitura do pacote foi provada em emulador (M5); o desenho, no navegador.
- **Estilos no MapLibre para Android e iOS**, e a leitura de fontes e ícones por `file://` e `asset://` (os nomes das
  pastas de fontes têm espaço).
- **Estilos para dirigir na moto, no sol.** O contraste é conta sobre as cores (`docs/ESTILOS.md`).
- **Postos de combustível contra o cadastro da ANP:** não comparado (`docs/QUALIDADE.md`).

## Riscos

| Risco | Efeito | O que reduz |
|---|---|---|
| A Protomaps muda o endereço ou o formato do índice de builds, ou deixa de publicar o build | A geração para | Ler sempre o índice; a geração falha com mensagem clara e os pacotes publicados continuam valendo. Só a etapa B eliminaria a dependência, e ela não tem data: é o risco que a decisão D6 aceita. O caminho, conferido, está na seção "Plano B" |
| A Protomaps sobe a versão maior do esquema (4 para 5) | Estilos escritos para a 4 podem deixar de desenhar | O gerador recusa versão maior inesperada; o catálogo publica a versão; a troca vira decisão deliberada, com aviso |
| Um build novo com dados velhos, ou sem parte do conteúdo | O mapa anda para trás com a data de hoje: o índice só diz quando o arquivo subiu | Desde 2026-12-28, a geração lê do próprio build a data dos dados do OpenStreetMap (no máximo 5 dias), a versão e as nove camadas antes de baixar; cada recorte tem de ter todos os tiles da área; e as camadas que toda capital tem são conferidas em cada pacote |
| Um byte errado no caminho da rede | Tiles que não abrem, num pacote de sha256 certo | Desde 2026-12-28, todo tile é aberto depois do recorte (o CRC de cada um), e um que não abre refaz o recorte |
| Um arquivo publicado some ou muda depois de publicado | O catálogo aponta para o que não existe, e só quem tenta baixar aquele estado descobre | Desde 2026-12-28, o `vigia` compara todo dia os 56 arquivos da release com o catálogo e abre a issue "Release diferente do catálogo" |
| A publicação cai entre a release e o catálogo | Uma release no ar para a qual nada aponta | O envio do catálogo é ensaiado antes de a release subir, cada passo que pode ser repetido tem três tentativas, e o disparo seguinte completa ([`GERACAO.md`](../docs/GERACAO.md), "Publicação") |
| Um estado passa de 2 GiB | O arquivo não entra na release | O maior (MG) tem cerca de 600 MB (599 em 2026-12-27; 592 na medição M1): falta um fator de três. A trava de tamanho antes de publicar continua; decisão X5 |
| O recorte corta o conteúdo do tile na borda da região | Divisas com falhas no mapa | Afastado pela medição M4 com o `pmtiles` 1.31.2: o tile vem inteiro. A trava "Divisa" pega se outra versão da ferramenta mudar isso |
| Pacotes grandes demais para o aparelho | Pouca gente baixa o estado inteiro | Medido na M1: 21 dos 27 estados ficam abaixo de 250 MB; os maiores são MG (592 MB) e SP (495 MB). Decisão X4 |
| A geração baixa vários GB da Protomaps toda semana (cerca de 4,9 GB) | Uso pesado de um serviço gratuito | É o uso que a própria Protomaps recomenda (copiar para armazenamento próprio); manter os pedidos em paralelo no padrão; gerações completas só no ciclo semanal, nunca em teste repetido |
| O agendamento do GitHub atrasa ou pula disparos | Geração atrasada | Dois disparos por dia, e a regra do domingo tenta de novo nos dias seguintes; o cron fica fora do minuto zero; ver "Lições herdadas" em [`GERACAO.md`](../docs/GERACAO.md) |
| O agendamento para de vez: workflow desligado, ou 60 dias sem commit | Ninguém gera, nada falha e a publicada envelhece em silêncio | Desde 2026-12-24, o workflow `vigia`, separado, abre a issue "Publicação parada" entre o 9º e o 10º dia ([`GERACAO.md`](../docs/GERACAO.md), "Vigia"). O que ele não cobre: o próprio vigia ser desligado à mão |
| A máquina do GitHub Actions fica sem disco para a geração inteira | A geração para antes de baixar qualquer coisa (exige 12 GB livres; em 2026-10-02 havia 14) | Decisão do dono em 2026-10-02: se o disco virar problema, **dividir a geração em tarefas** (por exemplo, um job por grupo de estados, cada um enviando os seus arquivos, e um job final que valida, monta o catálogo e publica). Não feito: hoje cabe numa execução só |
| Tiles mais ricos pesam mais para desenhar em aparelhos fracos | Mapa mais lento no zoom 15 real do que no zoom 13 ampliado | Medir em quem consome; a saída é otimizar o desenho, não empobrecer o pacote |

## O que não é objetivo

- **Fabricar o mapa.** O projeto recorta o build da Protomaps (etapa A); a geração própria não está planejada.
- **Roteamento.** É outro projeto.
- **Imagens de satélite.** Só o mapa vetorial. O relevo é a decisão X16, em aberto.
- **Outros países.** O recorte é pelo polígono do Brasil e das UFs.
- **Servir tiles online.** O projeto publica arquivos; quem quiser servir hospeda uma cópia.
- **Dados acima do zoom 15.** O esquema não tem.

## Plano B: se a Protomaps parar (conferido em 2026-12-24)

Nada some no mesmo dia: a geração falha com mensagem clara, o vigia avisa em até 10 dias e as gerações publicadas
continuam no ar. O caminho é a etapa B com o **mesmo perfil** que faz os builds de hoje, e para quem consome nada
muda. Endereços, versões e opções foram conferidos na origem ([`FONTES.md`](FONTES.md), "Plano B"); **nada foi rodado
aqui**.

1. **Guardar antes**, com a Protomaps ainda no ar, o que só ela hospeda: o `daylight-landcover.gpkg` (36 MB), o perfil
   (`protomaps/basemaps`, commit `42ffaaa4`) e o programa `pmtiles`. As fontes e os ícones já estão no
   `carcara-recursos.tar.gz` de cada release.
2. **Baixar o extrato do Brasil:** `https://download.geofabrik.de/south-america/brazil/brazil-latest.osm.pbf`
   (2,12 GB, todo dia, com o `.md5` ao lado). De reserva, o de `download.openstreetmap.fr` (2,37 GB).
3. **Compilar o perfil** com Java 21 e Maven (não há versão pronta para baixar). É a versão 4.15.2, a mesma dos builds
   que recortamos, com o Planetiler 0.10.2; o 0.11 já pede Java 25, então não subir junto.
4. **Gerar o Brasil inteiro** (decisão D7). O perfil baixa sozinho mais 2,5 GB de fontes auxiliares. Sem o `--force`
   do exemplo oficial, que também cala o aviso de disco e memória insuficientes:

   ```
   cd basemaps/tiles && mvn clean package -DskipTests
   java -Xmx4g -jar target/protomaps-basemap-HEAD-with-deps.jar --download \
       --osm_path=<pasta>/brazil-latest.osm.pbf --output=<pasta>/brasil.pmtiles
   ```

5. **Recortar** com os comandos de hoje, com o arquivo local no lugar do endereço do build. No gerador mudam o
   `carcara/sources.py`, que hoje só lê o índice da Protomaps, e o bloco `source` do catálogo (`osm-extract`, já
   previsto). As travas ficam como estão.
6. **Máquina, por conta e não por medida:** o Planetiler pede de disco 1 GB mais 5 a 10 vezes o extrato (12 a 22 GB) e
   de memória metade dele (1 GB). O GitHub Actions gratuito tem 4 processadores, 16 GB de memória e 14 GB de disco: a
   memória sobra, e o disco não chega para isso mais os nossos 5,9 GB. São dois jobs, ou uma máquina de casa. O tempo,
   por proporção com o planeta, vai de 6 a 32 minutos; com as partes fixas e o zoom 15, contar com até 1 hora.

No dia, ensaiar antes com uma região da Geofabrik (a `centro-oeste` tem o DF e Goiás) e passar as travas nela.
