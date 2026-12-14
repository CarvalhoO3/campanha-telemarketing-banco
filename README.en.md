# Bank telemarketing: a proposal to rank the list and cap calls at 4 per client

[Versão em português](README.md)

If the bank calls the top 30% of clients by score first, it keeps **58.0% of sales with 27.3% of the calls** (95% interval: 55.7% to 60.7% of sales), measured on clients the model never saw.

The data is real: a Portuguese bank called 41,188 clients to sell a term deposit between May 2008 and Nov 2010, and the study authors published the records on UCI. That was 105,754 calls and 4,640 sales, one sale every 22.8 calls. I compared four ways to spend those calls:

| Rule for the next campaign | Calls | Sales | Measured on |
|---|---:|---:|---|
| Call everyone, no cap (what the bank did) | 100% | 100% | full data |
| Stop after the 4th call to the same client | 19.3% fewer | at most 6.6% fewer | full data |
| Call only the top 50% by score | 46.1% | 76.7% (74.4% to 78.7%) | 12,356 clients the model did not see |
| Call only the top 30% by score | 27.3% | 58.0% (55.7% to 60.7%) | 12,356 clients the model did not see |

My recommendation combines the 4-call cap with one of the two score rows: rank the list by score before dialing and stop after the 4th call. The [dashboard](https://carvalhoo3.github.io/campanha-telemarketing-banco/painel.html) (in Portuguese) has a simulator for other cut-offs.

![Sales kept as the list grows, ordered by the score](graficos/ganho_pontuacao.png)

## Why the score holds up

Call duration predicts sales best, but it only exists after the call (sales lasted 553 seconds on average, against 221), so I left it out, as the dataset documentation suggests. The score is a logistic regression written with numpy, using 9 fields the bank knows before calling. Fitted on 28,832 clients and tested on another 12,356: AUC 0.727 (95% interval 0.712 to 0.743); the top 10% converted 38.7% and the bottom 10% 3.6%. I used a bootstrap for the intervals (2,000 resamples of the test clients), because the share of sales in the top 30% has no textbook formula; it covers sampling noise in the test set, with the weights held fixed. Fitting on the oldest 70% and testing on the newest 30% (a different test group), the AUC was 0.669 and the top 30% still held 51.0% of sales. Deciles come from [`sql/08_decis_pontuacao.sql`](sql/08_decis_pontuacao.sql), with a CTE, `NTILE(10)` and running `SUM() OVER (ORDER BY decil)`.

## Do the gaps pass a test?

Two-proportion z tests with 95% intervals and a Bonferroni correction for 3 comparisons ([`resultados/testes_estatisticos.csv`](resultados/testes_estatisticos.csv)): previous buyers vs first campaign, 56.3 points (53.7 to 58.8); top 10% by score vs the rest, 30.5 points (27.7 to 33.2); mobile vs landline, 9.5 points (8.9 to 10.1), with years mixed. All p-values are below 0.001. None of these groups was randomised, so the tests rule out sampling noise and say nothing about why the gaps exist.

## A number I had overstated

My first version told the bank to favour mobile numbers based on the overall rates, 14.74% against 5.23% (2.8 times). Mobile was 50.5% of contacts in 2008 and 91.8% in 2009, when conversion was already much higher, so I added [`sql/10_ano_canal.sql`](sql/10_ano_canal.sql) to compare within each estimated year: 5.7% vs 3.9% (2008), 19.9% vs 14.6% (2009) and 57.7% vs 28.4% (2010). Mobile still leads, at 1.4 to 2.0 times the landline rate.

## Power BI dashboard

![Power BI dashboard](powerbi/print.png)

The [`powerbi/`](powerbi/) folder has the dashboard built in Power BI, saved as a Power BI project (PBIP), so the model and the report are plain text files you can read on GitHub.

- Tables: `ligacoes` (clients and sales by number of calls received, from [`sql/11_ligacoes_por_cliente.sql`](sql/11_ligacoes_por_cliente.sql)), `decis` (the 10 score deciles) and `perfil` (four CSVs from `resultados/` combined in Power Query).
- DAX measures: conversion rate, calls, conversion on the k-th call, % fewer calls and % sales lost when stopping after the 4th call, cumulative % of sales and of calls by score decile, lift and conversion by group.
- Check: the numbers match [`resultados/numeros.json`](resultados/numeros.json): 41,188 clients, 11.27% conversion, 105,754 calls, 58.0% of sales from the top 30% of the list, 19.3% fewer calls stopping after the 4th and 65.1% conversion for previous buyers.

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

To open it, install Power BI Desktop (free), open `powerbi/Telemarketing.pbip` and click **Refresh**. By default the data comes from the `resultados/` CSVs in this GitHub repository; to use local files, go to *Transform data > Edit parameters* and set `PastaDados` to your `resultados\` folder (ending with a backslash). The whole project is written by [`powerbi/gerar_pbip.py`](powerbi/gerar_pbip.py).

## Before applying it

- The year is not in the data; it is estimated from the file order. Conversion went from 4.8% in 2008 to 52.1% in 2010, so months from different years are not comparable.
- "Sales lost" when stopping is an upper bound: some of those clients might have bought on an earlier call.
- The drop in sales per extra call has no significance test, because the groups overlap.
- Historical data from one Portuguese bank.

## What I would test next

A pilot before changing the whole campaign: half the agents follow the ranked list with the 4-call cap, the other half keep the current routine, with clients randomly split between them. Everything above is a simulation on past calls, and only a randomised pilot measures the effect of the rule. With the cost of a call and the value of a deposit, which the data does not have, the 30% or 50% cut-off becomes a profit calculation. I would also refit the score on recent contacts: in the time-based test the AUC was 0.669 (against 0.727 on a different, random test group) while conversion rose from 5.6% to 24.6% ([`resultados/modelo_resumo.csv`](resultados/modelo_resumo.csv)).

## Data and license

[Bank Marketing](https://archive.ics.uci.edu/dataset/222/bank+marketing), UCI Machine Learning Repository, file `bank-additional-full.csv`. Moro, Rita and Cortez (2014), [doi:10.24432/C5K306](https://doi.org/10.24432/C5K306). License [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), as stated on the [UCI dataset page](https://archive.ics.uci.edu/dataset/222/bank+marketing). The raw file stays out of the repository. Code under the MIT license ([LICENSE](LICENSE)).

## Run it

```
python -m pip install -r requirements.txt
python -I analise.py
```

The script downloads the data from UCI into `dados/` if needed and rebuilds `resultados/`, `graficos/` and `painel.html`.
