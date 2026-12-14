-- Dados do simulador do painel: dentro de cada segmento, os clientes de
-- teste são ordenados pela chance e divididos em 20 faixas de 5%
-- (NTILE com PARTITION BY). O painel soma as faixas para responder
-- "se eu ligar só para os X% mais prováveis deste segmento".
WITH segmentos AS (
    SELECT 'Todos' AS grupo, 'Todos os clientes' AS segmento, id, chance, y, campaign FROM pontuacao_teste
    UNION ALL
    SELECT 'Canal', CASE contact WHEN 'cellular' THEN 'Celular' ELSE 'Telefone fixo' END,
           id, chance, y, campaign FROM pontuacao_teste
    UNION ALL
    SELECT 'Faixa de idade', faixa_idade, id, chance, y, campaign FROM pontuacao_teste
    UNION ALL
    SELECT 'Campanha anterior',
           CASE poutcome WHEN 'success' THEN 'Comprou na anterior'
                         WHEN 'failure' THEN 'Não comprou na anterior'
                         ELSE 'Primeira campanha' END,
           id, chance, y, campaign FROM pontuacao_teste
),
faixas AS (
    SELECT grupo, segmento, y, campaign,
           NTILE(20) OVER (PARTITION BY grupo, segmento ORDER BY chance DESC, id) AS faixa
    FROM segmentos
)
SELECT grupo, segmento, faixa,
       COUNT(*)      AS clientes,
       SUM(y)        AS vendas,
       SUM(campaign) AS ligacoes
FROM faixas
GROUP BY grupo, segmento, faixa
ORDER BY grupo, segmento, faixa;
