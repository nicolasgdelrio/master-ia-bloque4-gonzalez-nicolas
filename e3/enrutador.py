"""P4. Clasificador de E2 y respuesta directa por el adaptador de E1."""
from time import perf_counter

from configuracion import CLASIFICADOR, GEMINI, LOCAL, OPENAI_URL, clave
from openai import OpenAI
from llm_client import LLM
from s2_extraer_correo import con_openai
from s3_agente import Agente

SISTEMA_CONSULTAS = (
    "Responde en español como asistente de Tostadero Retiro. Usa solo los datos del correo. "
    "Si hace falta consultar stock, facturas, precios o envíos, indica que requieren verificación. "
    "No inventes datos, no confirmes acciones y no prometas plazos."
)


class Enrutador:
    def __init__(self):
        self.cliente = OpenAI(base_url=OPENAI_URL, api_key=clave(), max_retries=0, timeout=60)

    def clasificar(self, correo):
        inicio = perf_counter()
        resultado, uso = con_openai(correo, cliente=self.cliente, modelo=CLASIFICADOR,
                                    con_medicion=True, local=bool(LOCAL))
        uso.update(fase="clasificador", segundos=round(perf_counter()-inicio, 4))
        return resultado, uso

    def atender(self, correo, modelo=LOCAL or GEMINI, clasificacion=None, aprobar=None):
        resultado, uso = clasificacion or self.clasificar(correo)
        if resultado.tipo == "consulta":
            proveedor = "gemini" if modelo == GEMINI else "openai"
            respuesta = LLM(proveedor, modelo=modelo, cliente_chat=self.cliente).responder(
                SISTEMA_CONSULTAS, correo, max_tokens=950,
            )
            return "directa", respuesta.texto, [uso, dict(
                fase="directa", modelo=respuesta.modelo, entrada=respuesta.tokens_entrada,
                salida=respuesta.tokens_salida, segundos=round(respuesta.segundos,4),
                id=respuesta.id_respuesta, parada=respuesta.parada)]
        agente = Agente(**({"aprobar": aprobar} if aprobar is not None else {}))
        final = agente.ejecutar(correo)
        return "agente", final, [uso, *agente.eventos]
