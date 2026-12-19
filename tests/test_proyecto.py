"""Pruebas automatizadas (pytest) para api.py y analisis.py."""
import json
from unittest.mock import MagicMock

import pandas as pd
import pytest

import analisis
import api


# ---------- Pruebas de parseo numérico y normalización ----------
@pytest.mark.parametrize(
    "entrada, esperado",
    [
        ("1.234,5", 1234.5),
        ("1234.5", 1234.5),
        ("0,5", 0.5),
        ("24.815.941", 24815.941),  # Caso real SINADER 2020
        ("183390", 183390.0),
        (57.7, 57.7),
        (0, 0.0),
        ("", None),
        (None, None),
        ("no_es_numero", None),
    ],
)
def test_a_numero(entrada, esperado):
    resultado = analisis.a_numero(entrada)
    if esperado is None:
        assert resultado is None
    else:
        assert resultado == pytest.approx(esperado)


def test_normalizar_region_homologa_variantes():
    assert analisis.normalizar_region("Región Metropolitana") == "Metropolitana de Santiago"
    assert analisis.normalizar_region("Metropolitana De Santiago") == "Metropolitana de Santiago"
    assert analisis.normalizar_region("Región de La Araucanía") == "La Araucanía"
    assert analisis.normalizar_region("Araucanía") == "La Araucanía"
    assert analisis.normalizar_region("Libertador Gral. Bernardo O'Higgins") == "O'Higgins"
    assert analisis.normalizar_region("Libertador General Bernardo O'Higgins") == "O'Higgins"
    assert analisis.normalizar_region(None) == "Sin información"


# ---------- Pruebas de limpieza (regresión bugs 2020 y 2022) ----------
def test_limpiar_ignora_columnas_id_en_tratamiento():
    """Regresión bug 2020: nunca debe seleccionar 'tratamiento_n3_id' en vez de 'name'."""
    datos = pd.DataFrame(
        [
            {
                "nombre_ler": "15 01 01 | Envases de papel y cartón",
                "tratamiento_n1_id": "1",
                "tratamiento_n1_name": "Valorización",
                "tratamiento_n3_id": "16",
                "tratamiento_n3_name": "Reciclaje de papel y cartón",
                "cantidad_toneladas": "24.815.941",
                "region": "Metropolitana",
                "entrada_salida": "1",
                "razon_social": "PLANTA A",
            },
            {
                "nombre_ler": "20 03 99 | Residuos municipales",
                "tratamiento_n1_id": "2",
                "tratamiento_n1_name": "Eliminación",
                "tratamiento_n3_id": "99",
                "tratamiento_n3_name": "Relleno sanitario",
                "cantidad_toneladas": "500",
                "region": "Metropolitana",
                "entrada_salida": "1",
                "razon_social": "PLANTA B",
            },
        ]
    )

    tabla, resumen = analisis.limpiar(datos, 2020)
    assert len(tabla) == 1
    assert tabla.loc[0, "tratamiento"] == "Reciclaje de papel y cartón"
    assert tabla.loc[0, "gestion"] == "Valorización"
    assert tabla.loc[0, "toneladas"] == pytest.approx(24815.941)
    assert tabla.loc[0, "region"] == "Metropolitana de Santiago"
    assert tabla.loc[0, "flujo"] == "Entrada (1)"
    assert resumen["validos"] == 1
    assert resumen["descartados"] == 0


def test_limpiar_marca_atipicos_y_descarta_ceros():
    datos = pd.DataFrame(
        [
            {
                "nombre_ler": "15 01 01 | Envases de papel y cartón",
                "tratamiento_nivel_1": "Valorización",
                "tratamiento_nivel_3": "Co-procesamiento",
                "cantidad_toneladas": "500782,24",
                "region": "Metropolitana de Santiago",
                "entrada_salida": "2",
                "razon_social": "RECUPAC S.A.",
            },
            {
                "nombre_ler": "15 01 02 | Envases de plástico",
                "tratamiento_nivel_1": "Eliminación",
                "tratamiento_nivel_3": "Relleno sanitario",
                "cantidad_toneladas": "15,5",
                "region": "Valparaíso",
                "entrada_salida": "1",
                "razon_social": "PLANTA VALPO",
            },
            {
                "nombre_ler": "15 01 07 | Envases de vidrio",
                "tratamiento_nivel_1": "Valorización",
                "tratamiento_nivel_3": "Reciclaje de vidrio",
                "cantidad_toneladas": "0",
                "region": "Valparaíso",
                "entrada_salida": "1",
                "razon_social": "PLANTA CERO",
            },
        ]
    )

    tabla, resumen = analisis.limpiar(datos, 2022)
    assert len(tabla) == 2
    assert resumen["descartados"] == 1
    assert resumen["atipicos"] == 1
    assert bool(tabla.loc[0, "es_atipico"]) is True
    assert bool(tabla.loc[1, "es_atipico"]) is False

    # Filtros de calidad de datos
    sin_atipicos = analisis.filtrar(tabla, [2022], excluir_atipicos=True)
    assert len(sin_atipicos) == 1
    assert sin_atipicos.iloc[0]["material"] == "Plástico"

    solo_entradas = analisis.filtrar(tabla, [2022], solo_entradas=True)
    assert len(solo_entradas) == 1
    assert solo_entradas.iloc[0]["flujo"] == "Entrada (1)"


# ---------- Pruebas de métricas y estadísticos (Semana 12) ----------
def test_tasa_valorizacion_sin_informacion_no_falla():
    tabla = pd.DataFrame(
        [
            {"material": "Papel y cartón", "gestion": "Sin información", "toneladas": 100.0},
            {"material": "Vidrio", "gestion": "Sin información", "toneladas": 50.0},
        ]
    )
    assert analisis.tasa_valorizacion(tabla) is None
    assert analisis.tasa_por(tabla, "material").empty
    assert analisis.cobertura_gestion(tabla) == pytest.approx(0.0)


def test_cobertura_gestion_parcial():
    tabla = pd.DataFrame(
        [
            {"material": "Papel y cartón", "gestion": "Valorización", "toneladas": 60.0},
            {"material": "Papel y cartón", "gestion": "Sin información", "toneladas": 40.0},
        ]
    )
    assert analisis.cobertura_gestion(tabla) == pytest.approx(60.0)


def test_estadisticas_descriptivas_calculo_exacto():
    tabla = pd.DataFrame(
        [
            {"material": "Papel y cartón", "toneladas": 10.0},
            {"material": "Papel y cartón", "toneladas": 20.0},
            {"material": "Papel y cartón", "toneladas": 30.0},
            {"material": "Vidrio", "toneladas": 5.0},
        ]
    )
    stats = analisis.estadisticas_descriptivas(tabla, "material")
    carton = stats[stats["Categoría"] == "Papel y cartón"].iloc[0]
    assert carton["Registros"] == 3
    assert carton["Total (t)"] == pytest.approx(60.0)
    assert carton["Promedio (t)"] == pytest.approx(20.0)
    assert carton["Mediana (t)"] == pytest.approx(20.0)
    assert carton["Mínimo (t)"] == pytest.approx(10.0)
    assert carton["Máximo (t)"] == pytest.approx(30.0)
    assert carton["Varianza"] == pytest.approx(100.0)
    assert carton["Desv. estándar (t)"] == pytest.approx(10.0)
    assert stats.iloc[-1]["Categoría"] == "Total general"


def test_generar_hallazgos_incluye_atipicos_y_cobertura():
    tabla = pd.DataFrame(
        [
            {
                "material": "Papel y cartón",
                "region": "Metropolitana de Santiago",
                "gestion": "Valorización",
                "toneladas": 200000.0,
                "es_atipico": True,
            },
            {
                "material": "Plástico",
                "region": "Valparaíso",
                "gestion": "Sin información",
                "toneladas": 100000.0,
                "es_atipico": False,
            },
        ]
    )
    hallazgos = analisis.generar_hallazgos(tabla)
    texto = " ".join(hallazgos)
    assert "Papel y cartón" in texto
    assert "Metropolitana de Santiago" in texto
    assert "100.000 t" in texto
    assert "Sin información" in texto


# ---------- Pruebas del cliente API y respaldo JSON ----------
def test_descargar_recurso_pagina_correctamente(monkeypatch):
    llamadas = []

    def fake_consultar(accion, parametros):
        llamadas.append(parametros["offset"])
        if parametros["offset"] == 0:
            return {"records": [{"_id": 1}, {"_id": 2}], "total": 3}
        return {"records": [{"_id": 3}], "total": 3}

    monkeypatch.setattr(api, "consultar", fake_consultar)
    df = api.descargar_recurso("recurso-demo")
    assert len(df) == 3
    assert llamadas == [0, 2]


def test_consultar_lanza_error_api_si_success_false(monkeypatch):
    mock_resp = MagicMock()
    mock_resp.raise_for_status.return_value = None
    mock_resp.text = json.dumps({"success": False, "error": "Not found"})
    monkeypatch.setattr(api.requests, "get", lambda *a, **kw: mock_resp)

    with pytest.raises(api.ErrorAPI):
        api.consultar("datastore_search", {"resource_id": "invalido"})


def test_respaldo_json_guarda_y_recarga(tmp_path):
    ruta = tmp_path / "respaldo.json"
    registros = {2022: [{"nombre_ler": "Envases de papel y cartón", "cantidad_toneladas": "10"}]}
    catalogo = {2022: "id-2022"}

    api.guardar_respaldo_json(registros, catalogo, ruta=ruta)
    cargado = api.cargar_respaldo_json(ruta=ruta)
    assert cargado["catalogo"]["2022"] == "id-2022"

    df = api.obtener_anio_desde_respaldo(2022, ruta=ruta)
    assert len(df) == 1
    muestra = api.formatear_muestra_json(df, cantidad=1)
    assert "Envases de papel y cartón" in muestra
