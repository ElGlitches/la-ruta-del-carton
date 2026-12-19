"""Consulta de datos a la API REST pública de datos.gob.cl (plataforma CKAN).

Se usan dos consultas GET:
  1. package_show      -> obtiene el recurso activo (datastore_active) de cada año.
  2. datastore_search  -> descarga los registros por páginas (limit/offset),
                          filtrando en el servidor el subcapítulo LER de envases.

Incluye además respaldo local en formato JSON para tolerar caídas temporales
del portal datos.gob.cl sin interrumpir el funcionamiento de la aplicación.
"""
from datetime import datetime, timezone
import json
from pathlib import Path
import re

import pandas as pd
import requests

URL_API = "https://datos.gob.cl/api/3/action"
ESPERA_MAXIMA = 45           # segundos por consulta HTTP
REGISTROS_POR_PAGINA = 10000
RUTA_RESPALDO = Path(__file__).resolve().parent / "data" / "respaldo_envases.json"

# Paquetes oficiales individuales (2014 a 2022) publicados por la
# Subsecretaría del Medio Ambiente en datos.gob.cl.
CONJUNTOS = [
    f"destinatarios-finales-de-residuos-no-peligrosos-{anio}"
    for anio in range(2014, 2023)
]

# Valores oficiales del subcapítulo LER de envases (capítulo 15 01),
# según cómo cambió la glosa entre 2014-2018, 2019 y 2020-2022.
SUBCAPITULOS_ENVASES = [
    "Envases (incluidos los residuos de envases de la recogida selectiva municipal)",
    "1 | Envases (incluidos los residuos de envases de la recogida selectiva municipal)",
    "01 | Envases (incluidos los residuos de envases de la recogida selectiva municipal)",
]


class ErrorAPI(Exception):
    """La API no respondió o devolvió un error."""


def consultar(accion, parametros):
    """Realiza una consulta GET a datos.gob.cl y devuelve el bloque 'result'."""
    try:
        respuesta = requests.get(
            f"{URL_API}/{accion}",
            params=parametros,
            timeout=ESPERA_MAXIMA,
            headers={"User-Agent": "LaRutaDelCarton-USS/2.0"},
        )
        respuesta.raise_for_status()
        contenido = json.loads(respuesta.text)
    except requests.RequestException as error:
        raise ErrorAPI(f"No se pudo consultar '{accion}': {error}") from error
    except json.JSONDecodeError as error:
        raise ErrorAPI(f"La respuesta de '{accion}' no es JSON válido.") from error

    if not contenido.get("success"):
        raise ErrorAPI(f"La API rechazó '{accion}': {contenido.get('error')}")
    return contenido["result"]


def obtener_catalogo():
    """Consulta los paquetes oficiales y devuelve {año: id_recurso} ordenados."""
    catalogo, errores = {}, []
    for conjunto in CONJUNTOS:
        try:
            paquete = consultar("package_show", {"id": conjunto})
        except ErrorAPI as error:
            errores.append(str(error))
            continue

        for recurso in paquete.get("resources", []):
            nombre = recurso.get("name") or ""
            # La Res. 5081 es una declaración complementaria y se excluye.
            if not recurso.get("datastore_active") or "5081" in nombre:
                continue
            anios = re.findall(r"20[12]\d", nombre) or re.findall(r"20[12]\d", conjunto)
            if len(set(anios)) == 1:
                catalogo.setdefault(int(anios[0]), recurso["id"])

    if not catalogo:
        raise ErrorAPI("No se encontraron recursos disponibles. " + " | ".join(errores))
    return dict(sorted(catalogo.items()))


def descargar_recurso(id_recurso, filtros=None):
    """Descarga todos los registros de un recurso página por página (limit/offset)."""
    registros = []
    filtros_json = json.dumps(filtros, ensure_ascii=False) if filtros else None

    while True:
        parametros = {
            "resource_id": id_recurso,
            "limit": REGISTROS_POR_PAGINA,
            "offset": len(registros),
            "sort": "_id",
        }
        if filtros_json:
            parametros["filters"] = filtros_json

        resultado = consultar("datastore_search", parametros)
        pagina = resultado.get("records", [])
        registros.extend(pagina)

        total = resultado.get("total")
        if not pagina or (total is not None and len(registros) >= total):
            break

    return pd.DataFrame(registros)


def descargar_envases(id_recurso):
    """Descarga los registros del subcapítulo de envases para un recurso dado.

    Primero filtra en el servidor mediante 'subcapitulo_ler' (respuesta en ~1 s).
    Si el esquema del recurso no usa esa columna, descarga el recurso completo
    para filtrarlo localmente.
    """
    try:
        datos = descargar_recurso(
            id_recurso, filtros={"subcapitulo_ler": SUBCAPITULOS_ENVASES}
        )
        if not datos.empty:
            return datos
    except ErrorAPI:
        pass
    return descargar_recurso(id_recurso)


def guardar_respaldo_json(registros_por_anio, catalogo, ruta=RUTA_RESPALDO):
    """Guarda un respaldo local en JSON solo con las columnas que usa la app."""
    ruta = Path(ruta)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    columnas_utiles = (
        "ano",
        "region",
        "nombre_ler",
        "ler",
        "cantidad_toneladas",
        "tratamiento_nivel_1",
        "tratamiento_n1_name",
        "tratamiento_nivel_3",
        "tratamiento_n3_name",
        "entrada_salida",
        "razon_social",
    )
    registros_compactos = {}
    for anio, recs in registros_por_anio.items():
        registros_compactos[str(anio)] = [
            {k: v for k, v in rec.items() if k in columnas_utiles}
            for rec in recs
        ]
    payload = {
        "fuente": "datos.gob.cl, Subsecretaría del Medio Ambiente (SINADER)",
        "fecha_generacion_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "catalogo": {str(anio): rid for anio, rid in catalogo.items()},
        "registros": registros_compactos,
    }
    with ruta.open("w", encoding="utf-8") as archivo:
        json.dump(payload, archivo, ensure_ascii=False)
    return ruta


def cargar_respaldo_json(ruta=RUTA_RESPALDO):
    """Carga el respaldo JSON local si existe; devuelve None en caso contrario."""
    ruta = Path(ruta)
    if not ruta.exists():
        return None
    with ruta.open("r", encoding="utf-8") as archivo:
        return json.load(archivo)


def obtener_anio_desde_respaldo(anio, ruta=RUTA_RESPALDO):
    """Devuelve un DataFrame con los registros crudos de un año desde el respaldo JSON."""
    respaldo = cargar_respaldo_json(ruta)
    if not respaldo:
        raise ErrorAPI("No existe respaldo JSON local disponible.")
    registros = respaldo.get("registros", {}).get(str(anio))
    if not registros:
        raise ErrorAPI(f"El respaldo local no contiene registros para el año {anio}.")
    return pd.DataFrame(registros)


def formatear_muestra_json(datos, cantidad=2):
    """Devuelve una muestra legible (pretty JSON) de los primeros registros crudos."""
    if datos is None or datos.empty:
        return "[]"
    muestra = datos.head(cantidad).to_dict(orient="records")
    return json.dumps(muestra, indent=2, ensure_ascii=False, default=str)
