from __future__ import annotations

import sqlite3
import json
from datetime import date, datetime, timedelta


CALIFICACIONES = {
    0: "Otra vez",
    1: "Difícil",
    2: "Bien",
    3: "Fácil",
}


def _fila_progreso(conn: sqlite3.Connection, tipo: str, elemento_id: int):
    return conn.execute(
        """
        SELECT * FROM estudio_progreso
        WHERE tipo = ? AND elemento_id = ?
        """,
        (tipo, elemento_id),
    ).fetchone()


def calificar(
    conn: sqlite3.Connection,
    tipo: str,
    elemento_id: int,
    calificacion: int,
    hoy: date | None = None,
) -> dict:
    """Aplica SM-2 simplificado y persiste el resultado de inmediato."""
    if calificacion not in CALIFICACIONES:
        raise ValueError("Calificación SRS inválida")

    hoy = hoy or date.today()
    fila = _fila_progreso(conn, tipo, elemento_id)
    if fila:
        estado_anterior = {
            "repasos": int(fila["repasos"] or 0),
            "aciertos": int(fila["aciertos"] or 0),
            "fallos": int(fila["fallos"] or 0),
            "racha": int(fila["racha"] or 0),
            "nivel_dominio": int(fila["nivel_dominio"] or 0),
            "intervalo_dias": int(fila["intervalo_dias"] or 0),
            "facilidad": float(fila["facilidad"] or 2.5),
            "proximo_repaso": fila["proximo_repaso"],
            "ultimo_repaso": fila["ultimo_repaso"],
        }
        intervalo = int(fila["intervalo_dias"] or 0)
        nivel = int(fila["nivel_dominio"] or 0)
        racha = int(fila["racha"] or 0)
        facilidad = float(fila["facilidad"] or 2.5)
        repasos = int(fila["repasos"] or 0)
        aciertos = int(fila["aciertos"] or 0)
        fallos = int(fila["fallos"] or 0)
    else:
        estado_anterior = {
            "repasos": 0,
            "aciertos": 0,
            "fallos": 0,
            "racha": 0,
            "nivel_dominio": 0,
            "intervalo_dias": 0,
            "facilidad": 2.5,
            "proximo_repaso": None,
            "ultimo_repaso": None,
        }
        intervalo, nivel, racha, facilidad = 0, 0, 0, 2.5
        repasos, aciertos, fallos = 0, 0, 0

    if calificacion == 0:
        intervalo = 1
        nivel = max(0, nivel - 1)
        racha = 0
        facilidad = max(1.3, facilidad - 0.2)
        fallos += 1
    elif calificacion == 1:
        intervalo = max(1, int(max(1, intervalo) * 1.2))
        racha = 0
        facilidad = max(1.3, facilidad - 0.15)
        fallos += 1
    elif calificacion == 2:
        intervalo = {0: 1, 1: 3, 2: 7, 3: 16}.get(nivel, 35)
        nivel = min(5, nivel + 1)
        racha += 1
        aciertos += 1
    else:
        intervalo = max(4, int(max(1, intervalo) * 2.5))
        nivel = min(5, nivel + 1)
        racha += 1
        facilidad = min(2.8, facilidad + 0.15)
        aciertos += 1

    repasos += 1
    proximo = (hoy + timedelta(days=intervalo)).isoformat()
    ultimo = datetime.now().isoformat(timespec="seconds")

    conn.execute(
        """
        INSERT INTO estudio_progreso (
            tipo, elemento_id, repasos, aciertos, fallos, racha,
            nivel_dominio, intervalo_dias, facilidad, proximo_repaso, ultimo_repaso
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(tipo, elemento_id) DO UPDATE SET
            repasos = excluded.repasos,
            aciertos = excluded.aciertos,
            fallos = excluded.fallos,
            racha = excluded.racha,
            nivel_dominio = excluded.nivel_dominio,
            intervalo_dias = excluded.intervalo_dias,
            facilidad = excluded.facilidad,
            proximo_repaso = excluded.proximo_repaso,
            ultimo_repaso = excluded.ultimo_repaso
        """,
        (
            tipo, elemento_id, repasos, aciertos, fallos, racha,
            nivel, intervalo, facilidad, proximo, ultimo,
        ),
    )
    cursor = conn.execute(
        """
        INSERT INTO repaso_log (
            tipo, elemento_id, fecha, calificacion, intervalo_dias, facilidad, estado_anterior
        ) VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (
            tipo, elemento_id, hoy.isoformat(), calificacion, intervalo,
            facilidad, json.dumps(estado_anterior, ensure_ascii=False),
        ),
    )
    conn.commit()
    return {
        "log_id": cursor.lastrowid,
        "intervalo_dias": intervalo,
        "proximo_repaso": proximo,
        "nivel_dominio": nivel,
        "facilidad": facilidad,
    }


def deshacer_ultima(conn: sqlite3.Connection, tipo: str, elemento_id: int) -> bool:
    """Revierte la calificación más reciente restaurando su estado anterior."""
    log = conn.execute(
        """
        SELECT id, estado_anterior FROM repaso_log
        WHERE tipo = ? AND elemento_id = ?
        ORDER BY id DESC LIMIT 1
        """,
        (tipo, elemento_id),
    ).fetchone()
    if log is None:
        return False
    snapshot = None
    if log["estado_anterior"]:
        try:
            snapshot = json.loads(log["estado_anterior"])
        except (TypeError, json.JSONDecodeError):
            snapshot = None
    conn.execute("DELETE FROM repaso_log WHERE id = ?", (log["id"],))
    if snapshot is not None:
        if snapshot["repasos"] == 0:
            conn.execute(
                "DELETE FROM estudio_progreso WHERE tipo = ? AND elemento_id = ?",
                (tipo, elemento_id),
            )
        else:
            conn.execute(
                """
                INSERT INTO estudio_progreso (
                    tipo, elemento_id, repasos, aciertos, fallos, racha,
                    nivel_dominio, intervalo_dias, facilidad, proximo_repaso, ultimo_repaso
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(tipo, elemento_id) DO UPDATE SET
                    repasos = excluded.repasos,
                    aciertos = excluded.aciertos,
                    fallos = excluded.fallos,
                    racha = excluded.racha,
                    nivel_dominio = excluded.nivel_dominio,
                    intervalo_dias = excluded.intervalo_dias,
                    facilidad = excluded.facilidad,
                    proximo_repaso = excluded.proximo_repaso,
                    ultimo_repaso = excluded.ultimo_repaso
                """,
                (
                    tipo, elemento_id,
                    snapshot["repasos"], snapshot["aciertos"], snapshot["fallos"],
                    snapshot["racha"], snapshot["nivel_dominio"],
                    snapshot["intervalo_dias"], snapshot["facilidad"],
                    snapshot["proximo_repaso"], snapshot["ultimo_repaso"],
                ),
            )
    else:
        # Compatibilidad con filas antiguas sin instantánea.
        conn.execute(
            "UPDATE estudio_progreso SET repasos = max(0, repasos - 1) "
            "WHERE tipo = ? AND elemento_id = ?",
            (tipo, elemento_id),
        )
    conn.commit()
    return True
