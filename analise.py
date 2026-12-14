"""
Campanha de telemarketing de um banco português: a quem ligar primeiro
para vender o depósito a prazo, e quando parar de insistir.

O que faz:
1. Baixa a base Bank Marketing da UCI (se ainda não estiver em dados/),
   confere e grava num banco SQLite (dados/campanha.sqlite, recriado a cada vez).
2. Ajusta uma pontuação simples e explicável (regressão logística feita
   com numpy, SEM a duração da ligação) em 70% dos clientes e grava a
   chance estimada dos outros 30% no banco.
3. Roda as consultas da pasta sql/ e salva cada resultado em resultados/.
4. Gera os gráficos em graficos/, resultados/numeros.json,
   resultados/conclusoes.md e painel.html (a partir de painel_modelo.html).

Como rodar (num ambiente virtual, com as versões de requirements.txt):
    python -m venv .venv
    .venv\Scripts\activate        (Linux/Mac: source .venv/bin/activate)
    python -m pip install -r requirements.txt
    python -I analise.py
"""
import html
import io
import json
import math
import os
import sqlite3
import sys
import urllib.error
import urllib.request
import warnings
import zipfile
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from string import Template

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

sys.stdout.reconfigure(encoding="utf-8")

PASTA = Path(__file__).resolve().parent
DADOS = PASTA / "dados"
SQL = PASTA / "sql"
GRAFICOS = PASTA / "graficos"
RESULTADOS = PASTA / "resultados"
BANCO = DADOS / "campanha.sqlite"
CSV = DADOS / "bank-additional-full.csv"
URL = "https://archive.ics.uci.edu/static/public/222/bank+marketing.zip"

SEMENTE = 42          # sorteio da divisão ajuste/teste
PARTE_TESTE = 0.30    # 30% dos clientes ficam fora do ajuste
L2 = 1.0              # penalidade leve para os pesos não explodirem em grupos pequenos
REPETICOES = 2000    # sorteios do bootstrap para o intervalo de 95%
PARTES = (30, 50)     # partes da lista destacadas no texto (em %, múltiplos de 10)
LINHAS_ESPERADAS = 41188
ANOS_ESPERADOS = {2008, 2009, 2010}

MESES_EN = "jan feb mar apr may jun jul aug sep oct nov dec".split()
MESES_PT = "jan fev mar abr mai jun jul ago set out nov dez".split()
MES_PT = dict(zip(MESES_EN, MESES_PT))
MES_NOME = dict(zip(MESES_EN, ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho",
                                "agosto", "setembro", "outubro", "novembro", "dezembro"]))
PROFISSOES = {
    "admin.": "Administrativo", "blue-collar": "Operário", "entrepreneur": "Empresário",
    "housemaid": "Empregada doméstica", "management": "Gestão", "retired": "Aposentado",
    "self-employed": "Autônomo", "services": "Serviços", "student": "Estudante",
    "technician": "Técnico", "unemployed": "Desempregado", "unknown": "Não informado",
}
FAIXAS_IDADE = [(0, 24, "até 24"), (25, 34, "25 a 34"), (35, 44, "35 a 44"),
                (45, 54, "45 a 54"), (55, 64, "55 a 64"), (65, 200, "65 ou mais")]

# Colunas que entram na pontuação: só o que o banco sabe ANTES de ligar.
# Ficam de fora: duration (só existe depois da ligação e praticamente
# entrega o resultado), campaign (conta as ligações até o fim, inclusive a
# que vendeu), mês, dia e indicadores econômicos (dizem QUANDO se ligou, iguais
# para todos os clientes do mesmo dia; não ajudam a escolher entre clientes).
VARIAVEIS = ["faixa_idade", "job", "marital", "education", "default", "housing",
             "loan", "contact", "poutcome"]
NOMES_VARIAVEIS = {
    "faixa_idade": "Idade", "job": "Profissão", "marital": "Estado civil",
    "education": "Escolaridade", "default": "Crédito em atraso", "housing": "Financiamento imobiliário",
    "loan": "Empréstimo pessoal", "contact": "Canal", "poutcome": "Campanha anterior",
}
VALORES_PT = {
    "contact": {"cellular": "celular", "telephone": "telefone fixo"},
    "poutcome": {"success": "comprou", "failure": "não comprou", "nonexistent": "não foi contatado"},
    "marital": {"married": "casado", "single": "solteiro", "divorced": "divorciado ou viúvo", "unknown": "não informado"},
    "education": {"basic.4y": "fundamental 4 anos", "basic.6y": "fundamental 6 anos",
                  "basic.9y": "fundamental 9 anos", "high.school": "ensino médio",
                  "illiterate": "sem escolaridade", "professional.course": "curso técnico",
                  "university.degree": "superior", "unknown": "não informado"},
    "default": {"no": "não", "yes": "sim", "unknown": "não informado"},
    "housing": {"no": "não", "yes": "sim", "unknown": "não informado"},
    "loan": {"no": "não", "yes": "sim", "unknown": "não informado"},
}

TINTA = "#22201C"
GRAFITE = "#5A544A"
COBALTO = "#0B6B63"   # petróleo, a cor de ação do painel
CINZA = "#A39A8B"
CORAL = "#D9622F"     # só no dado que importa

plt.rcParams.update({
    "font.size": 11,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.edgecolor": "#BDB3A3",
    "axes.titlesize": 13,
    "axes.titleweight": "bold",
    "axes.titlelocation": "left",
    "axes.titlepad": 12,
    "text.color": TINTA,
    "axes.labelcolor": GRAFITE,
    "xtick.color": GRAFITE,
    "ytick.color": GRAFITE,
})


# ---------- formatação no padrão brasileiro ----------

def br(valor, casas=1):
    # arredonda "meio para cima" sobre o número escrito (50,55 -> 50,6), igual ao navegador
    valor = Decimal(str(float(valor))).quantize(Decimal(1).scaleb(-casas), rounding=ROUND_HALF_UP)
    texto = f"{valor:,.{casas}f}"
    return texto.replace(",", "_").replace(".", ",").replace("_", ".")


def inteiro(valor):
    return br(int(round(valor)), 0)


# ---------- 1. dados ----------

def baixar():
    if CSV.exists():
        return
    DADOS.mkdir(exist_ok=True)
    print(f"Baixando {URL}")
    try:
        with urllib.request.urlopen(URL, timeout=120) as resposta:
            externo = zipfile.ZipFile(io.BytesIO(resposta.read()))
        # o zip da UCI traz outros dois zips; a base completa está em bank-additional.zip
        interno = zipfile.ZipFile(io.BytesIO(externo.read("bank-additional.zip")))
        conteudo = interno.read("bank-additional/bank-additional-full.csv")
    except urllib.error.URLError as erro:
        raise SystemExit(f"Não consegui baixar a base ({erro}). Confira a internet ou baixe à mão "
                         "(veja 'Como rodar' no README).")
    except zipfile.BadZipFile:
        raise SystemExit("O arquivo baixado não é um zip válido. A UCI pode ter mudado o endereço; "
                         "baixe à mão (veja 'Como rodar' no README).")
    except KeyError as erro:
        raise SystemExit(f"O zip da UCI não tem o arquivo esperado ({erro}). Baixe à mão "
                         "(veja 'Como rodar' no README).")
    # grava num arquivo temporário e só depois troca, para nunca deixar um CSV pela metade
    temporario = CSV.with_suffix(".tmp")
    temporario.write_bytes(conteudo)
    os.replace(temporario, CSV)


def faixa_idade(idade):
    for minimo, maximo, rotulo in FAIXAS_IDADE:
        if minimo <= idade <= maximo:
            return rotulo
    raise ValueError(idade)


def ano_estimado(meses):
    """O arquivo está em ordem de data (mai/2008 a nov/2010), mas não traz o ano.
    Conta um ano novo cada vez que o mês volta para trás (ex.: dez -> mar)."""
    ano, anterior, anos = 2008, None, []
    for mes in meses:
        if anterior is not None and MESES_EN.index(mes) < MESES_EN.index(anterior):
            ano += 1
        anos.append(ano)
        anterior = mes
    return anos


def carregar_banco():
    baixar()
    df = pd.read_csv(CSV, sep=";")
    df.columns = [c.replace(".", "_") for c in df.columns]

    repetidas = int(df.duplicated().sum())
    duracao_zero = int((df["duration"] == 0).sum())
    duracao_zero_sem_venda = bool((df.loc[df["duration"] == 0, "y"] == "no").all())
    print("Conferência dos dados")
    print(f"  {inteiro(len(df))} linhas e {len(df.columns)} colunas")
    print(f"  células vazias: {int(df.isna().sum().sum())}")
    print(f"  linhas repetidas (todas as colunas iguais): {repetidas} "
          "(mantidas: a base não tem identificador de cliente, podem ser pessoas diferentes)")
    print(f"  resposta y: {df['y'].value_counts().to_dict()}")
    print(f"  idade entre {df['age'].min()} e {df['age'].max()}; "
          f"ligações na campanha entre {df['campaign'].min()} e {df['campaign'].max()}")
    print(f"  ligações com duração 0: {duracao_zero} (todas sem venda: {duracao_zero_sem_venda})")
    print(f"  'unknown' por coluna: "
          f"{ {c: int((df[c] == 'unknown').sum()) for c in df.columns if (df[c] == 'unknown').any()} }")
    if len(df) != LINHAS_ESPERADAS:
        raise ValueError(f"a base completa tem {LINHAS_ESPERADAS} linhas; vieram {len(df)}")
    if set(df["y"]) != {"yes", "no"}:
        raise ValueError(f"valores inesperados em y: {set(df['y'])}")
    sem_nome = set(df["job"]) - set(PROFISSOES)
    if sem_nome:
        raise ValueError(f"profissões sem tradução: {sem_nome}")
    if not set(df["month"]) <= set(MESES_EN):
        raise ValueError(f"meses inesperados: {set(df['month']) - set(MESES_EN)}")

    df.insert(0, "id", range(1, len(df) + 1))  # ordem do arquivo = ordem de data
    df["ano_estimado"] = ano_estimado(df["month"])
    if set(df["ano_estimado"]) != ANOS_ESPERADOS:
        raise ValueError(f"anos estimados fora do esperado: {sorted(set(df['ano_estimado']))}")
    df["faixa_idade"] = df["age"].map(faixa_idade)
    df["job"] = df["job"].map(PROFISSOES)
    print(f"  ano estimado pela ordem: {df['ano_estimado'].value_counts().sort_index().to_dict()}")
    df.attrs["conferencia"] = {"repetidas": repetidas, "duracao_zero": duracao_zero,
                               "duracao_zero_sem_venda": duracao_zero_sem_venda}

    BANCO.unlink(missing_ok=True)
    con = sqlite3.connect(BANCO)
    df.to_sql("contatos", con, index=False)
    con.commit()
    return con, df


# ---------- 2. pontuação (regressão logística com numpy) ----------

def matriz(df, colunas):
    """Uma coluna 0/1 por valor de cada variável, menos o valor mais comum
    (que vira a referência, embutida no intercepto)."""
    partes, nomes = [np.ones((len(df), 1))], [("intercepto", "")]
    for var in VARIAVEIS:
        for valor in colunas[var]:
            partes.append((df[var].to_numpy() == valor).astype(float)[:, None])
            nomes.append((var, valor))
    return np.hstack(partes), nomes


def ajustar_logistica(X, y):
    """Newton-Raphson (IRLS) com penalidade L2 leve (o intercepto não é penalizado)."""
    w = np.zeros(X.shape[1])
    penal = np.full(X.shape[1], L2)
    penal[0] = 0
    for _ in range(50):
        p = 1 / (1 + np.exp(-X @ w))
        gradiente = X.T @ (p - y) + penal * w
        hessiana = (X * (p * (1 - p))[:, None]).T @ X + np.diag(penal)
        passo = np.linalg.solve(hessiana, gradiente)
        w -= passo
        if np.abs(passo).max() < 1e-8:
            return w
    warnings.warn("a regressão logística não convergiu em 50 passos; confira os pesos")
    return w


def auc(chance, y):
    """Área sob a curva ROC pela soma de postos (empates recebem posto médio)."""
    postos = pd.Series(chance).rank().to_numpy()
    positivos = y == 1
    n1, n0 = positivos.sum(), (~positivos).sum()
    return (postos[positivos].sum() - n1 * (n1 + 1) / 2) / (n1 * n0)


def captura(chance, y, parte):
    """Parte das vendas que fica nos `parte` clientes de maior chance."""
    ordem = np.argsort(-chance, kind="stable")
    corte = int(round(len(y) * parte))
    return y[ordem[:corte]].sum() / y.sum()


def bootstrap_teste(chance, y):
    """Intervalo de 95% (percentis 2,5 e 97,5) por bootstrap: sorteia com reposição os
    clientes de teste e recalcula a AUC e a parte das vendas nos 30% e 50% de maior chance.
    Mede a incerteza da amostra de teste; os pesos da pontuação ficam fixos."""
    sorteio = np.random.default_rng(SEMENTE + 1)
    valores = {"auc": [], **{f"captura_{p}": [] for p in PARTES}}
    for _ in range(REPETICOES):
        i = sorteio.integers(0, len(y), len(y))
        valores["auc"].append(auc(chance[i], y[i]))
        for p in PARTES:
            valores[f"captura_{p}"].append(captura(chance[i], y[i], p / 100))
    return {chave: np.percentile(v, [2.5, 97.5]) for chave, v in valores.items()}


def pontuar(con, df):
    y = (df["y"] == "yes").to_numpy().astype(float)
    sorteio = np.random.default_rng(SEMENTE)
    teste = np.zeros(len(df), dtype=bool)
    for classe in (0, 1):  # mesmo percentual de vendas nos dois grupos
        indices = np.flatnonzero(y == classe)
        teste[sorteio.choice(indices, int(round(len(indices) * PARTE_TESTE)), replace=False)] = True

    ajuste = df[~teste]
    colunas = {var: [v for v in ajuste[var].value_counts().index[1:]] for var in VARIAVEIS}
    referencia = {var: ajuste[var].value_counts().index[0] for var in VARIAVEIS}
    X, nomes = matriz(df, colunas)
    w = ajustar_logistica(X[~teste], y[~teste])
    chance = 1 / (1 + np.exp(-X @ w))

    auc_teste = auc(chance[teste], y[teste])
    auc_ajuste = auc(chance[~teste], y[~teste])
    ic = bootstrap_teste(chance[teste], y[teste])

    # Conferência extra: ajustar só no começo da campanha (70% mais antigos)
    # e testar no fim, quando a conversão era bem maior.
    corte = int(len(df) * (1 - PARTE_TESTE))
    w_tempo = ajustar_logistica(X[:corte], y[:corte])
    chance_tempo = 1 / (1 + np.exp(-X[corte:] @ w_tempo))
    tempo = {
        "auc": auc(chance_tempo, y[corte:]),
        "captura_30": captura(chance_tempo, y[corte:], PARTES[0] / 100),
        "captura_50": captura(chance_tempo, y[corte:], PARTES[1] / 100),
        "pct_conversao_ajuste": y[:corte].mean() * 100,
        "pct_conversao_teste": y[corte:].mean() * 100,
    }

    pd.DataFrame({
        "id": df.loc[teste, "id"], "chance": chance[teste], "y": y[teste].astype(int),
        "campaign": df.loc[teste, "campaign"], "contact": df.loc[teste, "contact"],
        "faixa_idade": df.loc[teste, "faixa_idade"], "poutcome": df.loc[teste, "poutcome"],
    }).to_sql("pontuacao_teste", con, index=False)
    con.commit()

    # tabela dos pesos, em "vezes a chance" (razão de chances) contra a referência
    linhas = []
    for (var, valor), peso in zip(nomes[1:], w[1:]):
        n = int((ajuste[var] == valor).sum())
        linhas.append({
            "variavel": NOMES_VARIAVEIS[var],
            "valor": VALORES_PT.get(var, {}).get(valor, valor),
            "referencia": VALORES_PT.get(var, {}).get(referencia[var], referencia[var]),
            "peso": round(float(peso), 3),
            "vezes_a_chance": round(float(np.exp(peso)), 2),
            "clientes_no_ajuste": n,
        })
    pesos = pd.DataFrame(linhas).sort_values("peso", ascending=False)
    RESULTADOS.mkdir(exist_ok=True)
    pesos.to_csv(RESULTADOS / "pesos_pontuacao.csv", index=False, encoding="utf-8-sig")

    modelo = {
        "clientes_ajuste": int((~teste).sum()), "clientes_teste": int(teste.sum()),
        "auc_teste": auc_teste, "auc_ajuste": auc_ajuste, "tempo": tempo,
        "intercepto": float(w[0]),
        "ic_auc_min": ic["auc"][0], "ic_auc_max": ic["auc"][1],
        **{f"ic_captura_{p}_{lado}": ic[f"captura_{p}"][j]
           for p in PARTES for j, lado in enumerate(("min", "max"))},
    }
    pd.DataFrame([{**{k: v for k, v in modelo.items() if k != "tempo"},
                   **{f"tempo_{k}": v for k, v in tempo.items()}}]).round(4).to_csv(
        RESULTADOS / "modelo_resumo.csv", index=False, encoding="utf-8-sig")
    print(f"\nPontuação: AUC no teste {auc_teste:.3f} (no ajuste {auc_ajuste:.3f}); "
          f"teste no tempo: AUC {tempo['auc']:.3f}, top 30% captura {tempo['captura_30']:.1%}")
    print(pesos.to_string(index=False))
    return modelo, pesos


def teste_duas_proporcoes(nome, grupo_a, n_a, v_a, grupo_b, n_b, v_b):
    """Teste z para diferença entre duas taxas de conversão.
    H0: as duas taxas são iguais. p-valor bilateral pelo erro padrão combinado;
    intervalo de 95% da diferença pelo erro padrão separado (Wald)."""
    p_a, p_b = v_a / n_a, v_b / n_b
    p_comb = (v_a + v_b) / (n_a + n_b)
    z = (p_a - p_b) / math.sqrt(p_comb * (1 - p_comb) * (1 / n_a + 1 / n_b))
    p_valor = math.erfc(abs(z) / math.sqrt(2))
    ep = math.sqrt(p_a * (1 - p_a) / n_a + p_b * (1 - p_b) / n_b)
    dif = p_a - p_b
    return {
        "comparacao": nome, "grupo_a": grupo_a, "clientes_a": n_a, "vendas_a": v_a,
        "pct_a": 100 * p_a, "grupo_b": grupo_b, "clientes_b": n_b, "vendas_b": v_b,
        "pct_b": 100 * p_b, "diferenca_pp": 100 * dif,
        "ic95_min_pp": 100 * (dif - 1.96 * ep), "ic95_max_pp": 100 * (dif + 1.96 * ep),
        "z": z, "p_valor": p_valor,
    }


def testes_estatisticos(r):
    canal = r["02_canal"].set_index("canal")
    ant = r["07_campanha_anterior"].set_index("campanha_anterior")
    decis = r["08_decis_pontuacao"].set_index("decil")
    # Só grupos sem sobreposição (cada cliente está em um grupo só). A comparação
    # 1ª x 5ª ligação fica como número descritivo: quem chegou à 5ª também recebeu
    # a 1ª, então as amostras não são independentes e o teste z não vale.
    testes = [
        teste_duas_proporcoes(
            "Canal", "Celular", int(canal.loc["Celular", "contatos"]), int(canal.loc["Celular", "vendas"]),
            "Telefone fixo", int(canal.loc["Telefone fixo", "contatos"]), int(canal.loc["Telefone fixo", "vendas"])),
        teste_duas_proporcoes(
            "Campanha anterior", "Comprou na anterior", int(ant.loc["Comprou na anterior", "contatos"]),
            int(ant.loc["Comprou na anterior", "vendas"]), "Primeira campanha",
            int(ant.loc["Primeira campanha", "contatos"]), int(ant.loc["Primeira campanha", "vendas"])),
        teste_duas_proporcoes(
            "Pontuação (teste)", "10% mais prováveis", int(decis.loc[1, "clientes"]), int(decis.loc[1, "vendas"]),
            "outros 90%", int(decis.loc[2:, "clientes"].sum()), int(decis.loc[2:, "vendas"].sum())),
    ]
    df = pd.DataFrame(testes)
    saida = df.round(4)
    # p-valor formatado a partir do valor sem arredondar; abaixo de ~1e-300 o
    # float zera (erfc estoura para baixo), então grava o limite em vez de 0
    saida["p_valor"] = df["p_valor"].map(lambda p: f"{p:.2e}" if p > 0 else "<1e-300")
    saida.to_csv(RESULTADOS / "testes_estatisticos.csv", index=False, encoding="utf-8-sig")
    print("\nTestes estatísticos (diferença de conversão, teste z de duas proporções)")
    print(saida.to_string(index=False))
    return df


def rodar_consultas(con):
    resultados = {}
    for arquivo in sorted(SQL.glob("*.sql")):
        df = pd.read_sql_query(arquivo.read_text(encoding="utf-8"), con)
        # o CSV leva 4 casas para leitura; as contas e o texto usam o valor sem arredondar
        df.round(4).to_csv(RESULTADOS / f"{arquivo.stem}.csv", index=False, encoding="utf-8-sig")
        resultados[arquivo.stem] = df
        if arquivo.stem != "09_simulador_segmentos":
            print(f"\n{arquivo.name}\n{df.to_string(index=False)}")
    return resultados


# ---------- 3. gráficos ----------

def salvar(fig, nome):
    fig.tight_layout()
    fig.savefig(GRAFICOS / nome, dpi=150, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def curva_ganho(ax, decis, destacar=(30, 50)):
    x = [0] + decis["pct_clientes_acum"].tolist()
    y = [0] + decis["pct_vendas_acum"].tolist()
    ax.plot([0, 100], [0, 100], color=CINZA, linewidth=1.5, linestyle=(0, (4, 3)),
            label="lista em ordem aleatória")
    ax.plot(x, y, color=COBALTO, linewidth=2.5, marker="o", markersize=5,
            label="lista ordenada pela pontuação")
    for parte in destacar:
        linha = linha_da_parte(decis, parte)
        ax.plot([parte], [linha["pct_vendas_acum"]], "o", markersize=11, color=CORAL,
                markeredgecolor=TINTA, markeredgewidth=1.5, zorder=5)
        ax.annotate(f"{parte}% dos clientes\n{br(linha['pct_vendas_acum'])}% das vendas",
                    (parte, linha["pct_vendas_acum"]), xytext=(12, -34),
                    textcoords="offset points", fontsize=10)
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 104)
    ax.set_xlabel("Clientes chamados, do mais provável ao menos provável (%)")
    ax.set_ylabel("Vendas capturadas (%)")
    ax.grid(color="#ECE6DB")
    ax.set_axisbelow(True)
    ax.legend(frameon=False, loc="lower right")


def grafico_ganho(decis):
    fig, ax = plt.subplots(figsize=(9, 5.6))
    curva_ganho(ax, decis)
    ax.set_title("Ligar primeiro para quem tem mais chance: quanto das vendas se mantém\n"
                 "(clientes de teste, que a pontuação não viu no ajuste)")
    salvar(fig, "ganho_pontuacao.png")


def grafico_retorno(ret, parar_depois):
    fig, ax = plt.subplots(figsize=(9.5, 4.6))
    cores = [COBALTO if k <= parar_depois else CINZA for k in ret["ligacao"]]
    ax.bar(ret["ligacao"], ret["pct_venda_nesta_ligacao"], color=cores, width=0.7)
    for k, v in zip(ret["ligacao"], ret["pct_venda_nesta_ligacao"]):
        ax.text(k, v + 0.08, br(v), ha="center", fontsize=8.5)
    metade = ret["pct_venda_nesta_ligacao"].iloc[0] / 2
    ax.axhline(metade, color=TINTA, linewidth=1, linestyle=(0, (3, 3)))
    ax.text(15.4, metade + 0.1, "metade da 1ª ligação", ha="right", va="bottom", fontsize=9)
    ax.set_xticks(ret["ligacao"])
    ax.set_xlabel("Número da ligação para o mesmo cliente nesta campanha")
    ax.set_ylabel("% que comprou nesta ligação")
    ax.grid(axis="y", color="#ECE6DB")
    ax.set_axisbelow(True)
    ax.set_title(f"Cada nova ligação vende menos: a partir da {parar_depois + 1}ª, "
                 "menos da metade da 1ª\n(entre os clientes que chegaram a receber aquela ligação)")
    salvar(fig, "retorno_por_ligacao.png")


def barras(ax, nomes, valores, media, titulo):
    cores = [COBALTO if v >= media else CINZA for v in valores]
    ax.barh(range(len(valores)), valores, color=cores, height=0.62)
    ax.set_yticks(range(len(valores)))
    ax.set_yticklabels(nomes)
    ax.invert_yaxis()
    for i, v in enumerate(valores):
        ax.text(v, i, f"  {br(v)}%", va="center", fontsize=9.5,
                bbox=dict(facecolor="white", edgecolor="none", pad=0.5))
    ax.axvline(media, color=TINTA, linewidth=1, linestyle=(0, (3, 3)))
    ax.set_xlim(0, max(valores) * 1.3)
    ax.xaxis.set_visible(False)
    ax.spines["bottom"].set_visible(False)
    ax.tick_params(axis="y", length=0)
    ax.set_title(titulo, fontsize=11.5)


def grafico_perfil(r, media):
    fig, eixos = plt.subplots(1, 3, figsize=(15, 4.2),
                              gridspec_kw={"width_ratios": [1, 1, 1]})
    ant, canal, idade = r["07_campanha_anterior"], r["02_canal"], r["06_faixa_idade"]
    barras(eixos[0], ant["campanha_anterior"], ant["pct_conversao"], media, "Campanha anterior")
    barras(eixos[1], canal["canal"], canal["pct_conversao"], media, "Canal")
    barras(eixos[2], idade["faixa_idade"], idade["pct_conversao"], media, "Faixa de idade")
    fig.suptitle(f"Conversão por grupo (linha tracejada: média geral de {br(media, 2)}%)",
                 x=0.01, ha="left", fontsize=13, fontweight="bold")
    salvar(fig, "conversao_por_grupo.png")


def grafico_profissao(prof, media):
    fig, ax = plt.subplots(figsize=(9, 5.4))
    barras(ax, prof["profissao"], prof["pct_conversao"], media,
           f"Conversão por profissão (linha: média geral de {br(media, 2)}%)")
    salvar(fig, "profissao.png")


def grafico_tempo(mes, ano):
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(14, 4.4), gridspec_kw={"width_ratios": [3, 1.3]})
    rot = [MES_PT[m] for m in mes["mes"]]
    a1.bar(rot, mes["pct_conversao"], color=[COBALTO if p < 50 else CINZA for p in mes["pct_em_2008"]],
           width=0.7)
    for i, (v, n) in enumerate(zip(mes["pct_conversao"], mes["contatos"])):
        a1.text(i, v + 1, f"{br(v)}%\n{inteiro(n)}", ha="center", fontsize=8.5)
    a1.set_ylim(0, mes["pct_conversao"].max() * 1.3)
    a1.set_ylabel("% de conversão")
    a1.set_title("Por mês (número de baixo: contatos). Cinza: mais da metade em 2008")
    a2.bar([str(a) for a in ano["ano_estimado"]], ano["pct_conversao"], color=COBALTO, width=0.6)
    for i, v in enumerate(ano["pct_conversao"]):
        a2.text(i, v + 1, f"{br(v)}%", ha="center", fontsize=9.5)
    a2.set_ylim(0, ano["pct_conversao"].max() * 1.25)
    a2.set_title("Por ano (estimado pela ordem)")
    for ax in (a1, a2):
        ax.grid(axis="y", color="#ECE6DB")
        ax.set_axisbelow(True)
    salvar(fig, "mes_e_ano.png")


def grafico_decis(decis):
    fig, ax = plt.subplots(figsize=(9, 4.4))
    media = decis["vendas"].sum() / decis["clientes"].sum() * 100
    cores = [CORAL if d == 1 else COBALTO if v >= media else CINZA
             for d, v in zip(decis["decil"], decis["pct_conversao"])]
    ax.bar(decis["decil"], decis["pct_conversao"], color=cores, width=0.7,
           edgecolor=[TINTA if d == 1 else "none" for d in decis["decil"]])
    for d, v, l in zip(decis["decil"], decis["pct_conversao"], decis["lift"]):
        ax.text(d, v + 0.6, f"{br(v)}%\n{br(l, 2)}x", ha="center", fontsize=8.5)
    ax.axhline(media, color=TINTA, linewidth=1, linestyle=(0, (3, 3)))
    ax.set_xticks(decis["decil"])
    ax.set_xlabel("Decil da pontuação (1 = 10% mais prováveis)")
    ax.set_ylabel("% de conversão")
    ax.set_ylim(0, decis["pct_conversao"].max() * 1.25)
    ax.grid(axis="y", color="#ECE6DB")
    ax.set_axisbelow(True)
    ax.set_title(f"Conversão por decil da pontuação (linha: média do teste, {br(media, 2)}%)")
    salvar(fig, "lift_decis.png")


def imagem_linkedin(t, decis):
    """Imagem 1080x1350 para o post: número grande, o gráfico que prova e a assinatura."""
    fig = plt.figure(figsize=(7.2, 9), dpi=150, facecolor="#F3EEE4")
    fig.text(0.07, 0.94, f"Telemarketing de um banco · {t['contatos']} clientes · simulação com dados históricos",
             fontsize=11, color=GRAFITE)
    fig.text(0.07, 0.80, f"{t['top30_vendas']}%", fontsize=64, fontweight="bold", color=TINTA)
    fig.text(0.07, 0.69, f"das vendas seriam mantidas ligando só para os {PARTES[0]}%\n"
             f"com mais chance ({t['top30_ligacoes']}% das ligações). Ajustando\n"
             f"no começo da campanha e testando no fim: {t['tempo_top30']}%.",
             fontsize=14, color=TINTA, linespacing=1.35)
    ax = fig.add_axes([0.13, 0.17, 0.80, 0.44])
    ax.set_facecolor("#FBF8F2")
    curva_ganho(ax, decis)
    ax.set_xlabel("Clientes chamados, do mais provável ao menos (%)")
    fig.text(0.07, 0.085, f"E parar depois da {t['parar_depois']}ª ligação economizaria "
             f"{t['corte_pct_ligacoes']}% das ligações.", fontsize=12, color=TINTA)
    fig.text(0.07, 0.035, f"Luan Carvalho · github.com/CarvalhoO3/campanha-telemarketing-banco",
             fontsize=11, color=GRAFITE)
    fig.savefig(PASTA / "linkedin-imagem.png", dpi=150, facecolor=fig.get_facecolor())
    plt.close(fig)


# ---------- 4. números e conclusões ----------

def linha_da_parte(decis, parte):
    """Linha acumulada dos décimos que cobre os `parte`% mais prováveis (parte múltiplo de 10)."""
    return decis.set_index("decil").loc[parte // 10]


def calcular_numeros(r, modelo, testes, df):
    g = r["00_visao_geral"].iloc[0]  # a consulta devolve sempre uma linha
    ret = r["01_ligacoes_retorno"].set_index("ligacao")
    canal = r["02_canal"].set_index("canal")
    mes = r["03_mes"]
    ano = r["04_ano_estimado"].set_index("ano_estimado")
    prof = r["05_profissao"].sort_values("pct_conversao", ascending=False)
    idade = r["06_faixa_idade"].set_index("faixa_idade")
    ant = r["07_campanha_anterior"].set_index("campanha_anterior")
    decis = r["08_decis_pontuacao"].set_index("decil")
    conf = df.attrs["conferencia"]

    # onde parar: a primeira ligação que vende menos da metade do que vende a 1ª
    lig = ret["pct_venda_nesta_ligacao"]
    abaixo = lig.index[lig < lig.loc[1] / 2]
    if len(abaixo) == 0 or abaixo[0] < 2:
        raise ValueError("não achei a ligação em que a venda cai abaixo da metade da 1ª")
    corte = int(abaixo[0])
    parar = ret.loc[corte - 1]

    idade_max = idade["pct_conversao"].idxmax()
    idade_min_pct = idade["pct_conversao"].round(1).min()  # empate na casa decimal mostrada
    idades_min = idade.index[idade["pct_conversao"].round(1) == idade_min_pct].tolist()
    mes_max = mes.loc[mes["pct_conversao"].idxmax()]
    mes_min = mes.loc[mes["pct_conversao"].idxmin()]
    teste_pct = decis["vendas"].sum() / decis["clientes"].sum() * 100
    tempo = modelo["tempo"]
    p1, p2 = (linha_da_parte(r["08_decis_pontuacao"], parte) for parte in PARTES)

    # meses com poucos contatos: quanto deles caiu em 2009 e 2010 (ano estimado)
    pequenos = mes.loc[mes["contatos"] < 1000, "mes"].tolist()
    pct_pequenos_depois = (df.loc[df["month"].isin(pequenos), "ano_estimado"] != 2008).mean() * 100

    # grupos acima da média, do maior para o menor (sem o líder, que é citado à parte)
    lider = "Comprou na anterior"
    candidatos = [(f"{nome} anos", v) for nome, v in idade["pct_conversao"].items()]
    candidatos += [(nome.lower() if nome != "Não informado" else "profissão não informada", v)
                   for nome, v in zip(prof["profissao"], prof["pct_conversao"])]
    candidatos += [(nome.lower(), v) for nome, v in canal["pct_conversao"].items()]
    candidatos += [(nome.lower(), v) for nome, v in ant["pct_conversao"].items() if nome != lider]
    candidatos = sorted([c for c in candidatos if c[1] > g["pct_conversao"]], key=lambda c: -c[1])[:5]
    acima = [f"{nome} ({br(v)}%)" for nome, v in candidatos]
    acima_texto = ", ".join(acima[:-1]) + " e " + acima[-1]

    primeiro, ultimo = df.iloc[0], df.iloc[-1]  # a base foi conferida: tem 41.188 linhas
    t = {
        "periodo": f"{MES_PT[primeiro['month']]}/{primeiro['ano_estimado']} a "
                   f"{MES_PT[ultimo['month']]}/{ultimo['ano_estimado']}",
        "contatos": inteiro(g["contatos"]),
        "vendas": inteiro(g["vendas"]),
        "repetidas": conf["repetidas"],
        "duracao_zero": conf["duracao_zero"],
        "duracao_zero_sem_venda": "todas sem venda" if conf["duracao_zero_sem_venda"] else "algumas com venda",
        "n_variaveis": len(VARIAVEIS),
        "pct_conversao": br(g["pct_conversao"], 2),
        "ligacoes": inteiro(g["ligacoes"]),
        "ligacoes_por_cliente": br(g["ligacoes_por_cliente"], 2),
        "ligacoes_por_venda": br(g["ligacoes_por_venda"]),
        "pct_celular": br(g["pct_celular"]),
        "duracao_venda": inteiro(g["duracao_media_venda_seg"]),
        "duracao_sem_venda": inteiro(g["duracao_media_sem_venda_seg"]),
        "lig1_pct": br(lig.loc[1], 2),
        "lig2_pct": br(lig.loc[2], 2),
        "corte_ligacao": corte,
        "corte_pct": br(lig.loc[corte], 2),
        "metade_lig1": br(lig.loc[1] / 2, 2),
        "parar_depois": corte - 1,
        "corte_ligacoes": inteiro(parar["ligacoes_economizadas_se_parar"]),
        "corte_pct_ligacoes": br(parar["pct_ligacoes_economizadas"]),
        "corte_vendas_perdidas": inteiro(parar["vendas_perdidas_se_parar"]),
        "corte_pct_vendas": br(parar["pct_vendas_perdidas"]),
        "celular_pct": br(canal.loc["Celular", "pct_conversao"], 2),
        "fixo_pct": br(canal.loc["Telefone fixo", "pct_conversao"], 2),
        "celular_vezes": br(canal.loc["Celular", "pct_conversao"] / canal.loc["Telefone fixo", "pct_conversao"]),
        "ant_sucesso_pct": br(ant.loc[lider, "pct_conversao"]),
        "ant_sucesso_contatos": br(ant.loc[lider, "pct_dos_contatos"]),
        "ant_sucesso_vendas": br(ant.loc[lider, "pct_das_vendas"]),
        "ant_nova_pct": br(ant.loc["Primeira campanha", "pct_conversao"]),
        "acima_media": acima_texto,
        "idade_max_faixa": idade_max,
        "idade_max_pct": br(idade.loc[idade_max, "pct_conversao"]),
        "idade_jovem_pct": br(idade.loc["até 24", "pct_conversao"]),
        "idade_min_faixas": " e ".join(idades_min),
        "idade_min_pct": br(idade_min_pct),
        "prof_1": prof["profissao"].iat[0],
        "prof_1_pct": br(prof["pct_conversao"].iat[0]),
        "prof_2": prof["profissao"].iat[1],
        "prof_2_pct": br(prof["pct_conversao"].iat[1]),
        "prof_ultima": prof["profissao"].iat[-1],
        "prof_ultima_pct": br(prof["pct_conversao"].iat[-1]),
        "mes_max": MES_NOME[mes_max["mes"]],
        "mes_max_pct": br(mes_max["pct_conversao"]),
        "mes_min": MES_NOME[mes_min["mes"]],
        "mes_min_pct": br(mes_min["pct_conversao"]),
        "meses_pequenos": ", ".join(MES_NOME[m] for m in pequenos[:-1]) + " e " + MES_NOME[pequenos[-1]],
        "meses_pequenos_pct_depois": br(pct_pequenos_depois),
        "ano_2008_pct": br(ano.loc[2008, "pct_conversao"]),
        "ano_2009_pct": br(ano.loc[2009, "pct_conversao"]),
        "ano_2010_pct": br(ano.loc[2010, "pct_conversao"]),
        "ano_2008_contatos": inteiro(ano.loc[2008, "contatos"]),
        "clientes_ajuste": inteiro(modelo["clientes_ajuste"]),
        "clientes_teste": inteiro(modelo["clientes_teste"]),
        "pct_teste": round(PARTE_TESTE * 100),
        "pct_ajuste": round((1 - PARTE_TESTE) * 100),
        "auc": br(modelo["auc_teste"], 3),
        "teste_pct": br(teste_pct, 2),
        "decil1_pct": br(decis.loc[1, "pct_conversao"]),
        "decil1_lift": br(decis.loc[1, "lift"], 2),
        "decil10_pct": br(decis.loc[10, "pct_conversao"]),
        "parte1": PARTES[0],
        "parte2": PARTES[1],
        "top30_vendas": br(p1["pct_vendas_acum"]),
        "top30_ic_min": br(modelo[f"ic_captura_{PARTES[0]}_min"] * 100),
        "top30_ic_max": br(modelo[f"ic_captura_{PARTES[0]}_max"] * 100),
        "top50_ic_min": br(modelo[f"ic_captura_{PARTES[1]}_min"] * 100),
        "top50_ic_max": br(modelo[f"ic_captura_{PARTES[1]}_max"] * 100),
        "auc_ic_min": br(modelo["ic_auc_min"], 3),
        "auc_ic_max": br(modelo["ic_auc_max"], 3),
        "repeticoes": inteiro(REPETICOES),
        "top30_ligacoes": br(p1["pct_ligacoes_acum"]),
        "top50_vendas": br(p2["pct_vendas_acum"]),
        "top50_ligacoes": br(p2["pct_ligacoes_acum"]),
        "tempo_auc": br(tempo["auc"], 3),
        "tempo_top30": br(tempo["captura_30"] * 100),
        "tempo_top50": br(tempo["captura_50"] * 100),
    }

    # canal dentro de cada ano estimado (o celular ganhou peso quando a conversão subiu)
    ano_canal = r["10_ano_canal"].set_index(["ano_estimado", "canal"])
    razoes = []
    for a in (2008, 2009, 2010):
        t[f"ac_{a}_cel"] = br(ano_canal.loc[(a, "Celular"), "pct_conversao"])
        t[f"ac_{a}_fixo"] = br(ano_canal.loc[(a, "Telefone fixo"), "pct_conversao"])
        t[f"ac_{a}_parte_cel"] = br(ano_canal.loc[(a, "Celular"), "pct_dos_contatos_do_ano"])
        razoes.append(ano_canal.loc[(a, "Celular"), "pct_conversao"]
                      / ano_canal.loc[(a, "Telefone fixo"), "pct_conversao"])
    t["ac_vezes_min"] = br(min(razoes))
    t["ac_vezes_max"] = br(max(razoes))
    t["canal_por_ano"] = (f"em 2008, {t['ac_2008_cel']}% no celular contra {t['ac_2008_fixo']}% no fixo; "
                          f"em 2009, {t['ac_2009_cel']}% contra {t['ac_2009_fixo']}%; "
                          f"em 2010, {t['ac_2010_cel']}% contra {t['ac_2010_fixo']}%")

    def p_texto(p):
        return "menor que 0,001" if p < 0.001 else br(p, 3)

    nomes_teste = {"Canal": "t_canal", "Campanha anterior": "t_ant", "Pontuação (teste)": "t_pont"}
    for linha in testes.itertuples():
        chave = nomes_teste[linha.comparacao]
        t[chave + "_dif"] = br(linha.diferenca_pp)
        t[chave + "_ic_min"] = br(linha.ic95_min_pp)
        t[chave + "_ic_max"] = br(linha.ic95_max_pp)
        t[chave + "_p"] = p_texto(linha.p_valor)
    n_testes = len(testes)
    limite = 0.05 / n_testes  # correção de Bonferroni para várias comparações
    t["n_testes"] = n_testes
    t["limite_bonferroni"] = br(limite, 4)
    todos = bool((testes["p_valor"] < limite).all())
    t["testes_resumo"] = (
        f"Como são {n_testes} comparações ao mesmo tempo, o limite foi dividido por {n_testes} "
        f"(correção de Bonferroni: p-valor abaixo de {t['limite_bonferroni']})"
        + ("; as três diferenças continuam bem abaixo dele." if todos and n_testes == 3 else
           "; todas continuam abaixo dele." if todos else "; nem todas ficam abaixo dele."))

    conclusoes = [
        f"Tamanho: {t['contatos']} clientes contatados de {t['periodo']}, com {t['ligacoes']} ligações "
        f"({t['ligacoes_por_cliente']} por cliente). {t['vendas']} compraram o depósito a prazo: "
        f"conversão de {t['pct_conversao']}%, ou uma venda a cada {t['ligacoes_por_venda']} ligações.",
        f"Quando parar: a 1ª ligação vende para {t['lig1_pct']}% dos clientes, a 2ª para {t['lig2_pct']}% "
        f"de quem chegou nela e a {t['corte_ligacao']}ª para {t['corte_pct']}%, menos da metade da 1ª. "
        f"Numa simulação com os dados históricos, parando depois da {t['parar_depois']}ª ligação o banco "
        f"teria feito {t['corte_pct_ligacoes']}% menos ligações ({t['corte_ligacoes']}) e perdido no máximo "
        f"{t['corte_pct_vendas']}% das vendas ({t['corte_vendas_perdidas']}).",
        f"Quem compra mais: quem comprou na campanha anterior converte {t['ant_sucesso_pct']}% (são só "
        f"{t['ant_sucesso_contatos']}% dos contatos, mas {t['ant_sucesso_vendas']}% das vendas), contra "
        f"{t['ant_nova_pct']}% de quem está na primeira campanha. Depois, pela taxa: {t['acima_media']}. "
        f"O celular converte {t['celular_pct']}% e o telefone fixo {t['fixo_pct']}% ({t['celular_vezes']} "
        f"vezes a taxa do fixo), mas parte dessa vantagem vem do ano: o celular era "
        f"{t['ac_2008_parte_cel']}% dos contatos em 2008 e {t['ac_2009_parte_cel']}% em 2009, quando a "
        f"conversão já era bem maior. Comparando dentro do mesmo ano estimado, o celular ainda converte "
        f"mais ({t['canal_por_ano']}), mas de {t['ac_vezes_min']} a {t['ac_vezes_max']} vezes a taxa do fixo, "
        f"abaixo das {t['celular_vezes']} vezes da conta geral. As faixas de {t['idade_min_faixas']} anos ficam em {t['idade_min_pct']}% e, "
        f"por profissão, {t['prof_ultima']} tem a menor taxa ({t['prof_ultima_pct']}%).",
        f"Teste estatístico (teste z de duas proporções, 95% de confiança): a diferença entre celular e "
        f"fixo é de {t['t_canal_dif']} pontos percentuais (intervalo de {t['t_canal_ic_min']} a "
        f"{t['t_canal_ic_max']}; p-valor {t['t_canal_p']}); entre quem comprou na campanha anterior e quem "
        f"está na primeira, {t['t_ant_dif']} pontos ({t['t_ant_ic_min']} a {t['t_ant_ic_max']}; p-valor "
        f"{t['t_ant_p']}). {t['testes_resumo']}",
        f"Cuidado com o mês: {t['mes_max']} tem {t['mes_max_pct']}% de conversão e {t['mes_min']} "
        f"{t['mes_min_pct']}%, mas o ano pesa mais que o mês. Pelo ano estimado na ordem do arquivo, a "
        f"conversão foi de {t['ano_2008_pct']}% em 2008 ({t['ano_2008_contatos']} contatos) para "
        f"{t['ano_2009_pct']}% em 2009 e {t['ano_2010_pct']}% em 2010 (anos estimados), e "
        f"{t['meses_pequenos_pct_depois']}% dos contatos dos meses com menos de 1.000 contatos "
        f"({t['meses_pequenos']}) caem em 2009 e 2010.",
        f"Pontuação: uma regressão logística com {t['n_variaveis']} informações que o banco tem antes de "
        f"ligar (sem a duração da ligação) foi ajustada em {t['clientes_ajuste']} clientes e testada em "
        f"outros {t['clientes_teste']}. Os 10% com maior pontuação converteram {t['decil1_pct']}% "
        f"({t['decil1_lift']} vezes a média do teste, {t['teste_pct']}%) e os 10% com menor, "
        f"{t['decil10_pct']}%. AUC no teste sorteado: {t['auc']} (intervalo de 95%: {t['auc_ic_min']} a "
        f"{t['auc_ic_max']}); ajustando no começo da campanha e "
        f"testando no fim: {t['tempo_auc']}.",
        f"Economia, numa simulação com os dados históricos: ligando só para os {PARTES[0]}% mais prováveis, "
        f"o banco teria feito {t['top30_ligacoes']}% das ligações e manteria {t['top30_vendas']}% das "
        f"vendas (intervalo de 95% por bootstrap com {t['repeticoes']} sorteios: {t['top30_ic_min']}% a "
        f"{t['top30_ic_max']}%); com os {PARTES[1]}% mais prováveis, {t['top50_ligacoes']}% das ligações e "
        f"{t['top50_vendas']}% das vendas ({t['top50_ic_min']}% a {t['top50_ic_max']}%). Na conferência mais dura (ajuste nos {t['pct_ajuste']}% mais "
        f"antigos, teste nos {t['pct_teste']}% mais recentes), os {PARTES[0]}% mais prováveis concentrariam "
        f"{t['tempo_top30']}% das vendas.",
    ]
    return t, conclusoes


def destaques(t):
    """Os 3 números do cartão do portfólio (mesmos valores do texto)."""
    itens = [
        {"numero": f"{t['top30_vendas']}%",
         "texto": f"das vendas mantidas ligando só para os {PARTES[0]}% mais prováveis"},
        {"numero": f"{t['corte_pct_ligacoes']}%",
         "texto": f"menos ligações parando depois da {t['parar_depois']}ª tentativa"},
        {"numero": f"{t['ant_sucesso_pct']}%",
         "texto": "de conversão entre quem comprou na campanha anterior"},
    ]
    for item in itens:
        if len(item["texto"]) > 75:
            raise ValueError(f"texto de destaque longo demais: {item['texto']}")
    return itens


# ---------- 5. painel ----------

def registros(df):
    return json.loads(df.to_json(orient="records", force_ascii=False))


def gerar_painel(t, conclusoes, r, pesos, testes):
    g = r["00_visao_geral"].iloc[0]
    mes = r["03_mes"].copy()
    mes["rotulo"] = mes["mes"].map(MES_PT)
    dados = {
        "geral": {"conversao": float(g["pct_conversao"]), "contatos": int(g["contatos"]),
                  "parar_depois": int(t["parar_depois"]), "parte_inicial": PARTES[0]},
        "ordem_idade": [rotulo for _, _, rotulo in FAIXAS_IDADE],
        "retorno": registros(r["01_ligacoes_retorno"]),
        "grupos": {
            "anterior": registros(r["07_campanha_anterior"].rename(columns={"campanha_anterior": "nome"})),
            "canal": registros(r["02_canal"].rename(columns={"canal": "nome"})),
            "idade": registros(r["06_faixa_idade"].rename(columns={"faixa_idade": "nome"})),
            "profissao": registros(r["05_profissao"].rename(columns={"profissao": "nome"})),
            "mes": registros(mes.drop(columns="mes").rename(columns={"rotulo": "nome"})),
        },
        "decis": registros(r["08_decis_pontuacao"]),
        "pesos": registros(pesos),
        "testes": registros(testes),
        "simulador": registros(r["09_simulador_segmentos"]),
    }
    valores = {chave: html.escape(str(valor)) for chave, valor in t.items()}
    for chave in ("top30_vendas", "top30_ligacoes"):  # larguras das barras do topo (CSS pede ponto)
        valores[chave + "_css"] = t[chave].replace(",", ".")
    for n, c in enumerate(conclusoes, start=1):
        valores[f"achado{n}"] = html.escape(c)
    valores["dados_json"] = (json.dumps(dados, ensure_ascii=False)
                             .replace("</", "<\\/").replace("<!--", "<\\u0021--"))
    modelo = Template((PASTA / "painel_modelo.html").read_text(encoding="utf-8"))
    (PASTA / "painel.html").write_text(modelo.substitute(valores), encoding="utf-8")


def main():
    GRAFICOS.mkdir(exist_ok=True)
    RESULTADOS.mkdir(exist_ok=True)
    con, df = carregar_banco()
    modelo, pesos = pontuar(con, df)
    r = rodar_consultas(con)
    con.close()

    testes = testes_estatisticos(r)
    t, conclusoes = calcular_numeros(r, modelo, testes, df)
    media = float(r["00_visao_geral"].iloc[0]["pct_conversao"])
    grafico_ganho(r["08_decis_pontuacao"])
    grafico_retorno(r["01_ligacoes_retorno"], t["parar_depois"])
    grafico_perfil(r, media)
    grafico_profissao(r["05_profissao"], media)
    grafico_tempo(r["03_mes"], r["04_ano_estimado"])
    grafico_decis(r["08_decis_pontuacao"])
    imagem_linkedin(t, r["08_decis_pontuacao"])

    (RESULTADOS / "numeros.json").write_text(
        json.dumps({"destaques": destaques(t), "texto": t, "conclusoes": conclusoes},
                   ensure_ascii=False, indent=2),
        encoding="utf-8")
    (RESULTADOS / "conclusoes.md").write_text(
        "\n".join(f"{i}. {c}" for i, c in enumerate(conclusoes, start=1)) + "\n", encoding="utf-8")
    gerar_painel(t, conclusoes, r, pesos, testes)

    # o README traz as mesmas conclusões, entre as marcas abaixo
    readme = PASTA / "README.md"
    if readme.exists():
        texto = readme.read_text(encoding="utf-8")
        inicio, fim = "<!-- CONCLUSOES:INICIO -->", "<!-- CONCLUSOES:FIM -->"
        if inicio in texto and fim in texto:
            antes, resto = texto.split(inicio, 1)
            depois = resto.split(fim, 1)[1]
            bloco = "\n".join(f"{i}. {c}" for i, c in enumerate(conclusoes, start=1))
            readme.write_text(f"{antes}{inicio}\n{bloco}\n{fim}{depois}", encoding="utf-8")

    print("\nConclusões")
    for i, c in enumerate(conclusoes, start=1):
        print(f"  {i}. {c}")
    print("\nPronto: graficos/, resultados/, painel.html e linkedin-imagem.png atualizados.")


if __name__ == "__main__":
    main()
