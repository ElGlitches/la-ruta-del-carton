# La ruta del cartón (Solemne II, Taller de Programación II)

Aplicación web hecha en Python y Streamlit que consulta la API REST pública de datos.gob.cl (Subsecretaría del Medio Ambiente, SINADER) para revisar qué ocurre en Chile con los residuos de envases de papel y cartón frente a otros materiales entre 2014 y 2022.

Aplicación publicada en línea: https://la-ruta-del-carton-j7fglpcvswgxvtj8sfi6fq.streamlit.app

## Librerías usadas

El proyecto usa solo las librerías definidas en la pauta:

* `requests` para las consultas `GET` a la API CKAN de datos.gob.cl (`package_show` y `datastore_search`).
* `json` para leer las respuestas, armar filtros de consulta y guardar un respaldo local si el portal no responde.
* `pandas` para limpiar los datos, unificar columnas y regiones entre años y calcular estadísticos descriptivos.
* `matplotlib` para los gráficos de barras horizontales y la comparación anual.
* `streamlit` para la interfaz web con filtros laterales, indicadores, cinco pestañas y descarga en CSV.
* `pytest` solo para las pruebas automáticas de verificación.

## Estructura de la carpeta

```text
solemne2_ruta_del_carton/
├── app.py                      # Interfaz en Streamlit (filtros, indicadores y 5 vistas)
├── api.py                      # Consultas GET paginadas a datos.gob.cl y respaldo JSON
├── analisis.py                 # Limpieza, normalización de regiones y cálculos con pandas
├── probar_api.py               # Prueba de conexión de los 9 años y actualización del respaldo
├── data/
│   └── respaldo_envases.json   # Copia local en JSON por si datos.gob.cl está caído
├── tests/
│   └── test_proyecto.py        # 18 pruebas automáticas con pytest
├── .streamlit/config.toml      # Tema visual claro
├── requirements.txt            # Dependencias (requiere Streamlit >= 1.50)
└── pytest.ini                  # Configuración de pytest
```

## Cómo ejecutar el proyecto en local

Desde la carpeta `solemne2_ruta_del_carton/`:

### Windows (CMD o PowerShell)
```bash
python -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
```

### macOS o Linux
```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

### Probar la API y correr los tests (opcional)
```bash
python probar_api.py
pytest -v
```

### Abrir la aplicación
```bash
streamlit run app.py
```

La aplicación se abre en `http://localhost:8501`.

## Ajustes incorporados en la versión 2

Se conectaron los 9 paquetes oficiales individuales de SINADER (2014 a 2022) filtrando el subcapítulo de envases directo en el servidor, lo que eliminó los errores 404 de 2016 a 2019 y dejó la carga en cerca de un segundo por año.

En `analisis.py` se excluyeron las columnas de ID al buscar el tratamiento (esto corregía los códigos numéricos que aparecían en 2020), se homologaron los nombres de regiones que cambian entre años (como Metropolitana, O'Higgins y La Araucanía) y se ajustó la conversión numérica para leer bien las cantidades con doble punto que vienen en 2019 y 2020.

En `app.py` se agregaron dos opciones en el panel lateral para activar o excluir las declaraciones sobre 100.000 toneladas (1 en 2016 y 4 en 2022) y los registros marcados como salida (`entrada_salida = 2`). También se sumó la tabla de estadísticos descriptivos por material (promedio, mediana, mínimo, máximo, varianza y desviación estándar), el porcentaje de cobertura de gestión informada en los indicadores y un respaldo local en `data/respaldo_envases.json`.
