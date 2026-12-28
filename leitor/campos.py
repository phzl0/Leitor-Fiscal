"""Formato único dos dados de um documento, venham do XML, do texto, da IA ou de uma pessoa."""
import re
from datetime import date
from decimal import Decimal, InvalidOperation

from .digitos import limpar

TEXTOS = {"emitente": 120, "destinatario": 120, "numero": 20}
DOCUMENTOS = ("emitente_documento", "destinatario_documento")
DATAS = ("emissao", "vencimento")
VALORES = ("valor", "valor_produtos")
ROTULOS = {
    "emitente": "Quem cobra", "emitente_documento": "CNPJ ou CPF de quem cobra",
    "destinatario": "Quem paga", "destinatario_documento": "CNPJ ou CPF de quem paga",
    "numero": "Número do documento", "emissao": "Emissão", "vencimento": "Vencimento",
    "valor": "Valor total", "valor_produtos": "Soma dos produtos", "codigo": "Chave ou linha digitável",
}
CAMPOS = tuple(ROTULOS)
LIMITE_DE_ITENS = 990


def ler_valor(texto):
    """Aceita 1234.5, 1.234,50 e R$ 1.234,50. Devolve texto com ponto, ou vazio."""
    texto = re.sub(r"[R$\s]", "", str(texto if texto is not None else ""))
    if "," in texto:
        texto = texto.replace(".", "").replace(",", ".")
    try:
        numero = Decimal(texto)
    except InvalidOperation:
        return ""
    if not numero.is_finite() or not 0 <= numero < Decimal("1e12"):
        return ""
    return format(numero, "f")


def ler_data(texto):
    texto = str(texto or "").strip()
    if achado := re.fullmatch(r"(\d{2})[/.-](\d{2})[/.-](\d{4})", texto):
        texto = "-".join(reversed(achado.groups()))
    try:
        return date.fromisoformat(texto[:10]).isoformat()
    except ValueError:
        return ""


def _texto(valor, limite):
    return " ".join(str(valor if valor is not None else "").split())[:limite]


def normalizar(dados):
    """Descarta o que não reconhece. Campo ilegível fica vazio, nunca com valor inventado."""
    limpo = {campo: _texto(dados.get(campo), limite) for campo, limite in TEXTOS.items()}
    limpo.update({campo: limpar(dados.get(campo))[:14] for campo in DOCUMENTOS})
    limpo.update({campo: ler_data(dados.get(campo)) for campo in DATAS})
    limpo.update({campo: ler_valor(dados.get(campo)) for campo in VALORES})
    limpo["codigo"] = limpar(dados.get("codigo"))[:48]
    limpo["tipo"] = dados.get("tipo") if dados.get("tipo") in ("nota", "boleto") else "nota"
    itens = dados.get("itens")
    limpo["itens"] = [{
        "codigo": _texto(item.get("codigo"), 60), "descricao": _texto(item.get("descricao"), 120),
        "quantidade": ler_valor(item.get("quantidade")), "valor_unitario": ler_valor(item.get("valor_unitario")),
        "valor_total": ler_valor(item.get("valor_total")),
    } for item in (itens if isinstance(itens, list) else [])[:LIMITE_DE_ITENS] if isinstance(item, dict)]
    return limpo
