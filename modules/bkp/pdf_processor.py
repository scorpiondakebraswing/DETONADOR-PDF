import os
import re
import fitz  # PyMuPDF
import pandas as pd
from datetime import datetime
from collections import defaultdict
from modules.file_exporter import export_results


def normalize_text(text):
    import unicodedata
    text = unicodedata.normalize("NFKD", text).encode("ASCII", "ignore").decode("utf-8")
    return re.sub(r"[\s\-_]+", "", text).lower()


def normalize_account(num):
    """Remove zeros à esquerda e caracteres não numéricos."""
    return re.sub(r"^0+|[^0-9]", "", str(num)).strip()


def get_column(df, keyword):
    for col in df.columns:
        if keyword in normalize_text(col):
            return col
    return None


def extract_possible_name(text):
    """Tenta identificar um nome provável dentro do texto do comprovante."""
    # Padrões comuns (Nome:, Cliente:, Titular:)
    padrao_nome = re.search(r"(?:nome|cliente|titular)[:\s]+([A-ZÇÉÃÂÊÍÓÚ\s]{5,})", text, re.IGNORECASE)
    if padrao_nome:
        nome = padrao_nome.group(1).strip().title()
        return nome

    # Fallback: tenta capturar uma linha com duas ou mais palavras com iniciais maiúsculas
    for linha in text.splitlines()[:6]:
        if re.search(r"\b[A-Z][a-z]+(?:\s+[A-Z][a-z]+){1,}\b", linha.strip()):
            return linha.strip().title()

    return "(não identificado)"


def _find_cut_lines_y(page):
    """Encontra posições Y das linhas 'Cortar aqui'."""
    words = page.get_text("words")
    if not words:
        return []
    words.sort(key=lambda w: (round(w[1], 1), w[0]))

    ys = []
    for i in range(len(words) - 1):
        w1 = words[i][4].strip().lower()
        w2 = words[i + 1][4].strip().lower()
        if w1 == "cortar" and w2 == "aqui":
            ys.append(words[i][1])
        if w1.endswith("cortar") and w2.startswith("aqui"):
            ys.append(words[i][1])

    ys_uniq = []
    for y in sorted(ys):
        if not ys_uniq or abs(y - ys_uniq[-1]) > 3:
            ys_uniq.append(y)
    return ys_uniq


def _split_page_into_blocks(page, margin=6.0):
    """Divide página em blocos visuais (Rect) usando as linhas 'Cortar aqui'."""
    cut_ys = _find_cut_lines_y(page)
    if not cut_ys:
        return [fitz.Rect(page.rect.x0, page.rect.y0, page.rect.x1, page.rect.y1)]

    blocks = []
    y_top = page.rect.y0
    for y in cut_ys:
        y_sep_top = max(page.rect.y0, y - margin)
        y_sep_bot = min(page.rect.y1, y + margin)
        blocks.append(fitz.Rect(page.rect.x0, y_top, page.rect.x1, y_sep_top))
        y_top = y_sep_bot
    if y_top < page.rect.y1:
        blocks.append(fitz.Rect(page.rect.x0, y_top, page.rect.x1, page.rect.y1))
    return [r for r in blocks if (r.y1 - r.y0) > 10]


def process_pdfs(pdf_files, base_path, selected_filiais, layout, pasta_saida_root, progress_callback=None):
    # === Leitura da base ===
    base_df = pd.read_excel(base_path, dtype=str).fillna("")
    cols = {normalize_text(c): c for c in base_df.columns}

    col_filial = get_column(base_df, "filial")
    col_nome = get_column(base_df, "nome")
    col_agencia = get_column(base_df, "agencia")
    col_conta = get_column(base_df, "conta")
    col_cpf = get_column(base_df, "cpf")

    if not all([col_filial, col_nome, col_agencia, col_conta]):
        raise ValueError("A base deve conter as colunas: filial, nome, agência e conta.")

    base_df = base_df[base_df[col_filial].isin(selected_filiais)]

    # === Criação das pastas ===
    data_exec = datetime.now().strftime("%d-%m-%Y")
    pasta_saida = os.path.join(pasta_saida_root, f"Comprovantes Itaú Separados {data_exec}")
    pasta_log = os.path.join(pasta_saida, "LOG")
    os.makedirs(pasta_saida, exist_ok=True)
    os.makedirs(pasta_log, exist_ok=True)

    identificados, nao_identificados = [], []
    comprovantes_por_colaborador = defaultdict(list)
    total_paginas = 0
    for f in pdf_files:
        with fitz.open(f) as doc_tmp:
            for page in doc_tmp:
                total_paginas += max(1, len(_split_page_into_blocks(page)))
    paginas_processadas = 0

    # === Renderização aprimorada ===
    zoom = 2.0  # fator de ampliação ≈ 150 DPI
    matrix = fitz.Matrix(zoom, zoom)

    # === Leitura e identificação ===
    for pdf_file in pdf_files:
        with fitz.open(pdf_file) as doc:
            for page_num, page in enumerate(doc, start=1):
                blocks = _split_page_into_blocks(page)
                for i, rect in enumerate(blocks, start=1):
                    bloco_txt = page.get_text("text", clip=rect) or ""
                    text_norm = normalize_text(bloco_txt)

                    match_found = False
                    for _, row in base_df.iterrows():
                        ag = normalize_account(row[col_agencia])
                        ct = normalize_account(row[col_conta])
                        if not ag or not ct:
                            continue
                        if ag in text_norm and ct in text_norm:
                            nome = str(row[col_nome]).strip().title()
                            cpf = str(row[col_cpf]).zfill(11) if col_cpf else "N/A"
                            chave = f"{cpf}_{nome}"

                            # Renderiza o bloco em alta qualidade
                            pix = page.get_pixmap(matrix=matrix, clip=rect, alpha=False, colorspace=fitz.csRGB)
                            comprovantes_por_colaborador[chave].append(pix)

                            identificados.append((cpf, nome))
                            match_found = True
                            break

                    if not match_found:
                        nome_possivel = extract_possible_name(bloco_txt)
                        nao_identificados.append((nome_possivel, f"{page_num}-{i}", os.path.basename(pdf_file)))

                    paginas_processadas += 1
                    if progress_callback:
                        progress_callback((paginas_processadas / total_paginas) * 100)



    total_gerados = 0

    # === Layout Wehandle ===
    if layout == "Wehandle":
        for chave, pixmaps in comprovantes_por_colaborador.items():
            cpf, nome = chave.split("_", 1)
            out_path = os.path.join(pasta_saida, f"{cpf}_{nome}.pdf")
            out_doc = fitz.open()
            for pix in pixmaps:
                page_out = out_doc.new_page(width=pix.width, height=pix.height)
                page_out.insert_image(page_out.rect, pixmap=pix)
            out_doc.save(out_path, deflate=True)
            out_doc.close()
            total_gerados += 1

    # === Layout Suricatta ===
    elif layout == "Suricatta":
        merged = fitz.open()
        for pixmaps in comprovantes_por_colaborador.values():
            for pix in pixmaps:
                page_out = merged.new_page(width=pix.width, height=pix.height)
                page_out.insert_image(page_out.rect, pixmap=pix)
        merged.save(os.path.join(pasta_saida, f"Comprovantes Consolidados {data_exec}.pdf"), deflate=True)
        merged.close()
        total_gerados = sum(len(p) for p in comprovantes_por_colaborador.values())

    # Atualiza a barra de progresso antes de salvar o log
    if progress_callback:
        progress_callback(100)

    # Só depois grava o log no disco
    export_results(identificados, nao_identificados, pasta_log)

    return total_gerados



