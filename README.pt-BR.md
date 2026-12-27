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
evolab audit log-compression   # quanto do ganho da rodada é real?
```

## Loop automático

O `evolab evolve` roda o loop inteiro sozinho, usando um agente de programação
de linha de comando como mutador. A cada geração ele escolhe pais do arquivo,
pede ao agente um candidato novo (*refinar*, *explorar*, *combinar* ou
*simplificar*), avalia no dev e guarda com a linhagem. Tudo sai do arquivo, então
uma rodada interrompida continua quando você a inicia de novo.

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

### Para não ficar preso

Uma população única logo descende de uma só ideia boa e passa a apenas polir essa ideia. Desde a 0.6, o
`evolve`:

- mantém **três famílias** separadas (`--families`). Uma em cada quatro gerações de uma família recebe o
  melhor candidato das outras, para combinar;
- dá um **recomeço** à família que passa cinco gerações sem recorde (`--patience`): ela volta ao baseline,
  recebe o pedido de um desenho diferente e só compete consigo mesma até travar também;
- pede uma **nota-alvo** nas gerações ambiciosas, para que pequenos ajustes não pareçam suficientes;
- **aprende** quais tipos de mudança trazem recordes naquela rodada e os pede mais vezes;
- mostra o **tamanho do código** quando o problema declara um limite (`max_code_kb`).

As ideias vêm das sete rodadas longas por trás dos projetos abaixo e do texto
[Swarm Scaling Laws](https://www.paradigm.xyz/writing/swarm-scaling-laws), da Paradigm. **No nosso teste, elas
não fizeram diferença mensurável**: no `log-compression`, com três rodadas de 36 gerações de cada lado, a
média das melhores notas de dev foi 24,99 com elas e 24,95 com a 0.5, e a busca nova venceu dois dos três
pares. Pela regra escrita antes do teste, isso bastou para virar o padrão, mas na prática é um empate.
`--families 1` com um `--patience` grande mantém uma população só.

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

## O ganho é real?

Uma rodada guarda o que tira a maior nota no dev, então o ganho no dev é sempre otimista. O `evolab audit`
mede cada novo recorde da rodada no holdout escondido e mostra quais se sustentaram:

```
$ evolab audit log-compression
...
8 new best(s) on dev; on the holdout: 8 rises
holdout gain / dev gain: 86%
#3 already had 95% of the holdout gain: the new bests after it added little
```

Fizemos isso com 848 programas de 22 rodadas. **21 dos 22 vencedores também foram melhores em dados nunca
vistos**, 78% dos novos recordes se sustentaram, e os últimos falharam mais que os primeiros. Em outras 16
rodadas, exemplos inventados levaram a algoritmos piores que exemplos reais.
[A pesquisa](research/real-gains/README.md) (em inglês) traz as previsões que falharam, os dados e o código.

A auditoria mostra o holdout várias vezes. Se você usá-la para escolher uma versão, confirme em dados novos.

## Anti-trapaça

- A avaliação roda em um processo separado, com timeout. No log-compression, `compress` e `decompress` rodam em **processos diferentes**.
- Há uma lista de imports permitidos e o acesso a arquivos, `exec` e introspecção é proibido.
- O tamanho do código entra na nota, então colar os dados no código não compensa.
- O holdout tem **mudança de distribuição** e nunca é exposto via MCP.
- Os testes incluem candidatos trapaceiros que precisam ser rejeitados.

Isso é um quebra-molas, não uma barreira de segurança. Agentes não confiáveis
devem rodar em container.

## Outro problema para testar: `tiny-tetris`

Um jogador de Tetris em até 4.000 bytes de JavaScript, sem ver a próxima peça. Quatro linhas de uma vez
valem 30 vezes uma linha só, então jogar com cautela rende pouco. Precisa do Node.js no PATH.

```bash
evolab evolve tiny-tetris -g 40 --workers 3
```

| Mil partidas de holdout | Pontos por partida | Derrotas antes de 500 peças |
|---|---|---|
| baseline | 8.078 | 18,9% |
| [two_modes](examples/tiny-tetris/two_modes.js) | **35.828** | **6,1%** |

O melhor jogador das primeiras 48 gerações fez 35.178 pontos no dev, mas perdeu 19 das 64 partidas. Uma segunda
etapa de 30 gerações, em que partida perdida não valia nada, deu neste: ele monta quatro linhas enquanto a pilha está
baixa e passa a sobreviver quando ela sobe. No dev, não perdeu nenhuma das 64; no holdout, 61 de 1.000. Ele joga na
[página inicial do autor](https://www.leonardopizzoquero.dev/pt-br).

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
- [dejalog](https://github.com/LeonardoPizzoquero/dejalog): compressor de logs e JSON, em Rust. Em 60
  gerações, a taxa média em partes de logs que o loop nunca viu foi de 74,6 para 96,6.
- [brwhere](https://github.com/LeonardoPizzoquero/brwhere): lê endereços brasileiros e confere no cadastro do Censo.
  Cinco regras do vencedor de 48 gerações no `address-choice` foram reescritas na biblioteca. A primeira reescrita não
  passou no teste final; a corrigida passou, com 6.647 endereços de outros dois estados (brwhere 0.2).

## Contribuindo

Veja o [AGENTS.md](AGENTS.md) (em inglês): configuração, checagens e convenções do projeto.

## Licença

MIT
