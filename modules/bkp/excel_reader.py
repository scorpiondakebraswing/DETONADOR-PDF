import pandas as pd
import os
from tkinter import messagebox


def load_excel_base(file_path: str, filiais_selecionadas: list):
    """
    Lê e filtra a base Excel de colaboradores conforme as filiais selecionadas.

    Parâmetros:
        file_path (str): Caminho do arquivo Excel base.
        filiais_selecionadas (list): Lista de filiais escolhidas pelo usuário.

    Retorna:
        pd.DataFrame: Dados filtrados e normalizados.
    """

    if not os.path.exists(file_path):
        messagebox.showerror("Erro", f"Arquivo não encontrado:\n{file_path}")
        return pd.DataFrame()

    try:
        df = pd.read_excel(file_path)
    except Exception as e:
        messagebox.showerror("Erro ao ler Excel", f"Não foi possível ler o arquivo:\n{e}")
        return pd.DataFrame()

    # Normaliza nomes de colunas
    df.columns = df.columns.str.strip().str.upper()

    # Mapeamento de possíveis variações de colunas
    col_map = {
        "AGENCIA": ["AGENCIA", "AGÊNCIAS", "AGÊNCIAS", "AGÊNCIAS", "AGENC", "AG"],
        "CONTA": ["CONTA", "CONTAS", "CT", "C/C"],
        "FILIAL": ["FILIAL", "EMPRESA", "UNIDADE"],
        "CPF": ["CPF", "C.P.F.", "CPF FUNCIONÁRIO"],
        "NOME COMPLETO": ["NOME COMPLETO", "NOME", "NOME FUNCIONÁRIO"],
    }

    # Verifica e renomeia colunas com base nas possíveis variações
    for target_col, aliases in col_map.items():
        for alias in aliases:
            if alias in df.columns:
                df.rename(columns={alias: target_col}, inplace=True)
                break

    # Verifica se colunas essenciais estão presentes
    required = ["FILIAL", "AGENCIA", "CONTA", "CPF", "NOME COMPLETO"]
    missing = [col for col in required if col not in df.columns]
    if missing:
        messagebox.showerror(
            "Erro",
            f"O arquivo base está faltando as seguintes colunas obrigatórias:\n{', '.join(missing)}",
        )
        return pd.DataFrame()

    # Limpeza e normalização
    df["AGENCIA"] = df["AGENCIA"].astype(str).str.replace("-", "").str.strip()
    df["CONTA"] = df["CONTA"].astype(str).str.replace("-", "").str.strip()
    df["CPF"] = df["CPF"].astype(str).str.replace(r"\D", "", regex=True).str.zfill(11)
    df["NOME COMPLETO"] = df["NOME COMPLETO"].astype(str).str.strip()

    # Filtra pelas filiais selecionadas
    if filiais_selecionadas:
        df = df[df["FILIAL"].isin(filiais_selecionadas)]

    # Remove linhas duplicadas
    df.drop_duplicates(subset=["AGENCIA", "CONTA"], inplace=True)

    # Remove linhas com dados incompletos
    df.dropna(subset=["AGENCIA", "CONTA", "CPF", "NOME COMPLETO"], inplace=True)

    return df.reset_index(drop=True)


def read_excel_filiais(file_path):
    """
    Lê o arquivo Excel e retorna a lista única de filiais encontradas.
    Compatível com o padrão de colunas e validações do load_excel_base().
    """
    try:
        df = pd.read_excel(file_path)
        df.columns = df.columns.str.strip().str.upper()

        # Tenta localizar a coluna de filiais com base nas variações conhecidas
        possiveis_nomes = ["FILIAL", "EMPRESA", "UNIDADE"]
        col_filial = next((col for col in df.columns if col in possiveis_nomes), None)

        if not col_filial:
            messagebox.showerror("Erro", "A planilha base não possui coluna de Filial.")
            return []

        filiais = sorted(df[col_filial].dropna().unique().tolist())
        return filiais

    except Exception as e:
        messagebox.showerror("Erro", f"Falha ao ler as filiais da base:\n{e}")
        return []
