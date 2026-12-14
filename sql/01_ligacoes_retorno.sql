-- Pergunta: a cada nova ligação para o mesmo cliente, quanto ainda se vende?
-- E quanto se economiza (e se perde) parando de insistir depois da k-ésima?
--
-- Como "campaign" conta as ligações até o fim (inclusive a última), quem
-- comprou comprou na ligação número "campaign". Então, para a ligação k:
--   chegaram_k  = clientes que receberam pelo menos k ligações
--   vendas_k    = clientes que compraram exatamente na ligação k
--   pct_venda_k = vendas_k / chegaram_k (chance de a ligação k vender)
-- Parar depois da ligação k:
--   ligações economizadas = soma de (campaign - k) de quem passou de k
--   vendas perdidas       = vendas que aconteceram depois da ligação k
-- (supõe que essas vendas não aconteceriam antes; é um limite de quanto se perde)
-- Funções de janela acumulam "de cima para baixo" no número de ligações.
WITH por_k AS (
    SELECT campaign AS k,
           COUNT(*)          AS clientes,
           SUM(y = 'yes')    AS vendas,
           SUM(campaign)     AS ligacoes
    FROM contatos
    GROUP BY campaign
),
acumulado AS (
    SELECT
        k, clientes, vendas,
        SUM(clientes) OVER (ORDER BY k DESC)  AS chegaram,
        COALESCE(SUM(clientes) OVER (ORDER BY k DESC ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING), 0) AS clientes_depois,
        COALESCE(SUM(ligacoes) OVER (ORDER BY k DESC ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING), 0) AS ligacoes_depois,
        COALESCE(SUM(vendas)   OVER (ORDER BY k DESC ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING), 0) AS vendas_depois,
        SUM(ligacoes) OVER () AS ligacoes_total,
        SUM(vendas)   OVER () AS vendas_total
    FROM por_k
)
SELECT
    k                                                     AS ligacao,
    chegaram                                              AS clientes_que_chegaram,
    vendas                                                AS vendas_nesta_ligacao,
    (100.0 * vendas / chegaram)                   AS pct_venda_nesta_ligacao,
    ligacoes_depois - k * clientes_depois                 AS ligacoes_economizadas_se_parar,
    (100.0 * (ligacoes_depois - k * clientes_depois) / ligacoes_total) AS pct_ligacoes_economizadas,
    vendas_depois                                         AS vendas_perdidas_se_parar,
    (100.0 * vendas_depois / vendas_total)        AS pct_vendas_perdidas
FROM acumulado
WHERE k <= 15
ORDER BY k;
