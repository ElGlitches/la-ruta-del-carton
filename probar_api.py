"""Prueba de conexión, auditoría de calidad y generación de respaldo JSON.

Uso:
    python probar_api.py

Consulta los 9 años oficiales (2014-2022) en datos.gob.cl, valida la limpieza
de cada uno, guarda el reporte en resultado_prueba.txt y genera/actualiza el
respaldo local en data/respaldo_envases.json.
"""
import analisis
import api

lineas = []


def informar(texto):
    """Imprime en consola y acumula el texto para el archivo de reporte."""
    print(texto)
    lineas.append(texto)


registros_respaldo = {}

try:
    catalogo = api.obtener_catalogo()
    informar(f"Años disponibles en datos.gob.cl ({len(catalogo)}): {list(catalogo)}")

    for anio, id_recurso in catalogo.items():
        informar(f"\n--- {anio} (recurso {id_recurso}) ---")
        try:
            datos = api.descargar_envases(id_recurso)
            registros_respaldo[anio] = datos.to_dict(orient="records")

            tabla, resumen = analisis.limpiar(datos, anio)
            informar(
                f"Descargados: {resumen['descargados']} | "
                f"Válidos (>0 t): {resumen['validos']} | "
                f"Descartados: {resumen['descartados']} | "
                f"Atípicos (>100k t): {resumen['atipicos']}"
            )
            informar("Toneladas por material:")
            informar(analisis.toneladas_por(tabla, "material").round(1).to_string())
            informar(f"Regiones normalizadas ({tabla['region'].nunique()}): {sorted(tabla['region'].unique())}")
            informar(f"Top 5 tratamientos: {list(analisis.toneladas_por(tabla, 'tratamiento').head(5).index)}")
            informar(f"Gestión: {tabla['gestion'].value_counts().to_dict()}")
        except (api.ErrorAPI, ValueError) as error:
            informar(f"ERROR en {anio}: {error}")

    if registros_respaldo:
        ruta_json = api.guardar_respaldo_json(registros_respaldo, catalogo)
        informar(f"\nRespaldo JSON guardado en: {ruta_json}")

except api.ErrorAPI as error:
    informar(f"ERROR general de conexión: {error}")

with open("resultado_prueba.txt", "w", encoding="utf-8") as archivo:
    archivo.write("\n".join(lineas))
print("\nListo. Se guardó resultado_prueba.txt")
