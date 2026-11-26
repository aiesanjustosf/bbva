"""Generadores de Excel y PDF para registración contable."""
from __future__ import annotations
from io import BytesIO
from xml.sax.saxutils import escape
from datetime import datetime
import pandas as pd
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet,ParagraphStyle
from reportlab.lib.enums import TA_CENTER
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, KeepTogether
from .bbva import breakdown,summary_rows
from .reconciliation import balance_control


def ar(value):
    try:return f'{float(value):,.2f}'.replace(',','_').replace('.',',').replace('_','.')
    except (ValueError,TypeError):return '—'


# Columnas monetarias visibles en las tablas Streamlit.
# No convierte los datos fuente: los cálculos y los archivos Excel reciben float.
MONEY_GRID_COLUMNS={
    'Débito','Crédito','Saldo','Importe','Saldo inicial','Débitos','Créditos',
    'Saldo calculado','Saldo final PDF','Diferencia',
}

def grid_ar(df: pd.DataFrame) -> pd.DataFrame:
    out=df.copy()
    for col in out.columns:
        if col in MONEY_GRID_COLUMNS:
            out[col]=out[col].map(lambda x: ar(x) if pd.notna(x) else '—')
    return out


def credit_payments(df):
    if df.empty:return df.copy()
    return df.loc[df['Categoría'].eq('Pago de préstamo') & (df['Débito']>0)].copy()


def incoming_credits(df):
    if df.empty:return df.copy()
    return df.loc[df['Crédito']>0].copy()


def pdf_summary(statement, df, alerts=None) -> bytes:
    totals=breakdown(df)
    mem=BytesIO()
    doc=SimpleDocTemplate(mem,pagesize=A4,rightMargin=44,leftMargin=44,topMargin=46,bottomMargin=44)
    sty=getSampleStyleSheet()
    sty.add(ParagraphStyle(name='BigAIE',parent=sty['Title'],fontSize=15,leading=20,alignment=TA_CENTER,spaceAfter=13))
    sty.add(ParagraphStyle(name='SmallAIE',parent=sty['Normal'],fontSize=9,leading=13))
    elems=[Paragraph('Resumen Operativo: Registración Módulo IVA (BBVA)',sty['BigAIE']),
           Paragraph(f'<b>Empresa:</b> {escape(statement.company)}',sty['SmallAIE']),
           Paragraph(f'<b>CUIT:</b> {escape(statement.cuit or "No identificado")}',sty['SmallAIE']),
           Paragraph(f'<b>Período:</b> {statement.month:02d}/{statement.year} &nbsp;&nbsp; <b>Cuentas:</b> {escape(", ".join(statement.accounts))}',sty['SmallAIE']),Spacer(1,16)]
    rows=[['Concepto','Importe']]
    for k,val in summary_rows(totals): rows.append([k,'$ '+ar(val)])
    table=Table(rows,colWidths=[347,158],repeatRows=1,hAlign='CENTER')
    table.setStyle(TableStyle([
      ('BACKGROUND',(0,0),(-1,0),colors.HexColor('#D9E1EA')),
      ('TEXTCOLOR',(0,0),(-1,0),colors.HexColor('#12233C')),
      ('FONTNAME',(0,0),(-1,0),'Helvetica-Bold'),
      ('FONTNAME',(0,-1),(-1,-1),'Helvetica-Bold'),
      ('BACKGROUND',(0,-1),(-1,-1),colors.HexColor('#E9EFF5')),
      ('LINEBELOW',(0,0),(-1,0),0.7,colors.HexColor('#8595AA')),
      ('LINEBELOW',(0,-1),(-1,-1),0.7,colors.HexColor('#8595AA')),
      ('GRID',(0,0),(-1,-1),0.3,colors.HexColor('#ADB5C1')),
      ('VALIGN',(0,0),(-1,-1),'MIDDLE'),('ALIGN',(1,1),(1,-1),'RIGHT'),
      ('LEFTPADDING',(0,0),(-1,-1),9),('RIGHTPADDING',(0,0),(-1,-1),9),
      ('TOPPADDING',(0,0),(-1,-1),6),('BOTTOMPADDING',(0,0),(-1,-1),6),
      ('FONTSIZE',(0,0),(-1,-1),9),
    ]))
    elems.extend([table,Spacer(1,14),
      Paragraph('Los brutos son subtotales informativos; no se suman dos veces. Los impuestos se computan netos de reintegros. La clasificación debe verificarse antes de su registración.',sty['SmallAIE'])])
    if df.empty: elems.extend([Spacer(1,10),Paragraph('<b>Sin movimientos bancarios registrados durante el período.</b>',sty['SmallAIE'])])
    if alerts:
        elems.extend([Spacer(1,8),Paragraph('<b>Controles / advertencias:</b>',sty['SmallAIE'])])
        for msg in alerts[:4]:elems.append(Paragraph('• '+escape(str(msg)),sty['SmallAIE']))
    elems.extend([Spacer(1,14),Paragraph('Herramienta para uso interno - AIE San Justo',sty['SmallAIE'])])
    doc.build(elems)
    return mem.getvalue()


def xlsx_report(statement, df, extra_alerts=None) -> bytes:
    result=BytesIO()
    totals=breakdown(df)
    balance=balance_control(statement,df)
    cash=credit_payments(df)
    incoming=incoming_credits(df)
    operative=df.loc[df['Categoría'].isin([
       'Gasto gravado 21%','IVA 21%','Gasto gravado 10,5%','IVA 10,5%',
       'Gastos exentos','Impuesto de Sellos','Percepción IVA','Percepción IIBB','Ley 25.413',
       'SIRCREB','Otros impuestos'])].copy()
    with pd.ExcelWriter(result,engine='xlsxwriter',datetime_format='dd/mm/yyyy',date_format='dd/mm/yyyy') as writer:
        wb=writer.book
        title_fmt=wb.add_format({'bold':True,'font_size':15,'font_color':'#1A2A44','bottom':2,'bottom_color':'#DD6A29'})
        hdr=wb.add_format({'bold':True,'font_color':'white','bg_color':'#1A2A44','border':0,'text_wrap':True,'valign':'vcenter'})
        money=wb.add_format({'num_format':'#,##0.00;[Red](#,##0.00);–'})
        date_fmt=wb.add_format({'num_format':'dd/mm/yyyy'})
        total_fmt=wb.add_format({'bold':True,'bg_color':'#DCE9F3','num_format':'#,##0.00'})
        note_fmt=wb.add_format({'font_color':'#697D94','italic':True})
        def tab(name,table,widths=None,amt_cols=None,date_cols=None):
            table=table.copy().reset_index(drop=True)
            if len(table)==0:table=table.iloc[:0]
            table.to_excel(writer,sheet_name=name,index=False,startrow=2)
            sh=writer.sheets[name];sh.write(0,0,f'AIE San Justo  |  BBVA  |  {statement.company}',title_fmt)
            for i,col in enumerate(table.columns):
                sh.write(2,i,str(col),hdr)
                default=min(42,max(13,len(str(col))+4))
                if widths and i in widths: default=widths[i]
                sh.set_column(i,i,default, money if amt_cols and str(col) in amt_cols else date_fmt if date_cols and str(col) in date_cols else None)
            sh.freeze_panes(3,0)
            if len(table):sh.autofilter(2,0,2+len(table),len(table.columns)-1)
            sh.set_row(2,26)
            return sh
        tab('Movimientos',df,{2:40,3:44,8:26,9:35},['Débito','Crédito','Saldo'],['Fecha'])
        sh=wb.add_worksheet('Resumen Operativo')
        sh.set_column('A:A',48);sh.set_column('B:B',20,money)
        sh.write('A1','AIE San Justo  |  Resumen Operativo BBVA',title_fmt)
        sh.write('A3','Concepto',hdr);sh.write('B3','Importe',hdr)
        for i,(label,value) in enumerate(summary_rows(totals),start=3):
            sh.write(i,0,label)
            if label.startswith('TOTAL GASTOS'):
                sh.write_formula(i,1,'=SUM(B4:B5,B7:B8,B10:B16)',total_fmt,float(value))
            elif label.startswith('Bruto 21%'):
                sh.write_formula(i,1,'=SUM(B4:B5)',money,float(value))
            elif label.startswith('Bruto 10,5%'):
                sh.write_formula(i,1,'=SUM(B7:B8)',money,float(value))
            else: sh.write_number(i,1,float(value),money)
        sh.write('A20','Los brutos se incluyen para control y NO se duplican en el total.',note_fmt)
        tab('Gastos detalle',operative,{3:44,8:26},['Débito','Crédito','Saldo'],['Fecha'])
        tab('Control de saldos',balance,{0:24},['Saldo inicial','Débitos','Créditos','Saldo calculado','Saldo final PDF','Diferencia'])
        tab('Pagos de créditos',cash,{3:44},['Débito','Crédito','Saldo'],['Fecha'])
        tab('Créditos recibidos',incoming,{3:44},['Débito','Crédito','Saldo'],['Fecha'])
        tab('Gastos exentos',df[df['Categoría'].isin(['Gastos exentos','Impuesto de Sellos'])],{3:44},['Débito','Crédito','Saldo'],['Fecha'])
        warnings=statement.warnings+(extra_alerts or [])
        alerts=pd.DataFrame({'Alertas y observaciones':warnings or ['Sin observaciones automáticas.']})
        tab('Alertas',alerts,{0:98})
        meta=pd.DataFrame({'Campo':['Banco','Razón social','CUIT','Período','Cuentas','Archivo origen','Cantidad de movimientos'],
          'Valor':['BBVA Argentina',statement.company,statement.cuit,f'{statement.month:02d}/{statement.year}',', '.join(statement.accounts),statement.source_name,len(df)]})
        tab('Datos del extracto',meta,{0:30,1:75})
    return result.getvalue()
