-- Pergunta: em que mês a campanha converteu mais?
-- Cuidado: a base não traz o ano, e os meses de 2008 (o ano com mais
-- contatos e menor conversão) puxam maio a agosto para baixo. A coluna
-- pct_em_2008 mostra quanto de cada mês veio desse ano (ano estimado pela
-- ordem do arquivo, que vem em ordem de data).
SELECT
    month                                          AS mes,
    COUNT(*)                                       AS contatos,
    SUM(y = 'yes')                                 AS vendas,
    (100.0 * SUM(y = 'yes') / COUNT(*))    AS pct_conversao,
    (100.0 * SUM(ano_estimado = 2008) / COUNT(*)) AS pct_em_2008
FROM contatos
GROUP BY month
ORDER BY CASE month
    WHEN 'jan' THEN 1 WHEN 'feb' THEN 2 WHEN 'mar' THEN 3 WHEN 'apr' THEN 4
    WHEN 'may' THEN 5 WHEN 'jun' THEN 6 WHEN 'jul' THEN 7 WHEN 'aug' THEN 8
    WHEN 'sep' THEN 9 WHEN 'oct' THEN 10 WHEN 'nov' THEN 11 ELSE 12 END;
