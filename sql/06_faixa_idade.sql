-- Pergunta: a idade muda a chance de comprar?
SELECT
    faixa_idade,
    COUNT(*)                                       AS contatos,
    SUM(y = 'yes')                                 AS vendas,
    (100.0 * SUM(y = 'yes') / COUNT(*))    AS pct_conversao,
    (100.0 * COUNT(*) / SUM(COUNT(*)) OVER ()) AS pct_dos_contatos
FROM contatos
GROUP BY faixa_idade
ORDER BY MIN(age);
