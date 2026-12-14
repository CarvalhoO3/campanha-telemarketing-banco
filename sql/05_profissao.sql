-- Pergunta: quais profissões compram mais?
-- Ordenado pela conversão; a posição vem de uma função de janela.
SELECT
    RANK() OVER (ORDER BY 1.0 * SUM(y = 'yes') / COUNT(*) DESC) AS posicao,
    job                                            AS profissao,
    COUNT(*)                                       AS contatos,
    SUM(y = 'yes')                                 AS vendas,
    (100.0 * SUM(y = 'yes') / COUNT(*))    AS pct_conversao
FROM contatos
GROUP BY job
ORDER BY posicao;
