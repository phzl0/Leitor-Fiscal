# Leitor Fiscal

> Lê notas fiscais e boletos, refaz as contas e mostra o que não fecha.

**Status:** beta para uso local · **Linguagem principal:** Python

![Tela de um boleto com o valor diferente do código](docs/tela.png)

## O que faz

Recebe o arquivo de uma nota fiscal ou de um boleto, extrai os dados e confere cada número por cálculo. O que não bate aparece na tela como erro. A aprovação é sempre de uma pessoa, e documento com erro não pode ser aprovado, nem por fora da tela.

## Principais recursos

| Documento | O que é conferido |
|---|---|
| Nota (NF-e e NFC-e) | Dígito da chave de acesso; CNPJ, número e mês da chave; quantidade vezes preço; soma dos produtos |
| Boleto bancário | Os quatro dígitos da linha; valor e vencimento escondidos no código; banco que recebe |
| Contas e impostos (48 números) | Dígitos de cada bloco, dígito geral e valor |
| Todos | CNPJ, inclusive o novo com letras, CPF e documento repetido |

Saídas:

- **Planilha (CSV)** com os documentos aprovados.
- **Comandos para o [RPA-Automation-Lab](https://github.com/phzl0/RPA-Automation-Lab)**, um por produto da nota aprovada, para colar no chat. O preço é o de custo.

## Como foi desenvolvido

A leitura e a conferência são etapas separadas: uma extrai os dados, a outra refaz as contas sem depender de como eles foram lidos.

1. **XML:** lido direto da estrutura do arquivo.
2. **PDF com texto:** o `pypdf` extrai o texto e o programa procura a chave ou a linha digitável, o valor e as datas. Os nomes são digitados na tela.
3. **Foto ou PDF escaneado:** os dados são digitados ou, se houver uma chave configurada, transcritos pela API Gemini no botão **Ler com IA**.
4. **Conferência:** regras fixas em Python, escritas a partir dos leiautes oficiais. Um número mal lido aparece como erro.
5. **Revisão e exportação:** a pessoa corrige, aprova e exporta.

O que já veio do arquivo ou da pessoa não é trocado pela transcrição da API.

**Regras usadas como referência**

- CNPJ com letras: [Receita Federal](https://www.gov.br/receitafederal/pt-br/centrais-de-conteudo/publicacoes/perguntas-e-respostas/cnpj/cnpj-alfanumerico.pdf)
- Contas e impostos: [leiaute FEBRABAN, versão 8](https://cmsarquivos.febraban.org.br/Arquivos/documentos/PDF/Layout%20-%20C%C3%B3digo%20de%20Barras%20-%20Vers%C3%A3o%208%20-%2011_05_2026.pdf)
- Boleto e fator de vencimento: [leiaute Santander, abril de 2025](https://cms.santander.com.br/sites/WPS/documentos/arq-cobranca-barras-port-jul22/25-05-06_134319_codigo-de+barras-santander-abril-2025-v36-ptbr.pdf)

## Tecnologias

| Camada | Ferramentas |
|---|---|
| Linguagens | Python, HTML e CSS |
| Aplicação web | Flask |
| Leitura de PDF | pypdf |
| Transcrição de imagem (opcional) | API Gemini |
| Banco de dados | SQLite |
| Testes | unittest e GitHub Actions |

## Estrutura

| Caminho | Responsabilidade |
|---|---|
| `leitor/extracao.py`, `leitor/campos.py` | Leitura dos arquivos e campos de cada documento |
| `leitor/digitos.py`, `leitor/conferencia.py` | Dígitos verificadores e contas |
| `leitor/ia.py` | Transcrição opcional pela API Gemini |
| `leitor/banco.py`, `leitor/exportacao.py` | Gravação e saídas |
| `leitor/web.py`, `leitor/templates/` | Telas |
| `exemplos/` | Documentos fictícios para testar |

## Como executar

```bash
git clone https://github.com/phzl0/Leitor-Fiscal.git
cd Leitor-Fiscal
python3 -m venv .venv
source .venv/bin/activate        # no Windows: .venv\Scripts\activate
pip install -r requirements.txt
python -m leitor
```

Abra http://127.0.0.1:5050 e envie um arquivo da pasta `exemplos/`.

Para ligar a transcrição de imagens, copie `.env.example` para `.env`, coloque a sua chave do Gemini e reinicie.

## Testes

```bash
python -m unittest
```

## Privacidade

- Os documentos ficam em `dados/leitor.db`, neste computador e sem criptografia. A pasta não vai para o Git.
- O programa só aceita acesso do próprio computador e não tem login.
- Nada é enviado para fora até você clicar em **Ler com IA**. Nesse caso, o arquivo inteiro vai para o Gemini. Na camada gratuita, o Google pode usar o conteúdo para melhorar os produtos dele.

## Limites

- As contas mostram número errado, não provam que o documento é verdadeiro. Um boleto falso pode ter todos os dígitos certos: confira o beneficiário antes de pagar.
- Não consulta a SEFAZ, a Receita nem o banco, e não valida a assinatura digital do XML.
- Lê até 10 páginas de cada PDF e 30 MB por envio.
- De nota parcelada, guarda só o primeiro vencimento.

## Autor

[phzl0](https://github.com/phzl0)
