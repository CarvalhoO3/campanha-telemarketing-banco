"""Gera o projeto Power BI (PBIP) do painel de telemarketing dentro de powerbi/.
Modelo (TMDL) e relatório (PBIR) saem como texto; os dados vêm dos CSVs de resultados/.
Uso: python gerar_pbip.py <PastaDados>
     PastaDados = pasta local de resultados/ (com \\ no fim) ou endereço na internet (com / no fim)."""
import json, shutil, sys
from pathlib import Path

PASTA_DADOS = sys.argv[1]
OUT = Path(__file__).resolve().parent; NOME = "Telemarketing"
SM = OUT / f"{NOME}.SemanticModel"; RP = OUT / f"{NOME}.Report"
TEMA = RP / "StaticResources/SharedResources/BaseThemes/CY24SU10.json"  # tema padrão do Power BI, fica no repositório
assert TEMA.exists(), f"falta o tema em {TEMA}"
for p in (SM, RP / "definition"):
    shutil.rmtree(p, ignore_errors=True)

def w(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")

def j(path, obj):
    w(path, json.dumps(obj, ensure_ascii=False, indent=2) + "\n")

# ---------- projeto ----------
j(OUT / f"{NOME}.pbip", {"version": "1.0", "artifacts": [{"report": {"path": f"{NOME}.Report"}}],
                          "settings": {"enableAutoRecovery": True}})
j(SM / "definition.pbism", {"version": "4.2", "settings": {}})
j(RP / "definition.pbir", {"version": "4.0", "datasetReference": {"byPath": {"path": f"../{NOME}.SemanticModel"}}})
w(OUT / ".gitignore", "**/.pbi/localSettings.json\n**/.pbi/cache.abf\n")

# ---------- modelo (TMDL) ----------
D = SM / "definition"
w(D / "database.tmdl", "database\n\tcompatibilityLevel: 1600\n")
w(D / "model.tmdl", """model Model
\tculture: pt-BR
\tdefaultPowerBIDataSourceVersion: powerBI_V3
\tsourceQueryCulture: pt-BR
\tdataAccessOptions
\t\tlegacyRedirects
\t\treturnErrorValuesAsNull

annotation PBI_QueryOrder = ["PastaDados","ligacoes","decis","perfil"]

annotation __PBI_TimeIntelligenceEnabled = 0

annotation PBI_ProTooling = ["DevMode"]

ref table ligacoes
ref table decis
ref table perfil
""")
w(D / "expressions.tmdl", f"""/// Pasta (ou endereço na internet) onde estão os CSVs de resultados/. Termina com barra.
expression PastaDados = "{PASTA_DADOS}" meta [IsParameterQuery=true, Type="Text", IsParameterQueryRequired=true]
\tannotation PBI_ResultType = Text
""")

# Lê um CSV de resultados/ (UTF-8 com BOM, gravado pelo analise.py).
LER = ('Bytes = if Text.StartsWith(PastaDados, "http") then Web.Contents(PastaDados & "{arq}") else File.Contents(PastaDados & "{arq}"),\n'
       'Fonte = Csv.Document(Bytes, [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),\n'
       'Cab = Table.TransformColumnNames(Table.PromoteHeaders(Fonte, [PromoteAllScalars=true]), each Text.Replace(_, Character.FromNumber(65279), "")),\n')

def particao(nome, passos, final):
    corpo = "\n".join("\t\t\t\t    " + p for p in passos.strip().split("\n"))
    return f"\tpartition {nome} = m\n\t\tmode: import\n\t\tsource =\n\t\t\t\tlet\n{corpo}\n\t\t\t\tin\n\t\t\t\t    {final}\n"

def col(nome, tipo, fmt=None, extra=""):
    s = f"\tcolumn {nome}\n\t\tdataType: {tipo}\n"
    if fmt: s += f"\t\tformatString: {fmt}\n"
    return s + f"\t\tsummarizeBy: none\n\t\tsourceColumn: {nome}\n{extra}\n"

def med(nome, expr, fmt, desc):
    expr = expr.strip()
    if "\n" in expr:
        expr = "\n" + "\n".join("\t\t\t" + l for l in expr.split("\n"))
    return f"\t/// {desc}\n\tmeasure '{nome}' = {expr}\n\t\tformatString: {fmt}\n\n"

# ligacoes: uma linha por número de ligações recebidas (sql/11_ligacoes_por_cliente.sql)
t = "table ligacoes\n\n"
t += med("Contatos", "SUM(ligacoes[clientes])", "#,0", "Clientes contatados na campanha.")
t += med("Vendas Totais", "SUM(ligacoes[vendas])", "#,0", "Clientes que compraram o depósito a prazo.")
t += med("Ligações", "SUMX(ligacoes, ligacoes[ligacoes_recebidas] * ligacoes[clientes])", "#,0", "Total de ligações feitas (cada cliente conta todas as que recebeu).")
t += med("Taxa de Conversão", "DIVIDE([Vendas Totais], [Contatos])", "0.00%", "Vendas sobre clientes contatados.")
t += med("Ligações por Venda", "DIVIDE([Ligações], [Vendas Totais])", "0.0", "Quantas ligações foram feitas para cada venda.")
t += med("Conversão na Ligação", """
VAR k = MAX(ligacoes[ligacoes_recebidas])
VAR chegaram = CALCULATE([Contatos], ligacoes[ligacoes_recebidas] >= k, REMOVEFILTERS(ligacoes))
RETURN DIVIDE([Vendas Totais], chegaram)""", "0.0%",
    "Chance de a k-ésima ligação vender: quem comprou nela, entre os clientes que chegaram a recebê-la.")
t += med("% Ligações a Menos (parar na 4ª)", """
VAR corte = 4
RETURN DIVIDE(
    SUMX(FILTER(ALL(ligacoes), ligacoes[ligacoes_recebidas] > corte), (ligacoes[ligacoes_recebidas] - corte) * ligacoes[clientes]),
    CALCULATE([Ligações], ALL(ligacoes)))""", "0.0%",
    "Ligações que deixariam de ser feitas se o banco parasse depois da 4ª tentativa.")
t += med("% Vendas Perdidas (parar na 4ª)", """
VAR corte = 4
RETURN DIVIDE(CALCULATE([Vendas Totais], ALL(ligacoes), ligacoes[ligacoes_recebidas] > corte), CALCULATE([Vendas Totais], ALL(ligacoes)))""", "0.0%",
    "Limite de vendas perdidas parando depois da 4ª tentativa (vendas que aconteceram da 5ª em diante).")
t += col("ligacoes_recebidas", "int64", "0")
t += col("ligacao", "string", extra="\t\tsortByColumn: ligacoes_recebidas\n")
t += col("clientes", "int64", "#,0")
t += col("vendas", "int64", "#,0")
t += particao("ligacoes", LER.format(arq="11_ligacoes_por_cliente.csv") + """Tipos = Table.TransformColumnTypes(Cab, {{"ligacoes_recebidas", Int64.Type}, {"clientes", Int64.Type}, {"vendas", Int64.Type}}, "en-US"),
Rotulo = Table.AddColumn(Tipos, "ligacao", each Text.From([ligacoes_recebidas]) & "ª", type text)""", "Rotulo")
w(D / "tables" / "ligacoes.tmdl", t)

# decis: clientes do teste em 10 faixas pela pontuação (sql/08_decis_pontuacao.sql)
t = "table decis\n\n"
t += med("Conversão do Decil", "DIVIDE(SUM(decis[vendas]), SUM(decis[clientes]))", "0.0%", "Conversão dos clientes da faixa de pontuação.")
t += med("Lift", "DIVIDE([Conversão do Decil], CALCULATE([Conversão do Decil], REMOVEFILTERS(decis)))", "0.00", "Quantas vezes a conversão média do teste.")
t += med("% Vendas Acumulada", """
VAR d = MAX(decis[decil])
RETURN DIVIDE(
    CALCULATE(SUM(decis[vendas]), REMOVEFILTERS(decis), decis[decil] <= d),
    CALCULATE(SUM(decis[vendas]), REMOVEFILTERS(decis)))""", "0.0%",
    "Parte das vendas já alcançada ligando para a lista em ordem de pontuação, até esta faixa.")
t += med("% Ligações Acumulada", """
VAR d = MAX(decis[decil])
RETURN DIVIDE(
    CALCULATE(SUM(decis[ligacoes]), REMOVEFILTERS(decis), decis[decil] <= d),
    CALCULATE(SUM(decis[ligacoes]), REMOVEFILTERS(decis)))""", "0.0%",
    "Parte das ligações gasta até esta faixa.")
t += med("% Vendas nos 30% Mais Prováveis", "CALCULATE([% Vendas Acumulada], decis[decil] = 3)", "0.0%",
         "Vendas mantidas ligando só para os 30% com maior pontuação.")
t += col("decil", "int64", "0")
t += col("faixa", "string", extra="\t\tsortByColumn: decil\n")
t += col("clientes", "int64", "#,0")
t += col("vendas", "int64", "#,0")
t += col("ligacoes", "int64", "#,0")
t += particao("decis", LER.format(arq="08_decis_pontuacao.csv") + """Sel = Table.SelectColumns(Cab, {"decil", "clientes", "vendas", "ligacoes"}),
Tipos = Table.TransformColumnTypes(Sel, {{"decil", Int64.Type}, {"clientes", Int64.Type}, {"vendas", Int64.Type}, {"ligacoes", Int64.Type}}, "en-US"),
Rotulo = Table.AddColumn(Tipos, "faixa", each Text.From([decil] * 10) & "%", type text)""", "Rotulo")
w(D / "tables" / "decis.tmdl", t)

# perfil: conversão por grupo de clientes, juntando 4 CSVs numa tabela só
t = "table perfil\n\n"
t += med("Conversão", "DIVIDE(SUM(perfil[vendas]), SUM(perfil[contatos]))", "0.0%", "Vendas sobre contatos do grupo.")
t += med("Conversão de Quem Comprou Antes", 'CALCULATE([Conversão], perfil[segmento] = "Comprou na anterior")', "0.0%",
         "Conversão de quem comprou na campanha anterior.")
t += med("Vezes a Média", "DIVIDE([Conversão], [Taxa de Conversão])", "0.0", "Conversão do grupo dividida pela conversão geral.")
t += col("grupo", "string")
t += col("segmento", "string", extra="\t\tsortByColumn: ordem\n")
t += col("ordem", "int64", "0", extra="\t\tisHidden\n")
t += col("contatos", "int64", "#,0")
t += col("vendas", "int64", "#,0")
ler_fn = LER.format(arq='" & arquivo & "').replace('& "" & arquivo & ""', "& arquivo")
t += particao("perfil", "Ler = (arquivo as text, chave as text, grupo as text) as table =>\n    let\n" +
    "".join("        " + l + "\n" for l in ler_fn.strip().split("\n")) +
    """        Sel = Table.SelectColumns(Cab, {chave, "contatos", "vendas"}),
        Ren = Table.RenameColumns(Sel, {{chave, "segmento"}}),
        Ordem = Table.AddIndexColumn(Ren, "ordem", 1, 1, Int64.Type),
        Grupo = Table.AddColumn(Ordem, "grupo", each grupo, type text)
    in
        Grupo,
Tudo = Table.Combine({
    Ler("07_campanha_anterior.csv", "campanha_anterior", "Campanha anterior"),
    Ler("02_canal.csv", "canal", "Canal"),
    Ler("06_faixa_idade.csv", "faixa_idade", "Idade"),
    Ler("05_profissao.csv", "profissao", "Profissão")}),
Tipos = Table.TransformColumnTypes(Tudo, {{"segmento", type text}, {"contatos", Int64.Type}, {"vendas", Int64.Type}}, "en-US")""", "Tipos")
w(D / "tables" / "perfil.tmdl", t)

# ---------- relatório (PBIR) ----------
SCH = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition"
R = RP / "definition"
j(R / "version.json", {"$schema": f"{SCH}/versionMetadata/1.0.0/schema.json", "version": "2.0.0"})
j(R / "report.json", {
    "$schema": f"{SCH}/report/3.0.0/schema.json",
    "themeCollection": {"baseTheme": {"name": "CY24SU10", "reportVersionAtImport": {"visual": "1.8.97", "report": "2.0.97", "page": "1.3.97"}, "type": "SharedResources"}},
    "resourcePackages": [{"name": "SharedResources", "type": "SharedResources",
                          "items": [{"name": "CY24SU10", "path": "BaseThemes/CY24SU10.json", "type": "BaseTheme"}]}],
    "settings": {"useStylableVisualContainerHeader": True, "defaultFilterActionIsDataFilter": True,
                 "defaultDrillFilterOtherVisuals": True, "allowChangeFilterTypes": True, "useEnhancedTooltips": True}})
PAG = "visaoGeral"
j(R / "pages" / "pages.json", {"$schema": f"{SCH}/pagesMetadata/1.0.0/schema.json", "pageOrder": [PAG], "activePageName": PAG})
lit = lambda v: {"expr": {"Literal": {"Value": v}}}
j(R / "pages" / PAG / "page.json", {"$schema": f"{SCH}/page/2.0.0/schema.json", "name": PAG, "displayName": "Visão geral",
     "displayOption": "FitToPage", "height": 720, "width": 1280,
     "objects": {"background": [{"properties": {"color": {"solid": {"color": lit("'#F4F6F9'")}}, "transparency": lit("0D")}}]}})

def ref(t, campo, tipo): return {tipo: {"Expression": {"SourceRef": {"Entity": t}}, "Property": campo}}
def medida(t, m): return {"field": ref(t, m, "Measure"), "queryRef": f"{t}.{m}", "nativeQueryRef": m}
def coluna(t, c): return {"field": ref(t, c, "Column"), "queryRef": f"{t}.{c}", "nativeQueryRef": c, "active": True}
def titulo(texto): return {"title": [{"properties": {"show": lit("true"), "text": lit(f"'{texto}'"), "fontSize": lit("12D"), "bold": lit("true")}}],
                           "background": [{"properties": {"show": lit("true"), "color": {"solid": {"color": lit("'#FFFFFF'")}}}}],
                           "dropShadow": [{"properties": {"show": lit("false")}}]}

def filtro(t, c, valores=None, ate=None):
    """Filtro do visual: coluna em uma lista de textos, ou coluna <= número."""
    col_ = {"Column": {"Expression": {"SourceRef": {"Source": "f"}}, "Property": c}}
    if valores:
        cond = {"In": {"Expressions": [col_], "Values": [[{"Literal": {"Value": f"'{v}'"}}] for v in valores]}}
        tipo = "Categorical"
    else:
        cond = {"Comparison": {"ComparisonKind": 4, "Left": col_, "Right": {"Literal": {"Value": f"{ate}L"}}}}
        tipo = "Advanced"
    return {"filterConfig": {"filters": [{"name": f"filtro_{c}", "field": ref(t, c, "Column"), "type": tipo,
            "filter": {"Version": 2, "From": [{"Name": "f", "Entity": t, "Type": 0}], "Where": [{"Condition": cond}]}}]}}

z = [0]
def visual(nome, x, y, wd, h, v, extra=None):
    z[0] += 1000
    j(R / "pages" / PAG / "visuals" / nome / "visual.json", {"$schema": f"{SCH}/visualContainer/2.7.0/schema.json", "name": nome,
       "position": {"x": x, "y": y, "z": z[0], "width": wd, "height": h, "tabOrder": z[0]}, "visual": v, **(extra or {})})

AZUL, VERMELHO, LARANJA, CINZA = "#1F4E79", "#B23A3A", "#D9822B", "#5A6573"
visual("titulo", 16, 8, 1248, 64, {"visualType": "textbox", "objects": {"general": [{"properties": {"paragraphs": [
    {"textRuns": [{"value": "Telemarketing de banco · a quem ligar primeiro e quando parar", "textStyle": {"fontFamily": "Segoe UI Semibold", "fontSize": "17pt", "color": AZUL}}]},
    {"textRuns": [{"value": "41.188 clientes de um banco português, mai/2008 a nov/2010. Ligando primeiro para os 30% com maior pontuação, o banco mantém 58,0% das vendas com 27,3% das ligações.",
                   "textStyle": {"fontFamily": "Segoe UI", "fontSize": "10pt", "color": CINZA}}]}]}}]},
    "visualContainerObjects": {"background": [{"properties": {"show": lit("false")}}], "border": [{"properties": {"show": lit("false")}}]}})

cards = [("ligacoes", "Contatos", "Clientes contatados", "0L"), ("ligacoes", "Taxa de Conversão", "Taxa de conversão", "2L"),
         ("ligacoes", "Ligações", "Ligações feitas", "0L"), ("decis", "% Vendas nos 30% Mais Prováveis", "Vendas mantidas com 30% da lista", "1L"),
         ("ligacoes", "% Ligações a Menos (parar na 4ª)", "Ligações a menos parando na 4ª", "1L"),
         ("perfil", "Conversão de Quem Comprou Antes", "Conversão de quem já comprou", "1L")]
for i, (tb, m, rot, casas) in enumerate(cards):
    visual(f"card{i+1}", 16 + i * 208, 84, 200, 92, {"visualType": "card",
        "query": {"queryState": {"Values": {"projections": [medida(tb, m)]}}},
        "objects": {"labels": [{"properties": {"color": {"solid": {"color": lit(f"'{AZUL}'")}}, "fontSize": lit("26D"),
                                               "labelDisplayUnits": lit("1D"), "labelPrecision": lit(casas)}}],
                    "categoryLabels": [{"properties": {"show": lit("false")}}]},
        "visualContainerObjects": titulo(rot)})

def grafico(nome, tipo, x, y, wd, h, cat, meds, tit, cores, ordem=None, extra=None, legenda=False):
    q = {"queryState": {"Category": {"projections": [coluna(*cat)]}, "Y": {"projections": [medida(cat[0], m) for m in meds]}}}
    if ordem:
        campo = medida(cat[0], meds[0])["field"] if ordem == "medida" else coluna(*cat)["field"]
        q["sortDefinition"] = {"sort": [{"field": campo, "direction": "Descending" if ordem == "medida" else "Ascending"}], "isDefaultSort": False}
    pontos = [{"properties": {"fill": {"solid": {"color": lit(f"'{c}'")}}}, **({"selector": {"metadata": f"{cat[0]}.{m}"}} if len(meds) > 1 else {})}
              for m, c in zip(meds, cores)]
    visual(nome, x, y, wd, h, {"visualType": tipo, "query": q,
        "objects": {"dataPoint": pontos,
                    "labels": [{"properties": {"show": lit("true"), "labelDisplayUnits": lit("1D")}}] +
                              [{"properties": {"showSeries": lit("false")}, "selector": {"metadata": f"{cat[0]}.{m}"}} for m in meds[1:]],
                    "legend": [{"properties": {"show": lit("true" if legenda else "false"), "position": lit("'Top'")}}],
                    "categoryAxis": [{"properties": {"showAxisTitle": lit("false"), "maxMarginFactor": lit("45L"), "innerPadding": lit("10L"), "fontSize": lit("8D")}}],
                    "valueAxis": [{"properties": {"showAxisTitle": lit("false"), "show": lit("false")}}]},
        "visualContainerObjects": titulo(tit)}, extra)

grafico("ganhoPontuacao", "lineChart", 16, 186, 624, 196, ("decis", "faixa"), ["% Vendas Acumulada", "% Ligações Acumulada"],
        "Vendas e ligações acumuladas, ligando pela ordem da pontuação (% da lista)", [AZUL, "#9AA5B1"], ordem="categoria", legenda=True)
grafico("conversaoLigacao", "clusteredColumnChart", 652, 186, 612, 196, ("ligacoes", "ligacao"), ["Conversão na Ligação"],
        "Chance de vender em cada ligação para o mesmo cliente", [VERMELHO], ordem="categoria",
        extra=filtro("ligacoes", "ligacoes_recebidas", ate=10))
grafico("historicoCanal", "clusteredBarChart", 16, 392, 410, 320, ("perfil", "segmento"), ["Conversão"],
        "Conversão por histórico e canal", [AZUL], ordem="medida", extra=filtro("perfil", "grupo", ["Campanha anterior", "Canal"]))
grafico("idade", "clusteredColumnChart", 438, 392, 410, 320, ("perfil", "segmento"), ["Conversão"],
        "Conversão por faixa de idade", [LARANJA], ordem="categoria", extra=filtro("perfil", "grupo", ["Idade"]))
grafico("profissao", "clusteredBarChart", 860, 392, 404, 320, ("perfil", "segmento"), ["Conversão"],
        "Conversão por profissão", [AZUL], ordem="medida", extra=filtro("perfil", "grupo", ["Profissão"]))
print("ok:", OUT)
