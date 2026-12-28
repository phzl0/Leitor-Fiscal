"""Telas do leitor. Feito para rodar só neste computador."""
import hashlib
import re
import secrets
from pathlib import Path
from urllib.parse import urlsplit

from dotenv import load_dotenv
from flask import Flask, Response, abort, flash, redirect, render_template, request, url_for

from . import ia
from .banco import Banco
from .campos import CAMPOS, DATAS, ROTULOS, VALORES, normalizar
from .conferencia import conferir, dia, reais
from .exportacao import comandos_rpa, planilha
from .extracao import ArquivoInvalido, formato, ler_texto, ler_xml, texto_do_pdf

PASTA = Path(__file__).resolve().parent.parent
LOCAIS = {"127.0.0.1", "localhost"}
ORIGENS = {"xml": "do XML", "texto": "do PDF", "ia": "lido pela IA", "voce": "digitado por você"}


def ler_arquivo(conteudo):
    """Devolve (formato, campos, origens, avisos)."""
    tipo = formato(conteudo)
    avisos = []
    if tipo == "application/xml":
        campos, avisos = ler_xml(conteudo)
        fonte = "xml"
    else:
        campos = ler_texto(texto_do_pdf(conteudo)) if tipo == "application/pdf" else normalizar({})
        fonte = "texto"
    return tipo, campos, {c: fonte for c in CAMPOS if campos[c]}, avisos


def valor_digitado(texto):
    """Quem digita 1.234 está escrevendo mil duzentos e trinta e quatro."""
    texto = texto.strip()
    return texto.replace(".", "") if re.fullmatch(r"(?:R\$\s*)?\d{1,3}(?:\.\d{3})+", texto) else texto


def criar_app(caminho_do_banco=None):
    app = Flask(__name__)
    app.secret_key = secrets.token_bytes(32)
    app.config.update(MAX_CONTENT_LENGTH=30 * 1024 * 1024, SESSION_COOKIE_SAMESITE="Strict")
    banco = Banco(caminho_do_banco or PASTA / "dados" / "leitor.db")
    app.jinja_env.filters.update(reais=reais, dia=dia, virgula=lambda v: v.replace('.', ','))

    @app.before_request
    def so_deste_computador():
        # Sem isso, um site aberto no navegador poderia ler ou enviar documentos por aqui.
        if urlsplit(f"//{request.host}").hostname not in LOCAIS:
            abort(403)
        if request.method == "POST" and request.headers.get("Origin") != request.host_url.rstrip("/"):
            abort(403)

    @app.after_request
    def proteger(resposta):
        resposta.headers.setdefault("Content-Security-Policy", "default-src 'none'; style-src 'self'; img-src 'self'; frame-src 'self'; "
                                    "form-action 'self'; base-uri 'none'; frame-ancestors 'none'")
        resposta.headers["X-Content-Type-Options"] = "nosniff"
        resposta.headers["Referrer-Policy"] = "same-origin"
        if request.endpoint != "static":
            resposta.headers["Cache-Control"] = "no-store"
        return resposta

    def pegar(ident):
        return banco.pegar(ident) or abort(404)

    def verificar(d):
        return conferir(d["campos"], d["avisos"], banco.repetido(d["id"], d["campos"]["codigo"]))

    @app.get("/")
    def inicio():
        documentos = banco.listar()
        for d in documentos:
            d["pior"] = next((nivel for nivel, _ in verificar(d) if nivel != "ok"), "ok")
        grupos = [("Para conferir", [d for d in documentos if d["situacao"] == "conferir"]),
                  ("Aprovados", [d for d in documentos if d["situacao"] == "aprovado"]),
                  ("Recusados", [d for d in documentos if d["situacao"] == "recusado"])]
        return render_template("inicio.html", grupos=grupos)

    @app.post("/enviar")
    def enviar():
        ids = []
        for arquivo in request.files.getlist("arquivos"):
            conteudo = arquivo.read()
            if not conteudo:
                continue
            try:
                tipo, campos, origens, avisos = ler_arquivo(conteudo)
            except ArquivoInvalido as erro:
                flash(f"{arquivo.filename}: {erro}")
                continue
            ident, novo = banco.guardar((arquivo.filename or "documento")[:200], tipo, conteudo, hashlib.sha256(conteudo).hexdigest(), campos, origens, avisos)
            if not novo:
                flash(f"{arquivo.filename} já tinha sido enviado. É o documento {ident}.")
            ids.append(ident)
        if not ids and not request.files.getlist("arquivos"):
            flash("Escolha pelo menos um arquivo.")
        return redirect(url_for("documento", ident=ids[0]) if len(ids) == 1 else url_for("inicio"))

    @app.get("/documento/<int:ident>")
    def documento(ident):
        d = pegar(ident)
        comandos = comandos_rpa(d["campos"]) if d["situacao"] == "aprovado" and d["campos"]["tipo"] == "nota" else ([], [])
        return render_template("documento.html", d=d, itens_conferidos=verificar(d), rotulos=ROTULOS, datas=DATAS, origens=ORIGENS,
                               com_ia=ia.disponivel() and d["formato"] != "application/xml", comandos=comandos)

    @app.get("/documento/<int:ident>/original")
    def original(ident):
        d = pegar(ident)
        tipo = "text/plain; charset=utf-8" if d["formato"] == "application/xml" else d["formato"]
        return Response(d["conteudo"], content_type=tipo, headers={
            "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; img-src 'self'; object-src 'self'; frame-ancestors 'self'"})

    @app.post("/documento/<int:ident>/salvar")
    def salvar(ident):
        d = pegar(ident)
        enviados = {c: valor_digitado(v) if c in VALORES else v for c, v in request.form.items() if c in (*CAMPOS, "tipo")}
        novos = normalizar({**d["campos"], **enviados})
        ilegiveis = [ROTULOS[c] for c in CAMPOS if request.form.get(c, "").strip() and not novos[c]]
        origens = {c: d["origens"].get(c, "voce") if novos[c] == d["campos"][c] else "voce" for c in CAMPOS if novos[c]}
        if not banco.corrigir(ident, novos, origens):
            flash("Reabra o documento antes de mudar os dados.")
        elif ilegiveis:
            flash("Não entendi: " + ", ".join(ilegiveis) + ". O campo ficou vazio.")
        else:
            flash("Dados salvos e conferidos de novo.")
        return redirect(url_for("documento", ident=ident))

    @app.post("/documento/<int:ident>/ler-com-ia")
    def ler_com_ia(ident):
        d = pegar(ident)
        if not ia.disponivel() or d["formato"] == "application/xml" or d["situacao"] != "conferir":
            abort(409)
        try:
            lido = ia.ler(d["conteudo"], d["formato"])
        except ia.FalhaNaLeitura as erro:
            flash(str(erro))
            return redirect(url_for("documento", ident=ident))
        # O que já veio do texto do PDF ou de uma pessoa vale mais que a leitura da IA.
        manter = {c for c in CAMPOS if d["campos"][c] and d["origens"].get(c) != "ia"}
        campos = {**lido, **{c: d["campos"][c] for c in manter}}
        if d["campos"]["codigo"] and "codigo" in manter:
            campos["tipo"] = d["campos"]["tipo"]
        origens = {c: d["origens"].get(c, "voce") if c in manter else "ia" for c in CAMPOS if campos[c]}
        diferentes = [ROTULOS[c] for c in CAMPOS if c in manter and lido[c] and lido[c] != d["campos"][c]]
        banco.corrigir(ident, campos, origens)
        flash("A IA terminou de ler. Compare com o original antes de aprovar.")
        if diferentes:
            flash("A IA leu outra coisa em: " + ", ".join(diferentes) + ". Mantive o que já estava.")
        return redirect(url_for("documento", ident=ident))

    @app.post("/documento/<int:ident>/decidir")
    def decidir(ident):
        d = pegar(ident)
        decisao = request.form.get("decisao")
        if decisao == "aprovado":
            if d["situacao"] != "conferir" or any(nivel == "erro" for nivel, _ in verificar(d)):
                flash("Ainda há erros. Corrija os dados ou recuse o documento.")
            elif not banco.decidir(ident, "aprovado", d["campos"]):
                flash("Os dados mudaram enquanto você conferia. Veja de novo.")
        elif decisao in ("recusado", "conferir"):
            banco.decidir(ident, decisao)
        else:
            abort(400)
        return redirect(url_for("documento", ident=ident))

    @app.post("/documento/<int:ident>/apagar")
    def apagar(ident):
        pegar(ident)
        if request.form.get("certeza") != "sim":
            flash("Marque a confirmação para apagar.")
            return redirect(url_for("documento", ident=ident))
        flash("Documento apagado." if banco.apagar(ident) else "Reabra o documento aprovado antes de apagar.")
        return redirect(url_for("inicio"))

    @app.get("/aprovados.csv")
    def aprovados():
        return Response(planilha(banco.listar("aprovado")), content_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": "attachment; filename=aprovados.csv"})

    @app.errorhandler(413)
    def grande(_):
        return render_template("erro.html", frase="Os arquivos passam de 30 MB. Envie menos de cada vez."), 413

    @app.errorhandler(404)
    def sumiu(_):
        return render_template("erro.html", frase="Este documento não existe."), 404

    return app


def main():
    load_dotenv(PASTA / ".env")
    print("Abra http://127.0.0.1:5050")
    criar_app().run(host="127.0.0.1", port=5050)
