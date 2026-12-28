"""Um arquivo SQLite com os documentos e os originais."""
import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path

TABELA = """CREATE TABLE IF NOT EXISTS documentos (
    id INTEGER PRIMARY KEY AUTOINCREMENT, nome TEXT NOT NULL, formato TEXT NOT NULL, conteudo BLOB NOT NULL, resumo TEXT NOT NULL UNIQUE,
    campos TEXT NOT NULL, origens TEXT NOT NULL, avisos TEXT NOT NULL,
    situacao TEXT NOT NULL DEFAULT 'conferir' CHECK (situacao IN ('conferir', 'aprovado', 'recusado')),
    criado_em TEXT NOT NULL DEFAULT (datetime('now', 'localtime')), decidido_em TEXT)"""


class Banco:
    def __init__(self, caminho):
        self.caminho = Path(caminho)
        self.caminho.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        with self.abrir() as c:
            c.execute(TABELA)

    @contextmanager
    def abrir(self):
        conexao = sqlite3.connect(self.caminho, timeout=10)
        conexao.row_factory = sqlite3.Row
        try:
            with conexao:
                yield conexao
        finally:
            conexao.close()

    @staticmethod
    def _montar(linha):
        return {**dict(linha), **{c: json.loads(linha[c]) for c in ("campos", "origens", "avisos")}}

    def listar(self, situacao=None):
        colunas = "id, nome, formato, campos, origens, avisos, situacao, criado_em, decidido_em"
        with self.abrir() as c:
            return [self._montar(x) for x in c.execute(
                f"SELECT {colunas} FROM documentos WHERE ?1 IS NULL OR situacao = ?1 ORDER BY id DESC", (situacao,))]

    def pegar(self, ident):
        with self.abrir() as c:
            linha = c.execute("SELECT * FROM documentos WHERE id = ?", (ident,)).fetchone()
        return self._montar(linha) if linha else None

    def guardar(self, nome, formato, conteudo, resumo, campos, origens, avisos):
        """Devolve (id, novo). O mesmo arquivo enviado de novo abre o que já existe."""
        with self.abrir() as c:
            # Procurar antes, na mesma transação, evita que um arquivo repetido gaste um número.
            c.execute("BEGIN IMMEDIATE")
            existente = c.execute("SELECT id FROM documentos WHERE resumo = ?", (resumo,)).fetchone()
            if existente:
                return existente["id"], False
            feito = c.execute("INSERT INTO documentos (nome, formato, conteudo, resumo, campos, origens, avisos) VALUES (?,?,?,?,?,?,?)",
                              (nome, formato, conteudo, resumo, *map(self._json, (campos, origens, avisos))))
            return feito.lastrowid, True

    @staticmethod
    def _json(dados):
        return json.dumps(dados, ensure_ascii=False)

    def repetido(self, ident, codigo):
        """Documento anterior, ou já aprovado, com o mesmo código. O primeiro enviado não é barrado pela cópia."""
        if not codigo:
            return None
        with self.abrir() as c:
            linha = c.execute("SELECT id FROM documentos WHERE json_extract(campos, '$.codigo') = ? AND id <> ? "
                              "AND (situacao = 'aprovado' OR situacao = 'conferir' AND id < ?) ORDER BY id LIMIT 1", (codigo, ident, ident)).fetchone()
        return linha["id"] if linha else None

    def corrigir(self, ident, campos, origens):
        with self.abrir() as c:
            return c.execute("UPDATE documentos SET campos = ?, origens = ? WHERE id = ? AND situacao = 'conferir'",
                             (self._json(campos), self._json(origens), ident)).rowcount == 1

    def decidir(self, ident, situacao, campos_vistos=None):
        """Aprova só se os dados ainda forem os que foram conferidos."""
        with self.abrir() as c:
            return c.execute("UPDATE documentos SET situacao = ?1, decidido_em = CASE ?1 WHEN 'conferir' THEN NULL ELSE datetime('now', 'localtime') END "
                             "WHERE id = ?2 AND (?3 IS NULL OR campos = ?3)",
                             (situacao, ident, self._json(campos_vistos) if campos_vistos else None)).rowcount == 1

    def apagar(self, ident):
        with self.abrir() as c:
            return c.execute("DELETE FROM documentos WHERE id = ? AND situacao <> 'aprovado'", (ident,)).rowcount == 1
