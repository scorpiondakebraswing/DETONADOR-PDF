import os
import re
import subprocess
from collections import defaultdict
from datetime import datetime

import fitz  # PyMuPDF
import pandas as pd

from modules.file_exporter import export_results


# ============================================================
# Utilitários
# ============================================================

def normalize_text(text: str) -> str:
    """Remove acentos, espaços, hífens etc. e deixa minúsculo."""
    import unicodedata

    text = unicodedata.normalize("NFKD", text).encode("ASCII", "ignore").decode("utf-8")
    return re.sub(r"[\s\-_]+", "", text).lower()


def normalize_account(num: str) -> str:
    """Remove zeros à esquerda e caracteres não numéricos."""
    return re.sub(r"^0+|[^0-9]", "", str(num))


def normalize_money(value) -> str:
    """Converte '1.234,56' em '123456' (apenas dígitos)."""
    if value is None:
        return ""
    s = str(value)
    s = s.replace(".", "").replace(",", "")
    s = re.sub(r"[^0-9]", "", s)
    return s


def get_column(df: pd.DataFrame, name_pattern: str):
    """Localiza coluna cujo nome se pareça com name_pattern."""
    target = re.sub(r"[^a-z0-9]", "", name_pattern.strip().lower())
    for col in df.columns:
        col_norm = re.sub(r"[^a-z0-9]", "", str(col).strip().lower())
        if target in col_norm or col_norm in target:
            return col
    return None


def resolve_col(df: pd.DataFrame, primary: str, *alts, required=True) -> str | None:
    """
    Tenta encontrar uma coluna com nome exato (primary ou alts) ou aproximado.
    Lança erro se não encontrar e 'required' for True.
    """
    # 1) nome exato (case-insensitive)
    cols_lower = {c.lower(): c for c in df.columns}
    for key in (primary, *alts):
        if key.lower() in cols_lower:
            return cols_lower[key.lower()]

    # 2) nome aproximado
    cand = get_column(df, primary)
    if cand:
        return cand
    for alt in alts:
        cand = get_column(df, alt)
        if cand:
            return cand

    if required:
        raise ValueError(f"A base Excel não contém a coluna obrigatória (ou equivalente) de '{primary}'.")
    return None


def extract_possible_name(text_block: str) -> str:
    """Heurística simples para extrair um nome (log de não identificados)."""
    lines = [l.strip() for l in text_block.splitlines() if l.strip()]
    if not lines:
        return ""
    for ln in lines[:8]:
        ln_clean = re.sub(r"[^A-Za-zÁ-Úá-úçÇ ]", "", ln).strip()
        parts = ln_clean.split()
        if len(parts) >= 2:
            return " ".join(parts)
    return ""


def _find_cut_lines_y(page):
    """Detecta posições Y das linhas 'Cortar aqui' (se existirem)."""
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
    """Divide a página em blocos visuais usando as linhas 'Cortar aqui'."""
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


# ============================================================
# Processamento de Comprovantes Itaú
# ============================================================

def process_pdfs(pdf_files, base_path, selected_filiais, layout, pasta_saida_root, progress_callback=None):
    """
    Processa comprovantes Itaú a partir da(s) base(s) Excel informada(s).

    - Aceita MAIS DE UMA base (string com caminhos separados por ';' ou lista).
    - Filtra pelas filiais selecionadas.
    - Separa os comprovantes em pastas por TIPO (FOLHA, FERIAS, RESCISAO etc.)
      usando a coluna de tipo da base (TIPODECALCULO / similar).
    - Correspondência ESTRITA:
      • Só aceita se AGÊNCIA + CONTA + VALOR LÍQUIDO baterem com alguma linha.
      • Se não bater, o bloco vai para "não identificado" (LOG) e não gera PDF.
    - Ao final, gera um TXT com resumo de colaboradores sem comprovante
      (por tipo) e abre automaticamente no Bloco de Notas (se houver faltantes).
    """

    # 1) Ler uma ou mais bases Excel
    if isinstance(base_path, str):
        base_paths = [p.strip() for p in base_path.split(";") if p.strip()]
    elif isinstance(base_path, (list, tuple)):
        base_paths = list(base_path)
    else:
        base_paths = [str(base_path)]

    bases = []
    for bp in base_paths:
        try:
            df_tmp = pd.read_excel(bp, dtype=str).fillna("")
            bases.append(df_tmp)
        except Exception as e:
            print(f"[AVISO] Não foi possível ler a base '{bp}': {e}")

    if not bases:
        raise ValueError("Nenhuma base Excel válida foi informada.")

    base_df = pd.concat(bases, ignore_index=True)

    # 2) Resolver colunas (suportando variações de nome)
    col_filial = resolve_col(base_df, "FILIAL")
    col_nome = resolve_col(base_df, "NOME", "NOME COLABORADOR")
    col_agencia = resolve_col(base_df, "AGENCIA", "AGÊNCIA")
    col_conta = resolve_col(base_df, "CONTA", "CONTA CORRENTE")
    col_cpf = resolve_col(base_df, "CPF")
    col_tipo_pag = resolve_col(
        base_df,
        "TIPODECALCULO",
        "TIPO DE CALCULO",
        "TIPO DE CÁLCULO",
        "TIPO DE PAGAMENTO",
        "TIPODEPAGAMENTO",
    )
    col_valor_liq = resolve_col(
        base_df,
        "R$ Líquido Total",
        "R$ LIQUIDO TOTAL",
        "VALOR LIQUIDO",
        "VALOR LÍQUIDO",
        "LIQUIDO",
    )

    # 3) Filtrar pelas filiais selecionadas
    base_df = base_df[base_df[col_filial].isin(selected_filiais)].copy()

    # 4) Normalizações
    base_df[col_cpf] = (
        base_df[col_cpf].astype(str)
        .str.replace(r"\D", "", regex=True)
        .str.zfill(11)
    )
    base_df[col_nome] = base_df[col_nome].astype(str).str.strip()

    base_df["AG_N"] = base_df[col_agencia].map(normalize_account)
    base_df["CT_N"] = base_df[col_conta].map(normalize_account)
    base_df["VALOR_N"] = base_df[col_valor_liq].apply(normalize_money)

    # 5) Pastas de saída
    data_exec = datetime.now().strftime("%d-%m-%Y")
    pasta_saida = os.path.join(pasta_saida_root, f"Comprovantes Itaú Separados {data_exec}")
    pasta_log = os.path.join(pasta_saida, "LOG")
    os.makedirs(pasta_saida, exist_ok=True)
    os.makedirs(pasta_log, exist_ok=True)

    identificados = []
    nao_identificados = []
    comprovantes_por_colaborador = defaultdict(list)

    # 6) Contagem de blocos para barra de progresso
    total_blocos = 0
    for f in pdf_files:
        with fitz.open(f) as doc_tmp:
            for page in doc_tmp:
                total_blocos += max(1, len(_split_page_into_blocks(page)))
    blocos_processados = 0

    zoom = 2.0
    matrix = fitz.Matrix(zoom, zoom)

    # 7) Processamento dos PDFs
    for pdf_file in pdf_files:
        doc = fitz.open(pdf_file)
        for page_index, page in enumerate(doc, start=1):
            blocks = _split_page_into_blocks(page)

            for i, rect in enumerate(blocks, start=1):
                bloco_txt = page.get_text("text", clip=rect) or ""
                text_norm = normalize_text(bloco_txt)
                digits_block = re.sub(r"[^0-9]", "", bloco_txt)

                candidatos_com_valor = []

                # 7.1) Procurar candidatos NA BASE onde:
                #      - AG_N está no texto
                #      - CT_N está no texto
                #      - VALOR_N aparece nos dígitos do bloco
                for _, row in base_df.iterrows():
                    agn = row["AG_N"]
                    ctn = row["CT_N"]
                    vn = row["VALOR_N"]

                    if not agn or not ctn or not vn:
                        continue

                    if agn not in text_norm or ctn not in text_norm:
                        continue

                    if vn and vn in digits_block:
                        candidatos_com_valor.append(row)

                # Agora SÓ aceitamos se valor bater
                linha_escolhida = candidatos_com_valor[0] if candidatos_com_valor else None

                if linha_escolhida is not None:
                    row = linha_escolhida
                    nome = str(row[col_nome]).strip().title()
                    cpf = str(row[col_cpf]).zfill(11)
                    filial = str(row[col_filial]).strip()
                    tipo_pag = str(row[col_tipo_pag]).strip()

                    # chave de agrupamento: (Tipo, CPF, Nome) → gera pastas por tipo
                    chave = (tipo_pag or "OUTROS", cpf, nome)

                    pix = page.get_pixmap(matrix=matrix, clip=rect, alpha=False, colorspace=fitz.csRGB)
                    comprovantes_por_colaborador[chave].append(pix)

                    identificados.append([
                        cpf,
                        nome,
                        filial,
                        tipo_pag,
                        f"{page_index}-{i}",
                        os.path.basename(pdf_file),
                    ])
                else:
                    nome_possivel = extract_possible_name(bloco_txt)
                    nao_identificados.append([
                        nome_possivel,
                        f"{page_index}-{i}",
                        os.path.basename(pdf_file),
                    ])

                blocos_processados += 1
                if progress_callback and total_blocos > 0:
                    progress_callback(min(100, int(blocos_processados * 100 / total_blocos)))

        doc.close()

    # 8) Exportar comprovantes (arquivos PDF)
    total_gerados = 0

    if layout == "Wehandle":
        for chave, pixmaps in comprovantes_por_colaborador.items():
            tipo_pag, cpf, nome = chave

            pasta_tipo = os.path.join(pasta_saida, (tipo_pag or "OUTROS").upper())
            os.makedirs(pasta_tipo, exist_ok=True)
            out_path = os.path.join(pasta_tipo, f"{cpf}_{nome}.pdf")

            out_doc = fitz.open()
            for pix in pixmaps:
                page_out = out_doc.new_page(width=pix.width, height=pix.height)
                page_out.insert_image(page_out.rect, pixmap=pix)
            out_doc.save(out_path, deflate=True)
            out_doc.close()
            total_gerados += 1

    elif layout == "Suricatta":
        merged = fitz.open()
        for pixmaps in comprovantes_por_colaborador.values():
            for pix in pixmaps:
                page_out = merged.new_page(width=pix.width, height=pix.height)
                page_out.insert_image(page_out.rect, pixmap=pix)
        merged.save(os.path.join(pasta_saida, f"Comprovantes Consolidados {data_exec}.pdf"), deflate=True)
        merged.close()
        total_gerados = sum(len(p) for p in comprovantes_por_colaborador.values())

    # 9) LOG em Excel
    export_results(identificados, nao_identificados, pasta_log)

    # 10) Resumo de colaboradores sem comprovante, separado por tipo
    #     - base_types_by_cpf: quais tipos existem na base para cada CPF
    #     - generated_types_by_cpf: quais tipos tiveram comprovante gerado para cada CPF
    base_colabs = {}  # cpf -> nome
    base_types_by_cpf = defaultdict(set)
    for _, row in base_df.iterrows():
        cpf = str(row[col_cpf]).zfill(11)
        nome = str(row[col_nome]).strip().title()
        tipo = str(row[col_tipo_pag]).strip()
        tipo_norm = (tipo or "OUTROS").upper()

        base_colabs[cpf] = nome
        base_types_by_cpf[cpf].add(tipo_norm)

    total_colabs_base = len(base_colabs)

    generated_types_by_cpf = defaultdict(set)
    for (tipo_pag, cpf, nome) in comprovantes_por_colaborador.keys():
        tipo_norm = (tipo_pag or "OUTROS").upper()
        generated_types_by_cpf[cpf].add(tipo_norm)

    # missing_by_type[tipo_norm] = set de CPFs que têm esse tipo na base,
    # mas não tiveram comprovante gerado nesse tipo.
    missing_by_type = defaultdict(set)
    for cpf, tipos_base in base_types_by_cpf.items():
        tipos_gerados = generated_types_by_cpf.get(cpf, set())
        for tipo_norm in tipos_base:
            if tipo_norm not in tipos_gerados:
                missing_by_type[tipo_norm].add(cpf)

    # totais globais (por CPF)
    cpfs_com_algum_comprovante = set(generated_types_by_cpf.keys())
    total_com_comprovante = len(cpfs_com_algum_comprovante)

    cpfs_com_alguma_falta = set()
    for cpfs in missing_by_type.values():
        cpfs_com_alguma_falta.update(cpfs)
    total_faltantes = len(cpfs_com_alguma_falta)

    # Cria TXT somente se houver faltantes em algum tipo
    if total_faltantes > 0:
        resumo_path = os.path.join(
            pasta_saida,
            f"RESUMO_COLABORADORES_SEM_COMPROVANTE_{data_exec}.txt",
        )
        with open(resumo_path, "w", encoding="utf-8") as f:
            f.write("Colaboradores da(s) filial(is) selecionadas que não tiveram seu comprovante de pagamento gerado. Verifique-os.\n\n")
            f.write(f"Total de colaboradores na base (filiais selecionadas): {total_colabs_base}\n")
            f.write(f"Total de colaboradores com pelo menos 1 comprovante gerado: {total_com_comprovante}\n")
            f.write(f"Total de colaboradores com algum tipo NÃO gerado: {total_faltantes}\n\n")

            # Detalhe por tipo de cálculo
            for tipo_norm in sorted(missing_by_type.keys()):
                cpfs = sorted(missing_by_type[tipo_norm])
                f.write(f"{tipo_norm} - {len(cpfs)} NÃO GERADOS\n")
                for cpf in cpfs:
                    nome = base_colabs.get(cpf, "")
                    f.write(f"{cpf} - {nome}\n")
                f.write("\n")

        # Abre automaticamente no Bloco de Notas
        try:
            subprocess.Popen(["notepad.exe", resumo_path])
        except Exception as e:
            print(f"[AVISO] Falha ao abrir resumo no Bloco de Notas: {e}")

    return total_gerados
