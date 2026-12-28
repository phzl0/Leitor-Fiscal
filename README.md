# Leitor Fiscal

Lê notas fiscais e boletos, refaz as contas e mostra o que não fecha. A aprovação é sempre de uma pessoa.

![Tela de um boleto com o valor diferente do código](docs/tela.png)

## O que ele confere

| Documento | Contas |
|---|---|
| Nota (NF-e e NFC-e) | Dígito da chave de acesso; CNPJ, número e mês da chave; quantidade vezes preço; soma dos produtos |
| Boleto bancário | Os quatro dígitos da linha; valor e vencimento escondidos no código; banco que recebe |
| Contas e impostos (48 números) | Dígitos de cada bloco, dígito geral e valor |
| Todos | CNPJ, inclusive o novo com letras, CPF e documento repetido |

Documento com erro não pode ser aprovado, nem por fora da tela.

## Instalar

```bash
python3 -m venv .venv
source .venv/bin/activate        # no Windows: .venv\Scripts\activate
pip install -r requirements.txt
python -m leitor
```

Abra http://127.0.0.1:5050 e envie um arquivo da pasta `exemplos/`. Todos são fictícios.

## Como cada arquivo é lido

1. **XML:** direto, sem IA.
2. **PDF com texto:** o programa procura a chave ou a linha digitável, o valor e as datas. Nomes ficam para você ou para a IA.
3. **Foto ou PDF escaneado:** precisa da IA ou de digitação.

Para usar a IA, copie `.env.example` para `.env`, coloque a sua chave do Gemini e reinicie. Aparece o botão **Ler com IA**.

A IA só copia o que está impresso. Quem confere é o código, então um número mal lido aparece como erro. O que já veio do arquivo ou de você não é trocado pela leitura da IA.

## Saídas

- **Planilha (CSV)** com os aprovados.
- **Comandos para o [RPA-Automation-Lab](https://github.com/phzl0/RPA-Automation-Lab)**, um por produto da nota aprovada, para colar no chat. O preço é o de custo.

## Privacidade

- Os documentos ficam em `dados/leitor.db`, neste computador e sem criptografia. A pasta não vai para o Git.
- O programa só aceita acesso do próprio computador e não tem login.
- Nada é enviado para fora até você clicar em **Ler com IA**. Nesse caso, o arquivo inteiro vai para o Gemini. Na camada gratuita, o Google pode usar o conteúdo para melhorar os produtos dele.

## Limites

- As contas mostram número errado, não provam que o documento é verdadeiro. Um boleto falso pode ter todos os dígitos certos: confira o beneficiário antes de pagar.
- Não consulta a SEFAZ, a Receita nem o banco, e não valida a assinatura digital do XML.
- Lê até 10 páginas de cada PDF e 30 MB por envio.
- De nota parcelada, guarda só o primeiro vencimento.

## Regras usadas

- CNPJ com letras: [Receita Federal](https://www.gov.br/receitafederal/pt-br/centrais-de-conteudo/publicacoes/perguntas-e-respostas/cnpj/cnpj-alfanumerico.pdf)
- Contas e impostos: [leiaute FEBRABAN, versão 8](https://cmsarquivos.febraban.org.br/Arquivos/documentos/PDF/Layout%20-%20C%C3%B3digo%20de%20Barras%20-%20Vers%C3%A3o%208%20-%2011_05_2026.pdf)
- Boleto e fator de vencimento: [leiaute Santander, abril de 2025](https://cms.santander.com.br/sites/WPS/documentos/arq-cobranca-barras-port-jul22/25-05-06_134319_codigo-de+barras-santander-abril-2025-v36-ptbr.pdf)

## Testes

```bash
python -m unittest
```
