import sqlite3
import os
import pandas as pd
import plotly.express as px
from dash import Dash, dcc, html
from dash.dependencies import Input, Output

# Configuração de temas e cores (Premium Dark Mode)
DARK_BG = "#1e1e24"
CARD_BG = "#2b2b36"
TEXT_COLOR = "#ffffff"
TEXT_MUTED = "#a0a0b0"
ACCENT_COLOR = "#00d2ff"

def load_data():
    base_dir = os.path.dirname(os.path.abspath(__file__))
    db_path = os.path.join(base_dir, "camara_dados.db")
    
    if not os.path.exists(db_path):
        return pd.DataFrame(), pd.DataFrame()
        
    conn = sqlite3.connect(db_path)
    df_dep = pd.read_sql_query("SELECT id, nome, partido, uf FROM deputados", conn)
    # Se a tabela não tiver tipo_despesa na versão legada, tratamos o erro dinamicamente.
    try:
        df_desp = pd.read_sql_query("SELECT deputado_id, valor_liquido, ano, mes, tipo_despesa, fornecedor FROM despesas", conn)
    except Exception:
        df_desp = pd.read_sql_query("SELECT deputado_id, valor_liquido, ano, mes, fornecedor FROM despesas", conn)
        df_desp['tipo_despesa'] = 'Não Identificada'
        
    conn.close()
    
    if df_desp.empty or df_dep.empty:
        return pd.DataFrame(), pd.DataFrame()
        
    df = df_desp.merge(df_dep, left_on="deputado_id", right_on="id", how="left")
    
    # Limpeza e Tratamento
    df['valor_liquido'] = pd.to_numeric(df['valor_liquido'], errors='coerce').fillna(0)
    df['ano'] = pd.to_numeric(df['ano'], errors='coerce')
    df['mes'] = pd.to_numeric(df['mes'], errors='coerce')
    
    # Criar coluna de período (Ano-Mês) para ordenação cronológica
    df_valid_dates = df.dropna(subset=['ano', 'mes']).copy()
    df_valid_dates['periodo'] = df_valid_dates['ano'].astype(int).astype(str) + "-" + df_valid_dates['mes'].astype(int).astype(str).str.zfill(2)
    
    return df, df_valid_dates

df, df_valid_dates = load_data()

app = Dash(__name__)
app.title = "Dashboard - Câmara dos Deputados"

if df.empty:
    app.layout = html.Div([
        html.H1("Nenhum dado encontrado", style={'color': TEXT_COLOR, 'textAlign': 'center', 'fontFamily': 'sans-serif', 'marginTop': '20%'}),
        html.P("O banco de dados está vazio. Execute a extração de dados no main.py primeiro.", style={'color': TEXT_MUTED, 'textAlign': 'center', 'fontFamily': 'sans-serif'})
    ], style={'backgroundColor': DARK_BG, 'minHeight': '100vh', 'padding': '50px'})
else:
    # --- PREPARAÇÃO DOS GRÁFICOS INTERATIVOS (PLOTLY) ---
    
    # 1. KPIs de Visão Geral
    total_gasto = df['valor_liquido'].sum()
    total_despesas = len(df)
    media_gasto = total_gasto / total_despesas if total_despesas > 0 else 0
    
    # 2. Evolução Temporal (Gráfico de Linha)
    df_temporal = df_valid_dates.groupby('periodo')['valor_liquido'].sum().reset_index()
    df_temporal = df_temporal.sort_values('periodo')
    fig_temporal = px.line(
        df_temporal, x='periodo', y='valor_liquido', 
        title="Evolução Temporal dos Gastos",
        labels={'periodo': 'Período', 'valor_liquido': 'Total Gasto (R$)'},
        markers=True
    )
    fig_temporal.update_layout(template="plotly_dark", paper_bgcolor=CARD_BG, plot_bgcolor=CARD_BG, font_color=TEXT_COLOR)
    fig_temporal.update_traces(line_color=ACCENT_COLOR, line_width=3, marker=dict(size=8))

    # 3. Ranking dos Maiores Gastos (Deputados - Barras Horizontais)
    df_ranking = df.groupby(['nome', 'partido', 'uf'])['valor_liquido'].sum().reset_index()
    df_ranking = df_ranking.sort_values('valor_liquido', ascending=False).head(15)
    df_ranking['Deputado_Label'] = df_ranking['nome'] + " (" + df_ranking['partido'] + "-" + df_ranking['uf'] + ")"
    fig_ranking = px.bar(
        df_ranking, x='valor_liquido', y='Deputado_Label', orientation='h',
        title="Top 15 Parlamentares com Maiores Gastos Acumulados",
        labels={'valor_liquido': 'Total Gasto (R$)', 'Deputado_Label': 'Deputado'},
        color='valor_liquido', color_continuous_scale="Blues"
    )
    fig_ranking.update_layout(template="plotly_dark", paper_bgcolor=CARD_BG, plot_bgcolor=CARD_BG, font_color=TEXT_COLOR, yaxis={'categoryorder':'total ascending'})

    # 4. Gastos por Categoria (Gráfico de Rosca)
    df_cat = df.groupby('tipo_despesa')['valor_liquido'].sum().reset_index()
    df_cat = df_cat.sort_values('valor_liquido', ascending=False)
    # Mostra top 10 categorias, agrupa o resto como "Outras" para não poluir
    if len(df_cat) > 10:
        top_cat = df_cat.head(10)
        outros = pd.DataFrame({'tipo_despesa': ['OUTRAS CATEGORIAS'], 'valor_liquido': [df_cat['valor_liquido'][10:].sum()]})
        df_cat = pd.concat([top_cat, outros])
        
    fig_cat = px.pie(
        df_cat, values='valor_liquido', names='tipo_despesa', hole=0.4,
        title="Proporção de Gastos por Categoria",
        color_discrete_sequence=px.colors.qualitative.Pastel
    )
    fig_cat.update_layout(template="plotly_dark", paper_bgcolor=CARD_BG, plot_bgcolor=CARD_BG, font_color=TEXT_COLOR)

    # 5. Gastos por Estado (Gráfico de Barras)
    df_uf = df.groupby('uf')['valor_liquido'].sum().reset_index().sort_values('valor_liquido', ascending=False)
    fig_uf = px.bar(
        df_uf, x='uf', y='valor_liquido',
        title="Distribuição de Gastos por Estado (UF)",
        labels={'uf': 'Estado (UF)', 'valor_liquido': 'Total Gasto (R$)'},
        color='valor_liquido', color_continuous_scale="Viridis"
    )
    fig_uf.update_layout(template="plotly_dark", paper_bgcolor=CARD_BG, plot_bgcolor=CARD_BG, font_color=TEXT_COLOR)

    # 6. Gastos por Partido (Gráfico de Barras)
    df_partido = df.groupby('partido')['valor_liquido'].sum().reset_index().sort_values('valor_liquido', ascending=False).head(15)
    fig_partido = px.bar(
        df_partido, x='partido', y='valor_liquido',
        title="Top 15 Partidos com Maiores Gastos",
        labels={'partido': 'Partido', 'valor_liquido': 'Total Gasto (R$)'},
        color='valor_liquido', color_continuous_scale="Sunset"
    )
    fig_partido.update_layout(template="plotly_dark", paper_bgcolor=CARD_BG, plot_bgcolor=CARD_BG, font_color=TEXT_COLOR)


    # --- LAYOUT DO DASHBOARD (HTML ESTRUTURADO NO DASH) ---
    
    app.layout = html.Div(style={'backgroundColor': DARK_BG, 'minHeight': '100vh', 'padding': '30px', 'fontFamily': 'Segoe UI, Tahoma, Geneva, Verdana, sans-serif'}, children=[
        
        # Header / Título
        html.Div([
            html.H1("📊 Dashboard de Análise Parlamentar", style={'color': ACCENT_COLOR, 'textAlign': 'center', 'marginBottom': '5px'}),
            html.P("Visão Interativa e Gráfica das Despesas da Câmara dos Deputados", style={'color': TEXT_MUTED, 'textAlign': 'center', 'fontSize': '18px', 'marginTop': '0px'})
        ], style={'marginBottom': '40px'}),
        
        # Painel de KPIs (3 Cards de Visão Geral)
        html.Div([
            html.Div([
                html.H3("Total Acumulado Gasto", style={'color': TEXT_MUTED, 'margin': '0', 'fontSize': '16px'}),
                html.H2(f"R$ {total_gasto:,.2f}".replace(',', 'X').replace('.', ',').replace('X', '.'), style={'color': ACCENT_COLOR, 'margin': '10px 0 0 0'})
            ], style={'backgroundColor': CARD_BG, 'padding': '20px', 'borderRadius': '10px', 'width': '30%', 'textAlign': 'center', 'boxShadow': '0 4px 6px rgba(0,0,0,0.3)'}),
            
            html.Div([
                html.H3("Despesas Registradas (Qtd)", style={'color': TEXT_MUTED, 'margin': '0', 'fontSize': '16px'}),
                html.H2(f"{total_despesas:,}".replace(',', '.'), style={'color': '#00ff9d', 'margin': '10px 0 0 0'})
            ], style={'backgroundColor': CARD_BG, 'padding': '20px', 'borderRadius': '10px', 'width': '30%', 'textAlign': 'center', 'boxShadow': '0 4px 6px rgba(0,0,0,0.3)'}),
            
            html.Div([
                html.H3("Ticket Médio por Despesa", style={'color': TEXT_MUTED, 'margin': '0', 'fontSize': '16px'}),
                html.H2(f"R$ {media_gasto:,.2f}".replace(',', 'X').replace('.', ',').replace('X', '.'), style={'color': '#ff9d00', 'margin': '10px 0 0 0'})
            ], style={'backgroundColor': CARD_BG, 'padding': '20px', 'borderRadius': '10px', 'width': '30%', 'textAlign': 'center', 'boxShadow': '0 4px 6px rgba(0,0,0,0.3)'}),
        ], style={'display': 'flex', 'justifyContent': 'space-between', 'marginBottom': '30px'}),
        
        # Gráfico: Evolução Temporal (Largura Total)
        html.Div([
            dcc.Graph(figure=fig_temporal)
        ], style={'backgroundColor': CARD_BG, 'borderRadius': '10px', 'padding': '15px', 'marginBottom': '30px', 'boxShadow': '0 4px 6px rgba(0,0,0,0.3)'}),
        
        # Gráficos: Rankings e Categoria (Dividido 50/50)
        html.Div([
            html.Div([
                dcc.Graph(figure=fig_ranking)
            ], style={'backgroundColor': CARD_BG, 'borderRadius': '10px', 'padding': '15px', 'width': '48%', 'boxShadow': '0 4px 6px rgba(0,0,0,0.3)'}),
            
            html.Div([
                dcc.Graph(figure=fig_cat)
            ], style={'backgroundColor': CARD_BG, 'borderRadius': '10px', 'padding': '15px', 'width': '48%', 'boxShadow': '0 4px 6px rgba(0,0,0,0.3)'})
        ], style={'display': 'flex', 'justifyContent': 'space-between', 'marginBottom': '30px'}),
        
        # Gráficos: Estados e Partido (Dividido 50/50)
        html.Div([
            html.Div([
                dcc.Graph(figure=fig_uf)
            ], style={'backgroundColor': CARD_BG, 'borderRadius': '10px', 'padding': '15px', 'width': '48%', 'boxShadow': '0 4px 6px rgba(0,0,0,0.3)'}),
            
            html.Div([
                dcc.Graph(figure=fig_partido)
            ], style={'backgroundColor': CARD_BG, 'borderRadius': '10px', 'padding': '15px', 'width': '48%', 'boxShadow': '0 4px 6px rgba(0,0,0,0.3)'})
        ], style={'display': 'flex', 'justifyContent': 'space-between', 'marginBottom': '30px'})
        
    ])

if __name__ == '__main__':
    print("Iniciando servidor do Dashboard...")
    print("Acesse no seu navegador: http://127.0.0.1:8050")
    app.run(debug=True, use_reloader=False)
