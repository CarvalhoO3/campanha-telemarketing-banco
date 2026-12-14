-- Pergunta: quem já comprou numa campanha anterior compra de novo?
-- poutcome: resultado da campanha anterior com este cliente
-- ('nonexistent' = não foi contatado antes).
SELECT
    CASE poutcome
        WHEN 'success'     THEN 'Comprou na anterior'
        WHEN 'failure'     THEN 'Não comprou na anterior'
        ELSE 'Primeira campanha' END             AS campanha_anterior,
    COUNT(*)                                       AS contatos,
    SUM(y = 'yes')                                 AS vendas,
    (100.0 * SUM(y = 'yes') / COUNT(*))    AS pct_conversao,
    (100.0 * COUNT(*) / SUM(COUNT(*)) OVER ()) AS pct_dos_contatos,
    (100.0 * SUM(y = 'yes') / SUM(SUM(y = 'yes')) OVER ()) AS pct_das_vendas
FROM contatos
GROUP BY poutcome
ORDER BY pct_conversao DESC;
