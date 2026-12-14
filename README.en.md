# Bank telemarketing: who to call first and when to stop calling

[Versão em português](README.md)

**Business question:** in a telemarketing campaign selling term deposits, who should the bank call first, and when should it stop calling the same client?

**Result in 30 seconds**

- Calling only the 30% of clients with the highest score, the bank would **keep 58.0% of sales with 27.3% of the calls** (measured on 12,356 clients the model did not see).
- Stopping after the 4th call to the same client would cut 19.3% of calls and lose at most 6.6% of sales.
- Clients who bought in the previous campaign convert at 65.1%, against 8.8% for first-time contacts (a 56.3 point gap, p-value below 0.001).

**[Open the interactive dashboard](https://carvalhoo3.github.io/campanha-telemarketing-banco/painel.html)** (in Portuguese, with a "call the top X%" simulator)

![Sales kept as the list grows, ordered by the score](graficos/ganho_pontuacao.png)

## What I would do with this

1. Sort the list before dialing: previous buyers first, then mobile numbers (within the same year, 1.4 to 2.0 times the landline rate) and the age extremes (65 or older: 47.2%; up to 24: 24.0%).
2. Cap the effort at 4 calls per client. From the 5th call on, each call sells less than half of what the 1st one sells.
3. Spend the saved calls on new clients from the top of the list.

## Data

- **Source:** [Bank Marketing](https://archive.ics.uci.edu/dataset/222/bank+marketing), UCI Machine Learning Repository, file `bank-additional-full.csv`: 41,188 clients of a Portuguese bank, May 2008 to Nov 2010. Moro, Rita and Cortez (2014), [doi:10.24432/C5K306](https://doi.org/10.24432/C5K306).
- **License:** [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), as stated on the [UCI dataset page](https://archive.ics.uci.edu/dataset/222/bank+marketing) (checked on 2026-12-14).

## Method

- **SQL (SQLite):** 12 commented queries in [`sql/`](sql/), with CTEs and window functions (`SUM() OVER` running totals for the "when to stop" analysis).
- **Score:** a logistic regression written with numpy, using 9 fields the bank knows before calling. Call duration was left out: it only exists after the call (sales lasted 553 seconds on average, against 221 for the rest). Fitted on 28,832 clients and tested on another 12,356: AUC 0.727. The top 10% converted 38.7%, the bottom 10% 3.6%. Fitting on the oldest 70% and testing on the newest 30%, the top 30% still held 51.0% of sales.
- **Statistics:** two-proportion z tests with 95% intervals and a Bonferroni correction for 3 comparisons ([`resultados/testes_estatisticos.csv`](resultados/testes_estatisticos.csv)). Mobile vs landline: 9.5 points (8.9 to 10.1), with years mixed (see limitations).

## Power BI dashboard

![Power BI dashboard](powerbi/print.png)

The [`powerbi/`](powerbi/) folder has the dashboard built in Power BI, saved as a Power BI project (PBIP), so the model and the report are plain text files you can read on GitHub.

- **Tables:** `ligacoes` (clients and sales by number of calls received, from [`sql/11_ligacoes_por_cliente.sql`](sql/11_ligacoes_por_cliente.sql)), `decis` (the 10 score deciles) and `perfil` (four CSVs from `resultados/` combined in Power Query).
- **DAX measures:** conversion rate, calls, conversion on the k-th call, % fewer calls and % sales lost when stopping after the 4th call, cumulative % of sales and of calls by score decile, lift and conversion by group.
- **Check:** the numbers match [`resultados/numeros.json`](resultados/numeros.json): 41,188 clients, 11.27% conversion, 105,754 calls, 58.0% of sales from the top 30% of the list, 19.3% fewer calls stopping after the 4th and 65.1% conversion for previous buyers.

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

**To open it:** install Power BI Desktop (free), open `powerbi/Telemarketing.pbip` and click **Refresh**. By default the data comes from the `resultados/` CSVs in this GitHub repository; to use local files, go to *Transform data > Edit parameters* and set `PastaDados` to your `resultados\` folder (ending with a backslash). The whole project is written by [`powerbi/gerar_pbip.py`](powerbi/gerar_pbip.py).

## Limitations

- The year is not in the data; it is estimated from the file order. Conversion went from 4.8% in 2008 to 52.1% in 2010, so months from different years are not comparable.
- The mobile advantage mixes channel and year: mobile was 50.5% of contacts in 2008 and 91.8% in 2009, when conversion was already much higher. Within each estimated year, mobile vs landline was 5.7% vs 3.9% (2008), 19.9% vs 14.6% (2009) and 57.7% vs 28.4% (2010), not the 2.8 times of the overall rates ([`sql/10_ano_canal.sql`](sql/10_ano_canal.sql)).
- "Sales lost" when stopping is an upper bound: some of those clients might have bought on an earlier call.
- Association, not cause: historical data from one Portuguese bank.

## How to run

```
python -m pip install -r requirements.txt
python -I analise.py
```

The script downloads the data from UCI into `dados/` if needed and rebuilds `resultados/`, `graficos/` and `painel.html`.

## Tools

SQL (SQLite), Python (pandas, numpy, matplotlib), Power BI (Power Query, DAX), HTML, CSS, JavaScript.
