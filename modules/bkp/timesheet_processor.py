
import os
import re
import fitz  # PyMuPDF
import pandas as pd
from datetime import datetime
from collections import defaultdict

# === Importa export_results respeitando sua ESTRUTURA ATUAL (file_exporter.py dentro de modules/) ===
try:
    from modules import file_exporter as _fe  # PRIORITÁRIO: sua estrutura mostrada no print
    export_results = _fe.export_results
except Exception:
    try:
        import file_exporter as _fe  # alternativa: se estiver ao lado do main_v2.py
        export_results = _fe.export_results
    except Exception as e:
        raise ImportError(
            "Não encontrei 'file_exporter.py'. Mantenha-o em 'modules/' (recomendado) "
            "ou ao lado do 'main_v2.py'."
        ) from e

# --------------------------
# Helpers
# --------------------------
def normalize_text(text: str) -> str:
    import unicodedata
    if text is None:
        return ""
    text = unicodedata.normalize("NFKD", str(text)).encode("ASCII", "ignore").decode("utf-8")
    return re.sub(r"[\s\-_]+", "", text).lower()

def normalize_name(text: str) -> str:
    import unicodedata
    if text is None:
        return ""
    text = unicodedata.normalize("NFKD", str(text)).encode("ASCII", "ignore").decode("utf-8")
    text = re.sub(r"[^a-zA-Z0-9\s]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text.lower()

def clean_digits_only(s: str) -> str:
    return re.sub(r"\D", "", str(s or ""))

def get_column(df, keyword_norm):
    for col in df.columns:
        if keyword_norm in normalize_text(col):
            return col
    return None

CPF_REGEX = re.compile(r"\b(\d{3}\.?\d{3}\.?\d{3}-?\d{2})\b")

def extract_possible_name(raw_text: str) -> str:
    m = re.search(r"(?:nome|funcion[aá]rio|colaborador|empregado)[:\s]+([A-ZÇÉÃÂÊÍÓÚ ]{5,})",
                  raw_text, re.IGNORECASE)
    if m:
        return m.group(1).strip().title()
    for linha in raw_text.splitlines()[:8]:
        if re.search(r"\b[A-Z][a-z]+(?:\s+[A-Z][a-z]+){1,}\b", linha.strip()):
            return linha.strip().title()
    return "(não identificado)"

# --------------------------
# Core
# --------------------------
def process_timesheets(pdf_files, base_path, selected_filiais, layout, pasta_saida_root, progress_callback=None):
    """
    Processa 'Espelhos de ponto' agrupando por CPF (ou Nome como fallback).
    - Gera PDFs individuais (Wehandle) como CPF_NOME.pdf
    - Ou um PDF consolidado (Suricatta)
    - Gera LOG com identificados e não identificados
    """
    # === Base ===
    base_df = pd.read_excel(base_path, dtype=str).fillna("")
    col_filial = get_column(base_df, "filial")
    col_nome   = get_column(base_df, "nome")
    col_cpf    = get_column(base_df, "cpf")

    if not all([col_filial, col_nome, col_cpf]):
        raise ValueError("A base deve conter as colunas: filial, nome e CPF.")

    # Filtra pelas filiais
    base_df = base_df[base_df[col_filial].isin(selected_filiais)].copy()

    # Índices auxiliares
    base_df[col_cpf] = base_df[col_cpf].map(lambda x: clean_digits_only(x).zfill(11))
    base_df[col_nome] = base_df[col_nome].astype(str).str.strip()
    nome_index = {normalize_name(n): (r[col_cpf], r[col_nome].strip().title())
                  for _, r in base_df.iterrows() for n in [r[col_nome]]}

    # === Pastas ===
    data_exec = datetime.now().strftime("%d-%m-%Y")
    pasta_saida = os.path.join(pasta_saida_root, f"Espelhos de Ponto Separados {data_exec}")
    pasta_log = os.path.join(pasta_saida, "LOG")
    os.makedirs(pasta_saida, exist_ok=True)
    os.makedirs(pasta_log, exist_ok=True)

    # === Contagem de páginas para barra de progresso ===
    total_paginas = 0
    for f in pdf_files:
        try:
            with fitz.open(f) as doc_tmp:
                total_paginas += len(doc_tmp)
        except Exception:
            pass
    paginas_processadas = 0

    # Render config
    zoom = 2.0
    matrix = fitz.Matrix(zoom, zoom)

    # Saídas
    identificados, nao_identificados = [], []
    por_colaborador = defaultdict(list)  # chave "cpf_nome": [pixmaps...]

    # === Leitura dos PDFs ===
    for pdf_file in pdf_files:
        with fitz.open(pdf_file) as doc:
            for page_num, page in enumerate(doc, start=1):
                raw_text = page.get_text("text") or ""
                cpf_found = None

                # 1) Tenta achar CPF explícito
                cpf_match = CPF_REGEX.search(raw_text)
                if cpf_match:
                    cpf_found = clean_digits_only(cpf_match.group(1)).zfill(11)

                nome_final = None
                if cpf_found:
                    row = base_df.loc[base_df[col_cpf] == cpf_found]
                    if not row.empty:
                        nome_final = row.iloc[0][col_nome].strip().title()
                # 2) Se não achou pelo CPF, tenta pelo Nome (heurística por tokens)
                if not nome_final:
                    text_norm_tokens = set([t for t in normalize_name(raw_text).split() if len(t) >= 3])
                    melhor = (0, None, None)  # (score, cpf, nome)
                    for nome_norm, (cpf_idx, nome_idx) in nome_index.items():
                        tokens = set([t for t in nome_norm.split() if len(t) >= 3])
                        score = len(tokens & text_norm_tokens)
                        if score > melhor[0] and score >= 2:
                            melhor = (score, cpf_idx, nome_idx)
                    if melhor[1]:
                        cpf_found, nome_final = melhor[1], melhor[2]

                if cpf_found and nome_final:
                    chave = f"{cpf_found}_{nome_final}"
                    pix = page.get_pixmap(matrix=matrix, alpha=False, colorspace=fitz.csRGB)
                    por_colaborador[chave].append(pix)
                    identificados.append((cpf_found, nome_final, "", "", str(page_num), os.path.basename(pdf_file)))
                else:
                    nome_poss = extract_possible_name(raw_text)
                    nao_identificados.append((nome_poss, f"{page_num}", os.path.basename(pdf_file)))

                paginas_processadas += 1
                if progress_callback:
                    progress_callback((paginas_processadas / max(1, total_paginas)) * 100)

    total_gerados = 0

    # === Layouts ===
    if layout == "Wehandle":
        for chave, pixmaps in por_colaborador.items():
            cpf, nome = chave.split("_", 1)
            out_path = os.path.join(pasta_saida, f"{cpf}_{nome}.pdf")
            out_doc = fitz.open()
            for pix in pixmaps:
                page_out = out_doc.new_page(width=pix.width, height=pix.height)
                page_out.insert_image(page_out.rect, pixmap=pix)
            out_doc.save(out_path, deflate=True)
            out_doc.close()
            total_gerados += 1

    elif layout == "Suricatta":
        merged = fitz.open()
        count_pages = 0
        for pixmaps in por_colaborador.values():
            for pix in pixmaps:
                page_out = merged.new_page(width=pix.width, height=pix.height)
                page_out.insert_image(page_out.rect, pixmap=pix)
                count_pages += 1
        merged.save(os.path.join(pasta_saida, f"Espelhos Consolidados {data_exec}.pdf"), deflate=True)
        merged.close()
        total_gerados = count_pages

    # Atualiza a barra de progresso antes de salvar o log
    if progress_callback:
        progress_callback(100)

    # Grava o log depois da atualização da barra
    export_results(identificados, nao_identificados, pasta_log)

    return total_gerados



