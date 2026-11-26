"""Bucle Claude Messages API con trazas, errores y aprobación de escritura."""
import json
import os
from time import perf_counter

import anthropic
from configuracion import ANTHROPIC_URL, CLAUDE, LOCAL, clave
from herramientas import DEFINICIONES, FUNCIONES

IDENTIFICAR = (
    "Si vas a usar cliente_id, tu primera llamada debe ser buscar_cliente con el nombre "
    "del negocio. Espera el resultado y copia su id numérico en la siguiente llamada. "
    "Si no hay coincidencia, pide el nombre correcto. "
)
SISTEMA = (
    "Eres agente de soporte técnico de Tostadero Retiro. " + IDENTIFICAR
    + "Haz una sola llamada a herramienta por paso. "
    "Si hay avería, registra una incidencia (alta si no pueden servir cafés). "
    "Consulta los pedidos reales. Si falta un dato, dilo y no inventes. "
    "Responde brevemente en español. Si se rechaza una acción, no la repitas."
)
CORREO = (
    "Restaurante Lumbre: la cafetera de dos grupos no calienta; hoy no podemos servir café. "
    "¿Cuándo llega el pedido pendiente?"
)
LIMITE = "Se ha alcanzado el límite de pasos. Escalo el caso a una persona."


def confirmar(nombre, datos):
    print(f"Solicitud de {nombre}: {datos}")
    return input("¿Aprobar registro de incidencia? [s/N] ").strip().lower() == "s"


class Agente:
    def __init__(self, max_pasos=8, sistema=SISTEMA, definiciones=DEFINICIONES,
                 aprobar=confirmar):
        self.max_pasos = max_pasos
        self.cliente = anthropic.Anthropic(base_url=ANTHROPIC_URL, api_key=clave(),
                                          max_retries=0, timeout=60)
        self.modelo = CLAUDE
        self.sistema = sistema
        self.aprobar = aprobar
        self.definiciones = [
            {"name": d["name"], "description": d["description"], "input_schema": d["parameters"]}
            for d in definiciones
        ]
        self.eventos = []

    def ejecutar(self, correo):
        self.eventos = []
        mensajes = [{"role": "user", "content": correo}]
        for paso in range(1, self.max_pasos + 1):
            inicio = perf_counter()
            respuesta = self.cliente.messages.create(
                model=self.modelo, max_tokens=650, system=self.sistema,
                messages=mensajes, tools=self.definiciones,
                extra_body={"temperature": 0} if LOCAL else None,
            )
            uso = respuesta.usage
            self.eventos.append(dict(evento="modelo", paso=paso, modelo=respuesta.model,
                id=respuesta.id, parada=respuesta.stop_reason, entrada=uso.input_tokens,
                entrada_cache_lectura=getattr(uso, "cache_read_input_tokens", None) or 0,
                entrada_cache_escritura=getattr(uso, "cache_creation_input_tokens", None) or 0,
                salida=uso.output_tokens, segundos=round(perf_counter()-inicio, 4)))
            mensajes.append({"role": "assistant", "content": respuesta.content})
            if respuesta.stop_reason != "tool_use":
                return "\n".join(b.text for b in respuesta.content if b.type == "text")
            salidas = []
            for bloque in respuesta.content:
                if bloque.type != "tool_use":
                    continue
                decision = None
                if bloque.name == "crear_incidencia":
                    decision = self.aprobar(bloque.name, bloque.input)
                if decision is False:
                    resultado = {"error": "Acción rechazada por una persona; no reintentar."}
                else:
                    try:
                        resultado = FUNCIONES[bloque.name](**bloque.input)
                    except Exception as exc:
                        resultado = {"error": str(exc)}
                error = isinstance(resultado, dict) and "error" in resultado
                self.eventos.append(dict(evento="herramienta", paso=paso, nombre=bloque.name,
                    argumentos=bloque.input, aprobada=decision, resultado=resultado))
                salidas.append({"type": "tool_result", "tool_use_id": bloque.id,
                                "content": json.dumps(resultado, ensure_ascii=False),
                                "is_error": error})
            mensajes.append({"role": "user", "content": salidas})
        self.eventos.append(dict(evento="limite", max_pasos=self.max_pasos))
        return LIMITE


if __name__ == "__main__":
    agente = Agente(max_pasos=int(os.getenv("MAX_PASOS", "8")))
    final = agente.ejecutar(CORREO)
    print(json.dumps(agente.eventos, indent=2, ensure_ascii=False))
    print(final)
