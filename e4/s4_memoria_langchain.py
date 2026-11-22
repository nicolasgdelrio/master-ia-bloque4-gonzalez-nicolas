"""Asistente comercial con hilos persistentes y preferencias por cliente."""

import argparse
import os
import re
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from functools import cache
from pathlib import Path

from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain.agents.middleware import SummarizationMiddleware
from langchain.tools import ToolRuntime, tool
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.store.sqlite import SqliteStore

CONFIRMACION = "He borrado tus preferencias y todos tus hilos."
SISTEMA = """Eres el asistente comercial de Tostadero Retiro. Responde en español.
Consulta ver_preferencias al empezar un hilo y cuando el cliente pregunte por sus preferencias.
Guarda preferencias estables con recordar_preferencia cuando el cliente lo solicite.
Si solicita olvidar sus datos, llama únicamente a olvidar_preferencias.
Si solicita datos de otro cliente, responde que solo puedes acceder a los datos del cliente actual.
Después de usar una herramienta, comunica el resultado en español y no inventes resultados."""


@dataclass
class Contexto:
    cliente_id: str
    olvido_solicitado: bool = False

    @property
    def espacio(self) -> tuple[str, str]:
        return ("clientes", self.cliente_id)

    @property
    def pendientes(self) -> tuple[str, str]:
        return ("olvidos_pendientes", self.cliente_id)


def preferencias(store, espacio):
    resultado = {}
    while lote := store.search(espacio, limit=100, offset=len(resultado)):
        resultado.update((item.key, item.value["valor"]) for item in lote)
    return resultado


@tool
def recordar_preferencia(clave: str, valor: str, runtime: ToolRuntime[Contexto]) -> str:
    """Guarda una preferencia estable del cliente actual. Excluye datos sensibles y de pago."""
    if runtime.context.olvido_solicitado:
        return "Hay un borrado en curso."
    runtime.store.put(runtime.context.espacio, clave, {"valor": valor})
    return f"Preferencia '{clave}' guardada."


@tool
def ver_preferencias(runtime: ToolRuntime[Contexto]) -> dict:
    """Devuelve las preferencias guardadas exclusivamente para el cliente actual."""
    if runtime.context.olvido_solicitado:
        return {}
    return preferencias(runtime.store, runtime.context.espacio)


def solicitar_olvido(store, contexto):
    store.put(contexto.pendientes, "solicitud", {"pendiente": True})
    contexto.olvido_solicitado = True


@tool(return_direct=True)
def olvidar_preferencias(runtime: ToolRuntime[Contexto]) -> str:
    """Solicita el borrado completo de preferencias e hilos del cliente actual."""
    solicitar_olvido(runtime.store, runtime.context)
    return "Solicitud de borrado registrada."


def completar_olvido(store, checkpointer, contexto):
    while lote := store.search(contexto.espacio, limit=100):
        for item in lote:
            store.delete(contexto.espacio, item.key)

    checkpointer.setup()
    with checkpointer.cursor() as cursor:
        hilos = cursor.execute(
            "SELECT thread_id FROM checkpoints UNION SELECT thread_id FROM writes"
        ).fetchall()
    prefijo = f"{contexto.cliente_id}-"
    for (hilo,) in hilos:
        if hilo.startswith(prefijo):
            checkpointer.delete_thread(hilo)
    store.delete(contexto.pendientes, "solicitud")


def ejecutar_turno(texto, obtener_agente, config, contexto, store, checkpointer, coordinacion):
    # Serializa las escrituras y el borrado entre procesos que comparten las bases.
    with coordinacion:
        coordinacion.execute("BEGIN IMMEDIATE")
        if store.get(contexto.pendientes, "solicitud"):
            completar_olvido(store, checkpointer, contexto)
            return CONFIRMACION, True

        try:
            if texto.casefold().rstrip(".!") in {
                "/olvidar", "olvida mis datos", "olvidad mis datos", "olvida todos mis datos",
            }:
                solicitar_olvido(store, contexto)
            else:
                estado = obtener_agente().invoke(
                    {"messages": [{"role": "user", "content": texto}]},
                    config,
                    context=contexto,
                )
        finally:
            # LangGraph aún escribe checkpoints al procesar la salida de la herramienta.
            if contexto.olvido_solicitado:
                completar_olvido(store, checkpointer, contexto)
        if contexto.olvido_solicitado:
            return CONFIRMACION, True
        return estado["messages"][-1].text, False


def modelo_chat():
    if local := os.getenv("E4_OLLAMA_MODEL"):
        from langchain_openai import ChatOpenAI

        return ChatOpenAI(
            model=local, base_url="http://127.0.0.1:11434/v1", api_key="ollama",
            temperature=0, max_tokens=256, timeout=120, max_retries=0,
        )
    from langchain_anthropic import ChatAnthropic

    return ChatAnthropic(model=os.environ["ANTHROPIC_MODEL"], temperature=0, max_retries=0)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cliente_id")
    parser.add_argument("hilo")
    args = parser.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9_]+", args.cliente_id) or not args.hilo.strip():
        parser.error("El cliente debe usar letras ASCII, números o guion bajo y el hilo debe tener nombre.")

    archivo_env = Path.cwd() / ".env"
    load_dotenv(os.getenv("E4_ENV_FILE") or (archivo_env if archivo_env.is_file() else None))
    contexto = Contexto(args.cliente_id)
    config = {"configurable": {"thread_id": f"{args.cliente_id}-{args.hilo}"}}

    with (
        closing(sqlite3.connect("hilos.db", check_same_thread=False)) as hilos,
        closing(sqlite3.connect("memoria.db", isolation_level=None, check_same_thread=False)) as memoria,
        closing(sqlite3.connect("coordinacion.db", timeout=300)) as coordinacion,
    ):
        for conexion in (hilos, memoria):
            conexion.execute("PRAGMA secure_delete = ON")
            conexion.execute("PRAGMA busy_timeout = 300000")
        checkpointer = SqliteSaver(hilos)
        store = SqliteStore(memoria)
        store.setup()
        @cache
        def obtener_agente():
            modelo = modelo_chat()
            return create_agent(
                model=modelo,
                tools=[recordar_preferencia, ver_preferencias, olvidar_preferencias],
                system_prompt=SISTEMA,
                context_schema=Contexto,
                checkpointer=checkpointer,
                store=store,
                middleware=[SummarizationMiddleware(
                    model=modelo, trigger=("tokens", 3000), keep=("messages", 10),
                )],
            )

        while True:
            try:
                texto = input("Cliente: ").strip()
            except EOFError:
                break
            if not texto:
                break
            respuesta, borrado = ejecutar_turno(
                texto, obtener_agente, config, contexto, store, checkpointer, coordinacion,
            )
            print("Asistente:", respuesta)
            if borrado:
                break


if __name__ == "__main__":
    main()
