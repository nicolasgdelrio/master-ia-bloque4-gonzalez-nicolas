# E3 · Agente de atención técnica

Nicolás González del Río · Tostadero Retiro S.L.

- [Comparación de una página](comparacion_E3.pdf)
- [Resultados, observaciones y método](resultados.md)
- [Trazas originales](trazas/) y [resumen de P4](trazas/p4_resumen.json)

## Ejecutar la práctica

Desde `e3/`, con el entorno Python 3.11 o posterior del bloque ya activado:

```powershell
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
```

Para reproducir P1–P3, abre Ollama con `llama3.2:latest` disponible. El `Modelfile` reutiliza sus pesos y mantiene las definiciones de herramientas disponibles después de cada respuesta de herramienta.

```powershell
ollama create e3-llama32 -f Modelfile
$env:E3_OLLAMA_MODEL = 'e3-llama32:latest'
python ejecutar_evidencias.py --parte p123
```

Responde `s` cuando el script solicite aprobar P1 y LangChain. `--aprobar-demo` introduce el sí de forma reproducible en la base temporal de demostración. Los casos de rechazo tienen una decisión negativa prefijada. Cada ejecución deja sus JSON en una carpeta con fecha dentro de `trazas/`.

La medición P4 incluida usa la plantilla estándar y el mismo modelo local en las tres etapas. P4 deniega las escrituras durante la evaluación.

```powershell
$env:E3_OLLAMA_MODEL = 'llama3.2:latest'
python ejecutar_evidencias.py --parte p4 --trabajadores 2
```

Para la variante remota, abre una sesión sin `E3_OLLAMA_MODEL` y configura `OPENROUTER_API_KEY` en el `.env` existente del bloque. Si está en otra carpeta, indica su ruta con `E3_ENV_FILE`. El conjunto remoto compara los caminos directos Gemini y GPT-5.4 Nano. Los archivos de evidencia de esta entrega corresponden a la ejecución local.

Para usar los agentes directamente con la base de demostración persistente:

```powershell
python crear_bd.py
python s3_agente.py
python s3_agente_langchain.py
```

## Código

| Práctica | Archivos |
| --- | --- |
| P1 y P2 | `s3_agente.py`, `herramientas.py`, `crear_bd.py` |
| P3 | `s3_agente_langchain.py` |
| P4 | `enrutador.py`, `s2_extraer_correo.py` (clasificador y correos de E2), `llm_client.py` (adaptador de E1) |
| Evidencias | `ejecutar_evidencias.py`, `tests/test_herramientas.py` |
