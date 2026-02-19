import pandas as pd
import os
from tkinter import messagebox


def read_excel_base(file_path: str) -> pd.DataFrame:
    """
    Lê a base Excel e retorna o DataFrame SEM filtro.
    (Compatibilidade com o main que importa read_excel_base)
    """
    if not os.path.exists(file_path):
        messagebox.showerror("Erro", f"Arquivo não encontrado:\n{file_path}")
        return pd.DataFrame()

    try:
        df = pd.read_excel(file_path, dtype=str).fillna("")
        return df
    except Exception as e:
        messagebox.showerror("Erro", f"Falha ao ler a base Excel:\n{e}")
        return pd.DataFrame()


def load_excel_base(file_path: str, filiais_selecionadas: list):
    """
    Lê e filtra a base Excel de colaboradores conforme as filiais selecionadas.

    Parâmetros:
        file_path (str): Caminho do arquivo Excel base.
        filiais_selecionadas (list): Lista de filiais escolhidas pelo usuário.

    Retorna:
        pd.DataFrame: Dados filtrados e normalizados.
    """
    df = read_excel_base(file_path)

    if df.empty:
        return df

    # Normaliza nomes das colunas
    df.columns = df.columns.astype(str).str.strip().str.upper()

    # Se existir coluna FILIAL, filtra pelas filiais selecionadas
    if "FILIAL" in df.columns and filiais_selecionadas:
        filiais_norm = [str(f).strip() for f in filiais_selecionadas]
        df["FILIAL"] = df["FILIAL"].astype(str).str.strip()
        df = df[df["FILIAL"].isin(filiais_norm)].copy()

    return df
