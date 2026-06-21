import sqlite3
import os
import sys
import statistics
from collections import defaultdict

class Cores:
    RESET = '\033[0m'
    NEGRITO = '\033[1m'
    SUBLINHADO = '\033[4m'
    AZUL = '\033[94m'
    CIANO = '\033[96m'
    VERDE = '\033[92m'
    AMARELO = '\033[93m'
    VERMELHO = '\033[91m'
    CINZA = '\033[90m'
    BG_PRETO_BRILHANTE = '\033[100m'

def formatar_moeda(valor):
    try:
        return f"R$ {valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    except (ValueError, TypeError):
        return "R$ 0,00"

def exibir_analise():
    print(f"{Cores.NEGRITO}{Cores.BG_PRETO_BRILHANTE}   📈 ANÁLISE GERAL DE DESPESAS   {Cores.RESET}\n")

    db_path = "camara_dados.db"
    base_dir = os.path.dirname(os.path.abspath(__file__))
    caminho_completo = os.path.join(base_dir, db_path)

    if not os.path.exists(caminho_completo):
        print(f"{Cores.VERMELHO}❌ Banco de dados '{db_path}' não encontrado.{Cores.RESET}")
        return

    try:
        conn = sqlite3.connect(caminho_completo)
        cursor = conn.cursor()
    except Exception as e:
        print(f"{Cores.VERMELHO}❌ Erro ao conectar ao banco de dados: {e}{Cores.RESET}")
        return

    # Verificar se a coluna tipo_despesa existe
    cursor.execute("PRAGMA table_info(despesas)")
    colunas = [info[1] for info in cursor.fetchall()]
    tem_categoria = 'tipo_despesa' in colunas

    # 1. Quantidade total de registros
    cursor.execute("SELECT COUNT(*) FROM despesas")
    total_registros = cursor.fetchone()[0]

    if total_registros == 0:
        print(f"{Cores.AMARELO}⚠️ O banco de dados está vazio. Salve despesas pelo main.py primeiro.{Cores.RESET}")
        return

    print(f"{Cores.NEGRITO}{Cores.AZUL}1. Quantidade Total de Registros:{Cores.RESET}")
    print(f"   ▶ {Cores.VERDE}{total_registros}{Cores.RESET} despesas cadastradas no banco de dados.\n")

    # 2. Período analisado
    # data_documento está no formato DD/MM/AAAA ou '-'. Vamos tentar pegar os anos ou meses válidos
    cursor.execute("SELECT data_documento FROM despesas WHERE data_documento != '-' AND data_documento IS NOT NULL")
    datas = [row[0] for row in cursor.fetchall()]
    
    # Datas precisam ser ordenadas para descobrir mínimas e máximas. Convertendo para AAAA-MM-DD
    datas_ordenadas = []
    for d in datas:
        try:
            dia, mes, ano = d.split('/')
            datas_ordenadas.append(f"{ano}-{mes}-{dia}")
        except:
            pass
    
    if datas_ordenadas:
        datas_ordenadas.sort()
        # Formatar de volta para DD/MM/AAAA
        data_min = '/'.join(datas_ordenadas[0].split('-')[::-1])
        data_max = '/'.join(datas_ordenadas[-1].split('-')[::-1])
        print(f"{Cores.NEGRITO}{Cores.AZUL}2. Período Analisado:{Cores.RESET}")
        print(f"   ▶ De {Cores.CIANO}{data_min}{Cores.RESET} até {Cores.CIANO}{data_max}{Cores.RESET}.\n")
    else:
        print(f"{Cores.NEGRITO}{Cores.AZUL}2. Período Analisado:{Cores.RESET}")
        print(f"   ▶ Não foi possível determinar o período exato (dados de data ausentes ou inválidos).\n")

    # 3. Principais Categorias de Gasto
    print(f"{Cores.NEGRITO}{Cores.AZUL}3. Principais Categorias de Gasto:{Cores.RESET}")
    if tem_categoria:
        cursor.execute("SELECT tipo_despesa, SUM(valor_liquido) FROM despesas GROUP BY tipo_despesa ORDER BY SUM(valor_liquido) DESC LIMIT 5")
        categorias = cursor.fetchall()
        for i, (cat, val) in enumerate(categorias, 1):
            cat_display = cat if cat else "Não Especificado"
            print(f"   {i}º) {cat_display:<40} | {Cores.VERDE}{formatar_moeda(val)}{Cores.RESET}")
    else:
        print(f"   {Cores.AMARELO}A coluna de categoria (tipo_despesa) não existia nas consultas antigas.{Cores.RESET}")
        print(f"   {Cores.CINZA}Atualize as despesas no main.py (Opção 3) para baixar as categorias.{Cores.RESET}")
    print()

    # 4. Valores Mínimo, Máximo, Médio e Mediano
    cursor.execute("SELECT valor_liquido FROM despesas WHERE valor_liquido IS NOT NULL")
    valores = [row[0] for row in cursor.fetchall() if row[0] is not None]
    
    if valores:
        val_min = min(valores)
        val_max = max(valores)
        val_med = sum(valores) / len(valores)
        val_mediano = statistics.median(valores)
        
        print(f"{Cores.NEGRITO}{Cores.AZUL}4. Estatísticas de Valores (R$):{Cores.RESET}")
        print(f"   ▶ Mínimo:  {formatar_moeda(val_min)}")
        print(f"   ▶ Máximo:  {Cores.VERMELHO}{formatar_moeda(val_max)}{Cores.RESET}")
        print(f"   ▶ Médio:   {Cores.AMARELO}{formatar_moeda(val_med)}{Cores.RESET}")
        print(f"   ▶ Mediano: {formatar_moeda(val_mediano)}\n")
    
    # 5. Identificação de campos ausentes ou com caracteres incomuns
    print(f"{Cores.NEGRITO}{Cores.AZUL}5. Qualidade dos Dados (Ausentes/Incomuns):{Cores.RESET}")
    cursor.execute("SELECT COUNT(*) FROM despesas WHERE data_documento = '-' OR data_documento IS NULL OR data_documento = ''")
    datas_ausentes = cursor.fetchone()[0]
    
    cursor.execute("SELECT COUNT(*) FROM despesas WHERE fornecedor = '-' OR fornecedor IS NULL OR fornecedor = ''")
    fornecedores_ausentes = cursor.fetchone()[0]
    
    cursor.execute("SELECT COUNT(*) FROM despesas WHERE cnpj_cpf = '00000000000000' OR cnpj_cpf IS NULL OR cnpj_cpf = ''")
    cnpjs_ausentes = cursor.fetchone()[0]

    print(f"   ▶ Datas de documento ausentes/inválidas: {Cores.AMARELO}{datas_ausentes}{Cores.RESET}")
    print(f"   ▶ Fornecedores não identificados: {Cores.AMARELO}{fornecedores_ausentes}{Cores.RESET}")
    print(f"   ▶ CNPJ/CPF em branco ou zerados: {Cores.AMARELO}{cnpjs_ausentes}{Cores.RESET}\n")

    # 6. Distribuição dos gastos ao longo do tempo (Por Mês/Ano)
    print(f"{Cores.NEGRITO}{Cores.AZUL}6. Distribuição dos Gastos ao Longo do Tempo:{Cores.RESET}")
    cursor.execute("SELECT ano, mes, SUM(valor_liquido) FROM despesas WHERE ano IS NOT NULL AND mes IS NOT NULL GROUP BY ano, mes ORDER BY ano, mes")
    distribuicao = cursor.fetchall()
    if distribuicao:
        for ano, mes, total in distribuicao:
            print(f"   ▶ {mes:02d}/{ano}: {Cores.VERDE}{formatar_moeda(total)}{Cores.RESET}")
    else:
        print(f"   ▶ {Cores.CINZA}Dados de ano/mês indisponíveis para agrupamento.{Cores.RESET}")
    print()

    # 7. Principais parlamentares (favorecidos)
    print(f"{Cores.NEGRITO}{Cores.AZUL}7. Principais Parlamentares (Maior Gasto Acumulado):{Cores.RESET}")
    cursor.execute("""
        SELECT deputados.nome, deputados.partido, SUM(despesas.valor_liquido) 
        FROM despesas 
        JOIN deputados ON despesas.deputado_id = deputados.id 
        GROUP BY deputados.id 
        ORDER BY SUM(despesas.valor_liquido) DESC 
        LIMIT 5
    """)
    parlamentares = cursor.fetchall()
    for i, (nome, partido, total) in enumerate(parlamentares, 1):
        print(f"   {i}º) {nome:<25} ({partido:<5}): {Cores.VERDE}{formatar_moeda(total)}{Cores.RESET}")
    print()

    # 8. Fornecedores ou beneficiários com maior concentração
    print(f"{Cores.NEGRITO}{Cores.AZUL}8. Top Fornecedores / Beneficiários (Maior Concentração):{Cores.RESET}")
    cursor.execute("SELECT fornecedor, SUM(valor_liquido), COUNT(*) FROM despesas WHERE fornecedor IS NOT NULL AND fornecedor != '' GROUP BY fornecedor ORDER BY SUM(valor_liquido) DESC LIMIT 5")
    top_fornecedores = cursor.fetchall()
    for i, (forn, total, qtd) in enumerate(top_fornecedores, 1):
        forn_nome = forn if len(forn) <= 35 else forn[:32] + "..."
        print(f"   {i}º) {forn_nome:<35} | {Cores.VERDE}{formatar_moeda(total)}{Cores.RESET} (em {qtd}x)")
    print()

    conn.close()

if __name__ == '__main__':
    if sys.platform.startswith('win'):
        try:
            sys.stdout.reconfigure(encoding='utf-8')
            sys.stderr.reconfigure(encoding='utf-8')
        except AttributeError:
            pass
    exibir_analise()
