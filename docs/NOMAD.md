# Os pacotes no Project N.O.M.A.D.

O [Project N.O.M.A.D.](https://github.com/Crosstalk-Solutions/project-nomad) é um servidor para usar em casa ou na
estrada sem internet, com uma tela de mapas que lê arquivos PMTiles no esquema da Protomaps, o mesmo destes pacotes.

**Conferido lendo o código dele em 2027-01-02, sem instalar nem rodar.** Os nomes dos botões podem mudar numa versão
nova.

## Baixar um estado

1. Abra o **Maps Manager**. Se ele pedir, baixe os arquivos base dele (**Download Base Assets**) e o mapa-múndi em
   zoom baixo (**Download Base Map**).
2. Em **Stored Map Files**, escolha **Download a Custom Map File**.
3. Cole o endereço do estado, trocando a sigla:

   ```
   https://github.com/Murkiriel/carcara/releases/latest/download/carcara-DF.pmtiles
   ```

   Para o pacote pequeno, até o zoom 13: `carcara-DF-leve.pmtiles`.

A base do Carcará (`carcara-base.pmtiles`) não é necessária ali: o N.O.M.A.D. usa o mapa-múndi dele em volta.

## Atualizar

O endereço acima é sempre o da geração mais recente, e o nome do arquivo não muda. Baixar de novo troca o arquivo.
Se um download parar no meio e a retomada acontecer depois de uma geração nova (domingo), apague o arquivo e comece
de novo.

## O que o N.O.M.A.D. faz com o estilo

Ele desenha com o estilo dele, não com os estilos deste repositório: vale o que ele mostrar para as camadas da
Protomaps.
