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

```mermaid
flowchart LR
    A[(Arquivo<br/>guarda todas as versões)] -->|as melhores e outras variadas| B[Agente de IA<br/>escreve um programa novo]
    B --> C[Avaliador<br/>roda e dá nota]
    C -->|nota e feedback| A
    A -.->|a vencedora, uma vez| D{{Holdout escondido<br/>decide se o ganho é real}}
```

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

## Loop automático

O `evolab evolve` roda o loop inteiro sozinho, usando um agente de programação
de linha de comando como mutador. A cada geração ele sorteia pais do arquivo,
pede ao agente um candidato novo (alternando entre *refinar*, *explorar*,
*combinar* e *simplificar*), avalia no dev e guarda com a linhagem.

```bash
evolab evolve log-compression --model sonnet -g 50 --workers 3 --max-minutes 60
evolab top log-compression
evolab validate 42        # você decide o que passa pelo holdout escondido
```

- `--agent claude` (o padrão) roda o Claude Code sem nenhuma ferramenta. Qualquer
  outro agente serve: passe um comando que leia o prompt pela entrada padrão e
  imprima a resposta.
- O prompt traz o enunciado, o código, as notas e o feedback dos pais, as falhas
  recentes e os arquivos de referência que o problema declara em `problem.toml`
  (`context = [...]`).
- Os candidatos são em Python por padrão. `language = "rust"` no `problem.toml` (ou `c`, `cpp`,
  `go`, `javascript`, `typescript`) muda os prompts e o arquivo do candidato; quem compila,
  executa e isola o programa é o avaliador.
- `--focus "..."` acrescenta um objetivo a todos os prompts, por exemplo
  `--focus "reduzir ligações erradas sem perder revocação"`.
- O holdout nunca é usado: validar os vencedores continua sendo decisão humana.

## Veja acontecer

O `evolab report` desenha uma rodada numa página única: a nota de cada candidato, os recordes com o
que cada um mudou e o caminho que levou ao melhor.

```bash
evolab evolve log-compression -g 50 --report rodada.html   # a página se atualiza durante a rodada
evolab report log-compression --watch --open               # acompanha uma rodada que já começou
evolab report log-compression -o rodada.svg                # só o gráfico, para um README ou post
```

![Nota no dev dos 63 candidatos de uma rodada real: sobe de 0,99267 para 0,99585 em 17 passos](docs/images/brmatch-round-3.svg)

*Uma rodada real no `tse-candidates` do brmatch: o baseline, dois candidatos de um teste curto e
60 gerações com o Claude Sonnet. A maioria não supera o melhor, e tudo bem: o arquivo guarda o que
funciona. Essas notas são do dev. No holdout escondido, o vencedor fez 0,99226, contra 0,98703 da
versão de onde partiu.*

A página não tem scripts nem acessa a rede, e o que os agentes escrevem é escapado. Durante a rodada
ela recarrega sozinha a cada 10 segundos.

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
- [brmatch](https://github.com/LeonardoPizzoquero/brmatch): deduplicação de cadastros brasileiros,
  com um problema sobre dados reais de eleições. A primeira execução do `evolab evolve` ali
  (60 gerações, Claude Sonnet, cerca de 45 minutos) levou o F1 num holdout escondido, com outros
  estados e eleições, de 0,987 para 0,992. Uma execução focada em precisão (`--focus`) venceu de
  novo num holdout novo. Essas regras evoluídas aproveitavam o formato dos dados das eleições, então
  foram reescritas à mão para contar pessoas em vez de registros, aprovadas em outro holdout e
  lançadas no brmatch 0.3.

- [brpii](https://github.com/LeonardoPizzoquero/brpii): encontra e mascara dados pessoais brasileiros. O
  problema `lener-names` evoluiu o detector de nomes por 60 gerações com processos judiciais. A versão
  vencedora foi reduzida à mão a cerca de um quarto do tamanho, e os nomes mascarados por inteiro foram
  de 72,8% para 92,8% numa base que nunca entrou no ajuste (brpii 0.2).
- [brseek](https://github.com/LeonardoPizzoquero/brseek): busca por palavras em português. A 0.1 não
  passou no teste final. O vencedor de 60 gerações no problema `ptbr-retrieval` passou em duas bases
  inéditas, e uma reescrita com as suas cinco ideias mais simples passou em outras duas (brseek 0.2).

## Contribuindo

Veja o [AGENTS.md](AGENTS.md) (em inglês): configuração, checagens e convenções do projeto.

## Licença

MIT
