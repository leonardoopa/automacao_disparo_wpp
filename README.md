# Disparo de mensagens no WhatsApp

Envia uma mensagem individual, seguida de imagens opcionais, para cada número de uma lista, usando a
[Evolution API](https://github.com/evolution-foundation/evolution-api). Tudo roda em Docker.

## Antes de usar

- **Risco de banimento.** A Evolution API usa uma conexão não oficial, contrária aos termos do
  WhatsApp. Intervalo e limite reduzem o risco, mas não o eliminam. Use um chip separado, nunca o
  seu número principal. Em chip novo, comece com `LIMITE_DIARIO` entre 20 e 30.
- **Consentimento (LGPD).** Envie somente para quem pode receber a mensagem. A responsabilidade é
  de quem envia.
- **Computador ligado.** O envio para se o computador desligar ou suspender.

## 1. Preparação

Abra o Docker Desktop. Crie o arquivo de configuração:

```bash
cp .env.example .env
```

Preencha `EVOLUTION_API_KEY` e `POSTGRES_PASSWORD` no `.env`, cada um com o resultado de:

```bash
openssl rand -hex 24
```

A senha do PostgreSQL vale a partir da primeira subida. Não a troque depois.

## 2. Arquivos da campanha

Todos ficam em `data/`, pasta que o git ignora por inteiro. Crie a pasta e copie os modelos:

```bash
mkdir -p data/imagens && cp -n exemplos/contatos.csv exemplos/mensagem.txt data/
```

| Arquivo | Conteúdo |
|---|---|
| `data/contatos.csv` | Primeira linha com a coluna `numero`. Outras colunas, como `nome`, são opcionais. Separador `;` ou `,`. |
| `data/mensagem.txt` | Texto da mensagem. `{nome}` é trocado pela coluna `nome`. Uma linha só com `---` separa variações, sorteadas a cada contato. |
| `data/imagens/` | Opcional. JPG, PNG ou WEBP, até 16 MB, Com uma imagem só, o texto vai como legenda dela. Com duas ou mais, o texto vai primeiro e as imagens seguem na ordem do nome: use `01-`, `02-`. |

Os modelos ficam em `exemplos/` e vão para o git: não coloque dados reais neles.

No Excel, formate a coluna de números como **texto** antes de salvar, e salve como CSV UTF-8. Um
número exibido como `5,51E+12` perdeu dígitos e será rejeitado.

São aceitos números do Brasil com DDD, com ou sem o `55`. Qualquer outro formato, inclusive número
estrangeiro, aparece como inválido e não recebe.

## 3. Conectar o WhatsApp

```bash
docker compose up -d
```

1. Abra <http://localhost:8080/manager>.
2. Em **Server URL**, use `http://localhost:8080`. Em **API Key Global**, cole o valor de
   `EVOLUTION_API_KEY`.
3. Crie uma instância com o mesmo nome de `EVOLUTION_INSTANCE` (`disparo`), canal **Baileys**.
4. Leia o QR code no celular do chip: WhatsApp, **Aparelhos conectados**.

## 4. Simular

Mostra o que seria enviado, sem enviar nada:

```bash
docker compose run --rm --build sender simular
```

## 5. Testar com o seu número

Deixe em `contatos.csv` somente um número seu (diferente do chip que envia) e rode:

```bash
docker compose run --rm sender disparar
```

Confira a mensagem no celular. Depois volte a lista completa. O número de teste fica no histórico;
apague `data/envios.db` antes da campanha se quiser que ele receba de novo.

## 6. Disparar

Se já houve um disparo antes, remova o container parado. Sem isso o Docker recusa o nome.

```bash
docker rm disparo
```

Inicie o envio:

```bash
docker compose run -d --name disparo sender disparar
```

Acompanhar:

```bash
docker logs -f disparo
```

No Mac, impedir que o computador suspenda enquanto o envio roda (deixe ligado na tomada e com a
tampa aberta):

```bash
caffeinate -i docker wait disparo
```

Parar o envio:

```bash
docker stop disparo
```

Para continuar, rode de novo os dois comandos do início desta seção. Quem já recebeu não recebe
outra vez.

O envio respeita o intervalo, o limite diário e o horário. Fora do horário ou com o limite
atingido, o programa espera e continua sozinho.

### Parada de segurança

O envio para se o WhatsApp não estiver conectado ou se houver 3 falhas seguidas. Confira a
instância no manager, rode `docker rm disparo` e inicie o envio de novo. Logo depois de reiniciar o Docker, a conexão pode
levar alguns segundos para voltar.

## 7. Relatório

```bash
docker compose run --rm sender relatorio
```

Gera `data/relatorio.csv`, que abre no Excel.

| Status | Significado |
|---|---|
| `enviado` | A API aceitou todas as partes. |
| `incerto` | Pode ter chegado, inteira ou em parte. Não é reenviado; confira no celular. |
| `falhou` | Nada saiu. Reenvie com `docker compose run --rm sender disparar --retentar-falhas`. |
| `sem_whatsapp` | O número não tem WhatsApp. |
| `enviando` | Envio em andamento. Se o programa cair, vira `incerto`. |
| `pendente` | Ainda não enviado. |
| `pulado` | Falta um dado usado na mensagem. |
| `invalido` | Número fora do formato. |

## Quem responder SAIR

O programa não lê respostas. Anote quem pedir para sair e remova do CSV nas próximas campanhas.

## Nova campanha

O histórico `data/envios.db` impede reenvio. Para começar outra campanha, renomeie esse arquivo.
Sem o histórico, todos da lista recebem de novo.

## Desligar

```bash
docker compose down
```

A conexão e o histórico são mantidos. A opção `-v` apaga a conexão do WhatsApp.

## Desenvolvimento

```bash
docker build -q --target test -t disparo-test . && docker run --rm disparo-test pytest -q
```
