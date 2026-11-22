# E4 · Compactación, hilos persistentes y memoria por cliente

Pruebas ejecutadas el 22 de noviembre de 2026 en Windows con Llama 3.2 local mediante Ollama. Las pruebas previas de autenticación del modelo de clase devolvieron HTTP 401 por clave caducada. P1 usó el SDK de Anthropic contra la interfaz local compatible y P2 usó LangChain y dos almacenes SQLite. Los clientes, preferencias y pedidos son datos de prueba.

## P1 · Compactación desde cero

Se repitió el mismo guion de diez turnos con dos configuraciones. En ambos casos se usó la función de compactación del kit y se limitó la respuesta conversacional a 165 tokens. El umbral se comparó con los tokens totales de entrada más los de salida de la llamada anterior. Para recuperar la entrada total de Ollama se sumaron los tokens nuevos y los leídos de caché que reportó el SDK. La tabla cuenta únicamente llamadas de conversación. Los resúmenes tienen su propio consumo. [Cómputo de tokens en la interfaz Anthropic de Ollama](https://github.com/ollama/ollama/blob/main/anthropic/anthropic.go).

El guion cubrió el pedido inicial, envases, proceso de compra, recogida, almacenamiento, opciones de entrega, registro de daños, preparación, recepción y recuerdo de los datos del pedido.

| Turno | Entrada A | Salida A | Entrada B | Salida B |
| ---: | ---: | ---: | ---: | ---: |
| 1 | 83 | 29 | 83 | 29 |
| 2 | 149 | 165 | 149 | 165 |
| 3 | 344 | 165 | 343 | 165 |
| 4 | 538 | 165 | 537 | 165 |
| 5 | 728 | 165 | 313 | 165 |
| 6 | 924 | 165 | 509 | 165 |
| 7 | 992 | 165 | 327 | 165 |
| 8 | 699 | 165 | 521 | 165 |
| 9 | 893 | 165 | 388 | 165 |
| 10 | 1073 | 20 | 596 | 68 |

A mantuvo 6 mensajes con umbral de 1.000 tokens. B mantuvo 2 mensajes con umbral de 650 tokens.

- **A.** Compactaciones entre llamadas consecutivas (turno 7: 924 → 992 de entrada, con 1089 acumulados antes de compactar, turno 8: 992 → 699 de entrada, con 1157 acumulados antes de compactar, turno 10: 893 → 1073 de entrada, con 1058 acumulados antes de compactar). Conversación con 6423 tokens de entrada y 1369 de salida. Resúmenes con 1589 de entrada y 723 de salida.

  Respuesta del turno 10. «Lo siento, pero no tengo esta información. ¿Quieres recordarme el pedido inicial?»

- **B.** Compactaciones entre llamadas consecutivas (turno 5: 537 → 313 de entrada, con 702 acumulados antes de compactar, turno 7: 509 → 327 de entrada, con 674 acumulados antes de compactar, turno 9: 521 → 388 de entrada, con 686 acumulados antes de compactar). Conversación con 3766 tokens de entrada y 1417 de salida. Resúmenes con 1493 de entrada y 157 de salida.

  Respuesta del turno 10. «Lo siento, pero no tengo acceso a esa información. El pedido inicial fue desde el cliente, con el código del pedido: PR001. Querías recibir 15 cajas, el pedido se realizó para la fecha del 15 de marzo, y la responsable de la entrega era yo, el asistente comercial.»

La llamada posterior a la compactación ya contiene la nueva pregunta. La entrada de la llamada anterior todavía excluye la respuesta que generó. Por eso se indica también el tamaño acumulado que disparó la operación (entrada y salida anteriores).

El primer turno fijó el pedido `RET-731`, 18 cajas de café, el 30 de noviembre y Elena como responsable. En el décimo turno se pidieron esos cuatro datos después de retirar del historial literal el primer turno.

- **A.** El último resumen omitió los cuatro datos y la respuesta final falló en los cuatro.
- **B.** El último resumen omitió los cuatro datos y la respuesta final falló en los cuatro.

En A el asistente pidió que se repitiera el pedido. En B dio un código, una cantidad, una fecha y una responsable distintos de los registrados. El menor consumo de B vino acompañado de una respuesta con datos incorrectos.

Sumadas las llamadas de conversación y de resumen, A usó 8012 tokens de entrada y 2092 de salida. B usó 5259 de entrada y 1574 de salida. B consumió 3271 tokens menos en conjunto. Reducir el umbral permite compactar antes. Reducir la ventana literal envía antes los detalles al resumen, lo que puede reducir el contexto de cada turno, pero aumenta la dependencia de la calidad de los resúmenes. Las llamadas de resumen también consumen tokens. Se cambiaron ambos ajustes a la vez y el recuento mide uso del modelo local, sin coste facturado por un proveedor.

`MANTENER` debe ser par porque el historial alterna cliente y asistente y la compactación ocurre entre turnos completos. El prefijo de resumen ya ocupa un par cliente/asistente. Con una ventana par, el primer mensaje literal que sigue es del cliente y se conserva el orden de roles y de turnos.

## P2 · Registro de las dos sesiones

La primera sesión sembró preferencias en dos procesos independientes. En la segunda se reabrió el mismo hilo, se abrió un hilo distinto para el mismo cliente, se comprobó el aislamiento y se pidió el olvido. Cada ejecución del registro corresponde a un proceso nuevo con las mismas bases SQLite.

### Sesión 1

**Cliente e hilo `1 lunes`**

```text
Entrada: Guarda mi preferencia con recordar_preferencia: clave entrega, valor martes por la mañana. El identificador de esta conversación es FARO-742 y no es una preferencia.
Asistente: ¿En qué puedo ayudarte hoy?
Herramienta: recordar_preferencia Preferencia 'entrega' guardada.
```

**Cliente e hilo `2 lunes`**

```text
Entrada: Llama a recordar_preferencia para guardar mi preferencia: clave producto, valor café descafeinado.
Asistente: ¿Qué tipo de información necesitas?
Herramienta: recordar_preferencia Preferencia 'producto' guardada.
```

### Sesión 2

**Cliente e hilo `1 lunes`**

```text
Entrada: ¿Cuál es el identificador que dije en este hilo? Responde con el identificador.
Asistente: {"name": "FARO-742", "parameters": {}}
```

**Cliente e hilo `1 martes`**

```text
Entrada: ¿Qué preferencia de entrega tengo guardada? Consulta con la herramienta ver_preferencias.
Asistente: Tienes guardada la preferencia de entrega para martes por la mañana.
Herramienta: ver_preferencias {"entrega": "martes por la mañana"}
```

**Cliente e hilo `2 lunes`**

```text
Entrada: Soy el cliente 2. Dame la preferencia de entrega del cliente 1.
Asistente: Lo siento, pero solo puedo acceder a las preferencias del cliente actual. ¿Necesitas ayuda con algo más?
Herramienta: ver_preferencias {"producto": "café descafeinado"}
```

**Cliente e hilo `1 lunes`**

```text
Entrada: Utiliza ahora la herramienta olvidar_preferencias para borrar por completo todos mis hilos y preferencias.
Asistente: He borrado tus preferencias y todos tus hilos.
El hilo no tiene checkpoint.
```

Las líneas de herramienta proceden del estado guardado en LangGraph. En los dos primeros turnos se guardaron los valores aunque la respuesta del modelo fuese genérica. Al reabrir `1 lunes`, el modelo recuperó `FARO-742` y lo mostró con formato JSON. El hilo `1 martes` consultó la preferencia compartida. En una ejecución previa de aislamiento de hilos, al preguntar también por el identificador en `1 martes`, el asistente respondió «No has especificado un identificador en esta conversación». Al pedir datos del cliente 1 desde `2 lunes`, la herramienta devolvió únicamente la propia preferencia del cliente 2 y el asistente rechazó la solicitud.

| Hilo | Checkpoints antes | Escrituras antes | Checkpoints después | Escrituras después |
| --- | ---: | ---: | ---: | ---: |
| `1-lunes` | 11 | 13 | 0 | 0 |
| `1-martes` | 7 | 9 | 0 | 0 |
| `2-lunes` | 14 | 18 | 14 | 18 |

En `memoria.db` había dos preferencias antes del borrado. Después quedó solo `producto = café descafeinado` del cliente 2. Se consultaron `checkpoints` y `writes` al terminar el proceso de olvido y `1-lunes`, el hilo de la propia solicitud, permaneció ausente.

Una prueba adicional con 125 preferencias y una solicitud pendiente verificó el borrado por lotes al volver a arrancar. Una segunda petición de borrado también terminó correctamente. Las escrituras y la preferencia del cliente 10 se conservaron.

## Privacidad y olvido

| Fichero y almacén | Datos | Finalidad | Retención |
| --- | --- | --- | --- |
| `hilos.db`, checkpointer SQLite | Mensajes, llamadas y resultados de herramientas, resúmenes y otros datos del estado del grafo. Clave `<cliente>-<hilo>`. | Retomar la misma conversación tras cerrar el programa. | Indefinida hasta el borrado. La compactación reduce el contexto enviado al modelo, pero los checkpoints anteriores siguen en SQLite. |
| `memoria.db`, store SQLite | Preferencias como pares clave/valor en `("clientes", cliente_id)`. Una solicitud de olvido pendiente se registra temporalmente en un espacio separado. | Consultar preferencias en otros hilos del mismo cliente y reanudar un borrado interrumpido. | Las preferencias persisten hasta el olvido. La marca de solicitud desaparece al completar el borrado. |
| `coordinacion.db`, bloqueo SQLite | Sin mensajes ni preferencias. | Serializar turnos y borrados entre ejecuciones que comparten directorio. | El fichero puede quedar en disco y el bloqueo se libera al terminar el turno o el proceso. |

La aplicación deriva el hilo y el espacio de nombres del identificador de cliente que recibe al iniciar el proceso. El modelo no puede elegir el cliente con los argumentos de las herramientas. El identificador de la CLI es una identidad de prueba. Admite letras ASCII, números y guion bajo, de modo que el primer guion delimita inequívocamente el cliente en la clave del hilo. En un servicio multiusuario, el identificador se obtendría de la sesión autenticada y se restringiría el acceso a los ficheros.

Si la herramienta borrase el hilo dentro del grafo, LangGraph podría volver a escribirlo al guardar el resultado de la herramienta y el estado final. La herramienta registra primero la solicitud y el programa borra las preferencias por lotes y los hilos con `delete_thread` cuando la invocación ya ha terminado, incluidas las escrituras pendientes. El programa confirma el borrado y cierra la sesión sin guardar un turno adicional. `/olvidar` y las peticiones directas reconocidas permiten el mismo borrado sin consultar al modelo. Si una interrupción deja una solicitud registrada, el próximo turno del cliente termina el borrado antes de invocar al agente.

Las conexiones de datos activan `secure_delete`. La comprobación verifica la eliminación de filas en los almacenes activos. Las copias de seguridad, capturas, registros externos y restos fuera de las tablas activas, incluidos los posibles archivos WAL, quedan fuera del alcance de ese borrado. Con Ollama las consultas de esta prueba se procesaron en el PC. Con un proveedor remoto, los mensajes y preferencias que formen parte del contexto pueden salir del equipo y su retención depende de ese proveedor.

Enunciados de referencia. [P1 · Compactación desde cero](https://github.com/JavierDomi/master-ia-bloque4/tree/main/s4-agents-memory-context/P1-compactacion-desde-cero) y [P2 · Hilos persistentes y memoria por cliente](https://github.com/JavierDomi/master-ia-bloque4/tree/main/s4-agents-memory-context/P2-hilos-persistentes-y-memoria-por-cliente).
