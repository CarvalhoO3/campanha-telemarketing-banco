-- Pergunta: a pontuação separa quem compra de quem não compra?
-- Tabela pontuacao_teste: os 30% de clientes que o modelo NÃO viu no ajuste,
-- com a chance estimada (sem usar a duração da ligação).
-- NTILE(10) divide em 10 grupos iguais, do mais provável (1) ao menos (10).
-- lift = conversão do decil / conversão média do grupo de teste.
WITH decis AS (
    SELECT id, y, campaign,
           NTILE(10) OVER (ORDER BY chance DESC, id) AS decil,
           chance
    FROM pontuacao_teste
),
por_decil AS (
    SELECT decil,
           COUNT(*)        AS clientes,
           SUM(y)          AS vendas,
           SUM(campaign)   AS ligacoes,
           AVG(chance)     AS chance_media
    FROM decis
    GROUP BY decil
)
SELECT
    decil,
    clientes,
    vendas,
    ligacoes,
    (100.0 * vendas / clientes)                                  AS pct_conversao,
    (100.0 * chance_media)                                       AS pct_chance_media,
    ((1.0 * vendas / clientes) / (1.0 * SUM(vendas) OVER () / SUM(clientes) OVER ())) AS lift,
    (100.0 * SUM(clientes) OVER (ORDER BY decil) / SUM(clientes) OVER ()) AS pct_clientes_acum,
    (100.0 * SUM(vendas)   OVER (ORDER BY decil) / SUM(vendas)   OVER ()) AS pct_vendas_acum,
    (100.0 * SUM(ligacoes) OVER (ORDER BY decil) / SUM(ligacoes) OVER ()) AS pct_ligacoes_acum
FROM por_decil
ORDER BY decil;
