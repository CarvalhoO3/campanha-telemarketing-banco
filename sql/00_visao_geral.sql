-- Pergunta: qual é o tamanho da campanha e quanto ela converte?
-- Cada linha da base é um cliente contatado; "campaign" é quantas ligações
-- ele recebeu nesta campanha (contando a última). Venda = y = 'yes'
-- (o cliente aceitou o depósito a prazo).
-- As porcentagens saem sem arredondar: o analise.py só arredonda na hora de
-- escrever (4 casas nos CSV, 1 ou 2 no texto), para não arredondar duas vezes.
SELECT
    COUNT(*)                                         AS contatos,
    SUM(y = 'yes')                                   AS vendas,
    (100.0 * SUM(y = 'yes') / COUNT(*))      AS pct_conversao,
    SUM(campaign)                                    AS ligacoes,
    (1.0 * SUM(campaign) / COUNT(*))         AS ligacoes_por_cliente,
    (1.0 * SUM(campaign) / SUM(y = 'yes'))   AS ligacoes_por_venda,
    (100.0 * SUM(contact = 'cellular') / COUNT(*))   AS pct_celular,
    (100.0 * SUM(poutcome <> 'nonexistent') / COUNT(*)) AS pct_contatado_antes,
    (AVG(duration))                          AS duracao_media_seg,
    (AVG(CASE WHEN y = 'yes' THEN duration END)) AS duracao_media_venda_seg,
    (AVG(CASE WHEN y = 'no'  THEN duration END)) AS duracao_media_sem_venda_seg
FROM contatos;
