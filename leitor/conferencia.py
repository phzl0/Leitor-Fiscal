"""Confere os dados por cálculo. É aqui que um número mal lido ou adulterado aparece."""
from datetime import date
from decimal import Decimal

from . import digitos
from .campos import ROTULOS

BANCOS = {"001": "Banco do Brasil", "033": "Santander", "077": "Inter", "104": "Caixa", "212": "Banco Original", "237": "Bradesco",
          "260": "Nubank", "290": "PagBank", "323": "Mercado Pago", "336": "C6 Bank", "341": "Itaú", "422": "Safra", "748": "Sicredi", "756": "Sicoob"}


def reais(valor):
    return "R$ " + f"{Decimal(valor):,.2f}".translate(str.maketrans(",.", ".,"))


def dia(texto):
    return date.fromisoformat(texto).strftime("%d/%m/%Y")


def conferir(campos, avisos=(), repetido=None, hoje=None):
    """Lista de (nível, frase), com nível erro, atencao ou ok."""
    lista = []

    def anotar(certo, bom, ruim, nivel="erro"):
        lista.append(("ok", bom) if certo else (nivel, ruim))
    if repetido:
        lista.append(("erro", f"Este documento já foi enviado: é o de número {repetido}."))
    for obrigatorio in ("emitente", "emitente_documento", "valor", "codigo"):
        if not campos[obrigatorio]:
            lista.append(("erro", f"Falta preencher: {ROTULOS[obrigatorio]}."))
    if campos["valor"] and Decimal(campos["valor"]) == 0:
        lista.append(("erro", "O valor total é zero."))
    for campo in ("emitente_documento", "destinatario_documento"):
        if campos[campo]:
            anotar(digitos.documento_valido(campos[campo]), f"{ROTULOS[campo]}: dígitos corretos.", f"{ROTULOS[campo]}: os dígitos não conferem.")
    (_nota if campos["tipo"] == "nota" else _boleto)(campos, lista, anotar, hoje or date.today())
    lista.extend(("atencao", aviso) for aviso in avisos)
    return sorted(lista, key=lambda item: ("erro", "atencao", "ok").index(item[0]))


def _nota(campos, lista, anotar, hoje):
    codigo = campos["codigo"]
    if codigo:
        certa = digitos.chave_valida(codigo)
        anotar(certa, "Chave de acesso: dígito correto.", "Chave de acesso: o dígito não confere ou faltam caracteres.")
        if certa:
            chave = digitos.ler_chave(codigo)
            if campos["emitente_documento"]:
                # Produtor rural usa CPF, que vem na chave com zeros à esquerda.
                anotar(chave["emitente"] == campos["emitente_documento"].zfill(14), "A chave é de quem cobra.", "A chave de acesso é de outra empresa.")
            if campos["numero"]:
                anotar(chave["numero"] == campos["numero"].lstrip("0"), "O número bate com a chave.", f"A chave é da nota {chave['numero']}, não da {campos['numero']}.")
            if campos["emissao"]:
                anotar(chave["ano_mes"] == campos["emissao"][:7], "O mês de emissão bate com a chave.", "O mês de emissão é diferente do que está na chave.")
            if chave["modelo"] not in ("55", "65"):
                lista.append(("atencao", f"A chave é de outro tipo de documento (modelo {chave['modelo']})."))
    if campos["emissao"] and campos["emissao"] > hoje.isoformat():
        lista.append(("atencao", "A data de emissão está no futuro."))
    totais = [item["valor_total"] for item in campos["itens"]]
    if totais and all(totais) and campos["valor_produtos"]:
        soma = sum(map(Decimal, totais))
        anotar(soma == Decimal(campos["valor_produtos"]), f"Os produtos somam {reais(soma)}.",
               f"Os produtos somam {reais(soma)}, mas a nota diz {reais(campos['valor_produtos'])}.")
    for item in campos["itens"]:
        if item["quantidade"] and item["valor_unitario"] and item["valor_total"]:
            conta = Decimal(item["quantidade"]) * Decimal(item["valor_unitario"])
            if abs(conta - Decimal(item["valor_total"])) > Decimal("0.01"):
                lista.append(("erro", f"{item['descricao'] or 'Produto'}: quantidade vezes preço dá {reais(conta)}, não {reais(item['valor_total'])}."))


def _boleto(campos, lista, anotar, hoje):
    if not campos["codigo"]:
        return
    lido = digitos.ler_linha(campos["codigo"], hoje)
    if lido is None:
        lista.append(("erro", "A linha digitável precisa ter 47 números, ou 48 em contas e impostos."))
        return
    anotar(not lido["erros"], "Linha digitável: todos os dígitos conferem.", f"Linha digitável com dígito errado: {', '.join(lido['erros'])}.")
    if lido["erros"]:
        return
    if lido["banco"]:
        lista.append(("ok", f"O dinheiro sai para o banco {lido['banco']}{' (' + BANCOS[lido['banco']] + ')' if lido['banco'] in BANCOS else ''}. Veja se é o banco impresso no boleto."))
    if lido["valor"] is None:
        lista.append(("atencao", "O código não traz o valor. Confira o valor impresso."))
    elif campos["valor"]:
        anotar(lido["valor"] == Decimal(campos["valor"]), "O valor é o mesmo do código.", f"O código cobra {reais(lido['valor'])}, não {reais(campos['valor'])}.")
    if lido["vencimento"] and campos["vencimento"]:
        anotar(lido["vencimento"] == campos["vencimento"], "O vencimento é o mesmo do código.", f"No código, o vencimento é {dia(lido['vencimento'])}.")
    if campos["vencimento"] and campos["vencimento"] < hoje.isoformat():
        lista.append(("atencao", f"Venceu em {dia(campos['vencimento'])}. Pode haver multa e juros."))
