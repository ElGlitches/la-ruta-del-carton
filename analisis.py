"""Limpieza de datos y cálculos con pandas."""
import re
import unicodedata

import pandas as pd

# Umbral sobre el cual una declaración individual se marca como valor atípico.
# Entre 2014 y 2021 ninguna declaración supera 67.000 t; en 2022 aparecen 4
# registros entre 317.000 t y 1.408.604 t que representan ~98% del total anual.
UMBRAL_ATIPICO_TON = 100_000.0

# Palabra clave en el nombre del residuo -> nombre del material en la aplicación.
MATERIALES = [
    ("carton", "Papel y cartón"),
    ("plastic", "Plástico"),
    ("madera", "Madera"),
    ("metal", "Metal"),
    ("vidrio", "Vidrio"),
    ("compuesto", "Compuestos"),
    ("mezcla", "Mezclados"),
    ("textil", "Textiles"),
]

# Homologación de nombres de regiones que varían entre años en SINADER.
REGIONES_CANONICAS = {
    "arica y parinacota": "Arica y Parinacota",
    "tarapaca": "Tarapacá",
    "antofagasta": "Antofagasta",
    "atacama": "Atacama",
    "coquimbo": "Coquimbo",
    "valparaiso": "Valparaíso",
    "metropolitana": "Metropolitana de Santiago",
    "metropolitana de santiago": "Metropolitana de Santiago",
    "libertador general bernardo o higgins": "O'Higgins",
    "libertador gral bernardo o higgins": "O'Higgins",
    "o higgins": "O'Higgins",
    "maule": "Maule",
    "nuble": "Ñuble",
    "biobio": "Biobío",
    "araucania": "La Araucanía",
    "la araucania": "La Araucanía",
    "los rios": "Los Ríos",
    "los lagos": "Los Lagos",
    "aysen": "Aysén",
    "aisen del general carlos ibanez del campo": "Aysén",
    "magallanes": "Magallanes",
    "magallanes y de la antartica chilena": "Magallanes",
}


def normalizar(texto):
    """Pasa a minúsculas, quita tildes y deja solo letras, números y espacios."""
    texto = unicodedata.normalize("NFKD", str(texto))
    texto = "".join(c for c in texto if not unicodedata.combining(c)).lower()
    return re.sub(r"[^a-z0-9]+", " ", texto).strip()


def a_numero(valor):
    """Convierte formatos numéricos chilenos, ingleses o con doble punto a float.

    Ejemplos soportados:
      - '1.234,5'    -> 1234.5   (formato chileno)
      - '1234.5'     -> 1234.5   (formato inglés)
      - '24.815.941' -> 24815.941 (formato atípico observado en SINADER 2020)
      - '1.500'      -> 1.5      (en SINADER un único punto es decimal, ej. 57.7)
      - None / ''    -> None
    """
    if valor is None or (isinstance(valor, float) and pd.isna(valor)):
        return None
    if isinstance(valor, (int, float)):
        return float(valor)

    texto = str(valor).strip().replace(" ", "")
    if not texto or texto.lower() in ("none", "nan", "null"):
        return None

    if "," in texto and "." in texto:
        if texto.rfind(",") > texto.rfind("."):
            texto = texto.replace(".", "").replace(",", ".")
        else:
            texto = texto.replace(",", "")
    elif "," in texto:
        texto = texto.replace(",", ".")
    elif texto.count(".") > 1:
        # Caso real detectado en 2020 (ej. '24.815.941' == 24815.941 toneladas):
        # los puntos previos al último actúan como separador de miles.
        partes = texto.split(".")
        texto = "".join(partes[:-1]) + "." + partes[-1]

    try:
        return float(texto)
    except ValueError:
        return None


def buscar_columna(datos, incluye, excluye=()):
    """Primera columna cuyo nombre normalizado contiene 'incluye' y nada de 'excluye'."""
    for columna in datos.columns:
        tokens = normalizar(columna).split()
        nombre = " ".join(tokens)
        contiene_todo = all(p in nombre for p in incluye)
        contiene_excluido = any(
            (p in tokens if len(p) <= 2 else p in nombre) for p in excluye
        )
        if contiene_todo and not contiene_excluido:
            return columna
    return None


def columna_por_contenido(datos, patron, excluye=()):
    """Columna con más celdas que calzan con el patrón (útil si cambia el nombre)."""
    mejor, maximo = None, 0
    for columna in datos.columns:
        nombre = normalizar(columna)
        if any(p in nombre for p in excluye):
            continue
        valores = datos[columna].dropna().map(normalizar)
        cantidad = int(valores.str.contains(patron, regex=True).sum())
        if cantidad > maximo:
            mejor, maximo = columna, cantidad
    return mejor


def clasificar_material(residuo):
    """Asigna el material principal a partir del nombre del residuo LER."""
    nombre = normalizar(residuo)
    for clave, material in MATERIALES:
        if clave in nombre:
            return material
    return "Otros envases"


def clasificar_gestion(valor):
    """Uniforma el tipo de gestión: Valorización, Eliminación o Sin información."""
    nombre = normalizar(valor)
    if "valoriz" in nombre:
        return "Valorización"
    if "elimin" in nombre:
        return "Eliminación"
    return "Sin información"


def clasificar_flujo(valor):
    """Traduce la columna 'entrada_salida' (presente desde 2018) a etiquetas claras."""
    texto = str(valor).strip()
    if texto == "1":
        return "Entrada (1)"
    if texto == "2":
        return "Salida (2)"
    return "No informado"


def normalizar_region(valor):
    """Limpia prefijos ('Región de...') y homologa variantes entre años."""
    if valor is None or (isinstance(valor, float) and pd.isna(valor)):
        return "Sin información"
    texto = str(valor).strip()
    if not texto or texto.lower() in ("none", "nan"):
        return "Sin información"

    sin_prefijo = re.sub(
        r"^regi[oó]n\s+(de\s+la\s+|de\s+los\s+|del\s+|de\s+)?",
        "",
        texto,
        flags=re.IGNORECASE,
    ).strip()
    clave = normalizar(sin_prefijo)
    return REGIONES_CANONICAS.get(clave, sin_prefijo.title())


def limpiar(datos, anio):
    """Deja solo residuos de envases, con esquema homogéneo para todos los años.

    Devuelve (tabla_limpia, resumen_limpieza).
    """
    columnas = {
        "residuo": (
            buscar_columna(datos, ["nombre", "ler"], excluye=("id",))
            or columna_por_contenido(
                datos,
                r"^(?:\d+ )*envases",
                excluye=("capitulo", "subcapitulo", "razon", "nombre establecimiento", "id"),
            )
        ),
        "gestion": (
            buscar_columna(datos, ["tratamiento", "1"], excluye=("id",))
            or columna_por_contenido(datos, r"^(?:valorizacion|eliminacion)", excluye=("id",))
        ),
        "toneladas": (
            buscar_columna(datos, ["tonelad"], excluye=("id",))
            or buscar_columna(datos, ["cantidad"], excluye=("id",))
        ),
        "region": buscar_columna(
            datos, ["region"], excluye=("generador", "origen", "trazabilidad", "id")
        ),
        "tratamiento": (
            buscar_columna(datos, ["tratamiento", "3"], excluye=("id",))
            or buscar_columna(datos, ["tratamiento"], excluye=("1", "id"))
        ),
    }

    faltan = [nombre for nombre, col in columnas.items() if col is None]
    if faltan:
        raise ValueError(
            f"Año {anio}: no se encontró {', '.join(faltan)}. "
            f"Columnas recibidas: {list(datos.columns)}"
        )

    col_flujo = buscar_columna(datos, ["entrada", "salida"], excluye=("id",))
    col_empresa = buscar_columna(datos, ["razon", "social"], excluye=("trazabilidad", "rut", "id"))

    tabla = pd.DataFrame({nombre: datos[col] for nombre, col in columnas.items()})
    tabla["flujo"] = datos[col_flujo].map(clasificar_flujo) if col_flujo else "No informado"
    tabla["destinatario"] = (
        datos[col_empresa].fillna("Sin información").astype(str).str.strip()
        if col_empresa
        else "Sin información"
    )

    # Filtro estricto: solo residuos cuyo código/glosa LER corresponde a envases.
    es_envase = tabla["residuo"].map(normalizar).str.contains(r"^(?:\d+ )*envases", na=False)
    tabla = tabla[es_envase].copy()
    total_envases_bruto = len(tabla)

    tabla["toneladas"] = pd.to_numeric(tabla["toneladas"].map(a_numero), errors="coerce")
    validas = tabla["toneladas"] > 0
    descartadas = int((~validas).sum())
    tabla = tabla[validas].copy()

    tabla["anio"] = int(anio)
    tabla["material"] = tabla["residuo"].map(clasificar_material)
    tabla["gestion"] = tabla["gestion"].map(clasificar_gestion)
    tabla["region"] = tabla["region"].map(normalizar_region)
    tabla["tratamiento"] = (
        tabla["tratamiento"]
        .fillna("Sin información")
        .astype(str)
        .str.strip()
        .replace({"": "Sin información", "None": "Sin información", "nan": "Sin información"})
    )
    tabla["es_atipico"] = tabla["toneladas"] > UMBRAL_ATIPICO_TON

    orden = [
        "anio",
        "region",
        "material",
        "residuo",
        "gestion",
        "tratamiento",
        "flujo",
        "destinatario",
        "toneladas",
        "es_atipico",
    ]
    tabla = tabla[orden].reset_index(drop=True)

    resumen = {
        "anio": int(anio),
        "descargados": int(len(datos)),
        "envases_brutos": int(total_envases_bruto),
        "validos": int(len(tabla)),
        "descartados": descartadas,
        "atipicos": int(tabla["es_atipico"].sum()),
        "tiene_flujo": col_flujo is not None,
    }
    return tabla, resumen


def filtrar(tabla, anios, regiones=None, materiales=None, solo_entradas=False, excluir_atipicos=False):
    """Aplica los filtros seleccionados por el usuario. Listas vacías significan 'todos'."""
    if tabla.empty:
        return tabla.copy()

    mascara = tabla["anio"].isin(anios)
    if regiones:
        mascara &= tabla["region"].isin(regiones)
    if materiales:
        mascara &= tabla["material"].isin(materiales)
    if solo_entradas:
        # Conserva 'Entrada (1)' y años sin esa columna ('No informado'), excluyendo 'Salida (2)'.
        mascara &= tabla["flujo"] != "Salida (2)"
    if excluir_atipicos:
        mascara &= ~tabla["es_atipico"]
    return tabla[mascara].copy()


def toneladas_por(tabla, columna):
    """Total de toneladas por categoría, ordenado de mayor a menor."""
    if tabla.empty:
        return pd.Series(dtype=float)
    return tabla.groupby(columna)["toneladas"].sum().sort_values(ascending=False)


def cobertura_gestion(tabla):
    """% de las toneladas que tiene tipo de gestión informado (no 'Sin información')."""
    if tabla.empty:
        return 0.0
    total = float(tabla["toneladas"].sum())
    if total == 0:
        return 0.0
    informadas = float(tabla.loc[tabla["gestion"] != "Sin información", "toneladas"].sum())
    return 100.0 * informadas / total


def tasa_valorizacion(tabla):
    """% de las toneladas con gestión informada que fue a valorización."""
    if tabla.empty:
        return None
    informadas = tabla[tabla["gestion"] != "Sin información"]
    total = informadas["toneladas"].sum()
    if total == 0:
        return None
    valorizadas = informadas.loc[informadas["gestion"] == "Valorización", "toneladas"].sum()
    return float(100.0 * valorizadas / total)


def tasa_por(tabla, columna):
    """Tasa de valorización (%) de cada categoría, de mayor a menor."""
    if tabla.empty:
        return pd.Series(dtype=float)
    tasas = {nombre: tasa_valorizacion(grupo) for nombre, grupo in tabla.groupby(columna)}
    return pd.Series(tasas, dtype=float).dropna().sort_values(ascending=False)


def estadisticas_descriptivas(tabla, columna="material"):
    """Calcula estadísticos descriptivos de toneladas por categoría (Semana 12).

    Incluye registros, total, promedio, mediana, mínimo, máximo, varianza y
    desviación estándar, más una fila de resumen general.
    """
    columnas_salida = [
        "Categoría",
        "Registros",
        "Total (t)",
        "Promedio (t)",
        "Mediana (t)",
        "Mínimo (t)",
        "Máximo (t)",
        "Varianza",
        "Desv. estándar (t)",
    ]
    if tabla.empty:
        return pd.DataFrame(columns=columnas_salida)

    def _resumen_serie(nombre, serie):
        return {
            "Categoría": nombre,
            "Registros": int(serie.count()),
            "Total (t)": float(serie.sum()),
            "Promedio (t)": float(serie.mean()),
            "Mediana (t)": float(serie.median()),
            "Mínimo (t)": float(serie.min()),
            "Máximo (t)": float(serie.max()),
            "Varianza": float(serie.var()) if len(serie) > 1 else 0.0,
            "Desv. estándar (t)": float(serie.std()) if len(serie) > 1 else 0.0,
        }

    filas = [
        _resumen_serie(str(nombre), grupo["toneladas"])
        for nombre, grupo in tabla.groupby(columna)
    ]
    filas.sort(key=lambda item: item["Total (t)"], reverse=True)
    filas.append(_resumen_serie("Total general", tabla["toneladas"]))
    return pd.DataFrame(filas, columns=columnas_salida)


def _fmt_cl(valor, decimales=0):
    """Formatea un número con separador de miles '.' y decimal ','."""
    texto = f"{valor:,.{decimales}f}"
    return texto.replace(",", "_").replace(".", ",").replace("_", ".")


def generar_hallazgos(tabla):
    """Genera conclusiones breves basadas en los datos filtrados actuales."""
    if tabla.empty:
        return []

    hallazgos = []
    total_ton = float(tabla["toneladas"].sum())
    por_mat = toneladas_por(tabla, "material")
    mat_lider = str(por_mat.index[0])
    ton_lider = float(por_mat.iloc[0])
    pct_lider = 100.0 * ton_lider / total_ton if total_ton > 0 else 0.0

    hallazgos.append(
        f"El material con mayor volumen declarado es {mat_lider}, con "
        f"{_fmt_cl(ton_lider)} t ({_fmt_cl(pct_lider, 1)}% del total filtrado)."
    )

    carton = tabla[tabla["material"] == "Papel y cartón"]
    tasa_tot = tasa_valorizacion(tabla)
    cobertura = cobertura_gestion(tabla)
    if not carton.empty:
        tasa_car = tasa_valorizacion(carton)
        if tasa_car is not None and tasa_tot is not None:
            hallazgos.append(
                f"Entre los registros con gestión informada ({_fmt_cl(cobertura, 1)}% de las toneladas), "
                f"Papel y cartón alcanza una tasa de valorización de {_fmt_cl(tasa_car, 1)}%, "
                f"frente a {_fmt_cl(tasa_tot, 1)}% en el total de envases."
            )
    elif tasa_tot is not None:
        hallazgos.append(
            f"La tasa de valorización de la selección es de {_fmt_cl(tasa_tot, 1)}%, "
            f"calculada sobre {_fmt_cl(cobertura, 1)}% de las toneladas con gestión informada."
        )

    if cobertura < 80.0:
        hallazgos.append(
            f"Un {_fmt_cl(100.0 - cobertura, 1)}% de las toneladas filtradas no declara tipo de gestión "
            "(aparece como 'Sin información'), por lo que la tasa de valorización debe leerse con esa cautela."
        )

    por_reg = toneladas_por(tabla, "region")
    if not por_reg.empty:
        reg_lider = str(por_reg.index[0])
        ton_reg = float(por_reg.iloc[0])
        pct_reg = 100.0 * ton_reg / total_ton if total_ton > 0 else 0.0
        hallazgos.append(
            f"La región de destino que concentra más residuos es {reg_lider}, con "
            f"{_fmt_cl(ton_reg)} t ({_fmt_cl(pct_reg, 1)}% del total)."
        )

    atipicos = tabla[tabla["es_atipico"]]
    if not atipicos.empty:
        ton_atip = float(atipicos["toneladas"].sum())
        pct_atip = 100.0 * ton_atip / total_ton if total_ton > 0 else 0.0
        mediana = float(tabla["toneladas"].median())
        promedio = float(tabla["toneladas"].mean())
        hallazgos.append(
            f"Existen {len(atipicos)} declaraciones sobre 100.000 t que suman {_fmt_cl(ton_atip)} t "
            f"({_fmt_cl(pct_atip, 1)}% del volumen). Esto explica por qué el promedio por registro "
            f"({_fmt_cl(promedio, 1)} t) es mucho más alto que la mediana ({_fmt_cl(mediana, 1)} t)."
        )

    return hallazgos
