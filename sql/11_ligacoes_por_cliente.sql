-- Pergunta: quantos clientes receberam 1, 2, 3... ligações, e quantos deles compraram?
-- Tabela base do painel de Power BI (powerbi/): sem corte no número de ligações,
-- para que as medidas DAX refaçam os totais (contatos, vendas, ligações) e o
-- efeito de parar depois da k-ésima ligação.
SELECT
    campaign        AS ligacoes_recebidas,
    COUNT(*)        AS clientes,
    SUM(y = 'yes')  AS vendas
FROM contatos
GROUP BY campaign
ORDER BY campaign;
