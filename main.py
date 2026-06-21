
"""
Automação e Consulta da API de Dados Abertos da Câmara dos Deputados do Brasil.
Consome informações de deputados federais e suas despesas correntes de forma interativa.

"""

import sys
import os
import json
import urllib.request
import urllib.parse
import urllib.error
import csv
import sqlite3
import time
from datetime import datetime
import analise_despesas

# Configuração de codificação para evitar erros de renderização de caracteres no console do Windows
if sys.platform.startswith('win'):
    try:
        sys.stdout.reconfigure(encoding='utf-8')
        sys.stderr.reconfigure(encoding='utf-8')
    except AttributeError:
        # Versões antigas do Python 3
        pass

# Estilos e Cores ANSI para o Terminal (Premium Design)
class Cores:
    RESET = '\033[0m'
    NEGRITO = '\033[1m'
    SUBLINHADO = '\033[4m'
    
    # Cores de texto
    AZUL = '\033[94m'
    CIANO = '\033[96m'
    VERDE = '\033[92m'
    AMARELO = '\033[93m'
    VERMELHO = '\033[91m'
    CINZA = '\033[90m'
    
    # Fundos
    BG_AZUL = '\033[44m'
    BG_PRETO_BRILHANTE = '\033[100m'

def limpar_tela():
    """Limpa o console de forma compatível com Windows e Linux/macOS."""
    os.system('cls' if os.name == 'nt' else 'clear')

def formatar_moeda(valor):
    """Formata um valor float para a representação monetária brasileira (R$)."""
    try:
        return f"R$ {valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    except (ValueError, TypeError):
        return "R$ 0,00"

def formatar_data(data_str):
    """Formata datas vindas da API (ex: 2025-11-27T00:00:00 ou 2025-11-27) para DD/MM/AAAA."""
    if not data_str:
        return "-"
    try:
        # Pega os primeiros 10 caracteres (AAAA-MM-DD)
        data_limpa = data_str[:10]
        dt = datetime.strptime(data_limpa, "%Y-%m-%d")
        return dt.strftime("%d/%m/%Y")
    except ValueError:
        return data_str

class CamaraAPI:
    BASE_URL = "https://dadosabertos.camara.leg.br/api/v2"
    HEADERS = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36",
        "Accept": "application/json"
    }

    @classmethod
    def _requisicao(cls, endpoint):
        """Faz a requisição HTTP GET de forma segura utilizando urllib e retorna o JSON parseado."""
        url = f"{cls.BASE_URL}/{endpoint.lstrip('/')}"
        req = urllib.request.Request(url, headers=cls.HEADERS)
        try:
            with urllib.request.urlopen(req, timeout=15) as resposta:
                if resposta.status == 200:
                    dados_brutos = resposta.read().decode('utf-8')
                    return json.loads(dados_brutos)
                else:
                    raise Exception(f"Erro na API: Código de status {resposta.status}")
        except urllib.error.HTTPError as e:
            raise Exception(f"Erro HTTP ao acessar a API ({e.code}): {e.reason}")
        except urllib.error.URLError as e:
            raise Exception(f"Erro de conexão com a API. Verifique sua internet. Detalhes: {e.reason}")
        except Exception as e:
            raise Exception(f"Ocorreu um erro inesperado: {str(e)}")

    @classmethod
    def obter_todos_deputados(cls):
        """Busca a lista de todos os deputados ativos paginando de 100 em 100 itens."""
        todos_deputados = []
        pagina = 1
        itens_por_pagina = 100
        
        print(f"\n{Cores.CIANO}📥 Conectando ao portal de Dados Abertos da Câmara...{Cores.RESET}")
        
        while True:
            # Mostra uma animação simples de progresso
            sys.stdout.write(f"\r{Cores.AMARELO}⏳ Carregando dados da Câmara (Página {pagina})...{Cores.RESET}")
            sys.stdout.flush()
            
            endpoint = f"deputados?pagina={pagina}&itens={itens_por_pagina}&ordem=ASC&ordenarPor=nome"
            try:
                resposta = cls._requisicao(endpoint)
                dados = resposta.get("dados", [])
                
                if not dados:
                    break
                    
                for dep in dados:
                    todos_deputados.append({
                        "id": dep.get("id"),
                        "nome": dep.get("nome"),
                        "partido": dep.get("siglaPartido"),
                        "uf": dep.get("siglaUf"),
                        "email": dep.get("email"),
                        "urlFoto": dep.get("urlFoto")
                    })
                
                # Se trouxer menos que 100 itens, significa que chegamos na última página
                if len(dados) < itens_por_pagina:
                    break
                    
                pagina += 1
            except Exception as e:
                print(f"\n{Cores.VERMELHO}❌ Erro durante o carregamento de deputados na página {pagina}: {e}{Cores.RESET}")
                if todos_deputados:
                    print(f"{Cores.AMARELO}⚠️ Continuando com {len(todos_deputados)} deputados já carregados.{Cores.RESET}")
                    break
                else:
                    raise e
                    
        print(f"\r{Cores.VERDE}✅ Carregamento completo! {len(todos_deputados)} deputados carregados em memória.{Cores.RESET}\n")
        return todos_deputados

    @classmethod
    def obter_despesas_deputado(cls, deputado_id, itens=100):
        """Busca as despesas recentes de um deputado específico através do seu ID."""
        endpoint = f"deputados/{deputado_id}/despesas?itens={itens}&ordem=DESC&ordenarPor=dataDocumento"
        try:
            resposta = cls._requisicao(endpoint)
            return resposta.get("dados", [])
        except Exception as e:
            raise Exception(f"Não foi possível obter despesas para o deputado ID {deputado_id}: {str(e)}")

    @classmethod
    def obter_despesas_ultimos_6_meses(cls, deputado_id):
        """Busca todas as despesas do deputado nos últimos 6 meses paginando se necessário."""
        hoje = datetime.now()
        m = hoje.month - 6
        y = hoje.year
        if m <= 0:
            m += 12
            y -= 1
        data_limite = datetime(y, m, 1)
        
        despesas_validas = []
        pagina = 1
        while True:
            endpoint = f"deputados/{deputado_id}/despesas?itens=100&ordem=DESC&ordenarPor=dataDocumento&pagina={pagina}"
            try:
                resposta = cls._requisicao(endpoint)
                dados = resposta.get("dados", [])
                
                if not dados:
                    break
                    
                mais_antigo = None
                for d in dados:
                    data_str = d.get("dataDocumento", "")
                    if data_str:
                        try:
                            data_obj = datetime.strptime(data_str[:10], "%Y-%m-%d")
                            if data_obj >= data_limite:
                                despesas_validas.append(d)
                            mais_antigo = data_obj
                        except ValueError:
                            pass
                            
                # Se a data mais antiga da página for anterior ao limite, paramos
                if mais_antigo and mais_antigo < data_limite:
                    break
                    
                if len(dados) < 100:
                    break
                pagina += 1
            except Exception:
                break
        return despesas_validas

# Funções auxiliares para renderização do layout de Tabelas no terminal
def exibir_tabela_deputados(deputados, titulo="DEPUTADOS FEDERAIS"):
    """Exibe uma lista de deputados formatada em uma tabela estruturada."""
    largura_id = 10
    largura_nome = 32
    largura_partido = 10
    largura_uf = 5
    
    # Cabeçalho da tabela
    linha_divisoria = f"+{'-'*largura_id}+{'-'*largura_nome}+{'-'*largura_partido}+{'-'*largura_uf}+"
    
    print(f"\n{Cores.NEGRITO}{Cores.CIANO}=== {titulo} ==={Cores.RESET}")
    print(linha_divisoria)
    print(f"| {'ID':<{largura_id-2}} | {'NOME':<{largura_nome-2}} | {'PARTIDO':<{largura_partido-2}} | {'UF':<{largura_uf-2}} |")
    print(linha_divisoria)
    
    for dep in deputados:
        dep_id = str(dep['id'])
        nome = dep['nome']
        # Trunca o nome caso exceda a largura reservada para manter a tabela alinhada
        if len(nome) > largura_nome - 2:
            nome = nome[:largura_nome - 5] + "..."
            
        partido = dep['partido']
        uf = dep['uf']
        
        print(f"| {dep_id:<{largura_id-2}} | {nome:<{largura_nome-2}} | {partido:<{largura_partido-2}} | {uf:<{largura_uf-2}} |")
        
    print(linha_divisoria)
    print(f"Total exibido nesta tela: {Cores.VERDE}{len(deputados)}{Cores.RESET} deputados.\n")

def exibir_tabela_despesas(despesas, limite=15):
    """Exibe as últimas despesas de um deputado em uma tabela formatada."""
    if not despesas:
        print(f"{Cores.AMARELO}Nenhuma despesa encontrada para os parâmetros informados.{Cores.RESET}")
        return
        
    largura_data = 12
    largura_fornecedor = 30
    largura_valor = 15
    
    linha_divisoria = f"+{'-'*largura_data}+{'-'*largura_fornecedor}+{'-'*largura_valor}+"
    
    print(linha_divisoria)
    print(f"| {'DATA':<{largura_data-2}} | {'FORNECEDOR':<{largura_fornecedor-2}} | {'VALOR':<{largura_valor-2}} |")
    print(linha_divisoria)
    
    # Exibe apenas até o limite definido para evitar estouro de tela
    exibidas = despesas[:limite]
    for desp in exibidas:
        data = formatar_data(desp.get("dataDocumento", ""))
        
        fornecedor = desp.get("nomeFornecedor", "-")
        if len(fornecedor) > largura_fornecedor - 2:
            fornecedor = fornecedor[:largura_fornecedor - 5] + "..."
            
        valor = formatar_moeda(desp.get("valorLiquido", desp.get("valorDocumento", 0.0)))
        
        print(f"| {data:<{largura_data-2}} | {fornecedor:<{largura_fornecedor-2}} | {valor:<{largura_valor-2}} |")
        
    print(linha_divisoria)
    if len(despesas) > limite:
        print(f"Exibindo as {Cores.VERDE}{limite}{Cores.RESET} despesas mais recentes de um total de {Cores.CIANO}{len(despesas)}{Cores.RESET} carregadas.")
    else:
        print(f"Exibindo o total de {Cores.VERDE}{len(despesas)}{Cores.RESET} despesas encontradas.")

def salvar_no_banco_de_dados(deputado, despesas):
    """Salva o deputado e suas despesas de forma estruturada em um banco de dados relacional SQLite."""
    if not despesas:
        print(f"{Cores.VERMELHO}❌ Não há despesas para salvar.{Cores.RESET}")
        return
        
    nome_arquivo_db = "camara_dados.db"
    base_dir = os.path.dirname(os.path.abspath(__file__))
    caminho_completo = os.path.join(base_dir, nome_arquivo_db)
    
    try:
        conn = sqlite3.connect(caminho_completo)
        cursor = conn.cursor()
        
        # Ativa suporte a chaves estrangeiras
        cursor.execute("PRAGMA foreign_keys = ON;")
        
        # Criação da tabela de deputados
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS deputados (
                id INTEGER PRIMARY KEY,
                nome TEXT NOT NULL,
                partido TEXT,
                uf TEXT,
                email TEXT
            );
        """)
        
        # Criação da tabela de despesas com relacionamento (chave estrangeira)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS despesas (
                id_despesa INTEGER PRIMARY KEY AUTOINCREMENT,
                deputado_id INTEGER,
                data_documento TEXT,
                fornecedor TEXT,
                cnpj_cpf TEXT,
                documento TEXT,
                valor_documento REAL,
                valor_liquido REAL,
                ano INTEGER,
                mes INTEGER,
                FOREIGN KEY (deputado_id) REFERENCES deputados(id) ON DELETE CASCADE
            );
        """)
        
        # Insere ou atualiza o deputado (usando INSERT OR REPLACE para manter atualizado)
        cursor.execute("""
            INSERT OR REPLACE INTO deputados (id, nome, partido, uf, email)
            VALUES (?, ?, ?, ?, ?);
        """, (
            deputado['id'],
            deputado['nome'],
            deputado['partido'],
            deputado['uf'],
            deputado.get('email', '')
        ))
        
        # Limpa despesas antigas desse deputado para evitar duplicados
        cursor.execute("DELETE FROM despesas WHERE deputado_id = ?;", (deputado['id'],))
        
        # Insere as novas despesas
        for d in despesas:
            data = formatar_data(d.get("dataDocumento", ""))
            doc_str = f"{d.get('tipoDocumento', '')} No. {d.get('numDocumento', '')}"
            val_doc = float(d.get("valorDocumento", 0.0) or 0.0)
            val_liq = float(d.get("valorLiquido", 0.0) or 0.0)
            
            cursor.execute("""
                INSERT INTO despesas (
                    deputado_id, data_documento, fornecedor, cnpj_cpf, documento, valor_documento, valor_liquido, ano, mes
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?);
            """, (
                deputado['id'],
                data,
                d.get("nomeFornecedor", ""),
                d.get("cnpjCpfFornecedor", ""),
                doc_str,
                val_doc,
                val_liq,
                d.get("ano", None),
                d.get("mes", None)
            ))
            
        conn.commit()
        conn.close()
        
        print(f"\n{Cores.VERDE}✨ Dados salvos no banco de dados relacional com sucesso!{Cores.RESET}")
        print(f"📁 Banco de dados SQLite salvo em: {Cores.NEGRITO}{Cores.AZUL}{caminho_completo}{Cores.RESET}")
        print(f"🗃️ Tabelas utilizadas: {Cores.CIANO}deputados{Cores.RESET} e {Cores.CIANO}despesas{Cores.RESET} (Relacionamento 1:N)\n")
        
    except Exception as e:
        print(f"\n{Cores.VERMELHO}❌ Erro ao salvar no banco de dados relacional: {str(e)}{Cores.RESET}\n")

def exibir_dashboard(deputado, despesas):
    """Gera um painel (dashboard) com indicadores avançados de negócios e análise inteligente de IA/ML."""
    limpar_tela()
    print(f"{Cores.NEGRITO}{Cores.BG_PRETO_BRILHANTE}   📊 DASHBOARD ANALÍTICO & INTELIGÊNCIA ARTIFICIAL   {Cores.RESET}")
    print("=" * 70)
    print(f"👤 {Cores.NEGRITO}Deputado(a):{Cores.RESET} {Cores.VERDE}{deputado['nome']}{Cores.RESET} | {Cores.NEGRITO}Partido-UF:{Cores.RESET} {deputado['partido']}-{deputado['uf']}")
    print("=" * 70)

    if not despesas:
        print(f"  ❌ {Cores.VERMELHO}Nenhuma despesa carregada para exibir o dashboard.{Cores.RESET}")
        input(f"\nPressione {Cores.NEGRITO}[Enter]{Cores.RESET} para voltar...")
        return

    # 1. Indicadores Financeiros
    total_acumulado = 0.0
    valores = []
    fornecedores = {}
    maior_despesa = {"valor": 0.0, "fornecedor": "-", "data": "-"}
    
    for desp in despesas:
        valor = float(desp.get("valorLiquido", desp.get("valorDocumento", 0.0)) or 0.0)
        total_acumulado += valor
        valores.append(valor)
        
        forn = desp.get("nomeFornecedor", "NÃO INFORMADO")
        fornecedores[forn] = fornecedores.get(forn, 0.0) + valor
        
        if valor > maior_despesa["valor"]:
            maior_despesa = {
                "valor": valor,
                "fornecedor": forn,
                "data": formatar_data(desp.get("dataDocumento", ""))
            }
            
    media_despesa = total_acumulado / len(despesas) if despesas else 0.0
    forn_unicos = len(fornecedores)
    
    # Concentração (Top Fornecedor)
    forn_ordenados = sorted(fornecedores.items(), key=lambda item: item[1], reverse=True)
    top_forn_nome = forn_ordenados[0][0] if forn_ordenados else "-"
    top_forn_valor = forn_ordenados[0][1] if forn_ordenados else 0.0
    percentual_concentracao = (top_forn_valor / total_acumulado * 100) if total_acumulado > 0 else 0.0

    print(f"{Cores.NEGRITO}{Cores.AMARELO}📈 INDICADORES FINANCEIROS RELEVANTES:{Cores.RESET}")
    print(f"  • Total Acumulado Declarado:  {Cores.VERDE}{formatar_moeda(total_acumulado)}{Cores.RESET}")
    print(f"  • Média por Gasto (Ticket Méd.): {formatar_moeda(media_despesa)}")
    print(f"  • Fornecedores Únicos Acionados: {Cores.CIANO}{forn_unicos}{Cores.RESET}")
    print(f"  • Maior Gasto Individual:       {Cores.VERMELHO}{formatar_moeda(maior_despesa['valor'])}{Cores.RESET} em {maior_despesa['data']}")
    print(f"    └─ Fornecedor: {maior_despesa['fornecedor']}")
    print(f"  • Índice de Concentração de Gastos:")
    print(f"    └─ {percentual_concentracao:.1f}% destinados ao fornecedor: {top_forn_nome}")
    print("-" * 70)

    # 2. Machine Learning 1: Previsão de Tendência e Regressão Linear
    print(f"{Cores.NEGRITO}{Cores.AMARELO}🔮 MACHINE LEARNING: PREVISÃO & PROJEÇÃO DE GASTOS MENSAL{Cores.RESET}")
    print(f"{Cores.CINZA}(Algoritmo de Regressão Linear Simples em Python Puro - Sem bibliotecas extras){Cores.RESET}")
    
    # Agrupamento cronológico dos gastos por Mês/Ano
    gastos_mensais = {}
    for desp in despesas:
        data_str = desp.get("dataDocumento", "")
        if not data_str:
            continue
        try:
            # Extrai "AAAA-MM"
            ano_mes = data_str[:7]
            valor = float(desp.get("valorLiquido", desp.get("valorDocumento", 0.0)) or 0.0)
            gastos_mensais[ano_mes] = gastos_mensais.get(ano_mes, 0.0) + valor
        except ValueError:
            continue
            
    if len(gastos_mensais) >= 2:
        # Ordena as chaves cronologicamente
        chaves_ordenadas = sorted(gastos_mensais.keys())
        y_valores = [gastos_mensais[k] for k in chaves_ordenadas]
        x_valores = list(range(1, len(chaves_ordenadas) + 1))
        
        # Regressão linear
        n = len(x_valores)
        sum_x = sum(x_valores)
        sum_y = sum(y_valores)
        sum_xx = sum(x**2 for x in x_valores)
        sum_xy = sum(x_valores[i] * y_valores[i] for i in range(n))
        
        denominador = n * sum_xx - sum_x**2
        if denominador != 0:
            a = (n * sum_xy - sum_x * sum_y) / denominador
            b = (sum_y - a * sum_x) / n
            
            # Previsão para o próximo mês (x_valores[-1] + 1)
            proximo_x = n + 1
            previsao_proximo_mes = a * proximo_x + b
            if previsao_proximo_mes < 0:
                previsao_proximo_mes = 0.0 # não existe gasto negativo
                
            # Determina tendência
            if a > 50.0:
                tendencia_str = f"{Cores.VERMELHO}📈 DE ALTA (gastos mensais aumentando){Cores.RESET}"
            elif a < -50.0:
                tendencia_str = f"{Cores.VERDE}📉 DE QUEDA (gastos mensais diminuindo){Cores.RESET}"
            else:
                tendencia_str = f"{Cores.AMARELO}➡️ ESTÁVEL (gastos mensais constantes){Cores.RESET}"
                
            # Renderização de Mini-Gráfico de Barras no Console!
            max_gasto = max(y_valores) if y_valores else 1.0
            print(f"\nHistórico Mensal Carregado:")
            for idx, k in enumerate(chaves_ordenadas):
                parts = k.split("-")
                ano_f = parts[0]
                mes_f = parts[1] if len(parts) > 1 else "00"
                valor_mes = gastos_mensais[k]
                proporcao = valor_mes / max_gasto
                num_blocos = int(proporcao * 15)
                if num_blocos == 0 and valor_mes > 0:
                    num_blocos = 1
                grafico_barra = "█" * num_blocos + "░" * (15 - num_blocos)
                print(f"  📅 {mes_f}/{ano_f}: {formatar_moeda(valor_mes):<14} |{grafico_barra}|")
                
            print(f"\n📊 Projeção de Análise Preditiva:")
            print(f"  • Inclinação da Reta (Coef. a): {a:+.2f}")
            print(f"  • Tendência dos Gastos:          {tendencia_str}")
            print(f"  • Previsão de Gastos Próx. Mês:  {Cores.NEGRITO}{Cores.CIANO}{formatar_moeda(previsao_proximo_mes)}{Cores.RESET}")
        else:
            print("  ⚠️ Dados insuficientes para realizar a regressão linear.")
    else:
        print("  ⚠️ Dados cronológicos insuficientes (mínimo de 2 meses diferentes necessários).")
        
    print("-" * 70)

    # 3. Machine Learning 2: Detecção de Anomalias e Outliers usando Z-Score
    print(f"{Cores.NEGRITO}{Cores.AMARELO}🚨 DETECÇÃO DE GASTOS ANÔMALOS (OUTLIERS) USANDO Z-SCORE{Cores.RESET}")
    print(f"{Cores.CINZA}(Algoritmo Estatístico Não-Supervisionado de Detecção de Outliers, Limiar Z > 1.8){Cores.RESET}\n")

    # Calcula desvio padrão
    if len(valores) >= 3:
        variancia = sum((x - media_despesa) ** 2 for x in valores) / len(valores)
        desvio_padrao = variancia ** 0.5
        
        outliers = []
        if desvio_padrao > 0:
            for desp in despesas:
                valor = float(desp.get("valorLiquido", desp.get("valorDocumento", 0.0)) or 0.0)
                z_score = (valor - media_despesa) / desvio_padrao
                if z_score > 1.8:
                    outliers.append((desp, z_score))
                    
        if outliers:
            outliers = sorted(outliers, key=lambda item: item[1], reverse=True)
            print(f"Foram detectadas {Cores.VERMELHO}{len(outliers)}{Cores.RESET} despesas atipicamente elevadas (estatisticamente anômalas):")
            largura_data = 12
            largura_forn_tab = 30
            largura_val_tab = 14
            largura_z = 8
            
            linha_div = f"+{'-'*largura_data}+{'-'*largura_forn_tab}+{'-'*largura_val_tab}+{'-'*largura_z}+"
            print(linha_div)
            print(f"| {'DATA':<{largura_data-2}} | {'FORNECEDOR':<{largura_forn_tab-2}} | {'VALOR':<{largura_val_tab-2}} | {'Z-SCORE':<{largura_z-2}} |")
            print(linha_div)
            
            for o_desp, z in outliers[:10]: # Exibe até 10 outliers
                data_o = formatar_data(o_desp.get("dataDocumento", ""))
                forn_o = o_desp.get("nomeFornecedor", "-")
                if len(forn_o) > largura_forn_tab - 2:
                    forn_o = forn_o[:largura_forn_tab - 5] + "..."
                valor_o = formatar_moeda(float(o_desp.get("valorLiquido", o_desp.get("valorDocumento", 0.0)) or 0.0))
                print(f"| {data_o:<{largura_data-2}} | {forn_o:<{largura_forn_tab-2}} | {valor_o:<{largura_val_tab-2}} | {z:<{largura_z-2}.2f} |")
            print(linha_div)
            if len(outliers) > 10:
                print(f"Exibindo os 10 desvios mais significativos de um total de {len(outliers)} detectados.")
        else:
            print(f"✨ {Cores.VERDE}Parabéns! Nenhum comportamento atípico extremo foi identificado nesta amostra.{Cores.RESET}")
    else:
        print("  ⚠️ Despesas insuficientes para cálculo de desvio padrão de anomalias.")

    print("=" * 70)
    input(f"\nPressione {Cores.NEGRITO}[Enter]{Cores.RESET} para voltar...")

def processar_despesas_deputado(deputado):
    """Busca as despesas do deputado, faz a agregação analítica e gerencia o menu de despesas."""
    limpar_tela()
    print(f"{Cores.NEGRITO}{Cores.BG_PRETO_BRILHANTE}   🔍 ANÁLISE PARLAMENTAR DE GASTOS   {Cores.RESET}")
    print("=" * 60)
    print(f"👤 {Cores.NEGRITO}Deputado(a):{Cores.RESET} {Cores.VERDE}{deputado['nome']}{Cores.RESET}")
    print(f"🆔 {Cores.NEGRITO}ID Legislativo:{Cores.RESET} {deputado['id']}")
    print(f"🚩 {Cores.NEGRITO}Partido / UF:{Cores.RESET} {deputado['partido']} - {deputado['uf']}")
    if deputado.get('email'):
        print(f"📧 {Cores.NEGRITO}E-mail:{Cores.RESET} {deputado['email']}")
    print("=" * 60)
    
    print(f"\n📥 Solicitando últimas despesas do deputado na API da Câmara...")
    try:
        # Obtém até 100 despesas (limite de 1 página da API)
        despesas = CamaraAPI.obter_despesas_deputado(deputado['id'], itens=100)
    except Exception as e:
        print(f"{Cores.VERMELHO}❌ Erro ao obter dados de despesas: {e}{Cores.RESET}")
        input(f"\nPressione {Cores.NEGRITO}[Enter]{Cores.RESET} para voltar ao menu principal...")
        return

    if not despesas:
        print(f"\n{Cores.AMARELO}ℹ️ Nenhuma despesa recente foi declarada por este parlamentar no período consultado.{Cores.RESET}")
        input(f"\nPressione {Cores.NEGRITO}[Enter]{Cores.RESET} para voltar ao menu principal...")
        return
        
    # Análise e Agrupamento das despesas por fornecedor (Business Intelligence no Terminal!)
    total_acumulado = 0.0
    gastos_por_fornecedor = {}
    
    for desp in despesas:
        valor = float(desp.get("valorLiquido", desp.get("valorDocumento", 0.0)))
        total_acumulado += valor
        
        fornecedor = desp.get("nomeFornecedor", "NÃO INFORMADO")
        gastos_por_fornecedor[fornecedor] = gastos_por_fornecedor.get(fornecedor, 0.0) + valor

    # Ordena os fornecedores por valor decrescente
    fornecedores_ordenados = sorted(gastos_por_fornecedor.items(), key=lambda item: item[1], reverse=True)
    
    # Exibe Resumo Consolidado de Gastos
    print(f"\n{Cores.NEGRITO}{Cores.AMARELO}📈 RESUMO CONSOLIDADO FINANCEIRO (Últimas {len(despesas)} Despesas){Cores.RESET}")
    print("-" * 60)
    
    largura_forn = 40
    largura_val = 18
    
    for forn, val in fornecedores_ordenados[:5]: # Mostra o top 5
        forn_formatado = forn
        if len(forn_formatado) > largura_forn - 3:
            forn_formatado = forn_formatado[:largura_forn - 5] + "..."
        print(f"{forn_formatado:<{largura_forn}} | {formatar_moeda(val):>{largura_val-2}}")
        
    if len(fornecedores_ordenados) > 5:
        outros_total = sum(val for forn, val in fornecedores_ordenados[5:])
        print(f"{'OUTROS FORNECEDORES CONSOLIDADOS':<{largura_forn}} | {formatar_moeda(outros_total):>{largura_val-2}}")
        
    print("-" * 60)
    print(f"{Cores.NEGRITO}{'TOTAL ACUMULADO DECLARADO':<{largura_forn}}{Cores.RESET} | {Cores.NEGRITO}{Cores.VERDE}{formatar_moeda(total_acumulado):>{largura_val-2}}{Cores.RESET}")
    print("-" * 60)
    
    while True:
        print(f"\n{Cores.NEGRITO}Ações Disponíveis para esta Análise:{Cores.RESET}")
        print(f" [{Cores.CIANO}1{Cores.RESET}] Ver tabela detalhada das {Cores.VERDE}últimas 15 despesas{Cores.RESET}")
        print(f" [{Cores.CIANO}2{Cores.RESET}] Ver tabela detalhada de {Cores.VERDE}todas as {len(despesas)} despesas{Cores.RESET}")
        print(f" [{Cores.CIANO}3{Cores.RESET}] 💾 Salvar despesas no Banco Relacional (SQLite)")
        print(f" [{Cores.CIANO}4{Cores.RESET}] 📊 Dashboard de Indicadores & Machine Learning (Previsões e Outliers)")
        print(f" [{Cores.CIANO}V{Cores.RESET}] Voltar ao menu de busca")
        
        opcao = input(f"\nEscolha uma opção: ").strip().lower()
        
        if opcao == '1':
            print(f"\n{Cores.NEGRITO}{Cores.CIANO}📋 ÚLTIMAS 15 DESPESAS DECLARADAS:{Cores.RESET}")
            exibir_tabela_despesas(despesas, limite=15)
        elif opcao == '2':
            print(f"\n{Cores.NEGRITO}{Cores.CIANO}📋 TODAS AS {len(despesas)} DESPESAS CARREGADAS:{Cores.RESET}")
            exibir_tabela_despesas(despesas, limite=len(despesas))
        elif opcao == '3':
            salvar_no_banco_de_dados(deputado, despesas)
        elif opcao == '4':
            exibir_dashboard(deputado, despesas)
        elif opcao in ['v', 'voltar', '0']:
            break
        else:
            print(f"{Cores.VERMELHO}Opção inválida. Escolha 1, 2, 3 ou V.{Cores.RESET}")

def buscar_deputado_por_termo(todos_deputados):
    """Permite filtrar deputados em memória por nome, partido ou UF."""
    limpar_tela()
    print(f"{Cores.NEGRITO}{Cores.BG_PRETO_BRILHANTE}   🔍 BUSCA RÁPIDA DE DEPUTADOS   {Cores.RESET}")
    print(f"Pesquise digitando uma parte do nome do deputado, a sigla do partido ou o estado (UF).")
    print("-" * 60)
    
    termo = input("\nDigite o termo para pesquisa (mínimo 2 caracteres): ").strip().lower()
    
    if len(termo) < 2:
        print(f"\n{Cores.VERMELHO}⚠️ O termo de pesquisa deve ter no mínimo 2 caracteres.{Cores.RESET}")
        input(f"\nPressione {Cores.NEGRITO}[Enter]{Cores.RESET} para tentar novamente...")
        return
        
    resultados = []
    for dep in todos_deputados:
        if (termo in dep['nome'].lower() or 
            termo == dep['partido'].lower() or 
            termo == dep['uf'].lower()):
            resultados.append(dep)
            
    if not resultados:
        print(f"\n{Cores.VERMELHO}❌ Nenhum deputado encontrado para o termo '{termo}'.{Cores.RESET}")
        input(f"\nPressione {Cores.NEGRITO}[Enter]{Cores.RESET} para voltar...")
        return
        
    exibir_tabela_deputados(resultados, titulo=f"RESULTADOS DA BUSCA POR '{termo.upper()}'")
    
    # Interação para ver despesas direto do resultado da busca
    while True:
        entrada = input(f"Digite o {Cores.VERDE}ID do deputado{Cores.RESET} para consultar despesas, ou {Cores.AMARELO}[V]{Cores.RESET} para voltar: ").strip()
        
        if entrada.lower() == 'v':
            break
            
        # Procura o deputado nos resultados
        deputado_selecionado = None
        for dep in resultados:
            if str(dep['id']) == entrada:
                deputado_selecionado = dep
                break
                
        if deputado_selecionado:
            processar_despesas_deputado(deputado_selecionado)
            # Ao voltar da análise, exibe a busca de novo e sai
            break
        else:
            print(f"{Cores.VERMELHO}ID inválido ou não consta na lista acima. Tente novamente.{Cores.RESET}")

def listar_deputados_paginado(todos_deputados):
    """Apresenta a listagem completa dos deputados federais de forma paginada no terminal."""
    itens_por_pagina = 15
    total_deputados = len(todos_deputados)
    total_paginas = (total_deputados + itens_por_pagina - 1) // itens_por_pagina
    pagina_atual = 1
    
    while True:
        limpar_tela()
        indice_inicio = (pagina_atual - 1) * itens_por_pagina
        indice_fim = min(indice_inicio + itens_por_pagina, total_deputados)
        
        sublista = todos_deputados[indice_inicio:indice_fim]
        titulo = f"TODOS OS DEPUTADOS (Pág. {pagina_atual}/{total_paginas})"
        
        exibir_tabela_deputados(sublista, titulo=titulo)
        
        print(f"{Cores.NEGRITO}Navegação:{Cores.RESET}")
        print(f" [{Cores.CIANO}P{Cores.RESET}] Próxima página | [{Cores.CIANO}A{Cores.RESET}] Página anterior | [{Cores.CIANO}V{Cores.RESET}] Voltar ao menu principal")
        print(f" Ou digite diretamente o {Cores.VERDE}ID do deputado{Cores.RESET} para abrir as despesas.")
        
        entrada = input(f"\nDigite o ID ou comando de navegação: ").strip()
        
        if entrada.lower() == 'p':
            if pagina_atual < total_paginas:
                pagina_atual += 1
            else:
                print(f"{Cores.AMARELO}Você já está na última página!{Cores.RESET}")
                time.sleep(1)
        elif entrada.lower() == 'a':
            if pagina_atual > 1:
                pagina_atual -= 1
            else:
                print(f"{Cores.AMARELO}Você já está na primeira página!{Cores.RESET}")
                time.sleep(1)
        elif entrada.lower() == 'v':
            break
        else:
            # Verifica se o ID inserido existe na base geral de deputados
            deputado_selecionado = None
            for dep in todos_deputados:
                if str(dep['id']) == entrada:
                    deputado_selecionado = dep
                    break
                    
            if deputado_selecionado:
                processar_despesas_deputado(deputado_selecionado)
                # Recarrega a visualização após fechar a análise
                break
            else:
                print(f"{Cores.VERMELHO}Entrada inválida ou ID não encontrado. Tente novamente.{Cores.RESET}")
                time.sleep(1.5)

def visualizar_dados_salvos():
    """Lê os dados salvos no banco de dados SQLite e exibe no terminal, agrupados/separados por deputado."""
    nome_arquivo_db = "camara_dados.db"
    base_dir = os.path.dirname(os.path.abspath(__file__))
    caminho_completo = os.path.join(base_dir, nome_arquivo_db)
    
    if not os.path.exists(caminho_completo):
        limpar_tela()
        print(f"{Cores.NEGRITO}{Cores.BG_PRETO_BRILHANTE}   🗃️ DADOS SALVOS NO BANCO DE DADOS (SQLite)   {Cores.RESET}")
        print("-" * 65)
        print(f"\n❌ {Cores.VERMELHO}Nenhum banco de dados local foi encontrado ainda.{Cores.RESET}")
        print(f"Vá na opção de despesas de um deputado e salve os dados no banco de dados primeiro.")
        input(f"\nPressione {Cores.NEGRITO}[Enter]{Cores.RESET} para voltar ao menu principal...")
        return

    try:
        conn = sqlite3.connect(caminho_completo)
        cursor = conn.cursor()
        
        # Verifica se as tabelas existem
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='deputados';")
        if not cursor.fetchone():
            conn.close()
            limpar_tela()
            print(f"{Cores.NEGRITO}{Cores.BG_PRETO_BRILHANTE}   🗃️ DADOS SALVOS NO BANCO DE DADOS (SQLite)   {Cores.RESET}")
            print("-" * 65)
            print(f"\n❌ {Cores.VERMELHO}As tabelas de deputados e despesas ainda não foram criadas.{Cores.RESET}")
            print(f"Consulte e salve as despesas de um deputado primeiro.")
            input(f"\nPressione {Cores.NEGRITO}[Enter]{Cores.RESET} para voltar ao menu...")
            return
            
        # Busca todos os deputados cadastrados no banco ordenados por nome
        cursor.execute("SELECT id, nome, partido, uf, email FROM deputados ORDER BY nome;")
        deputados = cursor.fetchall()
        
        if not deputados:
            conn.close()
            limpar_tela()
            print(f"{Cores.NEGRITO}{Cores.BG_PRETO_BRILHANTE}   🗃️ DADOS SALVOS NO BANCO DE DADOS (SQLite)   {Cores.RESET}")
            print("-" * 65)
            print(f"\nℹ️ {Cores.AMARELO}Nenhum deputado salvo no banco de dados relacional até o momento.{Cores.RESET}")
            input(f"\nPressione {Cores.NEGRITO}[Enter]{Cores.RESET} para voltar...")
            return
            
        limpar_tela()
        print(f"{Cores.NEGRITO}{Cores.BG_PRETO_BRILHANTE}   🗃️ DESPESAS SALVAS NO BANCO DE DADOS RELACIONAL   {Cores.RESET}")
        print(f"Exibindo os dados persistidos no SQLite, separados por parlamentar.")
        print("=" * 70)
        
        for dep_id, nome, partido, uf, email in deputados:
            # Busca as despesas desse deputado
            cursor.execute("""
                SELECT data_documento, fornecedor, valor_liquido, documento 
                FROM despesas 
                WHERE deputado_id = ? 
                ORDER BY data_documento DESC;
            """, (dep_id,))
            despesas = cursor.fetchall()
            
            # Cabeçalho do parlamentar
            print(f"\n👤 {Cores.NEGRITO}{Cores.VERDE}{nome}{Cores.RESET} | ID: {dep_id} | Partido-UF: {partido}-{uf}")
            if email:
                print(f"📧 E-mail: {email}")
            print("-" * 70)
            
            if not despesas:
                print(f"  {Cores.CINZA}Nenhuma despesa gravada para este deputado.{Cores.RESET}")
                print("-" * 70)
                continue
                
            # Exibe tabela estruturada no terminal
            largura_data = 12
            largura_fornecedor = 30
            largura_valor = 15
            
            linha_divisoria = f"  +{'-'*largura_data}+{'-'*largura_fornecedor}+{'-'*largura_valor}+"
            print(linha_divisoria)
            print(f"  | {'DATA':<{largura_data-2}} | {'FORNECEDOR':<{largura_fornecedor-2}} | {'VALOR':<{largura_valor-2}} |")
            print(linha_divisoria)
            
            total_parlamentar = 0.0
            for data, fornecedor, valor, documento in despesas:
                total_parlamentar += valor
                
                # Trunca fornecedor se necessário
                forn_formatado = fornecedor
                if len(forn_formatado) > largura_fornecedor - 2:
                    forn_formatado = forn_formatado[:largura_fornecedor - 5] + "..."
                    
                print(f"  | {data:<{largura_data-2}} | {forn_formatado:<{largura_fornecedor-2}} | {formatar_moeda(valor):<{largura_valor-2}} |")
                
            print(linha_divisoria)
            print(f"  💰 {Cores.NEGRITO}TOTAL ACUMULADO SALVO PARA O DEPUTADO:{Cores.RESET} {Cores.NEGRITO}{Cores.VERDE}{formatar_moeda(total_parlamentar)}{Cores.RESET}")
            print("=" * 70)
            
        conn.close()
        input(f"\n{Cores.NEGRITO}Fim da listagem.{Cores.RESET} Pressione {Cores.NEGRITO}[Enter]{Cores.RESET} para voltar ao menu principal...")
        
    except Exception as e:
        print(f"\n{Cores.VERMELHO}❌ Erro ao ler dados do banco: {str(e)}{Cores.RESET}\n")
        input(f"\nPressione {Cores.NEGRITO}[Enter]{Cores.RESET} para voltar...")

def sincronizar_todos_deputados(todos_deputados):
    """Percorre todos os deputados em memória, baixa as despesas dos últimos 6 meses e salva no banco de dados."""
    limpar_tela()
    print(f"{Cores.NEGRITO}{Cores.BG_PRETO_BRILHANTE}   📥 SINCRONIZAÇÃO EM MASSA: ÚLTIMOS 6 MESES   {Cores.RESET}")
    print("=" * 70)
    print(f"{Cores.AMARELO}⚠️ ATENÇÃO: Esta operação fará requisições para {len(todos_deputados)} parlamentares.{Cores.RESET}")
    print(f"{Cores.AMARELO}O processo pode levar VÁRIOS MINUTOS (aprox. 5 a 15 minutos dependendo da sua internet).{Cores.RESET}")
    print(f"{Cores.AMARELO}Por favor, NÃO feche a janela até a conclusão.{Cores.RESET}")
    print("=" * 70)
    
    confirmacao = input(f"\nDeseja iniciar o download e salvamento em massa agora? (s/n): ").strip().lower()
    if confirmacao != 's':
        return
        
    print(f"\n{Cores.CIANO}Iniciando a varredura e download (Isso pode demorar)...{Cores.RESET}\n")
    
    total = len(todos_deputados)
    sucesso = 0
    erros = 0
    total_despesas_salvas = 0
    
    nome_arquivo_db = "camara_dados.db"
    base_dir = os.path.dirname(os.path.abspath(__file__))
    caminho_completo = os.path.join(base_dir, nome_arquivo_db)
    
    try:
        conn = sqlite3.connect(caminho_completo)
        cursor = conn.cursor()
        cursor.execute("PRAGMA foreign_keys = ON;")
        
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS deputados (
                id INTEGER PRIMARY KEY, nome TEXT NOT NULL, partido TEXT, uf TEXT, email TEXT
            );
        """)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS despesas (
                id_despesa INTEGER PRIMARY KEY AUTOINCREMENT, deputado_id INTEGER, data_documento TEXT,
                fornecedor TEXT, cnpj_cpf TEXT, documento TEXT, valor_documento REAL, valor_liquido REAL,
                ano INTEGER, mes INTEGER, tipo_despesa TEXT,
                FOREIGN KEY (deputado_id) REFERENCES deputados(id) ON DELETE CASCADE
            );
        """)
        try:
            cursor.execute("ALTER TABLE despesas ADD COLUMN tipo_despesa TEXT;")
        except sqlite3.OperationalError:
            pass
            
        for i, deputado in enumerate(todos_deputados, 1):
            sys.stdout.write(f"\r{Cores.AMARELO}⏳ Processando deputado {i}/{total} ({deputado['nome']})...{Cores.RESET}")
            sys.stdout.flush()
            
            try:
                despesas = CamaraAPI.obter_despesas_ultimos_6_meses(deputado['id'])
                if not despesas:
                    continue
                    
                cursor.execute("""
                    INSERT OR REPLACE INTO deputados (id, nome, partido, uf, email)
                    VALUES (?, ?, ?, ?, ?);
                """, (deputado['id'], deputado['nome'], deputado['partido'], deputado['uf'], deputado.get('email', '')))
                
                cursor.execute("DELETE FROM despesas WHERE deputado_id = ?;", (deputado['id'],))
                
                for d in despesas:
                    data = formatar_data(d.get("dataDocumento", ""))
                    doc_str = f"{d.get('tipoDocumento', '')} No. {d.get('numDocumento', '')}"
                    val_doc = float(d.get("valorDocumento", 0.0) or 0.0)
                    val_liq = float(d.get("valorLiquido", 0.0) or 0.0)
                    
                    cursor.execute("""
                        INSERT INTO despesas (
                            deputado_id, data_documento, fornecedor, cnpj_cpf, documento, valor_documento, valor_liquido, ano, mes, tipo_despesa
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                    """, (
                        deputado['id'], data, d.get("nomeFornecedor", ""), d.get("cnpjCpfFornecedor", ""),
                        doc_str, val_doc, val_liq, d.get("ano", None), d.get("mes", None), d.get("tipoDespesa", "Não especificado")
                    ))
                    total_despesas_salvas += 1
                
                conn.commit()
                sucesso += 1
            except Exception:
                erros += 1
                
        conn.close()
        
        sys.stdout.write(f"\r{Cores.VERDE}✅ Sincronização concluída! Foram varridos {total} deputados.{Cores.RESET}" + " " * 30 + "\n")
        print(f"\n{Cores.NEGRITO}{Cores.CIANO}=== RESUMO DA OPERAÇÃO ==={Cores.RESET}")
        print(f"  • Deputados atualizados com despesas: {Cores.VERDE}{sucesso}{Cores.RESET}")
        print(f"  • Total de despesas salvas:           {Cores.VERDE}{total_despesas_salvas}{Cores.RESET}")
        if erros > 0:
            print(f"  • Erros de conexão ou timeout:        {Cores.VERMELHO}{erros}{Cores.RESET}")
            
    except Exception as e:
        print(f"\n{Cores.VERMELHO}❌ Erro crítico ao processar lote: {e}{Cores.RESET}")
        
    input(f"\nPressione {Cores.NEGRITO}[Enter]{Cores.RESET} para voltar ao menu...")

def main():
    """Função principal que gerencia o fluxo de controle e menu principal da automação."""
    limpar_tela()
    print(f"{Cores.NEGRITO}{Cores.AZUL}")
    print("================================================================")
    print("🏛️   SISTEMA DE MONITORAMENTO PARLAMENTAR - DADOS ABERTOS   🏛️")
    print("================================================================")
    print(f"{Cores.RESET}")
    
    try:
        todos_deputados = CamaraAPI.obter_todos_deputados()
    except Exception as e:
        print(f"\n{Cores.VERMELHO}❌ Erro crítico ao iniciar aplicação: {e}{Cores.RESET}")
        print("Certifique-se de que está conectado à internet e que o portal da Câmara está online.")
        sys.exit(1)
        
    while True:
        limpar_tela()
        print(f"{Cores.NEGRITO}{Cores.AZUL}")
        print("================================================================")
        print("🏛️   SISTEMA DE MONITORAMENTO PARLAMENTAR - DADOS ABERTOS   🏛️")
        print("================================================================")
        print(f"{Cores.RESET}")
        print(f"Total de Parlamentares Ativos em Memória: {Cores.VERDE}{len(todos_deputados)}{Cores.RESET}")
        print("-" * 64)
        print(f" [{Cores.CIANO}1{Cores.RESET}] 📋 Listar Todos os Deputados Federais (Paginado)")
        print(f" [{Cores.CIANO}2{Cores.RESET}] 🔍 Buscar Deputado (por Nome, Partido ou UF)")
        print(f" [{Cores.CIANO}3{Cores.RESET}] 💸 Consultar Despesas por ID do Deputado")
        print(f" [{Cores.CIANO}4{Cores.RESET}] 🗃️ Visualizar Despesas Salvas no Banco de Dados (SQLite)")
        print(f" [{Cores.CIANO}5{Cores.RESET}] 📈 Análise Geral de Despesas (Ranking e Estatísticas)")
        print(f" [{Cores.CIANO}6{Cores.RESET}] 📥 Sincronização em Massa (Salvar TODOS os deputados, últimos 6 meses)")
        print(f" [{Cores.CIANO}7{Cores.RESET}] 🌐 Iniciar Dashboard Web Interativo (Visão Gráfica)")
        print(f" [{Cores.CIANO}0{Cores.RESET}] 🚪 Sair do Sistema")
        print("-" * 64)
        
        opcao = input("\nEscolha uma opção (0-7): ").strip()
        
        if opcao == '1':
            listar_deputados_paginado(todos_deputados)
        elif opcao == '2':
            buscar_deputado_por_termo(todos_deputados)
        elif opcao == '3':
            limpar_tela()
            print(f"{Cores.NEGRITO}{Cores.BG_PRETO_BRILHANTE}   💸 CONSULTAR DESPESAS DIRETAS   {Cores.RESET}")
            print("-" * 60)
            dep_id = input("\nDigite o ID do deputado: ").strip()
            
            deputado_encontrado = None
            for dep in todos_deputados:
                if str(dep['id']) == dep_id:
                    deputado_encontrado = dep
                    break
                    
            if deputado_encontrado:
                processar_despesas_deputado(deputado_encontrado)
            else:
                print(f"\n{Cores.VERMELHO}❌ ID de deputado não encontrado na lista oficial.{Cores.RESET}")
                input(f"\nPressione {Cores.NEGRITO}[Enter]{Cores.RESET} para voltar ao menu...")
        elif opcao == '4':
            visualizar_dados_salvos()
        elif opcao == '5':
            limpar_tela()
            analise_despesas.exibir_analise()
            input(f"\nPressione {Cores.NEGRITO}[Enter]{Cores.RESET} para voltar ao menu...")
        elif opcao == '6':
            sincronizar_todos_deputados(todos_deputados)
        elif opcao == '7':
            limpar_tela()
            print(f"{Cores.NEGRITO}{Cores.BG_PRETO_BRILHANTE}   🌐 INICIANDO DASHBOARD WEB INTERATIVO   {Cores.RESET}")
            print("-" * 60)
            print(f"\n{Cores.VERDE}O servidor do Dashboard está sendo iniciado localmente!{Cores.RESET}")
            print(f"{Cores.CIANO}Para visualizar os gráficos, clique ou acesse no seu navegador o link:{Cores.RESET}")
            print(f"👉 {Cores.NEGRITO}{Cores.SUBLINHADO}http://127.0.0.1:8050{Cores.RESET}\n")
            print(f"{Cores.AMARELO}(Atenção: O terminal ficará rodando como servidor enquanto o painel estiver aberto.{Cores.RESET}")
            print(f"{Cores.AMARELO}Para fechar o Dashboard e voltar ao menu, pressione CTRL+C nesta janela){Cores.RESET}\n")
            try:
                import subprocess
                subprocess.run([sys.executable, "dashboard.py"])
            except KeyboardInterrupt:
                pass
            print(f"\n{Cores.AMARELO}Dashboard finalizado.{Cores.RESET}")
            input(f"\nPressione {Cores.NEGRITO}[Enter]{Cores.RESET} para voltar ao menu...")
        elif opcao == '0':
            print(f"\n{Cores.AMARELO}👋 Obrigado por utilizar o Sistema de Monitoramento Parlamentar!{Cores.RESET}\n")
            break
        else:
            print(f"\n{Cores.VERMELHO}❌ Opção inválida. Escolha uma opção de 0 a 7.{Cores.RESET}")
            time.sleep(1.5)

if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        print(f"\n\n{Cores.AMARELO}⚠️ Programa encerrado pelo usuário via atalho.{Cores.RESET}\n")
        sys.exit(0)
