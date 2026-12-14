-- Pergunta: ligar para celular converte mais que para telefone fixo?
SELECT
    CASE contact WHEN 'cellular' THEN 'Celular' ELSE 'Telefone fixo' END AS canal,
    COUNT(*)                                       AS contatos,
    SUM(y = 'yes')                                 AS vendas,
    (100.0 * SUM(y = 'yes') / COUNT(*))    AS pct_conversao,
    (AVG(campaign))                        AS ligacoes_por_cliente,
    (100.0 * COUNT(*) / SUM(COUNT(*)) OVER ()) AS pct_dos_contatos
FROM contatos
GROUP BY contact
ORDER BY pct_conversao DESC;
