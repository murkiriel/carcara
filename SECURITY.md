# Segurança

O que é falha de segurança aqui: um arquivo de uma release trocado por outro; uma dependência, uma ação do GitHub ou a
ferramenta `pmtiles` comprometida; um jeito de o workflow publicar o que não devia ou de vazar um segredo; um arquivo
publicado que faça mal a quem o abre.

Dado errado no mapa não é falha de segurança: veja [como ajudar](CONTRIBUTING.md#achei-um-dado-errado-no-mapa).

**Como avisar, em particular:** aba **Security** do repositório, botão **Report a vulnerability**. Se o botão não
aparecer, abra uma issue pedindo um canal, sem os detalhes. Vale a geração mais recente e o `main`.

**Como conferir um arquivo baixado:**

```
# o sha256 de cada arquivo está no catalogo.json da geração
sha256sum carcara-DF.pmtiles
# nas releases feitas depois de 2027-01-03, uma lista pronta para conferir de uma vez
sha256sum -c --ignore-missing SHA256SUMS.txt
# e o selo de origem: o arquivo saiu do workflow deste repositório
gh attestation verify carcara-DF.pmtiles -R Murkiriel/carcara
```

**English.** To report a vulnerability privately, use the **Security** tab, **Report a vulnerability**. Check downloads
against the sha256 in `catalogo.json` or `SHA256SUMS.txt`, and their origin with `gh attestation verify`.
