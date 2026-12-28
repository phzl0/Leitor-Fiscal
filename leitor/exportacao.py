"""Saídas dos documentos aprovados: planilha e comandos para o RPA."""
import csv
import io
from decimal import Decimal

from .campos import CAMPOS, ROTULOS, VALORES


def _celula(campo, valor):
    if campo in VALORES:
        return valor.replace(".", ",")
    # Texto que começa assim viraria fórmula ao abrir a planilha.
    return "'" + valor if valor[:1] in ("=", "+", "-", "@") else valor


def planilha(documentos):
    saida = io.StringIO()
    escritor = csv.writer(saida, delimiter=";")
    escritor.writerow(["Documento", "Tipo", *(ROTULOS[c] for c in CAMPOS)])
    for d in documentos:
        # O código tem 44 a 48 números: o apóstrofo impede a planilha de arredondar.
        linha = [_celula(c, d["campos"][c]) if c not in ("codigo", "emitente_documento", "destinatario_documento") or not d["campos"][c]
                 else "'" + d["campos"][c] for c in CAMPOS]
        escritor.writerow([d["id"], d["campos"]["tipo"], *linha])
    return "\ufeff" + saida.getvalue()


def comandos_rpa(campos):
    """Um comando por produto, para colar no chat do RPA-Automation-Lab. Devolve (comandos, deixados de fora)."""
    comandos, fora = [], []
    for item in campos["itens"]:
        quantidade = Decimal(item["quantidade"] or 0)
        if not item["codigo"] or not item["descricao"] or not item["valor_unitario"] or quantidade <= 0 or quantidade != int(quantidade):
            fora.append(item["descricao"] or "Produto sem nome")
            continue
        preco = f"{Decimal(item['valor_unitario']):.2f}".replace(".", ",")
        comandos.append(f"Cadastre o produto {item['descricao']}, SKU {item['codigo']}, {int(quantidade)} unidades, R$ {preco}.")
    return comandos, fora
