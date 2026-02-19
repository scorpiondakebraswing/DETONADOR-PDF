# -*- coding: utf-8 -*-
"""
HOLERITES (BENEL) - LÓGICA CORRIGIDA

- Filtra base por FILIAL selecionada (com normalização: "05" == "5")
- Depois filtra TIPO DE CÁLCULO = FOLHA (obrigatório para holerites)
- Casa por CPF encontrado na página
- Wehandle: gera CPF_NOME.pdf direto na pasta final (sem subpasta)
- Suricatta: gera PDF único consolidado
- LOG via export_results
"""
import os
import re
from datetime import datetime
from typing import Callable, List, Optional

import fitz  # PyMuPDF
import pandas as pd

from modules.file_exporter import export_results


def _norm_col(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", str(s).lower())


def _find_col(df: pd.DataFrame, *candidates: str) -> Optional[str]:
    norm_map = {_norm_col(c): c for c in df.columns}
    for cand in candidates:
        key = _norm_col(cand)
        if key in norm_map:
            return norm_map[key]
        for k, orig in norm_map.items():
            if key and key in k:
                return orig
    return None


def _cpf_from_text(text: str) -> str:
    if not text:
        return ""
    m = re.search(r"(\d{3})[\s\.\-]*(\d{3})[\s\.\-]*(\d{3})[\s\.\-]*(\d{2})", text)
    if not m:
        return ""
    cpf = "".join(m.groups())
    return cpf.zfill(11) if len(cpf) == 11 else ""


def _safe_filename(s: str) -> str:
    s = (s or "").strip()
    s = re.sub(r"[\\/:*?\"<>|]+", "", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def _money_digits(v) -> str:
    return re.sub(r"[^0-9]", "", str(v or ""))


def _norm_filial(v: str) -> str:
    # "05", "5", "Filial 5" -> "5"
    s = re.sub(r"[^0-9]", "", str(v or "")).lstrip("0")
    return s if s else str(v or "").strip()


def process_holerites(
    pdf_files: List[str],
    base_path: str,
    filiais_selecionadas: List[str],
    layout: str,
    destino_base: str,
    progress_callback: Callable | None = None,
) -> int:
    # 1) Carrega base (suporta "a.xlsx;b.xlsx" se existir)
    base_paths = [p.strip() for p in str(base_path).split(";") if p.strip()]
    bases = []
    for bp in base_paths:
        try:
            bases.append(pd.read_excel(bp, dtype=str).fillna(""))
        except Exception as e:
            print(f"[AVISO] Falha ao ler base '{bp}': {e}")

    if not bases:
        raise RuntimeError("Nenhuma base Excel válida foi informada.")

    df = pd.concat(bases, ignore_index=True)

    # 2) Colunas
    col_filial = _find_col(df, "FILIAL", "FILIAIS", "UNIDADE", "EMPRESA")
    col_cpf = _find_col(df, "CPF")
    col_nome = _find_col(df, "NOME COMPLETO", "NOME", "COLABORADOR")
    col_tipo = _find_col(df, "TIPODECALCULO", "TIPO DE CALCULO", "TIPO DE CÁLCULO")
    col_valor = _find_col(
        df,
        "R$ LÍQUIDO TOTAL",
        "R$ LIQUIDO TOTAL",
        "VALOR LIQUIDO",
        "LIQUIDO",
        "TOTAL LIQUIDO",
    )

    if not col_cpf or not col_nome:
        raise RuntimeError("A base precisa conter colunas de CPF e Nome.")

    # 3) Normaliza
    df[col_cpf] = df[col_cpf].astype(str).str.replace(r"\D", "", regex=True).str.zfill(11)
    df[col_nome] = df[col_nome].astype(str).str.strip()

    # 4) Filtra FILIAL selecionada (com normalização)
    if col_filial and filiais_selecionadas:
        df[col_filial] = df[col_filial].astype(str).str.strip()
        df["_FILIAL_NORM_"] = df[col_filial].apply(_norm_filial)
        fil_ok = {_norm_filial(f) for f in filiais_selecionadas}
        df = df[df["_FILIAL_NORM_"].isin(fil_ok)].copy()
        df.drop(columns=["_FILIAL_NORM_"], inplace=True, errors="ignore")
    elif filiais_selecionadas and not col_filial:
        print("[AVISO] Coluna FILIAL não encontrada na base — não foi possível filtrar por filial.")

    # 5) Filtra TIPO = FOLHA (obrigatório p/ holerite)
    if col_tipo:
        df[col_tipo] = df[col_tipo].astype(str).str.strip().str.upper()
        df = df[df[col_tipo] == "FOLHA"].copy()
    else:
        print("[AVISO] Coluna TIPODECALCULO não encontrada — pode confundir CPFs duplicados.")

    if df.empty:
        raise RuntimeError("Após filtrar FILIAL e TIPO=FOLHA, a base ficou vazia. Verifique filial selecionada.")

    # 6) Pastas
    data_hoje = datetime.now().strftime("%d-%m-%Y")
    pasta_saida = os.path.join(destino_base, f"Holerites Separados {data_hoje}")
    pasta_log = os.path.join(pasta_saida, "LOG")
    os.makedirs(pasta_saida, exist_ok=True)
    os.makedirs(pasta_log, exist_ok=True)

    identificados = []
    nao_identificados = []
    total = 0

    # 7) Processa PDFs
    for pdf in pdf_files:
        doc = fitz.open(pdf)
        total_paginas = doc.page_count

        consolidado = fitz.open() if str(layout).lower() == "suricatta" else None
        consolidado_path = os.path.join(pasta_saida, f"Holerites Consolidados {data_hoje}.pdf")

        for i in range(total_paginas):
            if progress_callback:
                progress_callback((i + 1) / total_paginas * 100)

            page = doc.load_page(i)
            text = page.get_text("text") or ""
            cpf = _cpf_from_text(text)

            if not cpf:
                nao_identificados.append({
                    "Nome no Comprovante": "CPF não encontrado",
                    "Página": i + 1,
                    "Arquivo": os.path.basename(pdf),
                })
                continue

            cand = df[df[col_cpf] == cpf]
            if cand.empty:
                nao_identificados.append({
                    "Nome no Comprovante": f"CPF {cpf} não encontrado na base filtrada",
                    "Página": i + 1,
                    "Arquivo": os.path.basename(pdf),
                })
                continue

            # Desempate por valor (se existir e houver duplicidade)
            row = None
            if col_valor and len(cand) > 1:
                digits_page = re.sub(r"[^0-9]", "", text)
                for _, r in cand.iterrows():
                    vdig = _money_digits(r[col_valor])
                    if vdig and vdig in digits_page:
                        row = r
                        break

            if row is None:
                row = cand.iloc[0]

            nome = _safe_filename(str(row[col_nome]).title())
            filial = str(row[col_filial]).strip() if col_filial else ""

            if str(layout).lower() == "wehandle":
                out_path = os.path.join(pasta_saida, f"{cpf}_{nome}.pdf")
                out_pdf = fitz.open()
                out_pdf.insert_pdf(doc, from_page=i, to_page=i)
                out_pdf.save(out_path)
                out_pdf.close()
            else:
                consolidado.insert_pdf(doc, from_page=i, to_page=i)

            identificados.append({
                "CPF": cpf,
                "Nome Completo": nome,
                "Filial": filial,
                "Função": "FOLHA",
                "Página": i + 1,
                "Arquivo": os.path.basename(pdf),
            })
            total += 1

        if consolidado is not None:
            if consolidado.page_count > 0:
                consolidado.save(consolidado_path)
            consolidado.close()

        doc.close()

    export_results(identificados, nao_identificados, pasta_log)
    print(f"[OK] {total} holerite(s) processado(s).")
    return total
