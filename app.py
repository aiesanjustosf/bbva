"""AIE San Justo | BBVA Argentina | Streamlit."""
from __future__ import annotations
import html
from pathlib import Path
import pandas as pd
import streamlit as st
from core.bbva import parse_bbva,breakdown,summary_rows,CATEGORIES,OPERATIVE
from core.reconciliation import balance_control,read_ledger,normalize_ledger,reconcile
from core.reports import ar,pdf_summary,xlsx_report,credit_payments,incoming_credits

ROOT=Path(__file__).resolve().parent
ICON=ROOT/'assets'/'favicon_aie.png'
LOGO=ROOT/'assets'/'logo_aie.png'
st.set_page_config(page_title='AIE San Justo | BBVA',page_icon=str(ICON) if ICON.exists() else '🏦',layout='wide',initial_sidebar_state='expanded')
st.markdown('''<style>
.block-container {max-width:1150px;padding-top:1.6rem;padding-bottom:3rem}
html,body,[class*="css"] {font-family:"Arial",sans-serif}
header[data-testid="stHeader"] {background:transparent}
h1,h2,h3 {color:#1A2A44;letter-spacing:-.025em}
div[data-testid="stMetric"] {border:1px solid #E2E6EC;border-radius:12px;padding:12px 16px;background:white}
[data-testid="stSidebar"] {border-right:1px solid #E4E7EB}
.aiehero {margin:5px auto 25px;text-align:center;max-width:900px}
.aiehero h1 {font-size:2rem;font-weight:760;margin:.3rem 0}
.aiehero p{color:#667385;font-size:.96rem}
.aie-label {color:#E77731;font-weight:700;text-transform:uppercase;letter-spacing:.16em;font-size:.75rem}
</style>''',unsafe_allow_html=True)
if LOGO.exists():
    left,center,right=st.columns([4,1.2,4])
    with center:st.image(str(LOGO),use_container_width=True)
st.markdown('<div class="aiehero"><span class="aie-label">AIE San Justo · Suite Bancaria</span><h1>Control y resumen operativo · BBVA</h1><p>Movimientos · Conciliación · IVA por alícuota · Impuestos · Créditos pagados</p></div>',unsafe_allow_html=True)

@st.cache_data(show_spinner=False)
def extract(data:bytes, name:str):return parse_bbva(data,name)

with st.sidebar:
    st.header('1 · Cargar resumen BBVA')
    input_pdf=st.file_uploader('Extracto original del BBVA (.pdf)',type=['pdf'],accept_multiple_files=False)
    st.caption('Formato: resumen de cuentas BBVA Argentina. La lectura requiere texto seleccionable; no se realiza OCR.')
    st.divider()
    st.header('2 · Conciliación contable')
    ledger_file=st.file_uploader('Mayor contable (.xlsx o .csv), opcional',type=['xlsx','csv'])
    st.caption('Debe = ingreso al banco; Haber = egreso del banco, salvo que inviertas el sentido en la configuración.')
    st.divider()
    st.caption('Los archivos se procesan durante la sesión. El ZIP no contiene información bancaria de clientes.')

if not input_pdf:
    st.info('Subí un resumen BBVA desde la barra lateral. Podés cargar extractos de distintas empresas y períodos, incluso cuentas sin movimientos.')
    with st.expander('¿Qué incluye esta aplicación?',expanded=True):
        st.write('Lectura de múltiples cuentas, saldos y movimientos; clasificación editable de gravados al 21% y 10,5%, percepciones, SIRCREB, Ley 25.413, sellos y exentos; conciliación con mayor contable, pagos de préstamos y exportación Excel/PDF.')
    st.stop()
try:
    statement=extract(input_pdf.getvalue(),input_pdf.name)
except Exception as exc:
    st.error(f'No se pudo interpretar el extracto: {exc}')
    st.caption('Comprobá que el PDF sea un resumen BBVA Argentina con texto seleccionable, sin contraseña y que incluya el período.')
    st.stop()

st.subheader(statement.company)
st.caption(f'CUIT: {statement.cuit or "No identificado"}  ·  Período: {statement.month:02d}/{statement.year}  ·  Cuentas: {", ".join(statement.accounts)}')
if statement.warnings:
    for msg in statement.warnings: st.warning(msg)

key='bbva_editor_'+str(hash(input_pdf.getvalue()))
if key not in st.session_state:
    st.session_state[key]=statement.movements.copy()

editable=st.session_state[key]
# La categoría y observación pueden corregirse sin alterar el importe bancario original.
tabs=st.tabs(['Movimientos','Resumen operativo','Conciliación','Préstamos y créditos','Exportar','Ayuda'])

with tabs[0]:
    st.markdown('#### Movimientos del extracto')
    a,b,c=st.columns(3)
    a.metric('Movimientos',f'{len(editable):,}'.replace(',','.'))
    b.metric('Débitos',f'$ {ar(editable["Débito"].sum())}')
    c.metric('Créditos',f'$ {ar(editable["Crédito"].sum())}')
    st.caption('Corregí **Categoría** u **Observaciones** cuando sea necesario. Las fechas, importes, saldos y la página de origen se mantienen como evidencia del PDF.')
    if len(editable):
        show=st.data_editor(editable,hide_index=True,key='editor_'+key,use_container_width=True,
          num_rows='fixed',height=440,
          disabled=['ID','Fecha','Cuenta','Descripción','Origen','Débito','Crédito','Saldo','Página PDF'],
          column_config={
            'Categoría':st.column_config.SelectboxColumn('Categoría',options=CATEGORIES,required=True,width='medium'),
            'Descripción':st.column_config.TextColumn('Descripción',width='large'),
            'Observaciones':st.column_config.TextColumn('Observaciones',width='large'),
            'Débito':st.column_config.NumberColumn('Débito',format='%.2f'),
            'Crédito':st.column_config.NumberColumn('Crédito',format='%.2f'),
            'Saldo':st.column_config.NumberColumn('Saldo',format='%.2f'),
          })
        st.session_state[key]=show.copy()
        editable=st.session_state[key]
    else:st.success('El período no registra movimientos bancarios.')
    if st.button('Restablecer clasificación automática',type='secondary'):
        st.session_state[key]=statement.movements.copy()
        st.rerun()

sums=breakdown(editable)
with tabs[1]:
    st.markdown('#### Resumen Operativo · Registración Módulo IVA')
    c1,c2,c3=st.columns(3)
    c1.metric('Neto gravado 21%',f'$ {ar(sums["Neto 21%"])}')
    c2.metric('Neto gravado 10,5%',f'$ {ar(sums["Neto 10,5%"])}')
    c3.metric('Total gastos e impuestos',f'$ {ar(sums["Total operativo"])}')
    rec=pd.DataFrame(summary_rows(sums),columns=['Concepto','Importe'])
    st.dataframe(rec,hide_index=True,use_container_width=True,column_config={'Importe':st.column_config.NumberColumn(format='$ %.2f')})
    st.caption('Los importes brutos son subtotales de comprobación: no se suman nuevamente. La Ley 25.413 se informa neta de devoluciones registradas en el extracto.')
    sub=editable[editable['Categoría'].isin(OPERATIVE)]
    with st.expander('Movimientos que integran el resumen'):
        st.dataframe(sub,hide_index=True,use_container_width=True)
    ignored=editable[editable['Categoría'].eq('Revisar')]
    if len(ignored):st.error(f'{len(ignored)} movimientos tienen clasificación pendiente. Revisalos antes de registrar.')
    if sums['Neto 21%'] and abs(sums['Neto 21%']*0.21-sums['IVA 21%'])>max(2,sums['Neto 21%']*.002):
        st.warning('El IVA 21% no guarda la relación habitual con las comisiones: podría existir una clasificación faltante o algún cargo particular.')
    if sums['Neto 10,5%'] and abs(sums['Neto 10,5%']*.105-sums['IVA 10,5%'])>max(2,sums['Neto 10,5%']*.002):
        st.warning('Revisá la composición de los intereses y la alícuota reducida de IVA.')

with tabs[2]:
    st.markdown('#### Control del saldo bancario')
    bal=balance_control(statement,editable)
    st.dataframe(bal,hide_index=True,use_container_width=True)
    if (bal['Estado']=='OK').all(): st.success('Saldos iniciales y finales conciliados contra el PDF en todas las cuentas.')
    else:st.error('Hay diferencias o saldos sin identificar. No se debe dar por conciliado el extracto.')
    st.divider()
    st.markdown('#### Conciliación contra el mayor contable')
    bank_match=ledger_match=None
    if ledger_file:
        try:
            mayor=read_ledger(ledger_file.getvalue(),ledger_file.name)
            cols=list(mayor.columns)
            if len(cols)<3: raise ValueError('El mayor necesita al menos columnas de fecha, debe y haber.')
            c1,c2,c3,c4=st.columns(4)
            def suggest(names):
                for part in names:
                    for col in cols:
                        if part in str(col).lower():return col
                return cols[0]
            datecol=c1.selectbox('Fecha',cols,index=cols.index(suggest(['fecha','date'])))
            debe=c2.selectbox('Debe',cols,index=cols.index(suggest(['debe','debito','débito'])))
            haber=c3.selectbox('Haber',cols,index=cols.index(suggest(['haber','credito','crédito'])))
            other=[col for col in cols if col not in (datecol,debe,haber)]
            desc=c4.selectbox('Detalle (opcional)',['Sin descripción']+cols,index=0 if not other else cols.index(suggest(['concepto','descripcion','detalle']))+1)
            rev=st.checkbox('El archivo usa débitos/créditos bancarios (invertir Debe/Haber)',value=False)
            tolerance=st.slider('Margen de días para emparejar',min_value=0,max_value=5,value=0)
            led=normalize_ledger(mayor,datecol,debe,haber,None if desc=='Sin descripción' else desc,reverse=rev)
            bank_match,ledger_match=reconcile(editable,led,tolerance_days=tolerance)
            s1,s2,s3=st.columns(3)
            s1.metric('Conciliados',str(int((bank_match['Estado']=='Conciliado').sum())))
            s2.metric('Pendientes en mayor',str(int((bank_match['Estado']!='Conciliado').sum())))
            s3.metric('Pendientes en banco',str(int((ledger_match['Estado']!='Conciliado').sum())))
            st.markdown('**Extracto vs. mayor**')
            st.dataframe(bank_match,hide_index=True,use_container_width=True)
            st.markdown('**Mayor vs. extracto**')
            st.dataframe(ledger_match,hide_index=True,use_container_width=True)
            st.caption('Se compara por importe, sentido (débito/crédito) y fecha. Cada movimiento se utiliza una sola vez. Las diferencias requieren revisión contable.')
        except Exception as exc:
            st.error(f'No se pudo conciliar el mayor: {exc}')
    else:st.info('Para cruzar contra el mayor, cargá un Excel o CSV desde la barra lateral. El control de saldos del PDF ya está disponible arriba.')

with tabs[3]:
    st.markdown('#### Pagos de préstamos / cuotas debitadas')
    loan=credit_payments(editable)
    if loan.empty:st.info('No se identificaron pagos de préstamos en los movimientos del período.')
    else:
        st.metric('Total debitado por préstamos',f'$ {ar(loan["Débito"].sum())}')
        st.dataframe(loan,hide_index=True,use_container_width=True)
    st.caption('Se listan los pagos efectivamente debitados; el PDF puede no separar amortización de capital, intereses y seguros. Un acuerdo de descubierto no equivale a un préstamo pagado.')
    st.divider()
    st.markdown('#### Acreditaciones recibidas')
    inc=incoming_credits(editable)
    if inc.empty:st.info('No se registraron acreditaciones durante el período.')
    else:st.dataframe(inc,hide_index=True,use_container_width=True)

with tabs[4]:
    st.markdown('#### Exportaciones contables')
    c1,c2=st.columns(2)
    stem=f'BBVA_{statement.month:02d}_{statement.year}'
    try:
        excel=xlsx_report(statement,editable,bank_match if 'bank_match' in locals() else None,ledger_match if 'ledger_match' in locals() else None)
        c1.download_button('Descargar Excel completo',excel,file_name=f'AIE_{stem}_movimientos_conciliacion.xlsx',mime='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',use_container_width=True,type='primary')
    except Exception as exc:st.error(f'Error al preparar Excel: {exc}')
    try:
        pdf=pdf_summary(statement,editable)
        c2.download_button('Descargar resumen operativo PDF',pdf,file_name=f'AIE_{stem}_resumen_operativo.pdf',mime='application/pdf',use_container_width=True)
    except Exception as exc:st.error(f'Error al preparar PDF: {exc}')
    st.caption('El Excel incluye movimientos, resumen con fórmulas, gastos, control de saldos, pagos de préstamos, acreditaciones, exentos y conciliación con el mayor cuando esté cargado.')

with tabs[5]:
    st.markdown('#### Criterios contables y limitaciones')
    st.write('**Período:** el motor usa el mes de cierre informado en el resumen y excluye automáticamente las líneas de meses anteriores (como 30/09).')
    st.write('**Movimientos sin cargos:** una carátula con intereses, límites o tarifas informativas no se considera movimiento efectivo.')
    st.write('**Reglas modificables:** la categoría puede cambiarse en la tabla; el movimiento bancario original no se altera.')
    st.write('**Créditos:** los débitos por cuotas y préstamos se listan aparte, pero no se mezclan en gastos bancarios sin desglose contable.')
    st.write('**Conciliación:** el cotejo con mayor es por fecha y monto (uno a uno), no por nombre del tercero ni por número de comprobante.')
    st.write('**Precaución:** el resumen operativo es un auxiliar de trabajo. Revisar imputación y crédito fiscal antes de registrar, especialmente cuando el extracto advierte sobre IVA no computable.')
    st.write('**Formatos:** PDF con texto seleccionable de BBVA Argentina. No analiza PDFs escaneados ni extractos de otros bancos.')
