# -*- coding: utf-8 -*-
import os
import sys
import time
import inspect
import tkinter as tk
import ttkbootstrap as tb
from ttkbootstrap.constants import *
from PIL import Image, ImageTk


def resource_path(rel_path: str) -> str:
    """
    Resolve caminho de recurso (funciona dentro e fora do executável PyInstaller).
    """
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    parent = os.path.dirname(base)
    for candidate in [
        os.path.join(base, rel_path),
        os.path.join(parent, rel_path),
        os.path.join(base, rel_path.replace("\\", "/")),
        os.path.join(parent, rel_path.replace("\\", "/")),
    ]:
        if os.path.exists(candidate):
            return candidate
    return os.path.join(base, rel_path)


def human_time(seconds: float) -> str:
    """
    Converte segundos em HH:MM:SS.
    """
    total = max(0.0, float(seconds or 0.0))
    h, rem = divmod(total, 3600)
    m, s = divmod(rem, 60)
    return f"{int(h):02}:{int(m):02}:{int(s):02}"


def _auto_center(win: tk.Toplevel, parent: tk.Tk | tk.Toplevel | None = None):
    """
    Centraliza o popup na tela ou em relação ao parent.
    """
    win.update_idletasks()
    if parent is None:
        sw = win.winfo_screenwidth()
        sh = win.winfo_screenheight()
        w = win.winfo_width() or 600
        h = win.winfo_height() or 400
        x = (sw - w) // 2
        y = (sh - h) // 2
    else:
        w = win.winfo_width()
        h = win.winfo_height()
        px = parent.winfo_rootx()
        py = parent.winfo_rooty()
        pw = parent.winfo_width()
        ph = parent.winfo_height()
        x = px + (pw - w) // 2
        y = py + (ph - h) // 2
    win.geometry(f"+{int(x)}+{int(y)}")


def show_summary(
    start_time_ts: float,
    total_processados: int,
    pasta_destino: str,
    set_icon_callback=None,
    centralizar_callback=None,
    atividade: str = "comprovantes",
    **kwargs,
):
    """
    Exibe popup de resumo ao final do processamento.

    start_time_ts: timestamp do início do processamento
    total_processados: quantidade de itens processados
    pasta_destino: pasta onde os arquivos foram salvos
    set_icon_callback: função opcional para aplicar o ícone da Benel na janela
    centralizar_callback: função opcional para centralizar o popup
    atividade: 'comprovantes', 'espelhos' ou 'holerites'
    tempo_execucao: pode ser passado em kwargs; se não, calculado a partir de start_time_ts
    """
    # Garante que o total é inteiro (evita número gigante / float)
    try:
        total_int = int(round(float(total_processados or 0)))
    except Exception:
        total_int = 0

    tempo_exec = float(kwargs.get("tempo_execucao", time.time() - start_time_ts))
    tempo_manual = float(total_int * 90)  # 90 segundos por documento (estimativa)
    tempo_economizado = max(0.0, tempo_manual - tempo_exec)

    parent = tk._default_root
    popup = tb.Toplevel(master=parent) if parent else tb.Toplevel()
    popup.withdraw()
    popup.title("Processamento Concluído - Benel")
    popup.resizable(False, False)
    popup.attributes("-topmost", True)
    popup.grab_set()

    if parent:
        try:
            popup.transient(parent)
        except Exception:
            pass

    # Ícone da Benel (mesmo do app) via callback do main
    if callable(set_icon_callback):
        try:
            set_icon_callback(popup)
        except Exception as e:
            print(f"[AVISO] set_icon_callback falhou: {e}")

    frame = tb.Frame(popup, padding=20)
    frame.pack(fill="both", expand=True)

    # Personagem Benel à direita (PERSON3.png)
    try:
        img_path = resource_path(os.path.join("assets", "PERSON3.png"))
        person_img = Image.open(img_path).resize((150, 240))
        person_tk = ImageTk.PhotoImage(person_img)
        lbl_img = tb.Label(frame, image=person_tk)
        lbl_img.image = person_tk
        lbl_img.pack(side="right", padx=(10, 20), pady=5)
    except Exception as e:
        print(f"[AVISO] Personagem (PERSON3.png) não carregado: {e}")

    # Título
    titulo = tb.Label(
        frame,
        text="✅  Processamento Concluído!",
        font=("Segoe UI", 18, "bold"),
        bootstyle="success",
    )
    titulo.pack(anchor="w", pady=(0, 8))

    corpo = tb.Frame(frame)
    corpo.pack(fill="x", pady=(0, 12))

    # Texto por tipo de atividade
    ativ = (atividade or "").lower()
    if "holerite" in ativ:
        tipo_texto = "holerite(s)"
    elif "espelho" in ativ:
        tipo_texto = "espelho(s)"
    else:
        tipo_texto = "comprovante(s)"

    tb.Label(
        corpo,
        text=f"Foram processados {total_int} {tipo_texto}.",
        font=("Segoe UI", 11),
    ).pack(anchor="w", pady=(0, 6))

    tb.Label(
        corpo,
        text=f"🕒 Tempo total de processamento: {human_time(tempo_exec)}",
        bootstyle="secondary",
    ).pack(anchor="w")

    tb.Label(
        corpo,
        text=f"🧑‍💻 Tempo estimado manual: {human_time(tempo_manual)}",
        bootstyle="secondary",
    ).pack(anchor="w")

    tb.Label(
        corpo,
        text=f"💸 Tempo economizado: {human_time(tempo_economizado)}",
        bootstyle="success",
    ).pack(anchor="w", pady=(0, 6))

    tb.Label(
        frame,
        text=(
            "Parabéns! Você economizou tempo valioso automatizando este processo.\n"
            "Continue otimizando suas rotinas com soluções inteligentes Benel!"
        ),
        bootstyle="secondary",
    ).pack(anchor="w", pady=(0, 10))

    tb.Label(
        frame,
        text=f"Arquivos salvos em:\n{pasta_destino}",
        bootstyle="info",
    ).pack(anchor="w", pady=(0, 10))

    btn_ok = tb.Button(frame, text="OK", bootstyle="success", width=15, command=popup.destroy)
    btn_ok.pack(pady=(5, 0), anchor="center")

    # Centralização
    try:
        if callable(centralizar_callback):
            sig = inspect.signature(centralizar_callback)
            if len(sig.parameters) == 1:
                centralizar_callback(popup)
            else:
                centralizar_callback(popup, parent or popup)
        else:
            _auto_center(popup, parent or popup)
    except Exception as e:
        print(f"[AVISO] centralizar_callback falhou: {e}")
        _auto_center(popup, parent or popup)

    popup.deiconify()
    popup.update_idletasks()
    popup.wait_window()
