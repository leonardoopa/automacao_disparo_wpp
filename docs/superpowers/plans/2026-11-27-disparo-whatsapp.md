# Disparo de mensagens no WhatsApp Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Enviar uma mensagem individual, com imagens opcionais, para cada número de um CSV pela Evolution API, com intervalo, limite diário e sem envio duplicado, tudo em Docker.

**Architecture:** Um pacote Python (`disparo/`) com módulos pequenos para configuração, contatos, mensagem, histórico SQLite, agenda, cliente HTTP e laço de envio, expostos por uma CLI. O Docker Compose sobe Evolution API, PostgreSQL e Redis; o serviço `sender` fica em um profile e só roda por comando explícito.

**Tech Stack:** Python 3.13, requests 2.34.2, tzdata 2026.6, pytest 9.2.0, SQLite, Docker Compose, Evolution API v2.3.8.

**Spec:** `docs/superpowers/specs/2026-11-27-disparo-whatsapp-design.md`

## Global Constraints

- Imagens: `python:3.13-slim`, `evoapicloud/evolution-api:v2.3.8`, `postgres:15-alpine`, `redis:7-alpine`.
- A porta da API é publicada só em `127.0.0.1:8080`.
- `docker compose up -d` nunca dispara mensagens.
- `INTERVALO_MIN=45`, `INTERVALO_MAX=60`; mínimo abaixo de 30 é recusado.
- `LIMITE_DIARIO=100`, contado em contatos. Janela das 09:00 às 20:00, `America/Sao_Paulo`.
- Imagens em `data/imagens/`: `.jpg .jpeg .png .webp`, até 16 MB, ordem do nome, texto como legenda da primeira, 3 a 6 s entre elas.
- Parada de segurança: instância diferente de `open` ou 3 falhas seguidas.
- Estados: `enviando`, `enviado`, `incerto`, `falhou`, `sem_whatsapp`.
- Nenhum número recebe duas vezes. Na dúvida, não reenviar.
- `.env` e o conteúdo de `data/` (exceto os arquivos `*.exemplo.*`) ficam fora do git.
- Textos exibidos ao usuário em português.
- Nenhum teste envia mensagem real nem acessa a rede.
- Testes rodam em Docker: `docker build -q --target test -t disparo-test . && docker run --rm disparo-test pytest <arquivo> -v` (abaixo: `TESTE <arquivo>`).
- Commits na branch `feat/disparo-whatsapp`, sem push.

## Review Focus

1. Número alterado pela planilha (notação científica, sufixo `.0`, zero à esquerda, `+` estrangeiro): rejeitar ou tratar, nunca produzir outro número. Task 2.
2. Mesma pessoa listada com e sem o nono dígito: recebe uma vez. Task 7.
3. Comando `disparar` executado duas vezes ao mesmo tempo: o segundo é recusado. Task 8.
4. Reinício logo após um envio: o intervalo continua valendo. Task 7.
5. Computador dorme durante a espera: ao acordar, não envia fora da janela. Task 7.

## Estrutura de arquivos

```
Dockerfile  docker-compose.yml  .env.example  .gitignore  .dockerignore
requirements.txt  requirements-dev.txt  pytest.ini  README.md
disparo/  __init__.py  __main__.py  config.py  contatos.py  mensagem.py
          historico.py  agenda.py  evolution.py  envio.py  relatorio.py
tests/    um test_<módulo>.py por módulo, mais test_cli.py
data/     contatos.exemplo.csv  mensagem.exemplo.txt
```

---

### Task 1: Base do projeto e configuração

**Files:**
- Create: `Dockerfile`, `requirements.txt`, `requirements-dev.txt`, `pytest.ini`, `.gitignore`, `.dockerignore`, `disparo/__init__.py`, `disparo/config.py`
- Test: `tests/test_config.py`

**Interfaces:**
- Produces: `class ConfigError(ValueError)`; `@dataclass(frozen=True) class Config` com `api_url: str`, `api_key: str`, `instancia: str`, `intervalo_min: int = 45`, `intervalo_max: int = 60`, `limite_diario: int = 100`, `janela_inicio: time = time(9, 0)`, `janela_fim: time = time(20, 0)`, `fuso: ZoneInfo = ZoneInfo("America/Sao_Paulo")`, `data_dir: Path = Path("/app/data")`; `carregar_config(env: Mapping[str, str]) -> Config`.
- Variáveis: `EVOLUTION_URL`, `EVOLUTION_API_KEY`, `EVOLUTION_INSTANCE` (obrigatórias); `INTERVALO_MIN`, `INTERVALO_MAX`, `LIMITE_DIARIO`, `JANELA_INICIO`, `JANELA_FIM` (`HH:MM`), `DATA_DIR`.

- [ ] **Step 1:** Criar a branch `feat/disparo-whatsapp`.
- [ ] **Step 2:** Criar o Dockerfile com os estágios `base` (instala `requirements.txt`, copia `disparo/`, `PYTHONUNBUFFERED=1`), `test` (instala `requirements-dev.txt`, copia `tests/` e `pytest.ini`) e `app` (último, `ENTRYPOINT ["python", "-m", "disparo"]`). `.dockerignore` exclui `data`, `.env`, `.git`, `docs`.
- [ ] **Step 3:** Escrever os testes.

```python
BASE = {"EVOLUTION_URL": "http://api:8080", "EVOLUTION_API_KEY": "chave-teste", "EVOLUTION_INSTANCE": "disparo"}

def test_padroes():
    c = carregar_config(BASE)
    assert (c.intervalo_min, c.intervalo_max, c.limite_diario) == (45, 60, 100)
    assert (c.janela_inicio, c.janela_fim) == (time(9, 0), time(20, 0))

@pytest.mark.parametrize("extra", [
    {"INTERVALO_MIN": "29"},
    {"INTERVALO_MIN": "61"},
    {"LIMITE_DIARIO": "0"},
    {"LIMITE_DIARIO": "cem"},
    {"JANELA_INICIO": "20:00", "JANELA_FIM": "09:00"},
    {"JANELA_INICIO": "9h"},
    {"EVOLUTION_API_KEY": ""},
])
def test_recusa(extra):
    with pytest.raises(ConfigError):
        carregar_config({**BASE, **extra})
```

- [ ] **Step 4:** `TESTE tests/test_config.py`. Esperado: FAIL por módulo ausente.
- [ ] **Step 5:** Implementar `config.py`. A mensagem de erro cita o nome da variável.
- [ ] **Step 6:** `TESTE tests/test_config.py`. Esperado: PASS.
- [ ] **Step 7:** Commit `feat: add project scaffold and configuration`.

### Task 2: Contatos

**Files:** Create `disparo/contatos.py`; Test `tests/test_contatos.py`

**Interfaces:**
- Produces: `Contato(numero: str, campos: dict[str, str])`; `Invalido(linha: int, valor: str, motivo: str)`; `ListaContatos(contatos: list[Contato], invalidos: list[Invalido], duplicados: int, colunas: set[str])`; `class ContatosError(ValueError)`; `normalizar_numero(bruto: str) -> str | None`; `ler_contatos(caminho: Path) -> ListaContatos`. Dataclasses congeladas.
- Regras: aceitar só dígitos, espaços, `+ - ( ) .`; remover um sufixo `.0`; sem `+` inicial, remover zeros à esquerda e prefixar `55` quando sobrarem 10 ou 11 dígitos; válido com 12 a 15 dígitos (com `+`, 8 a 15).
- CSV: `utf-8-sig`, com `cp1252` como alternativa; separador `;` se for mais frequente que `,` no cabeçalho; cabeçalhos em minúsculas e sem espaços nas pontas; `número` equivale a `numero`; duplicados mantêm a primeira linha; `campos["numero"]` é o número normalizado.

- [ ] **Step 1:** Escrever os testes.

```python
@pytest.mark.parametrize("bruto,esperado", [
    ("(11) 98765-4321", "5511987654321"),
    ("1133334444", "551133334444"),
    ("+55 11 98765-4321", "5511987654321"),
    ("011987654321", "5511987654321"),
    ("5511987654321.0", "5511987654321"),
    ("+1 415 555 2671", "14155552671"),
    ("5,51199E+12", None),
    ("11 98765-4321 / 11 91234-5678", None),
    ("987654321", None),
    ("", None),
])
def test_normalizar(bruto, esperado):
    assert normalizar_numero(bruto) == esperado

def test_ler_com_ponto_e_virgula_cp1252(tmp_path):
    p = tmp_path / "c.csv"
    p.write_bytes("Número;Nome\n11987654321;João\n(11) 98765-4321;Repetido\nabc;Ruim\n".encode("cp1252"))
    r = ler_contatos(p)
    assert [c.campos for c in r.contatos] == [{"numero": "5511987654321", "nome": "João"}]
    assert r.duplicados == 1
    assert [(i.linha, i.valor) for i in r.invalidos] == [(4, "abc")]
    assert r.colunas == {"numero", "nome"}
```

Também: `test_ler_com_virgula_e_bom` (arquivo `utf-8-sig`, separador `,`, 1 contato) e `test_sem_coluna_numero` / `test_arquivo_ausente` (ambos levantam `ContatosError`).

- [ ] **Step 2:** `TESTE tests/test_contatos.py`. Esperado: FAIL.
- [ ] **Step 3:** Implementar com o módulo `csv`.
- [ ] **Step 4:** `TESTE tests/test_contatos.py`. Esperado: PASS.
- [ ] **Step 5:** Commit `feat: add contact loading and phone normalization`.

### Task 3: Mensagem

**Files:** Create `disparo/mensagem.py`; Test `tests/test_mensagem.py`

**Interfaces:**
- Produces: `Imagem(nome: str, dados: bytes)` (dataclass congelada); `ler_imagens(pasta: Path) -> list[Imagem]`: ordem do nome; pasta ausente dá `[]`; arquivos ocultos são ignorados; extensão não suportada ou mais de 16 MB levanta `MensagemError`.
- Produces: `class MensagemError(ValueError)`; `ler_variacoes(caminho: Path) -> list[str]`; `validar(variacoes: list[str], colunas: set[str]) -> None`; `escolher(variacoes: list[str], campos: dict[str, str], rng: random.Random) -> str | None`.
- `escolher` sorteia entre as variações cujos marcadores têm valor não vazio e devolve o texto pronto; `None` se nenhuma servir. Marcador é `\{(\w+)\}`, sem diferenciar maiúsculas; outras chaves ficam intactas (não usar `str.format`). Leitura do arquivo com a mesma regra de codificação dos contatos.

- [ ] **Step 1:** Escrever os testes.

```python
def test_variacoes(tmp_path):
    p = tmp_path / "m.txt"
    p.write_text("Oi {nome}\n\nTudo bem?\n---\nOlá {Nome}!\n---\n", encoding="utf-8")
    assert ler_variacoes(p) == ["Oi {nome}\n\nTudo bem?", "Olá {Nome}!"]

def test_marcador_desconhecido():
    with pytest.raises(MensagemError, match="nmoe"):
        validar(["Oi {nmoe}"], {"numero", "nome"})

def test_preenche_e_preserva_chaves():
    assert escolher(["Olá {Nome} {}"], {"nome": "Ana"}, random.Random(1)) == "Olá Ana {}"

def test_so_usa_variacao_preenchivel():
    assert escolher(["Oi {nome}", "Oi!"], {"nome": " "}, random.Random(1)) == "Oi!"

def test_nenhuma_serve():
    assert escolher(["Oi {nome}"], {"nome": ""}, random.Random(1)) is None
```

Também: arquivo vazio ou ausente levanta `MensagemError`; `test_imagens_em_ordem` (`02.png` e `01.JPG` voltam como `01.JPG`, `02.png`, com os bytes; `.DS_Store` ignorado); `test_sem_pasta` (`[]`); `test_formato_nao_suportado` (`arte.heic`) e `test_imagem_grande` (16 MB + 1 byte) levantam `MensagemError`.

- [ ] **Step 2:** `TESTE tests/test_mensagem.py`. Esperado: FAIL.
- [ ] **Step 3:** Implementar.
- [ ] **Step 4:** `TESTE tests/test_mensagem.py`. Esperado: PASS.
- [ ] **Step 5:** Commit `feat: add message variations and placeholders`.

### Task 4: Histórico

**Files:** Create `disparo/historico.py`; Test `tests/test_historico.py`

**Interfaces:**
- Produces: `class Status(StrEnum)` com `ENVIANDO`, `ENVIADO`, `INCERTO`, `FALHOU`, `SEM_WHATSAPP`; `Registro(numero: str, jid: str | None, status: Status, detalhe: str, atualizado_em: datetime)`; `class Historico` com `__init__(caminho: Path)`, `gravar(numero: str, status: Status, quando: datetime, jid: str | None = None, detalhe: str = "") -> None`, `obter(numero: str) -> Registro | None`, `todos() -> list[Registro]`, `pode_enviar(numero: str, retentar_falhas: bool = False) -> bool`, `jid_ja_contatado(jid: str) -> bool`, `enviados_no_dia(dia: date) -> int`, `ultima_atividade() -> datetime | None`, `marcar_interrompidos() -> int`, `fechar() -> None`.
- `numero` é chave primária. `quando` tem fuso. `jid_ja_contatado` e `enviados_no_dia` consideram `enviando`, `enviado` e `incerto`. `jid=None` em uma regravação mantém o jid anterior. Toda gravação faz commit imediato.

- [ ] **Step 1:** Escrever os testes (`T = datetime(2026, 11, 27, 10, 0, tzinfo=ZoneInfo("America/Sao_Paulo"))`, banco em `tmp_path`):
  - `test_persiste`: gravar, fechar, reabrir; `obter` devolve o mesmo status, jid e `atualizado_em == T`.
  - `test_pode_enviar`: sem registro `True`; `FALHOU` dá `False`, e `True` com `retentar_falhas=True`; `ENVIANDO`, `ENVIADO`, `INCERTO` e `SEM_WHATSAPP` dão `False` mesmo com `retentar_falhas=True`.
  - `test_contagem_do_dia`: um registro de cada status em `T` e um `ENVIADO` no dia anterior; `enviados_no_dia(T.date()) == 3`.
  - `test_jid_ja_contatado`: `True` para `ENVIADO`, `False` para `FALHOU`.
  - `test_ultima_atividade`: `None` em banco vazio; depois, o maior `quando`.
  - `test_marcar_interrompidos`: um `ENVIANDO` vira `INCERTO`; retorna 1; os demais não mudam.
- [ ] **Step 2:** `TESTE tests/test_historico.py`. Esperado: FAIL.
- [ ] **Step 3:** Implementar com `sqlite3`; guardar o dia local em coluna própria.
- [ ] **Step 4:** `TESTE tests/test_historico.py`. Esperado: PASS.
- [ ] **Step 5:** Commit `feat: add send history`.

### Task 5: Agenda

**Files:** Create `disparo/agenda.py`; Test `tests/test_agenda.py`

**Interfaces:**
- Consumes: `Config`.
- Produces: `segundos_ate_liberar(agora: datetime, enviados_hoje: int, config: Config) -> float`; `sortear_intervalo(config: Config, rng: random.Random) -> float`.
- Retorna 0 dentro da janela (fim exclusivo) e abaixo do limite; senão, segundos até a próxima abertura (hoje, se ainda não abriu e há saldo; caso contrário, amanhã).

- [ ] **Step 1:** Testes parametrizados em 27/11/2026, limite 100: `(10:00, 0) == 0`; `(08:00, 0) == 3600`; `(20:00, 0) == 46800`; `(19:59, 99) == 0`; `(10:00, 100) == 82800`; `(08:00, 100) == 90000`. `sortear_intervalo`: 200 sorteios dentro de `[45, 60]`.
- [ ] **Step 2:** `TESTE tests/test_agenda.py`. Esperado: FAIL.
- [ ] **Step 3:** Implementar.
- [ ] **Step 4:** `TESTE tests/test_agenda.py`. Esperado: PASS.
- [ ] **Step 5:** Commit `feat: add sending window and daily limit`.

### Task 6: Cliente da Evolution API

**Files:** Create `disparo/evolution.py`; Test `tests/test_evolution.py`

**Interfaces:**
- Produces: `class ErroEvolution(Exception)`; `class EnvioIncerto(Exception)`; `NumeroWhatsApp(existe: bool, jid: str)`; `class ClienteEvolution` com `__init__(url: str, api_key: str, instancia: str, session: requests.Session | None = None, timeout: float = 30)`, `estado_conexao() -> str`, `verificar_numero(numero: str) -> NumeroWhatsApp`, `enviar_texto(destino: str, texto: str) -> None`, `enviar_imagem(destino: str, imagem: Imagem, legenda: str = "") -> None`.
- Contrato (v2.3.8), cabeçalho `apikey`, instância codificada na URL:
  - `GET /instance/connectionState/{instancia}` devolve `{"instance": {"instanceName": str, "state": str}}`. Qualquer falha: `"indisponivel"`.
  - `POST /chat/whatsappNumbers/{instancia}`, corpo `{"numbers": [numero]}`, devolve `[{"jid": str, "exists": bool, "number": str}]`. Qualquer falha ou resposta inesperada: `ErroEvolution`.
  - `POST /message/sendText/{instancia}`, corpo `{"number": destino, "text": texto}`, sucesso 200 ou 201. 4xx e `requests.ConnectTimeout`: `ErroEvolution`. 5xx, outro status e demais `RequestException`: `EnvioIncerto`.
  - `POST /message/sendMedia/{instancia}`, corpo `{"number": destino, "mediatype": "image", "media": <base64 sem prefixo>}` e `caption` só quando houver legenda; sem `fileName` nem `mimetype` (a API converte para JPEG). Mesma classificação de erros do `sendText`; timeout de 60 s.
- Nenhum método repete a chamada.

- [ ] **Step 1:** Testes com uma sessão falsa que registra `(método, url, headers, json)` e devolve resposta ou exceção programada: um teste de sucesso por método conferindo URL, `apikey` e corpo; `estado_conexao` com 404 e com `ConnectionError` dá `"indisponivel"`; `enviar_texto` parametrizado: 400 e `ConnectTimeout` levantam `ErroEvolution`, 500 e `ReadTimeout` levantam `EnvioIncerto`; `verificar_numero` com resposta `[]` levanta `ErroEvolution`; instância `"meu disparo"` aparece como `meu%20disparo`; `enviar_imagem` com e sem legenda confere URL e corpo.
- [ ] **Step 2:** `TESTE tests/test_evolution.py`. Esperado: FAIL.
- [ ] **Step 3:** Implementar.
- [ ] **Step 4:** `TESTE tests/test_evolution.py`. Esperado: PASS.
- [ ] **Step 5:** Commit `feat: add Evolution API client`.

### Task 7: Laço de envio

**Files:** Create `disparo/envio.py`; Test `tests/test_envio.py`

**Interfaces:**
- Consumes: tudo das Tasks 1 a 6.
- Produces: `@dataclass class Resumo` com `enviados`, `falhas`, `incertos`, `sem_whatsapp`, `pulados` (todos `int = 0`); `class ParadaDeSeguranca(Exception)`; `disparar(config: Config, contatos: list[Contato], variacoes: list[str], historico: Historico, cliente: ClienteEvolution, *, agora: Callable[[], datetime], dormir: Callable[[float], None], rng: random.Random, imagens: Sequence[Imagem] = (), retentar_falhas: bool = False, log: Callable[[str], None] = print) -> Resumo`.
- Algoritmo:
  1. `historico.marcar_interrompidos()`. `proximo` = `ultima_atividade() + sortear_intervalo`, ou agora se vazio.
  2. Para cada contato: ignorar se não `pode_enviar`; sem texto de `escolher`, contar `pulados`.
  3. Esperar em fatias de no máximo 60 s, recalculando a cada fatia `max(segundos_ate_liberar(...), proximo - agora())`.
  4. Estado diferente de `open`: levantar `ParadaDeSeguranca` sem gravar nada.
  5. `verificar_numero`. Inexistente: `SEM_WHATSAPP`. Erro: `FALHOU`. jid já contatado: contar `pulados`.
  6. Gravar `ENVIANDO` com jid; sem imagens, `enviar_texto(jid, texto)`; com imagens, `enviar_imagem` na ordem, a primeira com `legenda=texto`, dormindo `rng.uniform(3, 6)` entre elas. Gravar `ENVIADO`, `FALHOU` ou `INCERTO`. Falha depois de alguma parte entregue é sempre `INCERTO`, com detalhe `envio parcial: N de M`.
  7. Falhas (inclusive incertas e de verificação) somam no contador; um envio bem-sucedido zera. Em 3, levantar `ParadaDeSeguranca`.
  8. Depois de qualquer contato que chamou a API, redefinir `proximo = agora() + sortear_intervalo`.
- `log` informa cada resultado, o progresso e o horário de retomada quando a espera passa de 60 s.

- [ ] **Step 1:** Escrever testes com `Relogio` falso (`dormir` avança o relógio) e `ClienteFalso` (respostas programadas; guarda `(horário, jid, texto)`), começando às 10:00:

| Teste | Cenário | Asserções |
|---|---|---|
| `test_envia_com_intervalo` | 2 contatos | `enviados == 2`; 45 ≤ diferença entre envios ≤ 60 |
| `test_nao_reenvia` | rodar duas vezes | segunda: nenhum envio |
| `test_mesmo_jid_uma_vez` | `5511987654321` e `551187654321` com o mesmo jid | 1 envio, `pulados == 1` |
| `test_reinicio_respeita_intervalo` | `ENVIADO` gravado 5 s antes | primeiro envio ≥ 45 s após o registro |
| `test_acorda_fora_da_janela` | início 08:59; o primeiro `dormir` avança 12 h | todo envio entre 09:00 e 20:00, no dia seguinte |
| `test_limite_diario` | `limite_diario=2`, 3 contatos | terceiro envio no dia seguinte, ≥ 09:00 |
| `test_desconectado` | estado `close` | `ParadaDeSeguranca`; histórico vazio |
| `test_tres_falhas` | `ErroEvolution` sempre, 5 contatos | `ParadaDeSeguranca`; 3 registros `FALHOU` |
| `test_sucesso_zera_contador` | falha, falha, ok, falha, falha | termina sem exceção |
| `test_incerto_nao_reenvia` | `EnvioIncerto`, depois rodar com `retentar_falhas=True` | status `INCERTO`; nenhum novo envio |
| `test_retenta_falha` | `FALHOU`, depois `retentar_falhas=True` | status `ENVIADO` |
| `test_sem_whatsapp` | `existe=False` | status `SEM_WHATSAPP`; nenhum envio |
| `test_sem_campo` | `["Oi {nome}"]`, contato sem nome | `pulados == 1`; nenhuma chamada à API |
| `test_imagens_na_ordem` | 2 imagens | chamadas `(1ª, texto)`, `(2ª, "")`; 3 a 6 s entre elas; `enviados == 1` |
| `test_falha_primeira_imagem` | `ErroEvolution` na 1ª | `FALHOU` |
| `test_falha_segunda_imagem` | `ErroEvolution` na 2ª | `INCERTO`, detalhe `envio parcial: 1 de 2` |

- [ ] **Step 2:** `TESTE tests/test_envio.py`. Esperado: FAIL.
- [ ] **Step 3:** Implementar.
- [ ] **Step 4:** `TESTE tests/test_envio.py`. Esperado: PASS.
- [ ] **Step 5:** Commit `feat: add dispatch loop`.

### Task 8: CLI e relatório

**Files:** Create `disparo/__main__.py`, `disparo/relatorio.py`; Test `tests/test_cli.py`

**Interfaces:**
- Produces: `gerar_relatorio(lista: ListaContatos, variacoes: list[str], historico: Historico, destino: Path) -> Counter[str]`; `main(argv: list[str] | None = None, env: Mapping[str, str] | None = None) -> int`.
- Comandos: `simular`, `disparar [--retentar-falhas]`, `relatorio`. Arquivos em `data_dir`: `contatos.csv`, `mensagem.txt`, `imagens/`, `envios.db`, `relatorio.csv`, `disparo.lock`.
- Saída: 0 sucesso; 1 erro de configuração ou entrada (mensagem sem traceback); 2 `ParadaDeSeguranca`; 3 já há um disparo em andamento (`fcntl.flock` não bloqueante, mantido até o fim).
- Todos os comandos leem e validam contatos, mensagem e imagens antes de agir.
- `simular`: imprime cada número com a mensagem ou o motivo do pulo, os nomes das imagens na ordem de envio, os inválidos, os totais e a duração estimada em dias. Não cria o cliente HTTP.
- `relatorio.csv`: `utf-8-sig`, separador `;`, colunas `numero;nome;status;detalhe;atualizado_em`. Sem registro: `pendente`, ou `pulado` se nenhuma variação servir; linhas inválidas: `invalido`.

- [ ] **Step 1:** Testes com `env` apontando `DATA_DIR` para `tmp_path`:
  - `test_simular`: retorna 0; saída contém a mensagem preenchida e o número inválido; `envios.db` sem registros.
  - `test_marcador_errado`: retorna 1; saída contém `nmoe`; sem `Traceback`.
  - `test_sem_arquivo`: retorna 1; saída cita `contatos.csv`.
  - `test_disparo_concorrente`: com o `flock` de `disparo.lock` já tomado pelo teste, `main(["disparar"], env) == 3`.
  - `test_parada_segura`: `ClienteEvolution.estado_conexao` substituído para `"close"` e `disparo.envio.segundos_ate_liberar` substituído para retornar 0 (o teste não pode depender do relógio); retorna 2.
  - `test_relatorio`: um contato enviado, um pendente, um sem nome e um inválido geram os quatro status.
- [ ] **Step 2:** `TESTE tests/test_cli.py`. Esperado: FAIL.
- [ ] **Step 3:** Implementar. `disparar` usa `datetime.now(config.fuso)`, `time.sleep` e `random.Random()`.
- [ ] **Step 4:** `docker build -q --target test -t disparo-test . && docker run --rm disparo-test pytest -q`. Esperado: tudo PASS.
- [ ] **Step 5:** Commit `feat: add command line interface and report`.

### Task 9: Compose, exemplos, README e verificação

**Files:** Create `docker-compose.yml`, `.env.example`, `data/contatos.exemplo.csv`, `data/mensagem.exemplo.txt`; Modify `README.md`

**Interfaces:**
- Consumes: variáveis da Task 1, comandos da Task 8.
- Serviço `evolution-api`: `restart: unless-stopped`; porta `127.0.0.1:8080:8080`; volume para `/evolution/instances`; depende de `postgres` saudável (`pg_isready`) e de `redis`; ambiente: `SERVER_URL=http://localhost:8080`, `AUTHENTICATION_API_KEY=${EVOLUTION_API_KEY:?}`, `DATABASE_PROVIDER=postgresql`, `DATABASE_CONNECTION_URI=postgresql://evolution:${POSTGRES_PASSWORD:?}@postgres:5432/evolution?schema=evolution_api`, `CACHE_REDIS_ENABLED=true`, `CACHE_REDIS_URI=redis://redis:6379/6`, `CACHE_LOCAL_ENABLED=false`, `TELEMETRY_ENABLED=false`.
- `postgres` e `redis` (com `--appendonly yes`) com volumes nomeados e sem portas publicadas.
- Serviço `sender`: `build` com `target: app`; `profiles: ["envio"]`; `init: true`; `env_file: .env`; `EVOLUTION_URL=http://evolution-api:8080`; `DATA_DIR=/app/data`; volume `./data:/app/data`; depende de `evolution-api`.
- `.env.example`: chave e senha vazias, com a instrução `openssl rand -hex 24`; `EVOLUTION_INSTANCE=disparo` e os padrões das Global Constraints.
- `mensagem.exemplo.txt`: duas variações com `{nome}`, cada uma terminando em "Responda SAIR para não receber mais mensagens."

- [ ] **Step 1:** Criar Compose, `.env.example` e exemplos.
- [ ] **Step 2:** Escrever o README: aviso de banimento e de LGPD; preparação (`.env`, arquivos em `data/`); manager em `http://localhost:8080/manager`; `data/imagens/` com prefixos `01-`, `02-` para definir a ordem; `simular`; primeiro envio com o próprio número; `docker compose run -d --name disparo sender disparar`, `docker logs -f disparo`, `docker stop disparo`, `docker rm disparo`; `relatorio`; `docker compose build sender` após mudar o código; `caffeinate -i` no Mac; remover do CSV quem responder SAIR; nova campanha; significado dos estados.
- [ ] **Step 3:** Verificar com um `.env` de valores gerados na hora (com `JANELA_INICIO=00:00` e `JANELA_FIM=23:59`, para não depender do horário) e os exemplos copiados para `data/`. Não sobrescrever `.env`, `contatos.csv` ou `mensagem.txt` existentes.
  - `docker compose config -q`: sem saída.
  - `docker compose config --services`: não lista `sender`.
  - `docker compose up -d`, depois `curl -s http://127.0.0.1:8080/`: contém `Welcome to the Evolution API`.
  - `curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:8080/manager/`: `200`.
  - `docker compose run --rm --build sender simular`: mostra as mensagens dos dados fictícios.
  - Criar a instância `disparo` na API local (`POST /instance/create`, `integration: WHATSAPP-BAILEYS`) sem ler o QR code; `docker compose run --rm sender disparar`: sai com código 2 e não envia.
  - Com um container segurando o `flock` de `data/disparo.lock`, `disparar` em outro sai com código 3.
- [ ] **Step 4:** Remover a instância de teste e os arquivos criados só para a verificação; `docker compose down`.
- [ ] **Step 5:** Commit `feat: add docker compose setup and docs`.

O primeiro envio real é feito pelo dono do projeto, para o próprio número.
