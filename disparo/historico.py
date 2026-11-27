"""Histórico de envios em SQLite. É ele que impede envio duplicado."""

import sqlite3
from dataclasses import dataclass
from datetime import date, datetime
from enum import StrEnum
from pathlib import Path


class Status(StrEnum):
    ENVIANDO = "enviando"
    ENVIADO = "enviado"
    INCERTO = "incerto"
    FALHOU = "falhou"
    SEM_WHATSAPP = "sem_whatsapp"


# Estados em que a pessoa recebeu, ou pode ter recebido, a mensagem.
CONTATADOS = (Status.ENVIANDO, Status.ENVIADO, Status.INCERTO)
_MARCAS = ",".join("?" * len(CONTATADOS))
_COLUNAS = "numero, jid, status, detalhe, atualizado_em"


@dataclass(frozen=True)
class Registro:
    numero: str
    jid: str | None
    status: Status
    detalhe: str
    atualizado_em: datetime


def _registro(linha: tuple) -> Registro:
    numero, jid, status, detalhe, quando = linha
    return Registro(numero, jid, Status(status), detalhe, datetime.fromisoformat(quando))


class Historico:
    def __init__(self, caminho: Path):
        caminho.parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(caminho)
        with self._db:
            self._db.execute(
                """CREATE TABLE IF NOT EXISTS envios (
                    numero TEXT PRIMARY KEY,
                    jid TEXT,
                    status TEXT NOT NULL,
                    detalhe TEXT NOT NULL,
                    dia TEXT NOT NULL,
                    atualizado_em TEXT NOT NULL
                )"""
            )

    def gravar(
        self,
        numero: str,
        status: Status,
        quando: datetime,
        jid: str | None = None,
        detalhe: str = "",
    ) -> None:
        with self._db:
            self._db.execute(
                """INSERT INTO envios (numero, jid, status, detalhe, dia, atualizado_em)
                   VALUES (?, ?, ?, ?, ?, ?)
                   ON CONFLICT(numero) DO UPDATE SET
                       jid = COALESCE(excluded.jid, envios.jid),
                       status = excluded.status,
                       detalhe = excluded.detalhe,
                       dia = excluded.dia,
                       atualizado_em = excluded.atualizado_em""",
                (numero, jid, status.value, detalhe,
                 quando.date().isoformat(), quando.isoformat()),
            )

    def obter(self, numero: str) -> Registro | None:
        linha = self._db.execute(
            f"SELECT {_COLUNAS} FROM envios WHERE numero = ?", (numero,)
        ).fetchone()
        return _registro(linha) if linha else None

    def todos(self) -> list[Registro]:
        consulta = f"SELECT {_COLUNAS} FROM envios ORDER BY rowid"
        return [_registro(linha) for linha in self._db.execute(consulta)]

    def pode_enviar(self, numero: str, retentar_falhas: bool = False) -> bool:
        registro = self.obter(numero)
        if registro is None:
            return True
        return retentar_falhas and registro.status == Status.FALHOU

    def jid_ja_contatado(self, jid: str) -> bool:
        consulta = f"SELECT 1 FROM envios WHERE jid = ? AND status IN ({_MARCAS}) LIMIT 1"
        return self._db.execute(consulta, (jid, *CONTATADOS)).fetchone() is not None

    def enviados_no_dia(self, dia: date) -> int:
        consulta = f"SELECT COUNT(*) FROM envios WHERE dia = ? AND status IN ({_MARCAS})"
        return self._db.execute(consulta, (dia.isoformat(), *CONTATADOS)).fetchone()[0]

    def ultima_atividade(self) -> datetime | None:
        return max((r.atualizado_em for r in self.todos()), default=None)

    def marcar_interrompidos(self) -> int:
        with self._db:
            cursor = self._db.execute(
                "UPDATE envios SET status = ?, detalhe = ? WHERE status = ?",
                (Status.INCERTO.value, "interrompido durante o envio", Status.ENVIANDO.value),
            )
        return cursor.rowcount

    def fechar(self) -> None:
        self._db.close()
