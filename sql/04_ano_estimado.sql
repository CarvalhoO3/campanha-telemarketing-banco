-- Pergunta: a conversão mudou ao longo da campanha?
-- O ano não vem na base. Como o arquivo está em ordem de data (mai/2008 a
-- nov/2010), o analise.py conta um ano novo cada vez que o mês "volta"
-- (ex.: de dez para mar). É uma estimativa, usada só para mostrar a mudança.
SELECT
    ano_estimado,
    COUNT(*)                                       AS contatos,
    SUM(y = 'yes')                                 AS vendas,
    (100.0 * SUM(y = 'yes') / COUNT(*))    AS pct_conversao,
    (100.0 * SUM(contact = 'cellular') / COUNT(*)) AS pct_celular,
    (AVG(euribor3m))                       AS euribor_3m_media
FROM contatos
GROUP BY ano_estimado
ORDER BY ano_estimado;
