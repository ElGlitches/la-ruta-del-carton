"""La ruta del cartón: aplicación web interactiva con Streamlit.

Pregunta del proyecto: ¿qué pasa en Chile con los residuos de envases de
cartón, y cómo se comparan con los demás materiales de envase (2014-2022)?

Para ejecutar:  streamlit run app.py
"""
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter
import pandas as pd
import streamlit as st

import analisis
import api

DESTACADO = "Papel y cartón"
AZUL, GRIS, VERDE, ROJO, TINTA, TENUE = (
    "#2a78d6",
    "#b9b7b0",
    "#2e8b57",
    "#c94a4a",
    "#0b0b0b",
    "#52514e",
)

st.set_page_config(page_title="La ruta del cartón", page_icon="📦", layout="wide")


# ---------- Carga de datos (caché 24 h + respaldo JSON local) ----------
@st.cache_data(ttl=86400, show_spinner="Consultando catálogo en datos.gob.cl…")
def cargar_catalogo():
    """Obtiene {año: id_recurso} en vivo o desde el respaldo JSON si la API falla."""
    try:
        return api.obtener_catalogo(), "api"
    except api.ErrorAPI:
        respaldo = api.cargar_respaldo_json()
        if respaldo and respaldo.get("catalogo"):
            catalogo = {int(k): v for k, v in respaldo["catalogo"].items()}
            return dict(sorted(catalogo.items())), "respaldo"
        raise


@st.cache_data(ttl=86400, show_spinner="Descargando registros desde datos.gob.cl…")
def cargar_anio(anio, id_recurso, usar_respaldo=False):
    """Descarga y limpia los envases de un año; devuelve tabla, resumen, origen y muestra JSON."""
    origen = "api"
    if usar_respaldo:
        crudos = api.obtener_anio_desde_respaldo(anio)
        origen = "respaldo"
    else:
        try:
            crudos = api.descargar_envases(id_recurso)
        except api.ErrorAPI:
            crudos = api.obtener_anio_desde_respaldo(anio)
            origen = "respaldo"

    tabla, resumen = analisis.limpiar(crudos, anio)
    muestra_json = api.formatear_muestra_json(crudos, cantidad=2)
    return tabla, resumen, origen, muestra_json


# ---------- Formato y gráficos (Matplotlib) ----------
def numero(valor, decimales=0):
    """Formatea un número en estilo chileno: 1.234,5."""
    if valor is None or pd.isna(valor):
        return "Sin datos"
    texto = f"{valor:,.{decimales}f}"
    return texto.replace(",", "_").replace(".", ",").replace("_", ".")


def porcentaje(tasa):
    """Formatea una tasa porcentual con un decimal."""
    return "Sin datos" if tasa is None or pd.isna(tasa) else numero(tasa, 1) + "%"


def grafico_barras(
    serie,
    titulo,
    sufijo="",
    decimales=0,
    destacar=None,
    maximo=None,
    ancho=8,
    colores_mapa=None,
):
    """Dibuja barras horizontales limpias con etiqueta numérica al final."""
    serie = serie.dropna()
    if serie.empty:
        st.info("No hay datos suficientes para generar este gráfico con los filtros actuales.")
        return

    limite = maximo if maximo is not None else float(serie.max())
    if pd.isna(limite) or limite <= 0:
        st.info("Todos los valores de la selección son cero o sin información.")
        return

    serie = serie.iloc[::-1]  # matplotlib dibuja de abajo hacia arriba
    if colores_mapa:
        colores = [colores_mapa.get(n, GRIS) for n in serie.index]
    else:
        colores = [AZUL if destacar in (None, n) else GRIS for n in serie.index]

    alto = max(2.2, 0.44 * len(serie) + 1.0)
    figura, eje = plt.subplots(figsize=(ancho, alto))
    eje.barh([str(n) for n in serie.index], serie.values, color=colores, height=0.62)

    for posicion, valor in enumerate(serie.values):
        eje.text(
            valor + limite * 0.015,
            posicion,
            numero(valor, decimales) + sufijo,
            va="center",
            fontsize=9,
            color=TINTA,
        )

    eje.set_xlim(0, limite * 1.24)
    eje.set_title(titulo, loc="left", fontsize=11, fontweight="bold", color=TINTA, pad=10)
    eje.xaxis.set_visible(False)
    eje.tick_params(axis="y", length=0, labelsize=9, labelcolor=TENUE)
    for borde in ("top", "right", "bottom"):
        eje.spines[borde].set_visible(False)
    eje.spines["left"].set_color(GRIS)
    figura.tight_layout()
    st.pyplot(figura)
    plt.close(figura)


def grafico_evolucion(tabla):
    """Muestra evolución anual de toneladas totales vs Papel y cartón en barras agrupadas."""
    anios_ord = sorted(tabla["anio"].unique())
    totales = tabla.groupby("anio")["toneladas"].sum().reindex(anios_ord, fill_value=0)
    carton = (
        tabla[tabla["material"] == DESTACADO]
        .groupby("anio")["toneladas"]
        .sum()
        .reindex(anios_ord, fill_value=0)
    )

    posiciones = range(len(anios_ord))
    ancho_barra = 0.38
    figura, eje = plt.subplots(figsize=(9, 4.2))
    eje.bar(
        [p - ancho_barra / 2 for p in posiciones],
        totales.values,
        width=ancho_barra,
        color=GRIS,
        label="Todos los envases",
    )
    eje.bar(
        [p + ancho_barra / 2 for p in posiciones],
        carton.values,
        width=ancho_barra,
        color=AZUL,
        label=DESTACADO,
    )

    limite = float(totales.max()) if not totales.empty else 0.0
    if limite > 0:
        for p, val in zip(posiciones, totales.values):
            eje.text(
                p - ancho_barra / 2,
                val + limite * 0.015,
                numero(val),
                ha="center",
                va="bottom",
                fontsize=8,
                color=TENUE,
            )
        for p, val in zip(posiciones, carton.values):
            eje.text(
                p + ancho_barra / 2,
                val + limite * 0.015,
                numero(val),
                ha="center",
                va="bottom",
                fontsize=8,
                color=AZUL,
                fontweight="bold",
            )
        eje.set_ylim(0, limite * 1.18)

    eje.set_xticks(list(posiciones))
    eje.set_xticklabels([str(a) for a in anios_ord], fontsize=9, color=TINTA)
    eje.yaxis.set_major_formatter(FuncFormatter(lambda x, _: numero(x)))
    eje.set_ylabel("Toneladas declaradas", fontsize=9, color=TENUE)
    eje.set_title(
        "Evolución anual: total de envases vs Papel y cartón (toneladas)",
        loc="left",
        fontsize=11,
        fontweight="bold",
        color=TINTA,
        pad=10,
    )
    eje.grid(axis="y", linestyle="--", alpha=0.35)
    eje.set_axisbelow(True)
    for borde in ("top", "right"):
        eje.spines[borde].set_visible(False)
    eje.legend(frameon=False, loc="upper left")
    figura.tight_layout()
    st.pyplot(figura)
    plt.close(figura)


# ---------- Encabezado ----------
st.title("📦 La ruta del cartón")
st.write(
    "¿Qué pasa en Chile con los residuos de envases de cartón? "
    "Esta aplicación consulta los registros de destinatarios de residuos no peligrosos "
    "(2014 a 2022, Subsecretaría del Medio Ambiente en `datos.gob.cl`) "
    "para comparar cuánto se valoriza y cuánto se elimina frente a los demás materiales."
)

try:
    catalogo, origen_catalogo = cargar_catalogo()
except api.ErrorAPI as error:
    st.error("No fue posible conectarse con datos.gob.cl ni cargar el respaldo local.")
    st.caption(str(error))
    st.stop()

# ---------- Barra lateral de filtros y calidad de datos ----------
st.sidebar.header("Filtros de análisis")

anios_disponibles = list(catalogo.keys())
default_anios = anios_disponibles[-3:] if len(anios_disponibles) >= 3 else anios_disponibles
anios = st.sidebar.multiselect(
    "Años (2014 a 2022)",
    options=anios_disponibles,
    default=default_anios,
    help="Cada año se consulta en su paquete oficial de datos.gob.cl.",
)
if not anios:
    st.info("Selecciona al menos un año en el panel lateral para iniciar el análisis.")
    st.stop()

tablas, resumenes, origenes = [], [], set()
muestra_json_api, anio_muestra_json = "[]", None
usar_respaldo = origen_catalogo == "respaldo"

for anio in sorted(anios):
    try:
        tabla_anio, resumen_anio, origen_anio, muestra_json = cargar_anio(
            anio, catalogo[anio], usar_respaldo=usar_respaldo
        )
        tablas.append(tabla_anio)
        resumenes.append(resumen_anio)
        origenes.add(origen_anio)
        muestra_json_api = muestra_json
        anio_muestra_json = anio
    except (api.ErrorAPI, ValueError) as error:
        st.warning(f"No se pudo cargar el año {anio}.")
        st.caption(str(error))

if not tablas:
    st.error("No se pudieron cargar registros para los años elegidos.")
    st.stop()

datos = pd.concat(tablas, ignore_index=True)

regiones = st.sidebar.multiselect(
    "Región de destino",
    options=sorted(datos["region"].unique()),
    placeholder="Todas las regiones",
)
materiales = st.sidebar.multiselect(
    "Material del envase",
    options=sorted(datos["material"].unique()),
    placeholder="Todos los materiales",
)

st.sidebar.divider()
st.sidebar.subheader("Opciones de limpieza")
excluir_atipicos = st.sidebar.checkbox(
    "Excluir declaraciones extremas (>100.000 t)",
    value=False,
    help=(
        "Hay 1 declaración sobre 100.000 t en 2016 y 4 en 2022 (hasta 1,41 millones t). "
        "Activa esta opción para revisar los totales sin esos valores extremos."
    ),
)
solo_entradas = st.sidebar.checkbox(
    "Solo entradas (excluir Salida 2)",
    value=False,
    help=(
        "Desde 2018 SINADER incluye la columna 'entrada_salida'. Esta opción deja fuera "
        "los registros marcados como salida (2) para evitar sumar entradas y salidas juntas."
    ),
)

st.sidebar.divider()
if "respaldo" in origenes:
    st.sidebar.warning("Usando respaldo JSON local porque datos.gob.cl no respondió.")
else:
    st.sidebar.success("Conectado en vivo a datos.gob.cl (API REST GET).")

seleccion = analisis.filtrar(
    datos,
    anios=anios,
    regiones=regiones,
    materiales=materiales,
    solo_entradas=solo_entradas,
    excluir_atipicos=excluir_atipicos,
)

if seleccion.empty:
    st.info("No hay registros con esa combinación de filtros. Prueba ampliar la selección.")
    st.stop()

# Contenedor fijo para no desplazar pestañas al activar o desactivar el aviso
aviso_atipicos = st.empty()
n_atipicos_activos = int(seleccion["es_atipico"].sum())
if n_atipicos_activos > 0 and not excluir_atipicos:
    ton_atipicos = seleccion.loc[seleccion["es_atipico"], "toneladas"].sum()
    pct_atipicos = 100.0 * ton_atipicos / seleccion["toneladas"].sum()
    aviso_atipicos.info(
        f"La selección incluye {n_atipicos_activos} declaraciones sobre 100.000 t "
        f"que suman {numero(ton_atipicos)} t ({numero(pct_atipicos, 1)}% del total). "
        "Puedes activar 'Excluir declaraciones extremas' en el panel lateral para ver el resto sin esa distorsión."
    )

# ---------- Indicadores principales (KPIs) ----------
carton = seleccion[seleccion["material"] == DESTACADO]
total_ton = float(seleccion["toneladas"].sum())
carton_ton = float(carton["toneladas"].sum())
pct_carton = (100.0 * carton_ton / total_ton) if total_ton > 0 else 0.0
tasa_total = analisis.tasa_valorizacion(seleccion)
tasa_carton = analisis.tasa_valorizacion(carton)
cobertura_total = analisis.cobertura_gestion(seleccion)
cobertura_carton = analisis.cobertura_gestion(carton)

c1, c2, c3, c4 = st.columns(4)
with c1:
    st.metric("Residuos de envases (t)", numero(total_ton))
    st.caption(f"{numero(len(seleccion))} registros filtrados")
with c2:
    st.metric("Papel y cartón (t)", numero(carton_ton))
    st.caption(f"{numero(pct_carton, 1)}% del total de envases")
with c3:
    st.metric("Valorización total", porcentaje(tasa_total))
    st.caption(f"{numero(cobertura_total, 1)}% con gestión informada")
with c4:
    st.metric("Valorización del cartón", porcentaje(tasa_carton))
    st.caption(f"{numero(cobertura_carton, 1)}% con gestión informada")

# ---------- Vistas interactivas ----------
por_material, por_region, por_destino, por_anio, conclusiones, detalle = st.tabs(
    [
        "Materiales y estadísticos",
        "Regiones",
        "Tratamiento",
        "Evolución anual",
        "Conclusiones y glosario",
        "Datos y API",
    ]
)

with por_material:
    izquierda, derecha = st.columns(2)
    with izquierda:
        grafico_barras(
            analisis.toneladas_por(seleccion, "material"),
            "Toneladas declaradas por material",
            destacar=DESTACADO,
            ancho=5.5,
        )
    with derecha:
        grafico_barras(
            analisis.tasa_por(seleccion, "material"),
            "Tasa de valorización por material (%)",
            sufijo="%",
            decimales=1,
            destacar=DESTACADO,
            maximo=100,
            ancho=5.5,
        )

    st.subheader("Estadísticos descriptivos por material (toneladas por declaración)")
    tabla_stats = analisis.estadisticas_descriptivas(seleccion, "material")
    st.dataframe(
        tabla_stats,
        hide_index=True,
        width="stretch",
        column_config={
            "Total (t)": st.column_config.NumberColumn(format="%.1f"),
            "Promedio (t)": st.column_config.NumberColumn(format="%.2f"),
            "Mediana (t)": st.column_config.NumberColumn(format="%.2f"),
            "Mínimo (t)": st.column_config.NumberColumn(format="%.3f"),
            "Máximo (t)": st.column_config.NumberColumn(format="%.1f"),
            "Varianza": st.column_config.NumberColumn(format="%.1f"),
            "Desv. estándar (t)": st.column_config.NumberColumn(format="%.2f"),
        },
    )

with por_region:
    medida = st.radio(
        "Métrica regional", ["Toneladas recibidas", "Tasa de valorización (%)"], horizontal=True
    )
    if medida == "Toneladas recibidas":
        grafico_barras(
            analisis.toneladas_por(seleccion, "region"),
            "Toneladas recibidas por región de destino",
        )
    else:
        grafico_barras(
            analisis.tasa_por(seleccion, "region"),
            "Tasa de valorización por región de destino (%)",
            sufijo="%",
            decimales=1,
            maximo=100,
        )

with por_destino:
    opciones = sorted(seleccion["material"].unique())
    inicial = opciones.index(DESTACADO) if DESTACADO in opciones else 0
    material_sel = st.selectbox("Selecciona un material", opciones, index=inicial)
    sub_material = seleccion[seleccion["material"] == material_sel]

    col_trat, col_gest = st.columns([3, 2])
    with col_trat:
        tratamientos = analisis.toneladas_por(sub_material, "tratamiento")
        grafico_barras(
            tratamientos.head(10),
            f"Top 10 tratamientos: {material_sel} (toneladas)",
            ancho=6,
        )
    with col_gest:
        gestion_ton = analisis.toneladas_por(sub_material, "gestion")
        grafico_barras(
            gestion_ton,
            f"Distribución por gestión: {material_sel} (t)",
            ancho=4.5,
            colores_mapa={
                "Valorización": VERDE,
                "Eliminación": ROJO,
                "Sin información": GRIS,
            },
        )

with por_anio:
    if seleccion["anio"].nunique() < 2:
        st.info("Selecciona dos o más años en el panel lateral para ver la evolución anual.")
    else:
        grafico_evolucion(seleccion)
        grafico_barras(
            analisis.tasa_por(seleccion, "anio").sort_index(),
            "Tasa de valorización anual (%)",
            sufijo="%",
            decimales=1,
            maximo=100,
        )

with conclusiones:
    st.subheader("Hallazgos de la selección actual")
    st.write(
        "Estas conclusiones se recalculan automáticamente según los años, regiones, "
        "materiales y opciones de limpieza que elijas en el panel lateral."
    )
    for punto in analisis.generar_hallazgos(seleccion):
        st.markdown(f"- {punto}")

    st.divider()
    st.subheader("Conceptos clave para leer los datos")
    st.markdown(
        "- **Valorización:** el residuo se recicla, reutiliza o aprovecha en otro proceso (por ejemplo reciclaje o co-procesamiento).\n"
        "- **Eliminación:** el residuo se envía a disposición final, como relleno sanitario o depósito de seguridad.\n"
        "- **Tasa de valorización:** porcentaje de toneladas valorizadas respecto de las toneladas que sí informan tipo de gestión.\n"
        "- **Región de destino:** región donde se ubica la planta o destinatario que recibe el residuo (no necesariamente donde se generó).\n"
        "- **Flujo (entrada y salida):** a partir de 2018 SINADER incluye la columna `entrada_salida`; el filtro lateral permite dejar fuera las salidas (`Salida 2`)."
    )

with detalle:
    st.subheader("Explorador de registros filtrados")
    vista = seleccion.rename(
        columns={
            "anio": "Año",
            "region": "Región de destino",
            "material": "Material",
            "residuo": "Residuo LER",
            "gestion": "Gestión",
            "tratamiento": "Tratamiento",
            "flujo": "Flujo",
            "destinatario": "Destinatario",
            "toneladas": "Toneladas",
            "es_atipico": "Atípico (>100k t)",
        }
    )
    st.dataframe(
        vista,
        hide_index=True,
        width="stretch",
        column_config={
            "Año": st.column_config.NumberColumn(format="%d"),
            "Toneladas": st.column_config.NumberColumn(format="%.2f"),
        },
    )
    st.download_button(
        "Descargar selección filtrada (CSV)",
        data=seleccion.to_csv(index=False).encode("utf-8-sig"),
        file_name="ruta_del_carton_seleccion.csv",
        mime="text/csv",
    )

    st.subheader("Auditoría de limpieza por año cargado")
    tabla_auditoria = pd.DataFrame(resumenes)
    tabla_auditoria["tiene_flujo"] = tabla_auditoria["tiene_flujo"].map(
        {True: "Sí", False: "No"}
    )
    st.dataframe(
        tabla_auditoria.rename(
            columns={
                "anio": "Año",
                "descargados": "Descargados API",
                "envases_brutos": "Envases detectados",
                "validos": "Válidos (>0 t)",
                "descartados": "Descartados (<=0 o nulo)",
                "atipicos": "Atípicos (>100k t)",
                "tiene_flujo": "Distingue entrada/salida",
            }
        ),
        hide_index=True,
        width="stretch",
    )

    etiqueta_json = (
        f"Ver muestra JSON cruda desde datos.gob.cl (año {anio_muestra_json})"
        if anio_muestra_json
        else "Ver muestra JSON cruda desde datos.gob.cl"
    )
    with st.expander(etiqueta_json):
        st.code(muestra_json_api, language="json")

# ---------- Pie de página ----------
descartadas_total = sum(r["descartados"] for r in resumenes)
st.divider()
st.caption(
    "Grupo 2: Iván Durán Luengo, Gonzalo Honores Morales y Franco Carrasco Merino. "
    "Taller de Programación II, Universidad San Sebastián (Solemne II). "
    "Fuente: Subsecretaría del Medio Ambiente (SINADER, destinatarios finales de residuos no peligrosos), "
    "consultado por API REST en datos.gob.cl. La tasa de valorización considera solo registros con gestión "
    f"informada. Registros omitidos por cantidad nula o cero en los años cargados: {numero(descartadas_total)}."
)
