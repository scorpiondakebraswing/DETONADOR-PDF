import os
import datetime
import threading

LOG_FILE = os.path.join(os.path.dirname(os.path.dirname(__file__)), "app_debug_log.txt")
LOG_LOCK = threading.Lock()


def log_event(message: str):
    """
    Registra mensagens de debug no arquivo app_debug_log.txt.
    Inclui timestamp e ID da thread para rastreamento do processamento paralelo.
    """
    timestamp = datetime.datetime.now().strftime("%d/%m/%Y %H:%M:%S")
    thread_id = threading.get_ident()
    log_message = f"[{timestamp}] (Thread {thread_id}) {message}\n"

    with LOG_LOCK:
        try:
            with open(LOG_FILE, "a", encoding="utf-8") as log:
                log.write(log_message)
        except Exception as e:
            print(f"[ERRO AO GRAVAR LOG] {e}")


def start_log_session():
    """
    Inicia uma nova sessão de log, separando execuções anteriores.
    """
    with LOG_LOCK:
        with open(LOG_FILE, "a", encoding="utf-8") as log:
            log.write("\n" + "=" * 80 + "\n")
            log.write(f"INÍCIO DE NOVA EXECUÇÃO - {datetime.datetime.now().strftime('%d/%m/%Y %H:%M:%S')}\n")
            log.write("=" * 80 + "\n\n")


def end_log_session():
    """
    Finaliza a sessão de log com um separador.
    """
    with LOG_LOCK:
        with open(LOG_FILE, "a", encoding="utf-8") as log:
            log.write("\n" + "-" * 80 + "\n")
            log.write(f"FIM DA EXECUÇÃO - {datetime.datetime.now().strftime('%d/%m/%Y %H:%M:%S')}\n")
            log.write("-" * 80 + "\n\n")
