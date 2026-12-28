"""Leitura sem IA: XML da NF-e e texto do PDF."""
import io
import re
import xml.etree.ElementTree as ET
from xml.parsers import expat

from . import digitos
from .campos import normalizar

LIMITE_DE_PAGINAS = 10
LIMITE_DE_TEXTO = 200_000


class ArquivoInvalido(ValueError):
    pass


def formato(conteudo):
    """Pelo conteúdo, não pelo nome do arquivo."""
    if conteudo.startswith(b"%PDF-"):
        return "application/pdf"
    if conteudo.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if conteudo.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if conteudo[:4] == b"RIFF" and conteudo[8:12] == b"WEBP":
        return "image/webp"
    if conteudo.lstrip(b"\xef\xbb\xbf \r\n\t").startswith(b"<"):
        return "application/xml"
    raise ArquivoInvalido("Envie um XML, PDF, PNG, JPG ou WebP.")


def _sem_doctype(conteudo):
    """Uma NF-e nunca tem DOCTYPE. Recusá-lo evita entidades que explodem a memória ou leem arquivos."""
    def recusar(*_):
        raise ArquivoInvalido("XML com DOCTYPE não é aceito.")
    leitor = expat.ParserCreate()
    leitor.StartDoctypeDeclHandler = recusar
    try:
        leitor.Parse(conteudo, True)
    except expat.ExpatError as erro:
        raise ArquivoInvalido("O XML está incompleto ou com defeito.") from erro


def ler_xml(conteudo):
    _sem_doctype(conteudo)
    raiz = ET.fromstring(conteudo)
    for no in raiz.iter():
        no.tag = no.tag.rpartition("}")[2]
    nota = raiz if raiz.tag == "infNFe" else raiz.find(".//infNFe")
    if nota is None:
        raise ArquivoInvalido("Este XML não é de uma NF-e ou NFC-e.")

    def t(caminho, no=nota):
        return no.findtext(caminho) or ""
    campos = normalizar({
        "tipo": "nota", "codigo": nota.get("Id", "").removeprefix("NFe"),
        "emitente": t("emit/xNome"), "emitente_documento": t("emit/CNPJ") or t("emit/CPF"),
        "destinatario": t("dest/xNome"), "destinatario_documento": t("dest/CNPJ") or t("dest/CPF"),
        "numero": t("ide/nNF"), "emissao": t("ide/dhEmi") or t("ide/dEmi"),
        "vencimento": t("cobr/dup/dVenc"), "valor": t("total/ICMSTot/vNF"), "valor_produtos": t("total/ICMSTot/vProd"),
        "itens": [{"codigo": t("prod/cProd", item), "descricao": t("prod/xProd", item), "quantidade": t("prod/qCom", item),
                   "valor_unitario": t("prod/vUnCom", item), "valor_total": t("prod/vProd", item)}
                  # indTot 0 é item que não entra no total da nota.
                  for item in nota.findall("det") if t("prod/indTot", item) != "0"],
    })
    avisos = []
    if t("ide/tpAmb") == "2":
        avisos.append("Nota de teste (homologação), sem valor fiscal.")
    situacao = raiz.findtext(".//infProt/cStat")
    if situacao is None:
        avisos.append("O XML não traz o protocolo de autorização da SEFAZ.")
    elif situacao not in ("100", "150"):
        avisos.append(f"O protocolo diz que a nota não foi autorizada (código {situacao[:5]}).")
    if len(nota.findall("cobr/dup")) > 1:
        avisos.append("A nota tem mais de uma parcela. Aqui fica só o primeiro vencimento.")
    return campos, avisos


def texto_do_pdf(conteudo):
    from pypdf import PdfReader
    try:
        leitor = PdfReader(io.BytesIO(conteudo))
        if leitor.is_encrypted:
            raise ArquivoInvalido("O PDF tem senha. Envie uma cópia sem senha.")
        return "\n".join(pagina.extract_text() or "" for pagina in leitor.pages[:LIMITE_DE_PAGINAS])[:LIMITE_DE_TEXTO]
    except ArquivoInvalido:
        raise
    except Exception as erro:
        raise ArquivoInvalido("Não foi possível abrir o PDF.") from erro


LINHAS = (
    re.compile(r"(?<!\d)\d{5}[. ]?\d{5}\s*\d{5}[. ]?\d{6}\s*\d{5}[. ]?\d{6}\s*\d\s*\d{14}(?!\d)"),
    re.compile(r"(?<!\d)8\d{10}[- ]?\d(?:\s*\d{11}[- ]?\d){3}(?!\d)"),
)
CHAVE = re.compile(r"(?<![0-9A-Z])[0-9](?:\s?[0-9A-Z]){42}\s?[0-9](?![0-9A-Z])")


def _achar(padrao, texto):
    achado = re.search(padrao, texto, re.IGNORECASE)
    return achado[1] if achado else ""


def ler_texto(texto):
    """Só pega o que tem forma inconfundível. Nomes ficam para a IA ou para a pessoa."""
    linhas = [digitos.limpar(m[0]) for padrao in LINHAS for m in padrao.finditer(texto)]
    lidas = [(linha, lido) for linha in linhas if (lido := digitos.ler_linha(linha))]
    data, dinheiro = r"(\d{2}/\d{2}/\d{4})", r"(\d{1,3}(?:\.\d{3})*,\d{2})"
    if lidas:
        linha, lido = min(lidas, key=lambda par: len(par[1]["erros"]))
        return normalizar({
            "tipo": "boleto", "codigo": linha,
            "valor": _achar(r"valor\s+(?:do\s+)?documento\D{0,40}" + dinheiro, texto) or lido["valor"],
            "vencimento": _achar(r"vencimento\D{0,40}" + data, texto) or lido["vencimento"],
        })
    chaves = [chave for m in CHAVE.finditer(texto) if digitos.chave_valida(chave := digitos.limpar(m[0]))]
    if chaves:
        lida = digitos.ler_chave(chaves[0])
        return normalizar({
            "tipo": "nota", "codigo": chaves[0], "emitente_documento": lida["emitente"], "numero": lida["numero"],
            "valor": _achar(r"valor\s+total\s+da\s+nota\D{0,40}" + dinheiro, texto),
            "emissao": _achar(r"(?:data\s+d[ae]\s+)?emiss[ãa]o\D{0,40}" + data, texto),
        })
    return normalizar({"tipo": "boleto" if re.search("boleto|benefici[áa]rio", texto, re.IGNORECASE) else "nota"})
