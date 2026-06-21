import sqlite3
import os
import sys

# Cores do terminal (baseado no main.py para manter a consistência visual)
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
    BG_AZUL = '\033[44m'
    BG_PRETO_BRILHANTE = '\033[100m'

def formatar_moeda(valor):
    try:
        return f"R$ {valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    except (ValueError, TypeError):
        return "R$ 0,00"

# Tenta importar as bibliotecas de Machine Learning
try:
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.cluster import KMeans
except ImportError:
    print(f"{Cores.VERMELHO}Aviso: A biblioteca 'scikit-learn' não está instalada.{Cores.RESET}")
    print(f"Para executar este script e realizar a mineração de texto, instale-a rodando:\n")
    print(f"    {Cores.NEGRITO}pip install scikit-learn{Cores.RESET}\n")
    sys.exit(1)

def main():
    print(f"{Cores.NEGRITO}{Cores.BG_PRETO_BRILHANTE}   🧠 MACHINE LEARNING: CLUSTERING DE DESPESAS   {Cores.RESET}\n")
    
    db_path = "camara_dados.db"
    base_dir = os.path.dirname(os.path.abspath(__file__))
    caminho_completo = os.path.join(base_dir, db_path)
    
    if not os.path.exists(caminho_completo):
        print(f"{Cores.VERMELHO}❌ Banco de dados '{db_path}' não encontrado.{Cores.RESET}")
        print("Execute o 'main.py', faça a busca de um deputado e salve as despesas no banco de dados primeiro.")
        return

    try:
        # Conecta ao banco de dados gerado pelo main.py
        conn = sqlite3.connect(caminho_completo)
        cursor = conn.cursor()
        
        # Agrupa as despesas por fornecedor e soma os valores
        cursor.execute("""
            SELECT fornecedor, SUM(valor_liquido), COUNT(*) 
            FROM despesas 
            WHERE fornecedor IS NOT NULL AND fornecedor != ''
            GROUP BY fornecedor
        """)
        dados = cursor.fetchall()
        conn.close()
    except Exception as e:
        print(f"{Cores.VERMELHO}❌ Erro ao ler banco de dados: {e}{Cores.RESET}")
        return

    if not dados:
        print(f"{Cores.AMARELO}⚠️ Nenhum fornecedor encontrado no banco de dados. Salve despesas primeiro.{Cores.RESET}")
        return

    fornecedores = [row[0] for row in dados]
    valores = [row[1] for row in dados]
    quantidades = [row[2] for row in dados]

    print(f"📥 Foram carregados {Cores.VERDE}{len(fornecedores)}{Cores.RESET} fornecedores únicos do banco de dados.")
    
    if len(fornecedores) < 2:
        print(f"{Cores.AMARELO}⚠️ São necessários pelo menos 2 fornecedores para criar grupos (clusters).{Cores.RESET}")
        return

    print(f"⏳ Minerando texto e agrupando por similaridade semântica (K-Means)...\n")

    # 1. Mineração de Texto (Extração de Características com TF-IDF)
    # Ignora termos genéricos em nomes de empresas brasileiras para focar na essência do nome
    stop_words_pt = ['sa', 'ltda', 'me', 'epp', 'cia', 'comercio', 'servicos', 'de', 'do', 'da', 'e', 'em', 's']
    vectorizer = TfidfVectorizer(stop_words=stop_words_pt, lowercase=True)
    
    try:
        X = vectorizer.fit_transform(fornecedores)
    except ValueError:
        print(f"{Cores.VERMELHO}❌ Erro ao extrair características do texto.{Cores.RESET}")
        return

    # 2. Clusterização (Algoritmo K-Means)
    # Define o número de clusters dinamicamente com base na quantidade de fornecedores
    num_clusters = max(2, min(8, len(fornecedores) // 3)) 
    kmeans = KMeans(n_clusters=num_clusters, random_state=42, n_init=10)
    kmeans.fit(X)

    # 3. Organizando e Vinculando os Resultados
    clusters = {}
    for i, label in enumerate(kmeans.labels_):
        if label not in clusters:
            clusters[label] = []
        clusters[label].append({
            'fornecedor': fornecedores[i],
            'valor_total': valores[i],
            'qtd': quantidades[i]
        })

    print(f"{Cores.NEGRITO}{Cores.AZUL}=== 📊 RESULTADOS DO AGRUPAMENTO (CLUSTERING) ==={Cores.RESET}")
    print(f"Os dados foram divididos em {Cores.CIANO}{num_clusters}{Cores.RESET} grupos de despesas/empresas semelhantes.\n")

    # 4. Exibição dos Clusters
    for label, items in sorted(clusters.items()):
        total_grupo = sum(item['valor_total'] for item in items)
        qtd_total_grupo = sum(item['qtd'] for item in items)
        
        print(f"{Cores.NEGRITO}{Cores.AMARELO}▶ GRUPO {label + 1}{Cores.RESET} - {len(items)} fornecedores similares")
        print(f"  {Cores.CINZA}Valor acumulado do grupo:{Cores.RESET} {Cores.VERDE}{formatar_moeda(total_grupo)}{Cores.RESET} ({qtd_total_grupo} transações)")
        
        # Ordena as empresas do grupo pelo valor gasto
        items_ordenados = sorted(items, key=lambda x: x['valor_total'], reverse=True)
        
        # Exibe as principais empresas do cluster
        for item in items_ordenados[:5]:
            nome = item['fornecedor']
            if len(nome) > 40:
                nome = nome[:37] + "..."
            val = formatar_moeda(item['valor_total'])
            print(f"  ├─ {nome:<40} | {val:>15} ({item['qtd']}x)")
            
        if len(items) > 5:
            print(f"  └─ {Cores.CINZA}... e mais {len(items) - 5} fornecedor(es).{Cores.RESET}")
        else:
            print(f"  └─ {Cores.CINZA}Fim do grupo.{Cores.RESET}")
        print()

if __name__ == '__main__':
    # Configuração de codificação para evitar erros no console do Windows
    if sys.platform.startswith('win'):
        try:
            sys.stdout.reconfigure(encoding='utf-8')
            sys.stderr.reconfigure(encoding='utf-8')
        except AttributeError:
            pass
            
    main()
