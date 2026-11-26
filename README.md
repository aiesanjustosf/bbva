# AIE San Justo · Suite bancaria BBVA

App en **Streamlit**, preparada para subirse a GitHub y desplegarse en Streamlit Community Cloud. Admite resúmenes BBVA Argentina con **texto seleccionable** (no escaneados).

## Funcionalidades

- Lectura de resúmenes PDF BBVA de diferentes empresas, cuentas y períodos.
- Tabla de todos los movimientos: fecha, cuenta, concepto, origen, débitos, créditos, saldo, clasificación y página del PDF.
- Clasificación revisable en pantalla: netos gravados **21%**, netos gravados **10,5%**, IVA, percepciones, SIRCREB, Ley 25.413, sellos, gastos exentos y otros impuestos.
- **Resumen operativo** en PDF, con subtotales brutos informativos (no duplicar).
- Control de conciliación de saldo inicial, débitos, créditos y saldo final por cada cuenta.
- Conciliación **opcional** contra mayor contable **Excel o CSV** (debe/haber configurable), con cotejo uno a uno y tolerancia en días.
- Listado separado de **pagos de préstamos** y de acreditaciones recibidas.
- Excel con hojas: Movimientos; Resumen Operativo (con fórmulas); Gastos detalle; Control de saldos; Pagos de créditos; Créditos recibidos; Gastos exentos; Conciliación banco; Conciliación mayor; Alertas; Datos del extracto. Las hojas de conciliación del mayor aparecen cuando está cargado.
- Caso de cuentas sin movimientos: los cargos informativos de la carátula **no** se contabilizan.

## Instalación en GitHub + Streamlit Cloud

1. Descomprimí el ZIP en una carpeta y subí **su contenido**, incluida `.streamlit`, a un nuevo repositorio GitHub (no subas extractos ni documentación de clientes).
2. En [share.streamlit.io](https://share.streamlit.io) elegí **Create app** y conectá ese repositorio.
3. Elegí `app.py` como **Main file path** y la rama predeterminada del repositorio.
4. El `requirements.txt` instala las dependencias; `runtime.txt` solicita Python 3.12.
5. Desplegá la app y cargá tus propios PDF en el navegador.
6. Si ya tenés el logo y favicon **oficiales** de AIE, reemplazá `assets/logo_aie.png` y `assets/favicon_aie.png` por los originales.

Para ejecución local:

```bash
python -m venv .venv
# Activar el entorno virtual correspondiente a tu sistema
pip install -r requirements.txt
streamlit run app.py
```

## Conciliación del mayor contable

Usar un XLSX o CSV con columnas equivalentes a Fecha, Debe y Haber, y opcionalmente Detalle. Seleccionarlas en la pantalla. Por defecto en el mayor de la cuenta Banco: **Debe equivale a ingreso al banco (Crédito)** y **Haber equivale a egreso (Débito)**. Si el archivo ya expresa las columnas como en el extracto, activar *invertir Debe/Haber*. El cotejo considera fecha, importe exacto y sentido; cada importe se empareja como máximo una vez. No admite compensaciones de varios a uno.

## Criterios y controles

- El parser trabaja sobre coordenadas de las columnas del extracto oficial de BBVA, y detecta el cierre del período por el texto del resumen.
- No mezcla cifras del cuadro informativo del acuerdo, saldos u otras condiciones de producto con débitos reales.
- Excluye líneas fuera del período (p.ej. 30/09 en resumen de octubre).
- Las retenciones Ley 25.413 se toman como débitos menos reintegros acreditados.
- La clasificación automática **no sustituye revisión profesional**: impuesto a sellos, exentos o cargos especiales deben verificarse; el resumen puede advertir IVA no computable.
- La herramienta no autentica usuarios ni conserva expedientes en una base de datos. Si se publica en Streamlit Cloud, se debe **restringir su acceso** antes de procesar información bancaria sensible. El código no incorpora ni publica los extractos de prueba.
- Cuando se modifiquen importes en el mayor, actualizar el archivo y volver a cargarlo.

## Casos de prueba de desarrollo (documentos originales no incluidos)

El motor se verificó con extractos BBVA de octubre 2026 en tres perfiles: cuenta **sin movimientos**, cuenta con **20 movimientos** y cuenta con **493 movimientos**. En los tres casos, los cálculos del total operativo y la conciliación de saldos coincidieron con los informes de control. **Los datos de los clientes y sus extractos no se entregan en el repositorio.**

## Estructura

```text
app.py
core/bbva.py
core/reconciliation.py
core/reports.py
assets/logo_aie.png
assets/favicon_aie.png
.streamlit/config.toml
requirements.txt
runtime.txt
tests/test_core.py
```
