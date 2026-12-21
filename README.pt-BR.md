# evolab

**Uma arena de evolução de algoritmos em que *qualquer* agente de IA faz o papel do mutador.**

[English](README.md)

Sistemas no estilo AlphaEvolve descobrem algoritmos melhores com um loop
simples: *propor um programa → pontuar com um avaliador que não dá para enganar
→ guardar os bons → repetir*. Os clones abertos (OpenEvolve, ShinkaEvolve...)
embutem uma API de LLM dentro do loop.

O evolab transforma o loop em **ferramentas**. Um problema é uma pasta com um
avaliador rigoroso. Um arquivo compartilhado guarda cada candidato e sua
linhagem. Um **servidor MCP** deixa Claude Code, Codex, Cursor ou o seu próprio
agente fazer o papel do mutador. Não há chave de API embutida, e agentes e
humanos podem trabalhar na mesma população.

## Primeiro resultado: `log-compression`

Compressão sem perdas de logs web, de aplicação e JSON-lines, usando só a
biblioteca padrão do Python. O tamanho do código também conta na nota.

| Candidato | Ideia | dev | holdout | vs `xz -9e` (holdout) |
|---|---|---|---|---|
| baseline | LZMA2 com os parâmetros do `xz -9e` | 12,686 | 11,136 | +0,00% |
| [lzma_tuned](examples/log-compression/lzma_tuned.py) | parâmetros LZMA2 para texto (pb=0, lp=0) | 12,751 | 11,196 | +0,53% |
| [prefix_streams](examples/log-compression/prefix_streams.py) | prefixo comum com a linha anterior + 2 fluxos separados | **13,541** | **11,969** | **+7,48%** |

O holdout inclui um formato (syslog) que nunca aparece no dev, e mesmo assim
o candidato ganha 9% nele. Ou seja, a ideia generaliza.

## Uso com agentes (MCP)

```bash
claude mcp add evolab -- evolab mcp
```

Depois é só pedir: *"Use o evolab para melhorar o log-compression: amostre os
pais, teste ideias, submeta e itere."*

## Uso pelo terminal

```bash
evolab problems
evolab show log-compression
evolab eval log-compression meu_codec.py
evolab submit log-compression meu_codec.py --parent 3 --note "delta nos timestamps"
evolab top log-compression
evolab validate 7      # holdout escondido, só para humanos
```

## Anti-trapaça

- A avaliação roda em um processo separado, com timeout. No log-compression, `compress` e `decompress` rodam em **processos diferentes**.
- Há uma lista de imports permitidos e o acesso a arquivos, `exec` e introspecção é proibido.
- O tamanho do código entra na nota, então colar os dados no código não compensa.
- O holdout tem **mudança de distribuição** e nunca é exposto via MCP.
- Os testes incluem candidatos trapaceiros que precisam ser rejeitados.

Isso é um quebra-molas, não uma barreira de segurança. Agentes não confiáveis
devem rodar em container.

## Quem usa

- [kerfplan](https://github.com/LeonardoPizzoquero/kerfplan): planos de corte para pequenas indústrias,
  com o algoritmo padrão descoberto no problema `cutting-stock-1d`.

## Contribuindo

Veja o [AGENTS.md](AGENTS.md) (em inglês): configuração, checagens e convenções do projeto.

## Licença

MIT
