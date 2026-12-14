# Telemarketing de banco: proposta de lista ordenada e limite de 4 ligações por cliente

[English version](README.en.md)

Se o banco ligar primeiro para os 30% de clientes com maior pontuação, mantém **58,0% das vendas com 27,3% das ligações** (intervalo de 95%: 55,7% a 60,7% das vendas), medido em clientes que o modelo não viu.

Os dados são reais: um banco português ligou para 41.188 clientes oferecendo um depósito a prazo, de mai/2008 a nov/2010, e os autores do estudo publicaram a base na UCI. Foram 105.754 ligações e 4.640 vendas, uma venda a cada 22,8 ligações. Comparei quatro jeitos de gastar essas ligações:

| Regra para a próxima campanha | Ligações | Vendas | Onde foi medido |
|---|---:|---:|---|
| Ligar para todos, sem limite (o que o banco fez) | 100% | 100% | base inteira |
| Parar depois da 4ª ligação para o mesmo cliente | 19,3% a menos | no máximo 6,6% a menos | base inteira |
| Ligar só para os 50% com maior pontuação | 46,1% | 76,7% (74,4% a 78,7%) | 12.356 clientes que o modelo não viu |
| Ligar só para os 30% com maior pontuação | 27,3% | 58,0% (55,7% a 60,7%) | 12.356 clientes que o modelo não viu |

Recomendo juntar a regra das 4 ligações com uma das duas linhas de pontuação: ordenar a lista pela pontuação antes de discar e não passar da 4ª ligação por cliente. O corte de 30% ou 50% depende de quanta venda a gerência aceita trocar por menos ligações, e o [painel](https://carvalhoo3.github.io/campanha-telemarketing-banco/painel.html) tem um simulador para testar outros cortes e filtrar por segmento.

![Vendas mantidas conforme a lista cresce, ordenada pela pontuação](graficos/ganho_pontuacao.png)

## O que fazer na prática

1. Ordenar a lista antes de discar. No topo, quem comprou na campanha anterior (65,1% de conversão, contra 8,8% de quem está na primeira), números de celular e as pontas da idade (65 anos ou mais: 47,2%; até 24 anos: 24,0%). A pontuação junta isso numa nota por cliente.
2. Limitar a insistência a 4 ligações. A 1ª ligação vende para 5,58% dos clientes e a 2ª para 5,14% de quem chegou nela; da 5ª em diante, cada ligação vende menos da metade da 1ª (2,41% na 5ª).
3. Gastar as ligações economizadas com clientes novos do topo da lista, em vez de insistir em quem já disse não várias vezes.
4. Comparar metas dentro do mesmo ano. A conversão foi de 4,8% em 2008 para 52,1% em 2010, e comparar meses de anos diferentes engana.

## Por que a pontuação merece confiança

A coluna que mais "acerta" quem compra é `duration`, a duração da última ligação: as que venderam duraram em média 553 segundos, contra 221 nas outras. Só que ela só existe depois que a ligação aconteceu, e usá-la seria prever a resposta com a resposta. Deixei de fora, como a documentação da base recomenda. Pelo mesmo motivo saiu o número de ligações da campanha, que conta até a ligação que vendeu. Mês, dia e indicadores econômicos também ficaram fora, por outro motivo: dizem quando se ligou e são iguais para todos os clientes do mesmo dia, então não ajudam a escolher entre clientes.

Sobraram 9 informações que o banco tem antes de ligar. Com elas escrevi uma regressão logística só com numpy, sem biblioteca de modelo, e guardei os pesos em [`resultados/pesos_pontuacao.csv`](resultados/pesos_pontuacao.csv), em "vezes a chance". Sorteei 28.832 clientes para ajustar e 12.356 só para medir, com a mesma taxa de venda nos dois grupos. Na parte de teste, a AUC foi 0,727 (0,5 seria sorteio), com intervalo de 95% de 0,712 a 0,743. Os 10% de maior pontuação converteram 38,7%, 3,43 vezes a média do teste (11,27%), e os 10% de menor, 3,6%.

Os intervalos da pontuação vêm de bootstrap: sorteei com reposição os clientes de teste 2.000 vezes e recalculei a AUC e a parte das vendas nos 30% e 50% do topo. Escolhi bootstrap porque a "parte das vendas no topo" não tem fórmula pronta de intervalo. Ele mede só a incerteza da amostra de teste; os pesos ficam fixos, então a variação de um novo ajuste fica de fora.

Também fiz uma conferência mais dura: ajustei nos 70% de contatos mais antigos e testei nos 30% mais recentes, quando a conversão já era bem maior. A AUC caiu para 0,669, e os 30% mais prováveis ainda concentraram 51,0% das vendas.

Os décimos da pontuação saem de [`sql/08_decis_pontuacao.sql`](sql/08_decis_pontuacao.sql). `NTILE(10)` divide a parte de teste em dez grupos, e as somas acumuladas com `SUM() OVER (ORDER BY decil)` dão a curva do gráfico acima:

```sql
WITH decis AS (
    SELECT id, y, campaign,
           NTILE(10) OVER (ORDER BY chance DESC, id) AS decil,
           chance
    FROM pontuacao_teste
),
por_decil AS (
    SELECT decil,
           COUNT(*)        AS clientes,
           SUM(y)          AS vendas,
           SUM(campaign)   AS ligacoes,
           AVG(chance)     AS chance_media
    FROM decis
    GROUP BY decil
)
SELECT
    decil,
    clientes,
    vendas,
    ligacoes,
    (100.0 * vendas / clientes)                                  AS pct_conversao,
    (100.0 * chance_media)                                       AS pct_chance_media,
    ((1.0 * vendas / clientes) / (1.0 * SUM(vendas) OVER () / SUM(clientes) OVER ())) AS lift,
    (100.0 * SUM(clientes) OVER (ORDER BY decil) / SUM(clientes) OVER ()) AS pct_clientes_acum,
    (100.0 * SUM(vendas)   OVER (ORDER BY decil) / SUM(vendas)   OVER ()) AS pct_vendas_acum,
    (100.0 * SUM(ligacoes) OVER (ORDER BY decil) / SUM(ligacoes) OVER ()) AS pct_ligacoes_acum
FROM por_decil
ORDER BY decil;
```

A regra de parar na 4ª vem de [`sql/01_ligacoes_retorno.sql`](sql/01_ligacoes_retorno.sql), que soma clientes, ligações e vendas "de cima para baixo" no número de ligações com `SUM() OVER (ORDER BY k DESC ROWS BETWEEN ...)`. São 12 consultas comentadas na pasta [`sql/`](sql/).

## As diferenças passam no teste?

Usei o teste z de duas proporções, com intervalo de 95%. A hipótese de partida é que os dois grupos convertem igual; o intervalo mostra entre quanto e quanto a diferença real deve estar.

| Comparação | Diferença | Intervalo de 95% | p-valor |
|---|---:|---:|---:|
| Comprou na campanha anterior contra primeira campanha | 56,3 pontos | 53,7 a 58,8 | menor que 0,001 |
| 10% de maior pontuação contra os outros 90% (teste) | 30,5 pontos | 27,7 a 33,2 | menor que 0,001 |
| Celular contra fixo (anos misturados) | 9,5 pontos | 8,9 a 10,1 | menor que 0,001 |

Como são 3 comparações, dividi o limite do p-valor por 3 (correção de Bonferroni: abaixo de 0,0167), e as três ficam bem abaixo dele. Nenhum desses grupos foi sorteado pelo banco, então o teste diz que a diferença é grande demais para ser acaso da amostra e não diz por que ela existe. Resultados em [`resultados/testes_estatisticos.csv`](resultados/testes_estatisticos.csv).

## Uma conta que eu tinha exagerado

Na primeira versão, a recomendação mandava priorizar o celular com o número geral: 14,74% de conversão contra 5,23% no fixo, 2,8 vezes. Depois percebi que o celular era 50,5% dos contatos em 2008 e 91,8% em 2009, quando a conversão já era bem maior, então parte da vantagem vinha do ano. Escrevi a consulta [`sql/10_ano_canal.sql`](sql/10_ano_canal.sql) para comparar dentro de cada ano estimado: 5,7% contra 3,9% em 2008, 19,9% contra 14,6% em 2009 e 57,7% contra 28,4% em 2010. O celular continua na frente, com 1,4 a 2,0 vezes a taxa do fixo, e foi esse número que ficou na recomendação. O teste z da tabela acima ainda compara anos misturados.

## Painel no Power BI

![Painel no Power BI](powerbi/print.png)

A pasta [`powerbi/`](powerbi/) tem o painel montado no Power BI, salvo como projeto (formato PBIP). Nesse formato o modelo e o relatório viram arquivos de texto, então dá para ler as tabelas e as medidas DAX direto aqui no GitHub.

- Tabelas: `ligacoes` (clientes e vendas por número de ligações recebidas, de [`sql/11_ligacoes_por_cliente.sql`](sql/11_ligacoes_por_cliente.sql)), `decis` (os 10 décimos da pontuação) e `perfil` (quatro CSVs de `resultados/` juntados no Power Query: campanha anterior, canal, idade e profissão).
- Medidas DAX: Taxa de Conversão, Ligações, Ligações por Venda, Conversão na Ligação, % Ligações a Menos (parar na 4ª), % Vendas Perdidas (parar na 4ª), % Vendas Acumulada, % Ligações Acumulada, Lift e Conversão por grupo.
- Conferência: os números do painel batem com [`resultados/numeros.json`](resultados/numeros.json): 41.188 clientes, 11,27% de conversão, 105.754 ligações, 58,0% das vendas ligando para 30% da lista, 19,3% menos ligações parando na 4ª e 65,1% de conversão de quem comprou na campanha anterior.

Trecho das medidas ([`ligacoes.tmdl`](powerbi/Telemarketing.SemanticModel/definition/tables/ligacoes.tmdl) e [`decis.tmdl`](powerbi/Telemarketing.SemanticModel/definition/tables/decis.tmdl)):

```dax
Conversão na Ligação =
VAR k = MAX(ligacoes[ligacoes_recebidas])
VAR chegaram = CALCULATE([Contatos], ligacoes[ligacoes_recebidas] >= k, REMOVEFILTERS(ligacoes))
RETURN DIVIDE([Vendas Totais], chegaram)

% Vendas Acumulada =
VAR d = MAX(decis[decil])
RETURN DIVIDE(
    CALCULATE(SUM(decis[vendas]), REMOVEFILTERS(decis), decis[decil] <= d),
    CALCULATE(SUM(decis[vendas]), REMOVEFILTERS(decis)))
```

Para abrir, instale o Power BI Desktop (gratuito), abra `powerbi/Telemarketing.pbip` e clique em **Atualizar**. Por padrão os dados vêm dos CSVs de `resultados/` neste repositório no GitHub. Para usar os arquivos do seu computador, vá em *Transformar dados > Editar parâmetros* e troque `PastaDados` pelo caminho da pasta `resultados\` (com a barra no fim). O projeto inteiro é escrito pelo [`powerbi/gerar_pbip.py`](powerbi/gerar_pbip.py).

## Antes de aplicar

O ano não vem na base. Como o arquivo está em ordem de data, o script conta um ano novo cada vez que o mês "volta" (de dezembro para março, por exemplo). Por essa estimativa, os meses de taxa alta (março, setembro, outubro e dezembro) são quase todos de 2009 e 2010, mais um motivo para o mês ter ficado fora da pontuação.

"Vendas perdidas" ao parar na 4ª é um teto. A conta supõe que quem comprou na 6ª ligação não compraria antes, e parte dessas vendas poderia acontecer numa ligação anterior.

A queda de venda a cada nova ligação ficou sem teste estatístico. Quem chegou à 5ª ligação também recebeu a 1ª, os grupos não são independentes e o teste z não vale ali; a queda aparece só como número descritivo.

Alguns pesos da pontuação se apoiam em poucos clientes. "Sem escolaridade", por exemplo, tem 14 clientes no ajuste e peso alto; a tabela de pesos mostra quantos clientes há em cada valor.

A base tem 12 linhas repetidas, mantidas porque não há identificador de cliente, e tudo vem de um único banco português entre 2008 e 2010.

## O que eu testaria a seguir

Antes de trocar a regra da campanha inteira, eu faria um piloto: metade dos operadores segue a lista ordenada com limite de 4 ligações e a outra metade segue como hoje, com os clientes sorteados entre os dois grupos. É o único jeito de medir o efeito da regra, porque tudo aqui é simulação sobre o que já aconteceu.

Depois eu colocaria custo na conta. A base não tem o custo de uma ligação nem o valor de um depósito, e com esses dois números o corte de 30% ou 50% vira uma conta de lucro em vez de uma escolha da gerência.

Por fim, reajustaria a pontuação com os contatos mais recentes. No teste por tempo, a AUC foi 0,669, contra 0,727 no teste sorteado (os clientes de teste não são os mesmos nos dois), e a conversão foi de 5,6% no período de ajuste para 24,6% no período de teste ([`resultados/modelo_resumo.csv`](resultados/modelo_resumo.csv)). A minha hipótese, que não medi, é que uma pontuação ajustada no passado perde força quando a campanha muda tanto.

## Conclusões como o script escreve

O `analise.py` reescreve este bloco a cada execução, com os números de `resultados/numeros.json`:

<!-- CONCLUSOES:INICIO -->
1. Tamanho: 41.188 clientes contatados de mai/2008 a nov/2010, com 105.754 ligações (2,57 por cliente). 4.640 compraram o depósito a prazo: conversão de 11,27%, ou uma venda a cada 22,8 ligações.
2. Quando parar: a 1ª ligação vende para 5,58% dos clientes, a 2ª para 5,14% de quem chegou nela e a 5ª para 2,41%, menos da metade da 1ª. Numa simulação com os dados históricos, parando depois da 4ª ligação o banco teria feito 19,3% menos ligações (20.409) e perdido no máximo 6,6% das vendas (306).
3. Quem compra mais: quem comprou na campanha anterior converte 65,1% (são só 3,3% dos contatos, mas 19,3% das vendas), contra 8,8% de quem está na primeira campanha. Depois, pela taxa: 65 ou mais anos (47,2%), estudante (31,4%), aposentado (25,2%), até 24 anos (24,0%) e celular (14,7%). O celular converte 14,74% e o telefone fixo 5,23% (2,8 vezes a taxa do fixo), mas parte dessa vantagem vem do ano: o celular era 50,5% dos contatos em 2008 e 91,8% em 2009, quando a conversão já era bem maior. Comparando dentro do mesmo ano estimado, o celular ainda converte mais (em 2008, 5,7% no celular contra 3,9% no fixo; em 2009, 19,9% contra 14,6%; em 2010, 57,7% contra 28,4%), mas de 1,4 a 2,0 vezes a taxa do fixo, abaixo das 2,8 vezes da conta geral. As faixas de 35 a 44 e 45 a 54 anos ficam em 8,7% e, por profissão, Operário tem a menor taxa (6,9%).
4. Teste estatístico (teste z de duas proporções, 95% de confiança): a diferença entre celular e fixo é de 9,5 pontos percentuais (intervalo de 8,9 a 10,1; p-valor menor que 0,001); entre quem comprou na campanha anterior e quem está na primeira, 56,3 pontos (53,7 a 58,8; p-valor menor que 0,001). Como são 3 comparações ao mesmo tempo, o limite foi dividido por 3 (correção de Bonferroni: p-valor abaixo de 0,0167); as três diferenças continuam bem abaixo dele.
5. Cuidado com o mês: março tem 50,5% de conversão e maio 6,4%, mas o ano pesa mais que o mês. Pelo ano estimado na ordem do arquivo, a conversão foi de 4,8% em 2008 (27.690 contatos) para 19,5% em 2009 e 52,1% em 2010 (anos estimados), e 96,2% dos contatos dos meses com menos de 1.000 contatos (março, setembro, outubro e dezembro) caem em 2009 e 2010.
6. Pontuação: uma regressão logística com 9 informações que o banco tem antes de ligar (sem a duração da ligação) foi ajustada em 28.832 clientes e testada em outros 12.356. Os 10% com maior pontuação converteram 38,7% (3,43 vezes a média do teste, 11,27%) e os 10% com menor, 3,6%. AUC no teste sorteado: 0,727 (intervalo de 95%: 0,712 a 0,743); ajustando no começo da campanha e testando no fim: 0,669.
7. Economia, numa simulação com os dados históricos: ligando só para os 30% mais prováveis, o banco teria feito 27,3% das ligações e manteria 58,0% das vendas (intervalo de 95% por bootstrap com 2.000 sorteios: 55,7% a 60,7%); com os 50% mais prováveis, 46,1% das ligações e 76,7% das vendas (74,4% a 78,7%). Na conferência mais dura (ajuste nos 70% mais antigos, teste nos 30% mais recentes), os 30% mais prováveis concentrariam 51,0% das vendas.
<!-- CONCLUSOES:FIM -->

Outros gráficos: [quando parar](graficos/retorno_por_ligacao.png), [conversão por grupo](graficos/conversao_por_grupo.png), [profissão](graficos/profissao.png), [mês e ano](graficos/mes_e_ano.png), [décimos da pontuação](graficos/lift_decis.png).

## Fonte e licença

[Bank Marketing](https://archive.ics.uci.edu/dataset/222/bank+marketing), UCI Machine Learning Repository, arquivo `bank-additional-full.csv`: 41.188 clientes de campanhas de telemarketing de um banco português, de mai/2008 a nov/2010, com 20 colunas e a resposta (comprou ou não o depósito a prazo). Cada linha é um cliente contatado; a coluna `campaign` diz quantas ligações ele recebeu nesta campanha, contando a última.

Licença Creative Commons Attribution 4.0 International ([CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)), conforme a [página do conjunto na UCI](https://archive.ics.uci.edu/dataset/222/bank+marketing) (conferida em 07/12/2026): uso livre com crédito. Citação pedida pela fonte: S. Moro, P. Cortez e P. Rita. *A Data-Driven Approach to Predict the Success of Bank Telemarketing*. Decision Support Systems, 2014. [doi:10.1016/j.dss.2014.03.001](https://doi.org/10.1016/j.dss.2014.03.001). Conjunto: Moro, Rita e Cortez (2014), [doi:10.24432/C5K306](https://doi.org/10.24432/C5K306).

A base bruta fica em `dados/`, fora do repositório; no repositório ficam só os resultados agregados. O código está sob a licença MIT ([LICENSE](LICENSE)).

## Rodar

Python 3.9 ou mais novo, com pandas, numpy e matplotlib:

```
python -m pip install pandas numpy matplotlib
python -I analise.py
```

O script baixa a base da UCI para `dados/` se ela não estiver lá (cerca de 1 MB em zip), mostra a conferência dos dados (linhas, vazios, repetidas, valores "unknown" e as 4 ligações com duração 0, todas sem venda) e gera `resultados/`, `graficos/` e o `painel.html` a partir de `painel_modelo.html`. Para baixar à mão (PowerShell, na pasta do projeto):

```powershell
mkdir dados
curl.exe -L -o dados\bank+marketing.zip "https://archive.ics.uci.edu/static/public/222/bank+marketing.zip"
tar -xf dados\bank+marketing.zip -C dados
tar -xf dados\bank-additional.zip -C dados
Move-Item dados\bank-additional\bank-additional-full.csv dados\
```

Se o `-I` der "No module named pandas", rode sem ele. O painel HTML desenha os gráficos no navegador sem biblioteca externa; os PNG ficam em `graficos/`.
