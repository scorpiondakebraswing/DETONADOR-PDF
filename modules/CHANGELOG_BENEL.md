# 🧾 Detonador de PDF BENEL — Histórico de Versões

## v2.1 (Outubro/2025)
**Lançamento:** 27/10/2025  
**Responsável:** Ricardo Costa

### 🔧 Melhorias
- Ícone Benel aplicado a todos os popups, incluindo alertas de “Arquivos inválidos”.
- Após o processamento, botão **OK** do popup “Processamento Concluído” agora:
  - Fecha o popup.
  - **Limpa automaticamente** todas as seleções (base Excel, PDFs e filiais).
- Atualização visual da versão para **v2.1** em:
  - Título da janela principal.
  - Rodapé “By Ricardo Costa”.
  - Popup de resumo de processamento.

---

## v2.0 (Outubro/2025)
**Lançamento:** 24/10/2025  

### 🚀 Funcionalidades Principais
- Lançamento do **Detonador de PDF BENEL v2.0** com interface aprimorada via **ttkbootstrap**.
- Três modos de operação:
  - **Comprovantes de Pagamento Itaú**
  - **Espelhos de Ponto**
  - **Holerites**
- Suporte a dois layouts de exportação:
  - **Wehandle:** PDFs individuais por colaborador (CPF_NOME.pdf)
  - **Suricatta:** PDF único consolidado.
- Popup final com resumo de tempo total e economia estimada.
- Estrutura modular:
  - `excel_reader.py`, `pdf_processor.py`, `holerite_processor.py`, `timesheet_processor.py`, `file_exporter.py`
  - `summary_popup.py` para resumo visual.
  - `debug_logger.py` para logs detalhados de execução.

---

## v1.0 (Setembro/2025)
**Primeira versão funcional interna da Benel**  
- Leitura de base Excel e separação de comprovantes Itaú.  
- Exportação para PDFs individuais (Wehandle).  
- Interface Tkinter inicial (sem ttkbootstrap).  
- Processamento básico com logs manuais.
