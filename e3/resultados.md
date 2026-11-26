# E3 · Resultados de ejecución

Nicolás González del Río · 22 de noviembre de 2026

Las trazas contienen llamadas reales a Ollama, identificadores de respuesta, uso informado por las interfaces de modelo y resultados de SQLite. Las pruebas P1–P3 usaron `e3-llama32:latest`, que reutiliza los pesos de Llama 3.2 y cambia la plantilla de conversación para mantener visibles las herramientas tras cada resultado. P4 usó `llama3.2:latest` con su plantilla estándar para las tres etapas. OpenRouter devolvió HTTP 401 por clave caducada. Las cifras corresponden a los modelos locales. La comparación remota Gemini frente a GPT-5.4 Nano queda pendiente de una clave activa.

## P1 · Agente propio

| Caso | Llamadas al modelo | Nuevas incidencias en SQLite | Evidencia |
| --- | ---: | ---: | --- |
| Aprobación en demostración | 5 | 1 | [Traza P1 aprobada](trazas/p1_aprobacion.json) |
| Rechazo prefijado | 2 | 0 | [Traza P1 rechazada](trazas/p1_rechazo.json) |

Al aprobar, la primera propuesta tenía un ID nulo. SQLite la rechazó y el modelo buscó al cliente, obtuvo el ID 1 y registró la incidencia 1 con prioridad alta. Después consultó el pedido 101, cuyo estado era pendiente. La respuesta al cliente presentó la fecha que figuraba en el pedido como fecha de entrega sin disponer de ese dato. Al rechazar, el modelo propuso una escritura con argumentos incorrectos, recibió la denegación antes de que se ejecutara la herramienta, no la repitió y ofreció seguir consultando. Ambas decisiones eran entradas prefijadas de demostración. El modo interactivo solicita confirmación.

## P2 · Cinco experimentos

| Experimento | Observación | Evidencia |
| --- | --- | --- |
| 1. Correo de ejemplo | Secuencia observada: intento con ID nulo → búsqueda de Lumbre → incidencia alta → consulta de pedido → respuesta. Se creó una sola incidencia. La fecha de entrega afirmada carecía de respaldo. | [Correo de ejemplo](trazas/p1_aprobacion.json) |
| 2. Dos pasos | En la primera ejecución con la aprobación de referencia, el modelo cerró en la segunda llamada tras recibir un error de argumentos. En la repetición, la segunda llamada aún solicitó una herramienta y se devolvió el aviso de escalado al llegar al límite. Ambas ejecuciones dejaron cero incidencias nuevas. | [Cierre natural](trazas/p2_corte_2.json), [corte efectivo](trazas/p2_corte_2_repeticion_1.json) |
| 3. Rechazar | La herramienta de escritura quedó bloqueada. El modelo no volvió a solicitarla y ofreció alternativas, sin resolver por sí mismo el pedido. | [Rechazo](trazas/p1_rechazo.json) |
| 4. Quitar la restricción explícita y preguntar por agosto | Con la descripción original buscó un cliente y pasó una lista vacía a la consulta de pedidos. Con la descripción reducida usó el ID inventado 12345 y propuso una incidencia alta por «Falta de café», ajena al correo. La decisión de prueba impidió la escritura. | [Control](trazas/p2_agosto_control.json), [descripción reducida](trazas/p2_agosto_sin_restriccion.json) |
| 5. Quitar el paso de identificación | Propuso tres acciones en la primera respuesta. Aunque incluyó una búsqueda, envió el literal `buscar_cliente` como ID en las otras dos acciones sin esperar el número devuelto. La consulta quedó vacía y la escritura fue denegada. | [Sin paso de identificación](trazas/p2_sin_identificacion.json) |

Los cambios de P2 se aplicaron a copias de la configuración. Estas ejecuciones muestran fallos posibles con este modelo y estos correos. Con una muestra tan pequeña no se puede estimar su frecuencia.

## P3 · LangChain

La interrupción guardó el estado del grafo y permitió reanudarlo tras decidir. El caso aprobado realizó 5 llamadas y añadió una incidencia alta (ID 2). El caso rechazado realizó 4 y añadió cero. La primera propuesta aprobada falló la validación del ID. Tras consultar al cliente, la segunda propuesta usó el ID numérico y se ejecutó. La salida final aprobada dejó un marcador de fecha sin rellenar y la rechazada interpretó la fecha del pedido como fecha de entrega. Las trazas permiten comprobar la diferencia entre la respuesta del modelo y las escrituras reales.

- [LangChain con aprobación](trazas/p3_langchain_aprobacion.json)
- [LangChain con rechazo](trazas/p3_langchain_rechazo.json)

## P4 · Medición del enrutador

Mismos 18 correos ficticios y etiquetas previas de E2. Cada correo se ejecutó con el agente solo y con el clasificador seguido de respuesta directa o agente, según la categoría inferida. El clasificador usa el esquema de E2 y la respuesta directa usa el adaptador de E1. La base de E3 contiene datos reducidos de demostración. Se denegaron todas las solicitudes de escritura de ambos circuitos. El recuento suma cada respuesta de modelo, incluye el clasificador en el circuito enrutado y añade a la entrada del agente los tokens de caché informados por separado.

| Circuito | Llamadas | Entrada | Salida | Tokens totales |
| --- | ---: | ---: | ---: | ---: |
| Agente solo | 36 | 13.715 | 969 | 14.684 |
| Enrutador local | 46 | 9.743 | 2.493 | 12.236 |
| Enrutado menos agente solo | +10 | −3.972 | +1.524 | −2.448 |

Se redujo el total de tokens un 16,7 % y aumentaron las llamadas un 27,8 %. En los 8 correos derivados a la vía directa, las llamadas se mantuvieron en 16 y el total bajó de 6.556 a 2.555 tokens. En los otros 10, el circuito pasó de 20 a 30 llamadas y de 8.128 a 9.681 tokens. Los números miden consumo local, sin inferir coste facturado ni comparar modelos comerciales.

El clasificador acertó 14 de 18 etiquetas. Los casos 02, 04 y 07 tomaron la vía directa cuando debían pasar al agente por incluir averías. El caso 13 se etiquetó como pedido en vez de mixto y sí llegó al agente. El ahorro observado incluye tres derivaciones equivocadas, de modo que debe interpretarse junto con la calidad de clasificación. SQLite registró cero escrituras durante P4.

- [Resumen de P4](trazas/p4_resumen.json)
- Trazas individuales `trazas/p4_01.json` a `trazas/p4_18.json`, con respuesta, ruta, llamadas y tokens por correo.

## Conclusiones

El bucle propio permite seguir el intercambio en `s3_agente.py:52–90`, incluidos los errores como respuesta de herramienta y la decisión antes de modificar SQLite. LangChain concentra el límite y la pausa en el middleware y reanuda con `Command` en `s3_agente_langchain.py:25–54`. En las dos implementaciones, la aprobación y la escritura son hechos distintos: aceptar una propuesta mal formada no produjo una fila. Para evaluar la respuesta al usuario hay que comprobar sus afirmaciones contra los resultados de herramientas, especialmente cuando la base aporta una fecha de pedido y se pregunta por la entrega.

En P4, la rama de la línea 30 de `enrutador.py` hereda directamente los errores del clasificador. Las métricas de `ejecutar_evidencias.py:93–100` muestran un ahorro de tokens en esta muestra, con más llamadas y una pérdida de cobertura para ciertas averías. Una evaluación de producción tendría que medir el ahorro conservando la derivación correcta de esas incidencias.
