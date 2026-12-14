-- Pergunta: a vantagem do celular sobre o fixo continua dentro de cada ano?
-- O celular ganhou peso ao longo da campanha (e a conversão subiu muito de um
-- ano para o outro), então a taxa geral por canal mistura canal e ano.
-- Aqui a comparação é feita dentro do mesmo ano estimado.
-- Janela: parte de cada canal nos contatos do ano.
WITH ano_canal AS (
    SELECT
        ano_estimado,
        CASE contact WHEN 'cellular' THEN 'Celular' ELSE 'Telefone fixo' END AS canal,
        COUNT(*)       AS contatos,
        SUM(y = 'yes') AS vendas
    FROM contatos
    GROUP BY ano_estimado, contact
)
SELECT
    ano_estimado,
    canal,
    contatos,
    vendas,
    100.0 * vendas / contatos                                          AS pct_conversao,
    100.0 * contatos / SUM(contatos) OVER (PARTITION BY ano_estimado)  AS pct_dos_contatos_do_ano
FROM ano_canal
ORDER BY ano_estimado, canal;
