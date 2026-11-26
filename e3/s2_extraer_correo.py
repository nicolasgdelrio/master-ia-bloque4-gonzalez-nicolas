"""Esquema, clasificador OpenAI y correos de evaluación de E2 (entrega propia)."""
from typing import Literal
from pydantic import BaseModel, Field


class Linea(BaseModel):
    producto: str = Field(description='Producto tal y como lo menciona el cliente')
    cantidad: int = Field(description='Unidades o kilos pedidos')


class CorreoClasificado(BaseModel):
    tipo: Literal['pedido', 'incidencia', 'consulta', 'mixto']
    cliente: str | None = Field(description='Nombre del negocio si aparece; si no, null')
    lineas: list[Linea] = Field(description='Vacía si no hay pedido')
    urgente: bool
    resumen: str = Field(description='Una sola frase en español')


SISTEMA = 'Extraes información de correos de clientes de un distribuidor de café para hostelería.'

# Se conservan los seis casos iniciales. Etiquetas fijadas antes de ejecutar.
CASOS = [
    ('Necesito 20 kg del blend de hostelería para el viernes. Bar La Esquina.', 'pedido'),
    ('El molino hace un ruido raro desde ayer, ¿podéis venir?', 'incidencia'),
    ('¿Tenéis café descafeinado de especialidad?', 'consulta'),
    ('Mandadme 5 kg de Etiopía y, de paso, la cafetera gotea. Lumbre.', 'mixto'),
    ('URGENTE: sin café para mañana, 10 kg de blend. Hotel Prado Suites', 'pedido'),
    ('Buenas, ¿la factura de septiembre ya está emitida?', 'consulta'),
    ('Qué maravilla: otra vez el molino averiado. Así da gusto abrir el bar. Necesitamos que lo reparéis. Bar La Esquina.', 'incidencia'),
    ('Soy del Bar La Esquina. Enviadnos 4 kg de descafeinado. El Restaurante Lumbre nos recomendó vuestro café, pero este pedido es solo para nosotros.', 'pedido'),
    ('Hello, please send 6 kg of your house blend to Hotel Prado Suites next Monday. Thank you.', 'pedido'),
    ('Enviadme 3 kg de café de Etiopía. Gracias, Marta.', 'pedido'),
    ('Somos el Bar Inexistente. Queremos 2 kg de descafeinado.', 'pedido'),
    ('¿Cuál es el precio por kilo del blend y cuánto cuesta el envío? Panadería Ibiza.', 'consulta'),
    ('En Cafetería Atocha 12 la cafetera pierde agua. Además, enviadnos 8 kg de blend.', 'mixto'),
    ('No enviéis café todavía. Solo quiero saber si tenéis existencias de Etiopía. Restaurante Lumbre.', 'consulta'),
    ('El último pedido llegó con las bolsas rotas. Por favor, revisad la incidencia. Hotel Prado Suites.', 'incidencia'),
    ('Para Bar La Esquina: 2 kg de Etiopía y 3 kg de descafeinado, por favor.', 'pedido'),
    ('Soy de Cafetería Luna Azul. ¿Vendéis vasos compostables?', 'consulta'),
    ('Panadería Ibiza: enviad 0 kg de blend. Es la cantidad que figura en nuestra solicitud.', 'pedido'),
]


def con_openai(correo, *, cliente, modelo, con_medicion=False, local=False):
    if local:
        r = cliente.chat.completions.parse(model=modelo,
            messages=[{"role": "system", "content": SISTEMA}, {"role": "user", "content": correo}],
            response_format=CorreoClasificado, max_tokens=450, temperature=0)
        resultado = r.choices[0].message.parsed
        if resultado is None:
            raise ValueError("El modelo local no devolvió un objeto estructurado")
        if con_medicion:
            return resultado, dict(modelo=r.model, id=r.id, entrada=r.usage.prompt_tokens,
                                   salida=r.usage.completion_tokens)
        return resultado
    r = cliente.responses.parse(model=modelo, instructions=SISTEMA, input=correo,
                               text_format=CorreoClasificado, max_output_tokens=700)
    if r.output_parsed is None:
        raise ValueError("OpenAI no devolvió un objeto estructurado")
    if con_medicion:
        return r.output_parsed, dict(modelo=r.model, id=r.id, entrada=r.usage.input_tokens,
                                     salida=r.usage.output_tokens)
    return r.output_parsed
