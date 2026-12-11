# Disparo de mensagens no WhatsApp: design

Tamanho: pequeno (um script Python e um Docker Compose). Status: aprovado em 27/11/2026.

## Intenção

Enviar uma mensagem individual para cada número de uma lista, com efeito parecido ao de uma lista de transmissão. Os números são contatos novos. A prioridade é reduzir o risco de banimento.

## Objetivos

- Enviar uma mensagem por vez, com intervalo aleatório de 45 a 60 segundos.
- Nunca enviar duas vezes para o mesmo número.
- Enviar o texto junto com as imagens da campanha (pedido de 27/11/2026, depois da aprovação).
- Rodar tudo em Docker.

## Fora do escopo

Painel web, envio de vídeo, áudio ou documento, leitura de respostas, descadastro automático e uso de vários chips.

## O que não pode acontecer

- Envio duplicado.
- Disparo continuar com o WhatsApp desconectado ou com falhas em sequência.
- Disparo acidental ao subir os containers.
- Lista de contatos ou chaves no git.

## Restrições

- A Evolution API no modo Baileys usa uma conexão não oficial, contrária aos termos do WhatsApp. Nenhuma configuração elimina o risco de banimento. Use um chip separado.
- A imagem fica fixada em `evoapicloud/evolution-api:v2.3.8`, a versão estável mais recente em 27/11/2026. A série 2.4, ainda em pré-lançamento, exige ativação de licença.
- A Evolution API precisa de PostgreSQL e Redis.
- O consentimento dos destinatários (LGPD) é responsabilidade de quem envia.
- O computador precisa ficar ligado e acordado durante o disparo.

## Abordagens

| Abordagem | Troca | Decisão |
|---|---|---|
| Lista de transmissão nativa | Só entrega a quem salvou o seu número; até 256 por lista | Descartada |
| API oficial (Cloud API) | Menor risco; exige conta Meta Business, template aprovado, autorização prévia e pagamento | Não escolhida |
| Envio individual via Evolution API | Alcança contatos novos sem custo por mensagem; risco de banimento | **Escolhida** |

Dentro da opção escolhida, um script único com SQLite atende um chip enviando cerca de uma mensagem por minuto. Uma fila com workers acrescentaria complexidade sem ganho.

## Funcionamento

### Containers

`evolution-api`, `postgres`, `redis` e `sender`. O `sender` fica em um profile do Compose, então `docker compose up -d` não dispara nada. A porta da API fica acessível só em `127.0.0.1:8080`.

### Arquivos em `data/` (fora do git)

- `contatos.csv`: coluna `numero` obrigatória; outras colunas, como `nome`, são opcionais. Separador `,` ou `;`.
- `mensagem.txt`: texto da mensagem. Colunas do CSV viram marcadores, como `{nome}`. Variações separadas por uma linha `---` são sorteadas a cada envio.
- `imagens/` (opcional): arquivos `.jpg`, `.jpeg`, `.png` ou `.webp`, de até 16 MB, Uma imagem só leva o texto como legenda (07/12/2026); com duas ou mais, o texto vai antes e as imagens seguem a ordem do nome. Outro formato na pasta é erro.
- `envios.db`: histórico dos envios.

### Uso

1. Abrir `http://localhost:8080/manager`, criar a instância e ler o QR code.
2. `simular`: mostra os números tratados e as mensagens, sem enviar.
3. `disparar`: envia para os contatos pendentes.
4. `relatorio`: gera `data/relatorio.csv`.

Cada comando roda com `docker compose run --rm sender <comando>`.

### Regras

- **Números:** só do Brasil, com DDD. Mantém só os dígitos; acrescenta `55` aos de 10 ou 11 dígitos; remove duplicados. Qualquer outro formato, inclusive estrangeiro, é listado como inválido (revisão final: na dúvida, não enviar).
- **Marcador vazio:** o sorteio usa só as variações que o contato consegue preencher. Se nenhuma servir, o contato é pulado e aparece no relatório.
- **Antes de cada envio:** confere a conexão da instância e se o número tem WhatsApp.
- **Imagens:** primeiro vai o texto, em mensagem própria; depois cada imagem, com 3 a 6 segundos entre as mensagens (ordem pedida em 27/11/2026, depois do primeiro teste). Se uma falhar depois de outra já ter sido entregue, o contato fica `incerto`. O limite diário conta contatos, não mensagens.
- **Intervalo:** sorteado entre `INTERVALO_MIN=45` e `INTERVALO_MAX=60`. Mínimo abaixo de 30 segundos é recusado.
- **Limite diário:** `LIMITE_DIARIO=100`, definido pelo dono do projeto (a proposta inicial era 30). Cerca de 1h30 de envio por dia, com mais risco de banimento.
- **Janela de envio:** das 09:00 às 20:00, horário de São Paulo. Fora da janela ou com o limite atingido, o script espera e continua sozinho.
- **Parada de segurança:** instância desconectada ou 3 falhas seguidas.
- **Estados:** `enviando`, `enviado`, `incerto`, `falhou` e `sem_whatsapp`. O estado é gravado antes do envio. Se o script cair ou a API não responder no meio, o contato fica `incerto` e não recebe de novo. Contatos `falhou` só são reenviados com `--retentar-falhas`.
- **Nova campanha:** renomear `data/envios.db` para começar um histórico novo.

### Configuração

Arquivo `.env` (fora do git), com um `.env.example` versionado: chave da API, nome da instância, senha do PostgreSQL, intervalo, limite e janela.

## Verificação

- Testes automatizados para tratamento de números, montagem da mensagem, histórico, janela e limite, e cliente da API, com uma API falsa. Nenhum teste envia mensagem real.
- Subir o Compose, conferir que a API responde e rodar `simular` com dados fictícios.
- O primeiro envio real é feito pelo dono do projeto, para o próprio número.

## A critério de quem implementar

Organização do código, bibliotecas auxiliares e textos das saídas no terminal.
