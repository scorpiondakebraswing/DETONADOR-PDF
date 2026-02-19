# -*- coding: utf-8 -*-
import os
import pandas as pd
from datetime import datetime
import threading


def export_results(identificados, nao_identificados, pasta_log):
    """
    Gera o arquivo LOG_PROCESSAMENTO.xlsx contendo:
      - Aba 'Identificados': CPF, Nome, Filial, Função, Página, Arquivo
      - Aba 'Não Identificados': Nome no Comprovante, Página, Arquivo

    Compatível com registros do tipo dict ou DataFrame (ex: {'CPF':..., 'NOME':...})
    """
    try:
        os.makedirs(pasta_log, exist_ok=True)
        data_hoje = datetime.now().strftime("%d-%m-%Y")
        log_path = os.path.join(pasta_log, f"LOG_PROCESSAMENTO_{data_hoje}.xlsx")

        # 🔄 Normaliza dados de entrada para DataFrames
        def normalizar_dados(dados, colunas_padrao):
            if isinstance(dados, pd.DataFrame):
                return dados.reset_index(drop=True)
            if isinstance(dados, list):
                if dados and isinstance(dados[0], dict):
                    return pd.DataFrame(dados)
                elif dados and isinstance(dados[0], (list, tuple)):
                    return pd.DataFrame([list(item) + [""] * (len(colunas_padrao) - len(item))
                                         for item in dados], columns=colunas_padrao)
            return pd.DataFrame(columns=colunas_padrao)

        col_ident = ["CPF", "Nome Completo", "Filial", "Função", "Página", "Arquivo"]
        col_nao_ident = ["Nome no Comprovante", "Página", "Arquivo"]

        df_identificados = normalizar_dados(identificados, col_ident)
        df_nao_identificados = normalizar_dados(nao_identificados, col_nao_ident)

        # 🔒 Gravação em background para não travar a interface
        def salvar_log():
            try:
                with pd.ExcelWriter(log_path, engine="openpyxl", mode="w") as writer:
                    if not df_identificados.empty:
                        df_identificados.to_excel(writer, sheet_name="Identificados", index=False)
                    else:
                        pd.DataFrame(columns=col_ident).to_excel(writer, sheet_name="Identificados", index=False)

                    if not df_nao_identificados.empty:
                        df_nao_identificados.to_excel(writer, sheet_name="Não Identificados", index=False)
                    else:
                        pd.DataFrame(columns=col_nao_ident).to_excel(writer, sheet_name="Não Identificados", index=False)

                print(f"[OK] LOG_PROCESSAMENTO salvo em: {log_path}")
            except Exception as e:
                print(f"[ERRO] Falha ao salvar LOG_PROCESSAMENTO: {e}")

        threading.Thread(target=salvar_log, daemon=True).start()

    except Exception as e:
        print(f"[ERRO] Falha ao gerar LOG_PROCESSAMENTO.xlsx: {e}")
