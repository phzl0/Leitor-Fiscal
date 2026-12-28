"""Dígitos verificadores de CNPJ, CPF, chave da NF-e e boletos.

Regras: CNPJ alfanumérico (Receita, vale desde julho de 2026), chave da NF-e (NT Conjunta 2025.001),
cobrança bancária (leiaute Santander v36, abril de 2025) e arrecadação (leiaute FEBRABAN v8, maio de 2026).
"""
import re
from datetime import date, timedelta
from decimal import Decimal


def limpar(texto):
    return re.sub(r"[^0-9A-Z]", "", str(texto or "").upper())


def _soma(texto, maior=9):
    """Pesos de 2 até `maior`, da direita para a esquerda. Letras valem ASCII menos 48."""
    return sum((ord(c) - 48) * (2 + i % (maior - 1)) for i, c in enumerate(reversed(texto)))


def _dv11(texto):
    resto = _soma(texto) % 11
    return "0" if resto < 2 else str(11 - resto)


def _dv10(texto):
    soma = sum(sum(divmod(int(c) * (2 if i % 2 == 0 else 1), 10)) for i, c in enumerate(reversed(texto)))
    return str(-soma % 10)


def cnpj_valido(texto):
    c = limpar(texto)
    if not re.fullmatch(r"[0-9A-Z]{12}[0-9]{2}", c) or len(set(c)) == 1:
        return False
    primeiro = _dv11(c[:12])
    return c[12:] == primeiro + _dv11(c[:12] + primeiro)


def cpf_valido(texto):
    c = limpar(texto)
    if not re.fullmatch(r"[0-9]{11}", c) or len(set(c)) == 1:
        return False

    def dv(parte):
        resto = _soma(parte, 12) % 11
        return "0" if resto < 2 else str(11 - resto)
    return c[9:] == dv(c[:9]) + dv(c[:9] + dv(c[:9]))


def documento_valido(texto):
    return cpf_valido(texto) if len(limpar(texto)) == 11 else cnpj_valido(texto)


def chave_valida(texto):
    c = limpar(texto)
    return re.fullmatch(r"[0-9]{6}[0-9A-Z]{12}[0-9]{26}", c) is not None and c[43] == _dv11(c[:43])


def ler_chave(texto):
    c = limpar(texto)
    return {"ano_mes": f"20{c[2:4]}-{c[4:6]}", "emitente": c[6:20], "modelo": c[20:22], "numero": str(int(c[25:34]))}


def data_do_fator(fator, hoje=None):
    """O fator voltou a 1000 em 22/02/2025, então cada número serve a duas datas. Fica a mais próxima de hoje."""
    if fator == 0:
        return None
    hoje = hoje or date.today()
    datas = [date(1997, 10, 7) + timedelta(days=fator)]
    if fator >= 1000:
        datas.append(date(2025, 2, 22) + timedelta(days=fator - 1000))
    return min(datas, key=lambda d: abs(d - hoje))


def ler_linha(texto, hoje=None):
    """Lê a linha digitável. `erros` diz qual bloco tem dígito que não confere."""
    c = limpar(texto)
    if not c.isdigit() or len(c) not in (47, 48) or (len(c) == 48) != c.startswith("8"):
        return None
    if len(c) == 48:
        return _ler_arrecadacao(c)
    campos = [(c[:9], c[9]), (c[10:20], c[20]), (c[21:31], c[31])]
    erros = [f"bloco {i}" for i, (parte, dv) in enumerate(campos, 1) if _dv10(parte) != dv]
    # Código de barras sem o dígito geral, que fica na posição 33 da linha.
    resto = _soma(c[:4] + c[33:47] + c[4:9] + c[10:20] + c[21:31]) % 11
    if c[32] != ("1" if resto < 2 else str(11 - resto)):
        erros.append("dígito geral")
    centavos = int(c[37:47])
    vencimento = data_do_fator(int(c[33:37]), hoje)
    return {"tipo": "bancario", "banco": c[:3], "erros": erros, "valor": Decimal(centavos) / 100 if centavos else None,
            "vencimento": vencimento.isoformat() if vencimento else None}


def _ler_arrecadacao(c):
    blocos = [(c[i:i + 11], c[i + 11]) for i in range(0, 48, 12)]
    barras = "".join(parte for parte, _ in blocos)
    if barras[2] not in "6789":
        return {"tipo": "arrecadacao", "banco": None, "erros": ["identificador de valor"], "valor": None, "vencimento": None}
    dv = _dv10 if barras[2] in "67" else _dv11
    erros = [f"bloco {i}" for i, (parte, digito) in enumerate(blocos, 1) if dv(parte) != digito]
    if dv(barras[:3] + barras[4:]) != barras[3]:
        erros.append("dígito geral")
    # 7 e 9 trazem quantidade de moeda ou valor a reajustar, não o valor em reais.
    centavos = int(barras[4:15]) if barras[2] in "68" else 0
    return {"tipo": "arrecadacao", "banco": None, "erros": erros, "valor": Decimal(centavos) / 100 if centavos else None, "vencimento": None}
