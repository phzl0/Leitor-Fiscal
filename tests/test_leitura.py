import unittest
from datetime import date
from decimal import Decimal

from leitor import digitos
from leitor.campos import ler_data, ler_valor, normalizar
from leitor.conferencia import conferir
from leitor.exportacao import comandos_rpa, planilha
from leitor.extracao import ArquivoInvalido, formato, ler_texto, ler_xml, texto_do_pdf
from tests.apoio import CNPJ, chave, linha, nota, pdf

HOJE = date(2026, 12, 28)


def niveis(campos, **opcoes):
    return [nivel for nivel, _ in conferir(campos, hoje=HOJE, **opcoes)]


class Digitos(unittest.TestCase):
    def test_exemplo_da_receita(self):
        self.assertTrue(digitos.cnpj_valido("12.ABC.345/01DE-35"))
        self.assertFalse(digitos.cnpj_valido("12.ABC.345/01DE-36"))
        self.assertTrue(digitos.cnpj_valido("11.222.333/0001-81"))
        self.assertFalse(digitos.cnpj_valido("00000000000000"))
        self.assertTrue(digitos.cpf_valido("529.982.247-25"))
        self.assertFalse(digitos.cpf_valido("529.982.247-24"))

    def test_exemplos_da_febraban(self):
        self.assertEqual(digitos._dv10("01230067896"), "3")
        self.assertEqual(digitos._dv11("01230067896"), "0")
        resto = "0000215048200974123220154098290108605940"
        self.assertEqual(digitos._dv10("822" + resto), "1")
        self.assertEqual(digitos._dv11("822" + resto), "0")

    def test_fator_volta_a_mil(self):
        self.assertEqual(digitos.data_do_fator(1156, date(2000, 12, 1)), date(2000, 12, 6))
        self.assertEqual(digitos.data_do_fator(9999, date(2025, 2, 1)), date(2025, 2, 21))
        self.assertEqual(digitos.data_do_fator(1002, HOJE), date(2025, 2, 24))
        self.assertIsNone(digitos.data_do_fator(0))

    def test_linha_bancaria_pega_qualquer_digito_trocado(self):
        certa = linha()
        lida = digitos.ler_linha(certa, HOJE)
        self.assertEqual((lida["erros"], lida["valor"], lida["vencimento"], lida["banco"]), ([], Decimal(320), "2027-01-13", "341"))
        for i, atual in enumerate(certa):
            trocada = certa[:i] + str((int(atual) + 1) % 10) + certa[i + 1:]
            self.assertTrue(digitos.ler_linha(trocada, HOJE)["erros"], i)

    def test_arrecadacao(self):
        # Exemplos oficiais: o segundo identificador muda o módulo.
        for identificador, dv in (("6", digitos._dv10), ("8", digitos._dv11)):
            corpo = "82" + identificador + "0000215048200974123220154098290108605940"
            barras = corpo[:3] + dv(corpo) + corpo[3:]
            escrita = "".join(barras[i:i + 11] + dv(barras[i:i + 11]) for i in range(0, 44, 11))
            lida = digitos.ler_linha(escrita)
            self.assertEqual((lida["erros"], lida["valor"]), ([], Decimal("21504.82")), identificador)
            self.assertTrue(digitos.ler_linha(escrita[:20] + str((int(escrita[20]) + 1) % 10) + escrita[21:])["erros"])

    def test_chave(self):
        self.assertTrue(digitos.chave_valida(chave()))
        self.assertFalse(digitos.chave_valida(chave()[:-1] + str((int(chave()[-1]) + 1) % 10)))
        self.assertEqual(digitos.ler_chave(chave()), {"ano_mes": "2026-12", "emitente": CNPJ, "modelo": "55", "numero": "118"})


class Leitura(unittest.TestCase):
    def test_valores_e_datas(self):
        for texto, valor in {"R$ 1.234,50": "1234.50", "1234.5": "1234.5", "": "", "abc": "", "NaN": "", "-5": "", "1e99": ""}.items():
            self.assertEqual(ler_valor(texto), valor, texto)
        self.assertEqual(ler_data("05/01/2027"), "2027-01-05")
        self.assertEqual(ler_data("31/02/2027"), "")

    def test_dados_estranhos_nao_quebram(self):
        for itens in (None, "x", ["x", None], [{"quantidade": {}}]):
            conferir(normalizar({"itens": itens, "valor": [], "emitente": {}}))

    def test_nota_certa(self):
        campos, avisos = ler_xml(nota())
        self.assertEqual((campos["emitente"], campos["valor"], campos["emissao"], len(campos["itens"])), ("Copiadora Luz & Cia", "320.00", "2026-12-20", 2))
        self.assertEqual((avisos, set(niveis(campos))), ([], {"ok"}))

    def test_nota_adulterada(self):
        self.assertIn("erro", niveis(ler_xml(nota(quantidade="3.0000"))[0]))
        for ch, frase in ((chave("11222333000181"), "outra empresa"), (chave(numero=119), "nota 119"), (chave(ano_mes="2611"), "mês")):
            self.assertIn(frase, conferir(ler_xml(nota(ch))[0], hoje=HOJE)[0][1])

    def test_nota_sem_autorizacao_avisa(self):
        self.assertIn("SEFAZ", ler_xml(nota(protocolo=""))[1][0])
        self.assertIn("não foi autorizada", ler_xml(nota(protocolo="302"))[1][0])

    def test_xml_perigoso_ou_errado(self):
        bomba = '<!DOCTYPE x [<!ENTITY a "aaaa"><!ENTITY b "&a;&a;">]>'
        for ruim in (nota(antes=bomba), nota(antes=bomba).decode().replace("UTF-8", "UTF-16").encode("utf-16"), b"<a>", b"<a/>"):
            with self.assertRaises(ArquivoInvalido):
                ler_xml(ruim)
        with self.assertRaises(ArquivoInvalido):
            formato(b"MZ programa")
        with self.assertRaises(ArquivoInvalido):
            texto_do_pdf(b"%PDF-1.4 quebrado")

    def test_boleto_em_pdf(self):
        c = linha()
        escrita = f"{c[:5]}.{c[5:10]} {c[10:15]}.{c[15:21]} {c[21:26]}.{c[26:32]} {c[32]} {c[33:]}"
        campos = ler_texto(texto_do_pdf(pdf(f"Beneficiário Copiadora Luz\nVencimento 13/01/2027\nValor do documento 320,00\n{escrita}")))
        self.assertEqual((campos["tipo"], campos["codigo"], campos["valor"], campos["vencimento"]), ("boleto", c, "320.00", "2027-01-13"))
        campos.update(emitente="Copiadora Luz", emitente_documento=CNPJ)
        self.assertEqual(set(niveis(campos)), {"ok"})

    def test_boleto_com_valor_trocado(self):
        campos = normalizar({"tipo": "boleto", "codigo": linha(), "valor": "32.00", "vencimento": "2027-01-14", "emitente": "x", "emitente_documento": CNPJ})
        frases = " ".join(f for n, f in conferir(campos, hoje=HOJE) if n == "erro")
        self.assertIn("O código cobra R$ 320,00, não R$ 32,00", frases)
        self.assertIn("13/01/2027", frases)

    def test_danfe_em_pdf(self):
        ch = chave()
        campos = ler_texto(" ".join(ch[i:i + 4] for i in range(0, 44, 4)) + "\nVALOR TOTAL DA NOTA\n1.320,00")
        self.assertEqual((campos["codigo"], campos["numero"], campos["valor"], campos["emitente_documento"]), (ch, "118", "1320.00", CNPJ))


class Saidas(unittest.TestCase):
    def test_planilha_sem_formula_e_sem_arredondar(self):
        campos = {**ler_xml(nota())[0], "emitente": "=HYPERLINK(1)"}
        texto = planilha([{"id": 1, "campos": campos}])
        self.assertIn("'=HYPERLINK", texto)
        self.assertIn("'" + chave(), texto)
        self.assertIn(";320,00;", texto)

    def test_comandos_do_rpa(self):
        campos = ler_xml(nota())[0]
        campos["itens"][1]["quantidade"] = "1.5"
        self.assertEqual(comandos_rpa(campos), (["Cadastre o produto Papel A4, SKU PAP-A4, 2 unidades, R$ 150,00."], ["Fita larga"]))


if __name__ == "__main__":
    unittest.main()
