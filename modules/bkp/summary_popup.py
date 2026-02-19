# -*- coding: utf-8 -*-
import os
import sys
import time
import inspect
import tkinter as tk
import ttkbootstrap as tb
from ttkbootstrap.constants import *
from datetime import timedelta
from PIL import Image, ImageTk


def resource_path(rel_path: str) -> str:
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
    total = float(max(0, seconds or 0))
    h, remainder = divmod(total, 3600)
    m, s = divmod(remainder, 60)
    return f"{int(h):02}:{int(m):02}:{s:05.2f}"


def _auto_center(window: tk.Toplevel):
    window.update_idletasks()
    x = window.winfo_screenwidth() // 2 - window.winfo_reqwidth() // 2
    y = window.winfo_screenheight() // 2 - window.winfo_reqheight() // 2
    window.geometry(f"+{x}+{y}")


def show_summary(start_time_ts: float,
                 total_processados: int,
                 pasta_destino: str,
                 set_icon_callback=None,
                 centralizar_callback=None,
                 atividade: str = "comprovantes",
                 **kwargs):

    tempo_exec = float(kwargs.get("tempo_execucao", time.time() - start_time_ts))
    tempo_manual = float(total_processados * 90)
    tempo_economizado = max(0.0, tempo_manual - tempo_exec)

    parent = tk._default_root
    popup = tb.Toplevel(master=parent) if parent else tb.Toplevel()
    popup.title("Processamento Concluído - Benel")
    popup.attributes("-topmost", True)
    popup.resizable(False, False)
    popup.grab_set()
    if parent:
        try:
            popup.transient(parent)
        except Exception:
            pass

    if callable(set_icon_callback):
        try:
            set_icon_callback(popup)
        except Exception as e:
            print(f"[AVISO] set_icon_callback falhou: {e}")

    frm = tb.Frame(popup, padding=20)
    frm.pack(fill="both", expand=True)

    try:
        img_path = resource_path(os.path.join("assets", "PERSON3.png"))
        person_img = Image.open(img_path).resize((150, 240))
        person_tk = ImageTk.PhotoImage(person_img)
        lbl_img = tb.Label(frm, image=person_tk)
        lbl_img.image = person_tk
        lbl_img.pack(side="right", padx=(10, 20), pady=5)
    except Exception as e:
        print(f"[AVISO] Personagem (PERSON3.png) não carregado: {e}")

    titulo = tb.Label(frm, text="✅  Processamento Concluído!", font=("Segoe UI", 18, "bold"), bootstyle="success")
    titulo.pack(anchor="w", pady=(0, 8))

    corpo = tb.Frame(frm)
    corpo.pack(fill="x", pady=(0, 12))

    tipo_texto = "holerite(s)" if "holerite" in (atividade or "").lower() else (
        "espelho(s)" if "espelho" in (atividade or "").lower() else "comprovante(s)"
    )

    tb.Label(corpo,
             text=f"Foram processados {total_processados} {tipo_texto}.",
             font=("Segoe UI", 11)).pack(anchor="w", pady=(0, 6))

    tb.Label(corpo,
             text=f"🕒 Tempo total de processamento: {human_time(tempo_exec)}",
             bootstyle="secondary").pack(anchor="w")

    tb.Label(corpo,
             text=f"🧑‍💻 Tempo estimado manual: {human_time(tempo_manual)}",
             bootstyle="secondary").pack(anchor="w")

    tb.Label(corpo,
             text=f"💸 Tempo economizado: {human_time(tempo_economizado)}",
             bootstyle="success").pack(anchor="w", pady=(0, 6))

    tb.Label(frm,
             text=("Parabéns! Você economizou tempo valioso automatizando este processo.\n"
                   "Continue otimizando suas rotinas com soluções inteligentes Benel!"),
             bootstyle="secondary").pack(anchor="w", pady=(0, 10))

    tb.Label(frm,
             text=f"Arquivos salvos em:\n{pasta_destino}",
             bootstyle="info").pack(anchor="w", pady=(0, 10))

    # Atualização: botão OK agora limpa as seleções do app principal
    def on_ok():
        try:
            if parent:
                if hasattr(parent, "base_path"): parent.base_path.set("")
                if hasattr(parent, "pdf_files"): parent.pdf_files.clear()
                if hasattr(parent, "pdf_listbox"): parent.pdf_listbox.delete(0, "end")
                if hasattr(parent, "update_pdf_count"): parent.update_pdf_count()
                if hasattr(parent, "selected_filiais"): parent.selected_filiais.clear()
                if hasattr(parent, "filiais_info"):
                    parent.filiais_info.config(text="Nenhuma filial selecionada.", bootstyle="secondary")
        except Exception as e:
            print(f"[AVISO] Falha ao limpar seleções: {e}")
        finally:
            popup.destroy()

    tb.Button(frm, text="OK", bootstyle="success-outline",
              command=on_ok, width=12).pack(pady=(5, 0))

    try:
        if callable(centralizar_callback):
            sig = inspect.signature(centralizar_callback)
            n = len(sig.parameters)
            if n == 0:
                centralizar_callback()
            elif n == 1:
                param_name = next(iter(sig.parameters.keys()))
                if param_name.lower() in ("parent", "root", "master", "window"):
                    centralizar_callback(parent or popup)
                else:
                    centralizar_callback(popup)
            else:
                centralizar_callback(popup, parent or popup)
        else:
            _auto_center(popup)
    except Exception as e:
        print(f"[AVISO] centralizar_callback falhou: {e}")
        _auto_center(popup)

    popup.update_idletasks()
    popup.deiconify()
