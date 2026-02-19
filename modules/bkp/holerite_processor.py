# -*- coding: utf-8 -*-
import os
import re
import fitz  # PyMuPDF
import pandas as pd
from datetime import datetime
from typing import Callable, List
from modules.file_exporter import export_results


def normalizar_cpf(texto: str) -> str:
    """Extrai e normaliza CPF, mesmo com formatação quebrada."""
    padrao = r"(\d{3})[\s\.\-]*(\d{3})[\s\.\-]*(\d{3})[\s\.\-]*(\d{2})"
    match = re.search(padrao, texto)
    if match:
        cpf = "".join(match.groups())
        return cpf if len(cpf) == 11 else ""
    return ""


def extrair_nome(texto: str) -> str:
    """Extrai o nome do colaborador, normalmente antes do CPF."""
    linhas = texto.splitlines()
    for i, linha in enumerate(linhas):
        if re.search(r"\b\d{11}\b", linha.replace(".", "").replace("-", "").replace(" ", "")):
            if i > 0:
                nome = linhas[i - 1].strip()
                if len(nome.split()) >= 2:
                    return nome.title()
    for linha in linhas:
        if len(linha.split()) >= 2 and not any(x.isdigit() for x in linha):
            return linha.title().strip()
    return ""


def process_holerites(pdf_files: List[str],
                      base_path: str,
                      filiais_selecionadas: List[str],
                      layout: str,
                      destino_base: str,
                      progress_callback: Callable = None) -> int:
    """
    Processa Holerites (layout Wehandle e Suricatta).
    Estrutura final:
    Holerites Separados DD-MM-AAAA/
    ├── Holerites Consolidados DD-MM-AAAA.pdf
    └── LOG/
        └── LOG_PROCESSAMENTO_DD-MM-AAAA.xlsx
    """

    try:
        df_base = pd.read_excel(base_path)
        # Normaliza os nomes das colunas: remove espaços, acentos e padroniza para maiúsculas
        df_base.columns = (
            df_base.columns.str.strip()
            .str.upper()
            .str.replace("É", "E")
            .str.replace("Ê", "E")
            .str.replace("Á", "A")
            .str.replace("Â", "A")
            .str.replace("Í", "I")
            .str.replace("Ó", "O")
            .str.replace("Ú", "U")
        )

        # Mapeia nomes conhecidos
        col_map = {}
        for col in df_base.columns:
            if "CPF" in col:
                col_map[col] = "CPF"
            elif "NOME" in col:
                col_map[col] = "NOME COMPLETO"

        df_base = df_base.rename(columns=col_map)
    except Exception as e:
        print(f"[ERRO] Falha ao ler base: {e}")
        return 0

    if not {"CPF", "NOME COMPLETO"}.issubset(df_base.columns):
        print(f"[ERRO] A base precisa conter as colunas 'CPF' e 'NOME COMPLETO'. Colunas encontradas: {list(df_base.columns)}")
        return 0

    df_base["CPF"] = df_base["CPF"].astype(str).str.replace(r"\D", "", regex=True).str.zfill(11)
    df_base["NOME COMPLETO"] = df_base["NOME COMPLETO"].astype(str).str.strip()

    data_hoje = datetime.now().strftime("%d-%m-%Y")
    pasta_saida = os.path.join(destino_base, f"Holerites Separados {data_hoje}")
    pasta_log = os.path.join(pasta_saida, "LOG")
    os.makedirs(pasta_saida, exist_ok=True)
    os.makedirs(pasta_log, exist_ok=True)

    identificados, nao_identificados = [], []
    total_processados = 0

    for arquivo in pdf_files:
        try:
            doc = fitz.open(arquivo)
            total_paginas = len(doc)
            print(f"[INFO] Processando {os.path.basename(arquivo)} ({total_paginas} páginas)")

            consolidado = fitz.open() if layout.lower() == "suricatta" else None

            for i, page in enumerate(doc):
                if progress_callback:
                    progress_callback((i + 1) / total_paginas * 100)

                texto = page.get_text("text")
                cpf = normalizar_cpf(texto)
                nome = extrair_nome(texto)

                if not cpf:
                    nao_identificados.append(["Sem CPF detectado", i + 1, os.path.basename(arquivo)])
                    continue

                base_match = df_base[df_base["CPF"] == cpf]
                if base_match.empty:
                    nao_identificados.append([f"CPF {cpf}", i + 1, os.path.basename(arquivo)])
                    continue

                nome_base = base_match.iloc[0]["NOME COMPLETO"].title()

                # --- salva PDF individual (Wehandle)
                if layout.lower() == "wehandle":
                    out_path = os.path.join(pasta_saida, f"{cpf}_{nome_base}.pdf")
                    out_pdf = fitz.open()
                    out_pdf.insert_pdf(doc, from_page=i, to_page=i)
                    out_pdf.save(out_path)
                    out_pdf.close()

                # --- adiciona ao consolidado (Suricatta)
                elif layout.lower() == "suricatta":
                    consolidado.insert_pdf(doc, from_page=i, to_page=i)

                identificados.append([cpf, nome_base, "", "", i + 1, os.path.basename(arquivo)])
                total_processados += 1

            if layout.lower() == "suricatta" and consolidado.page_count > 0:
                consolidado_final = os.path.join(pasta_saida, f"Holerites Consolidados {data_hoje}.pdf")
                consolidado.save(consolidado_final)
                consolidado.close()

            doc.close()

        except Exception as e:
            print(f"[ERRO] Falha ao processar {arquivo}: {e}")

    # ordena por nome
    identificados.sort(key=lambda x: x[1])

    # gera log
    export_results(identificados, nao_identificados, pasta_log)

    print(f"[OK] {total_processados} holerite(s) processado(s).")
    return total_processados
