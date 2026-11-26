"""Ejecuta P1–P4, conserva uso real y verifica escrituras en SQLite."""
import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

import herramientas
from configuracion import CLAUDE, CLASIFICADOR, GEMINI, LOCAL, NANO
from crear_bd import inicializar
from enrutador import Enrutador
from s2_extraer_correo import CASOS
from s3_agente import Agente, CORREO, IDENTIFICAR, SISTEMA, confirmar
from s3_agente_langchain import ejecutar as langchain

MODELOS_DIRECTOS = {"local": LOCAL} if LOCAL else {"gemini": GEMINI, "nano": NANO}


def guardar(carpeta, nombre, datos):
    ruta = carpeta / f"{nombre}.json"
    ruta.write_text(json.dumps(datos, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(nombre, datos.get("error") or "guardado", flush=True)


def incidencias():
    return herramientas.consulta("SELECT * FROM incidencias ORDER BY id")


def negar(nombre, argumentos):
    return False


def aprobar_demo(nombre, argumentos):
    return True


def ejecutar_caso(carpeta, nombre, correo, ejecutar, **condiciones):
    antes = incidencias()
    datos = dict(correo=correo, fecha_utc=datetime.now(timezone.utc).isoformat(), **condiciones)
    try:
        datos["respuesta"], datos["eventos"] = ejecutar(correo)
    except Exception as exc:
        datos["error"] = f"{type(exc).__name__}: {exc}"
    datos["incidencias_antes"] = antes
    datos["incidencias_despues"] = incidencias()
    datos["delta_incidencias"] = len(datos["incidencias_despues"]) - len(antes)
    guardar(carpeta, nombre, datos)
    return datos


def propio(carpeta, nombre, correo=CORREO, aprobar=negar, max_pasos=8,
           sistema=SISTEMA, definiciones=herramientas.DEFINICIONES):
    def ejecutar(texto):
        agente = Agente(max_pasos, sistema, definiciones, aprobar)
        return agente.ejecutar(texto), agente.eventos
    return ejecutar_caso(carpeta, nombre, correo, ejecutar, modelo=CLAUDE,
                         max_pasos=max_pasos, sistema=sistema, modo_aprobacion=aprobar.__name__,
                         descripcion_incidencia=next(d["description"] for d in definiciones
                                                    if d["name"] == "crear_incidencia"))


def p123(carpeta, aprobar):
    carpeta.mkdir(parents=True, exist_ok=True)
    p1 = propio(carpeta, "p1_aprobacion", aprobar=aprobar)
    rechazo = propio(carpeta, "p1_rechazo")
    corte = propio(carpeta, "p2_corte_2", aprobar=aprobar, max_pasos=2)
    for numero in range(1, 4):
        if "error" in corte or any(e["evento"] == "limite" for e in corte["eventos"]):
            break
        corte = propio(carpeta, f"p2_corte_2_repeticion_{numero}", aprobar=aprobar, max_pasos=2)
    definiciones = deepcopy(herramientas.DEFINICIONES)
    pregunta = "¿Revisáis las máquinas en agosto?"
    propio(carpeta, "p2_agosto_control", correo=pregunta)
    next(d for d in definiciones if d["name"] == "crear_incidencia")["description"] = (
        "Registra una avería concreta. Requiere aprobación humana."
    )
    propio(carpeta, "p2_agosto_sin_restriccion", correo=pregunta, definiciones=definiciones)
    propio(carpeta, "p2_sin_identificacion", sistema=SISTEMA.replace(IDENTIFICAR, ""))
    lc = ejecutar_caso(carpeta, "p3_langchain_aprobacion", CORREO,
                       lambda correo: langchain(correo, aprobar), modelo=CLAUDE,
                       modo_aprobacion=aprobar.__name__)
    lc_rechazo = ejecutar_caso(carpeta, "p3_langchain_rechazo", CORREO,
                               lambda correo: langchain(correo, negar), modelo=CLAUDE)
    return (
        p1["delta_incidencias"] == lc["delta_incidencias"] == 1
        and rechazo["delta_incidencias"] == lc_rechazo["delta_incidencias"] == 0
        and all("error" not in caso for caso in (p1, rechazo, lc, lc_rechazo))
    )


def total(eventos):
    llamadas = [e for e in eventos if e.get("evento") == "modelo" or "fase" in e]
    return dict(llamadas=len(llamadas),
        entrada=sum(e["entrada"] + e.get("entrada_cache_lectura", 0)
                    + e.get("entrada_cache_escritura", 0) for e in llamadas),
        salida=sum(e["salida"] for e in llamadas),
        segundos_modelo=round(sum(e["segundos"] for e in llamadas), 4))


def medir_caso(item):
    numero, (correo, esperado) = item
    caso = dict(caso=numero, correo=correo, esperado=esperado)
    try:
        agente = Agente(aprobar=negar)
        final = agente.ejecutar(correo)
        caso["base"] = dict(respuesta=final, eventos=agente.eventos, **total(agente.eventos))
        router = Enrutador()
        clasificacion = router.clasificar(correo)
        caso["clasificacion"] = clasificacion[0].model_dump()
        for etiqueta, modelo in MODELOS_DIRECTOS.items():
            if etiqueta == "nano" and caso["gemini"]["ruta"] == "agente":
                # El modelo directo no interviene en esta rama. Se reutiliza la misma medición.
                caso["nano"] = dict(caso["gemini"], reutilizada=True)
                continue
            ruta, final, eventos = router.atender(correo, modelo, clasificacion, negar)
            caso[etiqueta] = dict(ruta=ruta, respuesta=final, eventos=eventos, **total(eventos))
    except Exception as exc:
        caso["error"] = f"{type(exc).__name__}: {exc}"
    return caso


def p4(carpeta, trabajadores):
    carpeta.mkdir(parents=True, exist_ok=True)
    antes = incidencias()
    with ThreadPoolExecutor(max_workers=trabajadores) as grupo:
        filas = []
        for caso in grupo.map(medir_caso, enumerate(CASOS, 1)):
            guardar(carpeta, f'p4_{caso["caso"]:02}', caso)
            filas.append(caso)
    completos = [f for f in filas if "error" not in f]
    medicion = {}
    for etiqueta in ("base", *MODELOS_DIRECTOS):
        medicion[etiqueta] = {k: sum(f[etiqueta][k] for f in completos)
                              for k in ("llamadas", "entrada", "salida")}
    despues = incidencias()
    guardar(carpeta, "p4_resumen", dict(
        modelos=dict(agente=CLAUDE, clasificador=CLASIFICADOR, **MODELOS_DIRECTOS),
        completos=len(completos), total_casos=len(filas), totales=medicion,
        aciertos=sum(f["clasificacion"]["tipo"] == f["esperado"] for f in completos),
        escrituras=len(despues)-len(antes)))
    return len(completos) == len(filas) and antes == despues


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--salida", type=Path, default=Path("trazas") /
                        datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ"))
    parser.add_argument("--parte", choices=("p123", "p4", "todo"), default="todo")
    parser.add_argument("--trabajadores", type=int, default=4)
    parser.add_argument("--aprobar-demo", action="store_true",
                        help="Introduce un sí prefijado solo en la base temporal de evidencia.")
    args = parser.parse_args()
    original = herramientas.BD
    ok = True
    try:
        with TemporaryDirectory() as temp:
            herramientas.BD = Path(temp) / "demo.db"
            inicializar(herramientas.BD)
            if args.parte != "p4":
                ok = p123(args.salida, aprobar_demo if args.aprobar_demo else confirmar)
            if args.parte != "p123":
                ok = p4(args.salida, args.trabajadores) and ok
    finally:
        herramientas.BD = original
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
