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


def clean_digits_only(s: str) -> str:
    return re.sub(r"\D", "", str(s or ""))


def get_column(df, keyword_norm):
    for col in df.columns:
        if keyword_norm in normalize_text(col):
            return col
    return None


CPF_REGEX = re.compile(r"\b(\d{3}\.?\d{3}\.?\d{3}-?\d{2})\b")


def extract_possible_name(raw_text: str) -> str:
    m = re.search(
        r"(?:nome|funcion[aá]rio|colaborador|empregado)[:\s]+([A-ZÇÉÃÂÊÍÓÚ ]{5,})",
        raw_text,
        re.IGNORECASE,
    )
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
    Processa 'Espelhos de ponto' agrupando por CPF.

    - Gera PDFs individuais (Wehandle) como CPF_NOME.pdf
    - Ou um PDF consolidado (Suricatta)
    - Gera LOG com identificados e não identificados

    *** REGRA IMPORTANTE ***
    Somente serão considerados colaboradores cuja FILIAL esteja em `selected_filiais`.
    Páginas de outras filiais são ignoradas (contam como não identificadas e não entram no PDF final).
    """
    # === Base ===
    base_df = pd.read_excel(base_path, dtype=str).fillna("")

    col_filial = get_column(base_df, "filial")
    col_nome = get_column(base_df, "nome")
    col_cpf = get_column(base_df, "cpf")

    if not all([col_filial, col_nome, col_cpf]):
        raise ValueError("A base deve conter as colunas: filial, nome e CPF.")

    # --- FILTRO POR FILIAIS (regra solicitada) ---
    # Mantém na base apenas as filiais escolhidas no popup
    base_df = base_df[base_df[col_filial].isin(selected_filiais)].copy()

    # Índices auxiliares (apenas para as filiais selecionadas)
    base_df[col_cpf] = base_df[col_cpf].map(lambda x: clean_digits_only(x).zfill(11))
    base_df[col_nome] = base_df[col_nome].astype(str).str.strip()

    # Mapa CPF -> Nome (somente das filiais selecionadas)
    cpf_to_nome = {}
    for _, row in base_df.iterrows():
        cpf_to_nome[row[col_cpf]] = row[col_nome].strip().title()

    # Conjunto de CPFs permitidos (filiais selecionadas)
    cpfs_permitidos = set(cpf_to_nome.keys())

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
    identificados = []
    nao_identificados = []
    por_colaborador = defaultdict(list)  # chave "cpf_nome": [(pdf_file, page_idx)]

    # === Leitura dos PDFs ===
    for pdf_file in pdf_files:
        with fitz.open(pdf_file) as doc:
            for page_num, page in enumerate(doc, start=1):
                raw_text = page.get_text("text") or ""

                # 1) Tenta achar CPF explícito
                cpf_found = None
                cpf_match = CPF_REGEX.search(raw_text)
                if cpf_match:
                    cpf_found = clean_digits_only(cpf_match.group(1)).zfill(11)

                # *** REGRA DE FILIAL ***
                # Só aceita a página se:
                # - Achou CPF, e
                # - Este CPF está na base filtrada pelas filiais selecionadas
                if cpf_found and cpf_found in cpfs_permitidos:
                    nome_final = cpf_to_nome.get(cpf_found, "").strip().title()
                else:
                    cpf_found = None
                    nome_final = None

                if cpf_found and nome_final:
                    chave = f"{cpf_found}_{nome_final}"
                    # Guardamos referência ao PDF + índice da página
                    por_colaborador[chave].append((pdf_file, page_num - 1))
                    identificados.append(
                        (cpf_found, nome_final, "", "", str(page_num), os.path.basename(pdf_file))
                    )
                else:
                    # Página não corresponde a nenhum CPF de filial selecionada
                    nome_poss = extract_possible_name(raw_text)
                    nao_identificados.append((nome_poss, f"{page_num}", os.path.basename(pdf_file)))

                paginas_processadas += 1
                if progress_callback:
                    progress_callback((paginas_processadas / max(1, total_paginas)) * 100)

    total_gerados = 0

    # === Layouts ===
    if layout == "Wehandle":
        # Gera um PDF por colaborador
        for chave, items in por_colaborador.items():
            cpf, nome = chave.split("_", 1)
            out_path = os.path.join(pasta_saida, f"{cpf}_{nome}.pdf")
            out_doc = fitz.open()
            for src_pdf, page_idx in items:
                with fitz.open(src_pdf) as src_doc:
                    out_doc.insert_pdf(src_doc, from_page=page_idx, to_page=page_idx)
            out_doc.save(out_path, deflate=True)
            out_doc.close()
            total_gerados += 1

    elif layout == "Suricatta":
        # Gera um único PDF consolidado SOMENTE com as páginas dos CPFs das filiais selecionadas
        merged = fitz.open()
        count_pages = 0
        for items in por_colaborador.values():
            for src_pdf, page_idx in items:
                with fitz.open(src_pdf) as src_doc:
                    merged.insert_pdf(src_doc, from_page=page_idx, to_page=page_idx)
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
