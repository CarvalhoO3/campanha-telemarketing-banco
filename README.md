# Telemarketing de banco: a quem ligar primeiro e quando parar de insistir

[English version](README.en.md)

**Pergunta de negócio:** numa campanha de telemarketing para vender depósito a prazo, a quem o banco deve ligar primeiro, e quando deve parar de ligar para o mesmo cliente?

**Resultado em 30 segundos**

- Ligando só para os 30% de clientes com maior pontuação, o banco **manteria 58,0% das vendas com 27,3% das ligações** (medido em 12.356 clientes que o modelo não viu).
- Parar depois da 4ª ligação para o mesmo cliente cortaria 19,3% das ligações e perderia no máximo 6,6% das vendas.
- Quem comprou na campanha anterior converte 65,1%, contra 8,8% de quem está na primeira campanha (diferença de 56,3 pontos, p-valor menor que 0,001).

**[Ver o painel interativo](https://carvalhoo3.github.io/campanha-telemarketing-banco/painel.html)** (com simulador "ligar para os X% mais prováveis" e filtro por segmento)

![Vendas mantidas conforme a lista cresce, ordenada pela pontuação](graficos/ganho_pontuacao.png)

## O que eu faria com isso

1. **Ordenar a lista antes de discar.** Começar por quem comprou na campanha anterior (65,1% de conversão), por números de celular (no mesmo ano, de 1,4 a 2,0 vezes a taxa do fixo; as 2,8 vezes da conta geral exageram, veja Cuidados nas contas) e pelas pontas da idade (65 ou mais: 47,2%; até 24: 24,0%). A pontuação junta tudo isso numa nota só por cliente.
2. **Limitar a insistência a 4 ligações por cliente.** A partir da 5ª, cada ligação vende menos da metade do que vende a 1ª.
3. **Usar as ligações economizadas em clientes novos do topo da lista**, em vez de insistir em quem já disse não várias vezes.
4. **Planejar metas olhando o ano, não o mês.** A conversão mudou de 4,8% em 2008 para 52,1% em 2010; comparar meses de anos diferentes engana.

## As perguntas

1. Quanto a campanha converte e quantas ligações custa cada venda.
2. A cada nova ligação para o mesmo cliente, quanto ainda se vende (retorno decrescente) e onde parar.
3. Quem compra mais: por canal (celular ou fixo), mês, profissão, faixa de idade e resultado da campanha anterior.
4. Se dá para ordenar a lista com uma pontuação explicável, sem usar a duração da ligação, e quanto isso economiza ligando só para os 30% ou 50% mais prováveis.

## Dados

- **Fonte:** [Bank Marketing](https://archive.ics.uci.edu/dataset/222/bank+marketing), UCI Machine Learning Repository, arquivo `bank-additional-full.csv`: 41.188 clientes de campanhas de telemarketing de um banco português, de mai/2008 a nov/2010, com 20 colunas e a resposta (comprou ou não o depósito a prazo).
- **Licença:** Creative Commons Attribution 4.0 International ([CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)), conforme a [página do conjunto na UCI](https://archive.ics.uci.edu/dataset/222/bank+marketing) (conferida em 07/12/2026). Uso livre com crédito.
- **Citação pedida pela fonte:** S. Moro, P. Cortez e P. Rita. *A Data-Driven Approach to Predict the Success of Bank Telemarketing*. Decision Support Systems, 2014. [doi:10.1016/j.dss.2014.03.001](https://doi.org/10.1016/j.dss.2014.03.001). Conjunto: Moro, Rita e Cortez (2014), [doi:10.24432/C5K306](https://doi.org/10.24432/C5K306).
- **O que cada linha é:** um cliente contatado. A coluna `campaign` diz quantas ligações ele recebeu nesta campanha, contando a última.

A base bruta fica em `dados/` (fora do repositório); o `analise.py` baixa sozinho se ela não estiver lá. Ficam no repositório só os resultados agregados.

## O que foi feito

1. **Conferência dos dados:** o script mostra linhas, colunas vazias, linhas repetidas (12, mantidas porque a base não tem identificador de cliente), valores "unknown" por coluna e as ligações com duração 0 (todas sem venda) antes das contas.
2. **Banco SQLite** com a base inteira e **12 consultas SQL comentadas** na pasta [`sql/`](sql/):
   - `00_visao_geral.sql`: contatos, vendas, ligações, ligações por venda
   - `01_ligacoes_retorno.sql`: chance de vender em cada ligação e o efeito de parar depois dela
   - `02_canal.sql`, `03_mes.sql`, `05_profissao.sql`, `06_faixa_idade.sql`, `07_campanha_anterior.sql`: conversão por grupo
   - `04_ano_estimado.sql`: conversão por ano (o ano é estimado pela ordem do arquivo)
   - `08_decis_pontuacao.sql`: conversão e lift por décimo da pontuação
   - `09_simulador_segmentos.sql`: dados do simulador do painel, em faixas de 5% por segmento
   - `10_ano_canal.sql`: celular contra fixo dentro de cada ano estimado
   - `11_ligacoes_por_cliente.sql`: clientes e vendas por número de ligações recebidas (base do painel no Power BI)
3. **Pontuação explicável** em Python: regressão logística feita só com numpy (sem biblioteca de modelo), com 9 informações que o banco tem antes de ligar. Os pesos ficam em [`resultados/pesos_pontuacao.csv`](resultados/pesos_pontuacao.csv), em "vezes a chance".
4. **Teste estatístico** das diferenças de conversão (teste z de duas proporções, com intervalo de 95% e p-valor) em [`resultados/testes_estatisticos.csv`](resultados/testes_estatisticos.csv).
5. **Gráficos** em [`graficos/`](graficos/) (matplotlib) e **painel** de uma página: [`painel.html`](painel.html) ([ver online](https://carvalhoo3.github.io/campanha-telemarketing-banco/painel.html)). Os gráficos do painel são desenhados no navegador a partir dos resultados das consultas, sem biblioteca externa. Sem JavaScript, a página mostra as imagens e os números. O `analise.py` monta o painel a partir do modelo `painel_modelo.html`.

### SQL em destaque

Trecho de [`sql/01_ligacoes_retorno.sql`](sql/01_ligacoes_retorno.sql), com CTE (`WITH`) e funções de janela (`SUM() OVER`), executado pelo `analise.py`. A ligação k vende para quem comprou exatamente nela, entre os clientes que chegaram a recebê-la. As somas "de cima para baixo" no número de ligações dizem quantos chegaram em cada uma e quanto se economiza parando antes:

```sql
WITH por_k AS (
    SELECT campaign AS k, COUNT(*) AS clientes, SUM(y = 'yes') AS vendas, SUM(campaign) AS ligacoes
    FROM contatos
    GROUP BY campaign
),
acumulado AS (
    SELECT k, clientes, vendas,
        SUM(clientes) OVER (ORDER BY k DESC) AS chegaram,
        COALESCE(SUM(clientes) OVER (ORDER BY k DESC ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING), 0) AS clientes_depois,
        COALESCE(SUM(ligacoes) OVER (ORDER BY k DESC ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING), 0) AS ligacoes_depois,
        COALESCE(SUM(vendas)   OVER (ORDER BY k DESC ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING), 0) AS vendas_depois,
        SUM(ligacoes) OVER () AS ligacoes_total,
        SUM(vendas)   OVER () AS vendas_total
    FROM por_k
)
SELECT k AS ligacao,
       ROUND(100.0 * vendas / chegaram, 2)                                          AS pct_venda_nesta_ligacao,
       ROUND(100.0 * (ligacoes_depois - k * clientes_depois) / ligacoes_total, 1) AS pct_ligacoes_economizadas,
       ROUND(100.0 * vendas_depois / vendas_total, 1)                               AS pct_vendas_perdidas
FROM acumulado
WHERE k <= 15
ORDER BY k;
```

### Por que a duração da ligação ficou de fora

A coluna `duration` (duração da última ligação, em segundos) é a que mais "acerta" quem compra, mas ela só existe depois que a ligação aconteceu: as ligações que venderam duraram em média 553 segundos, contra 221 nas outras, porque fechar a venda leva tempo. Usar essa coluna para decidir a quem ligar seria usar a resposta para prever a resposta. A própria documentação da base recomenda descartá-la num modelo realista. Pelo mesmo motivo ficaram de fora o número de ligações da campanha (conta até a ligação que vendeu) e, por outro motivo, mês, dia e indicadores econômicos (dizem quando se ligou e são iguais para todos os clientes do mesmo dia, então não ajudam a escolher entre clientes).

### Como a pontuação foi medida

A base foi sorteada em duas partes, mantendo a mesma taxa de venda: 28.832 clientes para ajustar os pesos e 12.356 só para medir. Todos os números de "30% / 50% mais prováveis" e dos décimos vêm dessa parte de teste. A AUC no teste foi 0,727 (0,5 seria sorteio, 1 seria acerto perfeito). Numa conferência mais dura, ajustando nos 70% mais antigos e testando nos 30% mais recentes (quando a conversão era bem maior), os 30% mais prováveis ainda concentraram 51,0% das vendas.

### O teste estatístico, em português simples

A pergunta é: a diferença entre dois grupos é grande demais para ser sorte? A hipótese de partida é que os dois grupos convertem igual. O **p-valor** é a chance de aparecer uma diferença do tamanho observada se essa hipótese fosse verdade; o **intervalo de 95%** mostra entre quanto e quanto a diferença real deve estar.

- Celular contra fixo: diferença de 9,5 pontos percentuais, intervalo de 8,9 a 10,1 pontos, p-valor menor que 0,001. Esse teste mistura os anos; dentro de cada ano a diferença muda bastante (veja Cuidados nas contas).
- Comprou na campanha anterior contra primeira campanha: 56,3 pontos, intervalo de 53,7 a 58,8, p-valor menor que 0,001.
- 10% com maior pontuação contra os outros 90% (na parte de teste): 30,5 pontos, intervalo de 27,7 a 33,2, p-valor menor que 0,001.

Como são 3 comparações, o limite do p-valor foi dividido por 3 (correção de Bonferroni: abaixo de 0,0167), e as três continuam bem abaixo dele. Com milhares de clientes em cada grupo, diferenças desse tamanho praticamente não aparecem por acaso. O teste mostra que a diferença existe nesta base; não mostra a causa (quem tem celular pode ser diferente de quem tem fixo em outras coisas). Resultados em [`resultados/testes_estatisticos.csv`](resultados/testes_estatisticos.csv).

## Painel no Power BI

![Painel no Power BI](powerbi/print.png)

A pasta [`powerbi/`](powerbi/) tem o painel montado no Power BI, salvo como projeto (formato PBIP). Nesse formato o modelo e o relatório viram arquivos de texto, então dá para ler as tabelas e as medidas DAX direto aqui no GitHub.

- **Tabelas:** `ligacoes` (clientes e vendas por número de ligações recebidas, de [`sql/11_ligacoes_por_cliente.sql`](sql/11_ligacoes_por_cliente.sql)), `decis` (os 10 décimos da pontuação) e `perfil` (quatro CSVs de `resultados/` juntados no Power Query: campanha anterior, canal, idade e profissão).
- **Medidas DAX:** Taxa de Conversão, Ligações, Ligações por Venda, Conversão na Ligação, % Ligações a Menos (parar na 4ª), % Vendas Perdidas (parar na 4ª), % Vendas Acumulada, % Ligações Acumulada, Lift e Conversão por grupo.
- **Conferência:** os números do painel batem com [`resultados/numeros.json`](resultados/numeros.json): 41.188 clientes, 11,27% de conversão, 105.754 ligações, 58,0% das vendas ligando para 30% da lista, 19,3% menos ligações parando na 4ª e 65,1% de conversão de quem comprou na campanha anterior.

Trecho das medidas ([`ligacoes.tmdl`](powerbi/Telemarketing.SemanticModel/definition/tables/ligacoes.tmdl) e [`decis.tmdl`](powerbi/Telemarketing.SemanticModel/definition/tables/decis.tmdl)):

```dax
Conversão na Ligação =
VAR k = MAX(ligacoes[ligacoes_recebidas])
VAR chegaram = CALCULATE([Contatos], ligacoes[ligacoes_recebidas] >= k, REMOVEFILTERS(ligacoes))
RETURN DIVIDE([Vendas Totais], chegaram)

% Vendas Acumulada =
VAR d = MAX(decis[decil])
RETURN DIVIDE(
    CALCULATE(SUM(decis[vendas]), REMOVEFILTERS(decis), decis[decil] <= d),
    CALCULATE(SUM(decis[vendas]), REMOVEFILTERS(decis)))
```

**Para abrir:** instale o Power BI Desktop (gratuito), abra `powerbi/Telemarketing.pbip` e clique em **Atualizar**. Por padrão os dados vêm dos CSVs de `resultados/` neste repositório no GitHub. Para usar os arquivos do seu computador, vá em *Transformar dados > Editar parâmetros* e troque `PastaDados` pelo caminho da pasta `resultados\` (com a barra no fim). O projeto inteiro é escrito pelo [`powerbi/gerar_pbip.py`](powerbi/gerar_pbip.py).

## Cuidados nas contas

- **O ano pesa mais que o mês.** A base não traz o ano. Como o arquivo vem em ordem de data, o script conta um ano novo cada vez que o mês "volta" (por exemplo, de dezembro para março). Por essa estimativa, a conversão foi de 4,8% em 2008 para 19,5% em 2009 e 52,1% em 2010, e os meses de taxa alta (março, setembro, outubro, dezembro) são quase todos de 2009 e 2010. Por isso o mês não entrou na pontuação.
- **A vantagem do celular mistura canal e ano.** O celular era 50,5% dos contatos em 2008 e 91,8% em 2009, quando a conversão já era bem maior. Comparando dentro do mesmo ano ([`sql/10_ano_canal.sql`](sql/10_ano_canal.sql)): 5,7% contra 3,9% em 2008, 19,9% contra 14,6% em 2009 e 57,7% contra 28,4% em 2010. O celular continua na frente, mas com 1,4 a 2,0 vezes a taxa do fixo, abaixo das 2,8 vezes da conta geral. O teste z de celular contra fixo também compara anos misturados.
- **"Vendas perdidas" ao parar é um teto.** A conta supõe que quem comprou na 6ª ligação não compraria antes. Na prática, parte dessas vendas poderia acontecer numa ligação anterior.
- **A queda por ligação ficou sem teste.** Quem chegou à 5ª ligação também recebeu a 1ª, então os grupos não são independentes e o teste z não vale ali. A queda aparece só como número descritivo.
- **Pesos com poucos clientes são instáveis.** Alguns valores (por exemplo, "sem escolaridade", com 14 clientes no ajuste) têm peso alto mas pouca base. A tabela de pesos mostra quantos clientes há em cada um.
- **Associação, não causa.** Os números descrevem esta base histórica de um banco português.

## Conclusões

Números gerados pelo `analise.py` (também em `resultados/conclusoes.md` e `resultados/numeros.json`):

<!-- CONCLUSOES:INICIO -->
1. Tamanho: 41.188 clientes contatados de mai/2008 a nov/2010, com 105.754 ligações (2,57 por cliente). 4.640 compraram o depósito a prazo: conversão de 11,27%, ou uma venda a cada 22,8 ligações.
2. Quando parar: a 1ª ligação vende para 5,58% dos clientes, a 2ª para 5,14% de quem chegou nela e a 5ª para 2,41%, menos da metade da 1ª. Numa simulação com os dados históricos, parando depois da 4ª ligação o banco teria feito 19,3% menos ligações (20.409) e perdido no máximo 6,6% das vendas (306).
3. Quem compra mais: quem comprou na campanha anterior converte 65,1% (são só 3,3% dos contatos, mas 19,3% das vendas), contra 8,8% de quem está na primeira campanha. Depois, pela taxa: 65 ou mais anos (47,2%), estudante (31,4%), aposentado (25,2%), até 24 anos (24,0%) e celular (14,7%). O celular converte 14,74% e o telefone fixo 5,23% (2,8 vezes a taxa do fixo), mas parte dessa vantagem vem do ano: o celular era 50,5% dos contatos em 2008 e 91,8% em 2009, quando a conversão já era bem maior. Comparando dentro do mesmo ano estimado, o celular ainda converte mais (em 2008, 5,7% no celular contra 3,9% no fixo; em 2009, 19,9% contra 14,6%; em 2010, 57,7% contra 28,4%), mas de 1,4 a 2,0 vezes a taxa do fixo, abaixo das 2,8 vezes da conta geral. As faixas de 35 a 44 e 45 a 54 anos ficam em 8,7% e, por profissão, Operário tem a menor taxa (6,9%).
4. Teste estatístico (teste z de duas proporções, 95% de confiança): a diferença entre celular e fixo é de 9,5 pontos percentuais (intervalo de 8,9 a 10,1; p-valor menor que 0,001); entre quem comprou na campanha anterior e quem está na primeira, 56,3 pontos (53,7 a 58,8; p-valor menor que 0,001). Como são 3 comparações ao mesmo tempo, o limite foi dividido por 3 (correção de Bonferroni: p-valor abaixo de 0,0167); as três diferenças continuam bem abaixo dele.
5. Cuidado com o mês: março tem 50,5% de conversão e maio 6,4%, mas o ano pesa mais que o mês. Pelo ano estimado na ordem do arquivo, a conversão foi de 4,8% em 2008 (27.690 contatos) para 19,5% em 2009 e 52,1% em 2010 (anos estimados), e 96,2% dos contatos dos meses com menos de 1.000 contatos (março, setembro, outubro e dezembro) caem em 2009 e 2010.
6. Pontuação: uma regressão logística com 9 informações que o banco tem antes de ligar (sem a duração da ligação) foi ajustada em 28.832 clientes e testada em outros 12.356. Os 10% com maior pontuação converteram 38,7% (3,43 vezes a média do teste, 11,27%) e os 10% com menor, 3,6%. AUC no teste sorteado: 0,727; ajustando no começo da campanha e testando no fim: 0,669.
7. Economia, numa simulação com os dados históricos: ligando só para os 30% mais prováveis, o banco teria feito 27,3% das ligações e manteria 58,0% das vendas; com os 50% mais prováveis, 46,1% das ligações e 76,7% das vendas. Na conferência mais dura (ajuste nos 70% mais antigos, teste nos 30% mais recentes), os 30% mais prováveis concentrariam 51,0% das vendas.
<!-- CONCLUSOES:FIM -->

Outros gráficos: [quando parar](graficos/retorno_por_ligacao.png), [conversão por grupo](graficos/conversao_por_grupo.png), [profissão](graficos/profissao.png), [mês e ano](graficos/mes_e_ano.png), [décimos da pontuação](graficos/lift_decis.png).

## Como rodar

Precisa de Python 3.9 ou mais novo, com pandas, numpy e matplotlib:

```
python -m pip install pandas numpy matplotlib
python -I analise.py
```

O script baixa a base da UCI para `dados/` se ela ainda não estiver lá (cerca de 1 MB em zip) e gera `resultados/`, `graficos/` e `painel.html`. Para baixar à mão (PowerShell, dentro da pasta do projeto):

```powershell
mkdir dados
curl.exe -L -o dados\bank+marketing.zip "https://archive.ics.uci.edu/static/public/222/bank+marketing.zip"
tar -xf dados\bank+marketing.zip -C dados
tar -xf dados\bank-additional.zip -C dados
Move-Item dados\bank-additional\bank-additional-full.csv dados\
```

O `-I` faz o Python ignorar pacotes instalados só para o seu usuário. Se aparecer "No module named pandas", instale num ambiente virtual ou rode sem o `-I`.

## Ferramentas

SQL (SQLite, com CTE e funções de janela), Python (pandas, numpy, matplotlib), regressão logística e teste de hipótese feitos à mão com numpy, Power BI (Power Query e DAX), HTML/CSS/JavaScript.
