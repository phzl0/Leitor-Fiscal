"""Documentos fictícios para os testes."""
from leitor.digitos import _dv10, _dv11, _soma

CNPJ = "12ABC34501DE35"


def chave(cnpj=CNPJ, numero=118, ano_mes="2612"):
    corpo = f"35{ano_mes}{cnpj}55001{numero:09d}112345678"
    return corpo + _dv11(corpo)


def linha(valor=32000, fator="1690", banco="341"):
    livre = "1234567890123456789012345"
    corpo = banco + "9" + fator + f"{valor:010d}" + livre
    resto = _soma(corpo) % 11
    dv = "1" if resto < 2 else str(11 - resto)
    blocos = [banco + "9" + livre[:5], livre[5:15], livre[15:25]]
    return "".join(b + _dv10(b) for b in blocos) + dv + fator + f"{valor:010d}"


def nota(ch=None, total="320.00", quantidade="2.0000", extra="", protocolo="100", antes=""):
    ch = ch or chave()
    prot = f"<protNFe><infProt><cStat>{protocolo}</cStat></infProt></protNFe>" if protocolo else ""
    return f"""<?xml version="1.0" encoding="UTF-8"?>{antes}<nfeProc xmlns="http://www.portalfiscal.inf.br/nfe"><NFe><infNFe Id="NFe{ch}" versao="4.00">
<ide><nNF>118</nNF><dhEmi>2026-12-20T10:00:00-03:00</dhEmi><tpAmb>1</tpAmb></ide>
<emit><CNPJ>{CNPJ}</CNPJ><xNome>Copiadora Luz &amp; Cia</xNome></emit><dest><CPF>52998224725</CPF><xNome>Pessoa Fictícia</xNome></dest>
<det nItem="1"><prod><cProd>PAP-A4</cProd><xProd>Papel A4</xProd><qCom>{quantidade}</qCom><vUnCom>150.0000</vUnCom><vProd>300.00</vProd><indTot>1</indTot></prod></det>
<det nItem="2"><prod><cProd>FITA</cProd><xProd>Fita larga</xProd><qCom>1.0000</qCom><vUnCom>20.0000</vUnCom><vProd>20.00</vProd><indTot>1</indTot></prod></det>
<total><ICMSTot><vProd>320.00</vProd><vNF>{total}</vNF></ICMSTot></total>{extra}</infNFe></NFe>{prot}</nfeProc>""".encode()


def pdf(texto):
    """PDF mínimo, com uma linha de texto por linha."""
    linhas = "".join(f"({t}) Tj T* " for t in texto.split("\n"))
    fluxo = f"BT /F1 10 Tf 12 TL 40 780 Td {linhas}ET".encode("latin-1")
    objetos = [b"<</Type/Catalog/Pages 2 0 R>>", b"<</Type/Pages/Kids[3 0 R]/Count 1>>",
               b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 595 842]/Contents 4 0 R/Resources<</Font<</F1 5 0 R>>>>>>",
               b"<</Length %d>>stream\n%s\nendstream" % (len(fluxo), fluxo), b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica/Encoding/WinAnsiEncoding>>"]
    saida, posicoes = b"%PDF-1.4\n", []
    for i, objeto in enumerate(objetos, 1):
        posicoes.append(len(saida))
        saida += b"%d 0 obj%s\nendobj\n" % (i, objeto)
    tabela = b"".join(b"%010d 00000 n \n" % p for p in posicoes)
    return saida + b"xref\n0 6\n0000000000 65535 f \n" + tabela + b"trailer<</Size 6/Root 1 0 R>>\nstartxref\n%d\n%%%%EOF" % len(saida)
