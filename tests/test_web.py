import io
import json
import os
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest import mock

from leitor.web import criar_app
from tests.apoio import CNPJ, chave, linha, nota, pdf

ORIGEM = {"Origin": "http://localhost"}


class Telas(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.app = criar_app(Path(pasta.name, "t.db"))
        self.web = self.app.test_client()
        ambiente = mock.patch.dict(os.environ, {"GEMINI_API_KEY": ""})
        ambiente.start()
        self.addCleanup(ambiente.stop)

    def enviar(self, conteudo, nome="a.xml"):
        return self.web.post("/enviar", data={"arquivos": (io.BytesIO(conteudo), nome)}, headers=ORIGEM)

    def postar(self, caminho, **dados):
        return self.web.post(caminho, data=dados, headers=ORIGEM, follow_redirects=True).get_data(as_text=True)

    def test_da_leitura_a_aprovacao(self):
        self.assertEqual(self.enviar(nota()).location, "/documento/1")
        self.assertIn("Todas as contas fecham", self.web.get("/documento/1").get_data(as_text=True))
        self.assertNotIn("Papel", self.web.get("/aprovados.csv").get_data(as_text=True))
        self.assertIn("SKU PAP-A4", self.postar("/documento/1/decidir", decisao="aprovado"))
        self.assertIn("Copiadora Luz", self.web.get("/aprovados.csv").get_data(as_text=True))
        self.assertIn("Reabra", self.postar("/documento/1/salvar", valor="1"))
        self.assertIn("Reabra", self.postar("/documento/1/apagar", certeza="sim"))
        self.assertIn("320,00", self.web.get("/documento/1").get_data(as_text=True))

    def test_erro_impede_aprovar_mesmo_sem_o_botao(self):
        self.enviar(nota(quantidade="3.0000"))
        self.assertNotIn('value="aprovado"', self.web.get("/documento/1").get_data(as_text=True))
        self.assertIn("Ainda há erros", self.postar("/documento/1/decidir", decisao="aprovado"))

    def test_repetido(self):
        self.enviar(nota())
        self.assertEqual(self.enviar(nota()).location, "/documento/1")
        self.enviar(nota() + b"<!-- outra copia -->")
        self.assertIn("já foi enviado: é o de número 1", self.web.get("/documento/2").get_data(as_text=True))
        self.assertNotIn("já foi enviado", self.web.get("/documento/1").get_data(as_text=True))
        self.postar("/documento/1/decidir", decisao="recusado")
        self.assertNotIn("já foi enviado", self.web.get("/documento/2").get_data(as_text=True))

    def test_corrigir_a_mao(self):
        self.enviar(pdf("Boleto\n" + linha()), "b.pdf")
        pagina = self.postar("/documento/1/salvar", emitente="<b>Loja</b>", emitente_documento=CNPJ, valor="1.320", vencimento="2027-01-13")
        self.assertIn("&lt;b&gt;Loja", pagina)
        self.assertIn("não R$ 1.320,00", pagina)
        self.assertIn("digitado por você", pagina)
        self.assertIn("Não entendi: Valor total", self.postar("/documento/1/salvar", valor="muito"))

    def test_outros_sites_nao_entram(self):
        self.enviar(nota())
        for cabecalhos in ({}, {"Origin": "https://ruim.example"}, {"Origin": "null"}):
            self.assertEqual(self.web.post("/documento/1/decidir", data={"decisao": "recusado"}, headers=cabecalhos).status_code, 403)
        self.assertEqual(self.web.get("/", headers={"Host": "ruim.example"}).status_code, 403)

    def test_original_xml_nao_vira_pagina(self):
        self.enviar(nota())
        resposta = self.web.get("/documento/1/original")
        self.assertTrue(resposta.content_type.startswith("text/plain"))
        self.assertEqual(resposta.headers["X-Content-Type-Options"], "nosniff")

    def test_arquivo_invalido_e_apagar(self):
        self.enviar(b"MZ", "virus.exe")
        self.assertIn("Envie um XML", self.web.get("/").get_data(as_text=True))
        self.enviar(nota())
        self.assertIn("Marque a confirmação", self.postar("/documento/1/apagar"))
        self.assertIn("Documento apagado", self.postar("/documento/1/apagar", certeza="sim"))
        self.assertEqual(self.web.get("/documento/1").status_code, 404)

    def test_ia_com_o_sdk_real(self):
        recebidos, estado = [], {"codigo": 200}
        lido = {"tipo": "boleto", "emitente": "Copiadora Luz", "emitente_documento": CNPJ, "valor": "32.00", "codigo": chave(), "itens": []}

        class Gemini(BaseHTTPRequestHandler):
            def do_POST(self):
                recebidos.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
                corpo = json.dumps({"candidates": [{"content": {"role": "model", "parts": [{"text": json.dumps(lido)}]}}]}).encode()
                self.send_response(estado["codigo"])
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(corpo)))
                self.end_headers()
                self.wfile.write(corpo)

            def log_message(self, *_):
                pass
        servidor = HTTPServer(("127.0.0.1", 0), Gemini)
        threading.Thread(target=servidor.serve_forever, daemon=True).start()
        self.addCleanup(servidor.server_close)
        self.addCleanup(servidor.shutdown)
        self.enviar(pdf(linha()), "b.pdf")
        self.assertNotIn("Ler com IA", self.web.get("/documento/1").get_data(as_text=True))
        with mock.patch.dict(os.environ, {"GEMINI_API_KEY": "teste", "GOOGLE_GEMINI_BASE_URL": f"http://127.0.0.1:{servidor.server_port}"}):
            self.assertIn("Ler com IA", self.web.get("/documento/1").get_data(as_text=True))
            self.assertEqual(recebidos, [])  # nada sai do computador antes do clique
            pagina = self.postar("/documento/1/ler-com-ia")
            self.assertIn("Copiadora Luz", pagina)
            self.assertIn("lido pela IA", pagina)
            # O valor e a linha vieram do PDF e continuam; a divergência aparece.
            self.assertIn(linha(), pagina)
            self.assertIn("A IA leu outra coisa em: Valor total, Chave ou linha digitável", pagina)
            self.assertIn("application/pdf", json.dumps(recebidos[0]["contents"][0]["parts"][0]))
            estado["codigo"] = 403
            self.assertIn("recusou a chave", self.postar("/documento/1/ler-com-ia"))


if __name__ == "__main__":
    unittest.main()
