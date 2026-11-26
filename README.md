# AIE San Justo · Suite bancaria BBVA

App en **Streamlit**, preparada para subirse a GitHub y desplegarse en Streamlit Community Cloud. Admite resúmenes BBVA Argentina con **texto seleccionable** (no escaneados).

## Funcionalidades

- Lectura de resúmenes PDF BBVA de diferentes empresas, cuentas y períodos.
- Carga del PDF centrada en la pantalla principal, sin barra lateral.
- Grillas de importes con formato argentino `1.000,00` (punto de miles y coma decimal); los valores internos siguen siendo numéricos.
- Tabla de todos los movimientos: fecha, cuenta, concepto, origen, débitos, créditos, saldo, clasificación y página del PDF.
- Clasificación revisable en pantalla: netos gravados **21%**, netos gravados **10,5%**, IVA, percepciones, SIRCREB, Ley 25.413, sellos, gastos exentos y otros impuestos.
- **Resumen operativo** en PDF, con subtotales brutos informativos (no duplicar).
- Control de conciliación de saldo inicial, débitos, créditos y saldo final por cada cuenta.
- **La conciliación es exclusivamente bancaria:** saldo inicial + créditos - débitos = saldo final del extracto, por cada cuenta; sin mayor contable.
- Listado separado de **pagos de préstamos** y de acreditaciones recibidas.
- Excel con formatos numéricos y separador de miles; Excel respeta los separadores regionales configurados en el equipo.
- Excel con hojas: Movimientos; Resumen Operativo (con fórmulas); Gastos detalle; Control de saldos; Pagos de créditos; Créditos recibidos; Gastos exentos; Alertas; Datos del extracto.
- Caso de cuentas sin movimientos: los cargos informativos de la carátula **no** se contabilizan.

## Instalación en GitHub + Streamlit Cloud

1. Descomprimí el ZIP en una carpeta y subí **su contenido**, incluida `.streamlit`, a un nuevo repositorio GitHub (no subas extractos ni documentación de clientes).
2. En [share.streamlit.io](https://share.streamlit.io) elegí **Create app** y conectá ese repositorio.
3. Elegí `app.py` como **Main file path** y la rama predeterminada del repositorio.
4. El `requirements.txt` instala las dependencias; `runtime.txt` solicita Python 3.12.
5. Desplegá la app y cargá tus propios PDF en el navegador.
6. El logo y favicon incluidos se tomaron de la captura de la interfaz AIE aportada como ejemplo. Para máxima nitidez, se pueden sustituir por los archivos oficiales en alta resolución (`assets/logo_aie.png` y `assets/favicon_aie.png`).

Para ejecución local:

```bash
python -m venv .venv
# Activar el entorno virtual correspondiente a tu sistema
pip install -r requirements.txt
streamlit run app.py
```

## Conciliación bancaria de saldos (sin mayor)

Para cada cuenta encontrada en el PDF, se verifica:

**Saldo inicial + total créditos - total débitos = saldo final calculado**

Luego se compara el saldo final calculado con el **saldo final que informa el PDF**. La tabla muestra importe inicial, débitos, créditos, saldo calculado, saldo PDF, diferencia y estado. Si falta un saldo o la diferencia excede la tolerancia de $0,02, se marca «Revisar». También contempla cuentas sin movimientos (0 débitos y 0 créditos).

**No se solicita ni procesa el mayor contable.**

## Criterios y controles

- El parser trabaja sobre coordenadas de las columnas del extracto oficial de BBVA, y detecta el cierre del período por el texto del resumen.
- No mezcla cifras del cuadro informativo del acuerdo, saldos u otras condiciones de producto con débitos reales.
- Excluye líneas fuera del período (p.ej. 30/09 en resumen de octubre).
- Las retenciones Ley 25.413 se toman como débitos menos reintegros acreditados.
- La clasificación automática **no sustituye revisión profesional**: impuesto a sellos, exentos o cargos especiales deben verificarse; el resumen puede advertir IVA no computable.
- La herramienta no autentica usuarios ni conserva expedientes en una base de datos. Si se publica en Streamlit Cloud, se debe **restringir su acceso** antes de procesar información bancaria sensible. El código no incorpora ni publica los extractos de prueba.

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
