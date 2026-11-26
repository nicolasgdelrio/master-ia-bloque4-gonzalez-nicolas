"""P3. Agente LangChain con checkpoint, aprobación y límite de llamadas."""
from uuid import uuid4

from langchain.agents import create_agent
from langchain.agents.middleware import HumanInTheLoopMiddleware, ModelCallLimitMiddleware
from langchain_anthropic import ChatAnthropic
from langchain_core.messages import AIMessage, ToolMessage
from langchain_core.tools import StructuredTool
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from configuracion import ANTHROPIC_URL, CLAUDE, clave
from herramientas import DEFINICIONES, FUNCIONES
from s3_agente import CORREO, SISTEMA, confirmar


def ejecutar(correo=CORREO, aprobar=confirmar, max_pasos=8):
    modelo = ChatAnthropic(model=CLAUDE, anthropic_api_url=ANTHROPIC_URL,
                          anthropic_api_key=clave(), max_tokens=650, temperature=0,
                          max_retries=0, timeout=60)
    herramientas = [
        StructuredTool.from_function(FUNCIONES[d["name"]], description=d["description"])
        for d in DEFINICIONES
    ]
    agente = create_agent(model=modelo, tools=herramientas, system_prompt=SISTEMA,
        middleware=[HumanInTheLoopMiddleware(interrupt_on={
            "crear_incidencia": {"allowed_decisions": ["approve", "reject"]}
        }), ModelCallLimitMiddleware(thread_limit=max_pasos)],
        checkpointer=InMemorySaver())
    config = {"configurable": {"thread_id": uuid4().hex}}
    estado = agente.invoke({"messages": [{"role": "user", "content": correo}]}, config)
    eventos = []
    vistos = set()
    while True:
        for mensaje in estado["messages"]:
            if mensaje.id in vistos:
                continue
            vistos.add(mensaje.id)
            if isinstance(mensaje, AIMessage):
                eventos.append(dict(evento="modelo" if mensaje.usage_metadata else "mensaje_grafo",
                    id=mensaje.id, modelo=mensaje.response_metadata.get("model"),
                    llamadas=mensaje.tool_calls, uso=mensaje.usage_metadata, texto=mensaje.text))
            elif isinstance(mensaje, ToolMessage):
                eventos.append(dict(evento="herramienta", nombre=mensaje.name,
                    llamada_id=mensaje.tool_call_id, resultado=mensaje.content))
        if not estado.get("__interrupt__"):
            return estado["messages"][-1].text, eventos
        decisiones = []
        for accion in estado["__interrupt__"][0].value["action_requests"]:
            ok = aprobar(accion["name"], accion["args"])
            eventos.append(dict(evento="decision_humana", accion=accion, aprobada=ok))
            decisiones.append({"type": "approve"} if ok else {"type": "reject",
                               "message": "Acción rechazada por una persona; no reintentar."})
        estado = agente.invoke(Command(resume={"decisions": decisiones}), config)


if __name__ == "__main__":
    import json
    final, eventos = ejecutar()
    print(json.dumps(eventos, ensure_ascii=False, indent=2))
    print(final)
