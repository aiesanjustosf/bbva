"""Lector de resúmenes BBVA Argentina (PDF con texto seleccionable).

Reglas clave:
- Solo los movimientos del detalle se consideran transacciones.
- Las cifras informativas (acuerdos, honorarios, intereses proyectados) no son débitos.
- Se mantiene la trazabilidad (página, cuenta, renglón y saldo de cada movimiento).
- Se evitan deduplicaciones: puede haber operaciones idénticas, ambas legítimas.
"""
from __future__ import annotations
from collections import Counter
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, InvalidOperation
import re
import unicodedata
import fitz
import pandas as pd

ZERO = Decimal('0.00')
MONEY_RE = re.compile(r'^[+-]?\d{1,3}(?:\.\d{3})*(?:,\d{2})$|^[+-]?\d+(?:,\d{2})$')
ACCOUNT_RE = re.compile(r'CC\s*\$\s*(\d{3}-\d{6}/\d)', re.I)
MOVEMENT_ACCOUNT_RE = re.compile(r'CC\s*\$\s*(\d{3}-\d{6}/\d)\s*\(Cta\.Cte\.Bancaria\)\s*-\s*Iva',re.I)
DATE_RE = re.compile(r'^\d{2}/\d{2}$')
NAME_CUIT_RE = re.compile(r'([A-Z0-9., &/ÁÉÍÓÚÑ-]{10,})\((\d{2}-\d{8}-\d)\)',re.I)
MONTHS = {'ENERO':1,'FEBRERO':2,'MARZO':3,'ABRIL':4,'MAYO':5,'JUNIO':6,'JULIO':7,'AGOSTO':8,'SEPTIEMBRE':9,'OCTUBRE':10,'NOVIEMBRE':11,'DICIEMBRE':12}
CATEGORIES = [
  'Gasto gravado 21%', 'IVA 21%', 'Gasto gravado 10,5%', 'IVA 10,5%',
  'Gastos exentos', 'Percepción IVA', 'Percepción IIBB', 'Ley 25.413',
  'SIRCREB', 'Impuesto de Sellos', 'Otros impuestos', 'Pago de préstamo',
  'Crédito recibido', 'Transferencias / pagos', 'Débito automático',
  'Inversiones', 'Acreditaciones', 'Otros movimientos', 'Revisar',
]
OPERATIVE = set(CATEGORIES[:11])


def norm(s: str) -> str:
    return ''.join(c for c in unicodedata.normalize('NFKD',str(s or '').upper()) if not unicodedata.combining(c))


def money(s) -> Decimal:
    s=str(s or '').replace('$','').replace(' ','').replace('\u2212','-')
    try: return Decimal(s.replace('.','').replace(',','.'))
    except InvalidOperation: return ZERO


def is_stamp_tax(desc: str) -> bool:
    x = norm(desc)
    return bool(re.search(r'\b(?:IMPUESTO|IMP)\.?\s*(?:DE\s+)?SELLOS?\b|\bSELLADOS?\b', x))


def classify(desc: str, debit: Decimal=ZERO, credit: Decimal=ZERO) -> str:
    x = norm(desc)
    if 'PERCEPCION' in x and 'IVA' in x or ('RG 2408' in x and 'IVA' in x): return 'Percepción IVA'
    if 'SIRCREB' in x: return 'SIRCREB'
    if 'IMP.LEY 25413' in x or 'LEY NRO 25.413' in x or 'LEY 25.413' in x or 'LEY 25413' in x: return 'Ley 25.413'
    if is_stamp_tax(desc): return 'Gastos exentos'
    if 'PERCEPCION' in x and ('INGRESOS BRUTOS' in x or 'IIBB' in x): return 'Percepción IIBB'
    if 'IVA R.I.' in x or 'IVA REDUC' in x or 'IVA 10,5' in x or 'IVA 10.5' in x: return 'IVA 10,5%'
    if 'IVA TASA GENERAL' in x or 'IVA 21' in x: return 'IVA 21%'
    if ('INTERES SALDO DEUD' in x or 'INTERESES SALDO DEUD' in x or 'AJUSTE INTERESES' in x): return 'Gasto gravado 10,5%'
    if any(q in x for q in ('COMISION', 'COMI TRANSFERENCIA', 'COM MANT', 'MANTENIMIENTO DE CUENTA', 'SERVICIO MODULO', 'SERVICIO CUENTA','COM. TRANS')): return 'Gasto gravado 21%'
    if any(q in x for q in ('SIN IVA', 'CARGO EXENTO', 'GASTO EXENTO')):return 'Gastos exentos'
    if ('IMPUESTO' in x or 'IMP.' in x) and debit: return 'Otros impuestos'
    if any(q in x for q in ('PRESTAMO', 'PRESTAMOS', 'DEBITO CUOTA', 'PAGO CUOTA', 'PAGO DE CUOTA', 'CREDITO PRENDARIO', 'AMORTIZACION')) and debit: return 'Pago de préstamo'
    if any(q in x for q in ('PLAZO FIJO','FONDO COMUN','FONDOS DE INVERSION','SUSCRIPCION','RESCATE FCI')):return 'Inversiones'
    if any(q in x for q in ('TRANSFERENCIA','PAGO AFIP','PAGOS AFIP','PAGO DE HABERES', 'DEBITO DIRECTO','DEBITO AUTOMATICO', 'DEBIN','CUENTA VISA','PAGO TARJETA')):
        return 'Transferencias / pagos' if 'TRANSFERENCIA' in x or 'PAGO' in x else 'Débito automático'
    if credit: return 'Acreditaciones'
    if debit: return 'Otros movimientos'
    return 'Revisar'


@dataclass
class BankAccount:
    number: str
    opening: Decimal | None = None
    closing: Decimal | None = None
    original_opening: Decimal | None = None
    extras: dict = field(default_factory=dict)


@dataclass
class ParsedStatement:
    company: str
    cuit: str
    year: int
    month: int
    accounts: dict[str, BankAccount]
    movements: pd.DataFrame
    warnings: list[str]
    source_name: str = ''
    

def rows_from_words(page):
    """Devuelve filas de fecha sin depender de columnas espaciadas del texto PDF."""
    words = page.get_text('words')
    anchors=[w for w in words if w[0]<90 and DATE_RE.fullmatch(w[4])]
    # Evita fechas sueltas del cuadro de avisos / columnas de transferencias.
    rows=[]
    for a in anchors:
        y=(a[1]+a[3])/2
        if not any(x[0]>132 and abs((x[1]+x[3])/2-y)<4.3 for x in words): continue
        row=sorted([w for w in words if abs((w[1]+w[3])/2-y)<4.3],key=lambda w:w[0])
        if not any(w[2]>=540 and MONEY_RE.fullmatch(w[4]) for w in row):continue
        description=' '.join(w[4] for w in row if 132<=w[0]<375)
        debit_strings=[w[4] for w in row if 350<=w[2]<450 and MONEY_RE.fullmatch(w[4])]
        credit_strings=[w[4] for w in row if 450<=w[2]<515 and MONEY_RE.fullmatch(w[4])]
        balance_strings=[w[4] for w in row if w[2]>=515 and MONEY_RE.fullmatch(w[4])]
        if not description or not balance_strings:continue
        debit=abs(money(debit_strings[-1])) if debit_strings else ZERO
        credit=abs(money(credit_strings[-1])) if credit_strings else ZERO
        # Cargo negativo en columna débitos; devolución positiva en columna crédito.
        # En caso excepcional de negativo en créditos, respetar signo para conciliación.
        if credit_strings and credit_strings[-1].startswith('-'):
            debit+=credit;credit=ZERO
        origin=' '.join(w[4] for w in row if 96<=w[0]<132)
        rows.append({'day_month':a[4], 'description':description, 'debit':debit,
                     'credit':credit, 'balance':money(balance_strings[-1]),
                     'origin':origin, 'y':y})
    return rows


def _get_summary_saldo(words, y):
    arr=[w for w in words if w[2]>=515 and abs((w[1]+w[3])/2-y)<5 and MONEY_RE.fullmatch(w[4])]
    return money(arr[-1][4]) if arr else None


def parse_bbva(content: bytes, filename: str='') -> ParsedStatement:
    pdf = fitz.open(stream=content, filetype='pdf')
    if not pdf.page_count: raise ValueError('El PDF está vacío.')
    full='\n'.join(p.get_text(sort=True) for p in pdf)
    if 'BBVA' not in full.upper():
        raise ValueError('El archivo no se reconoce como un resumen BBVA.')
    company='Empresa no identificada'
    cuit=''
    m=NAME_CUIT_RE.search(full)
    if m:
        company=' '.join(m.group(1).split()).strip(' -')
        company=re.sub(r'\s+(?:ESTABL|TRANSPORTE)$','',company,flags=re.I)
        cuit=m.group(2)
    if company=='Empresa no identificada':
        p0=pdf[0].get_text(sort=True)
        cm_name=re.search(r'(?m)^\s*(ANTONIO[^\n]*?\bSRL)\s*$',p0,re.I)
        if cm_name:company=' '.join(cm_name.group(1).split())
    if not cuit:
        cm=re.search(r'\b(\d{2}-\d{8}-\d)\b',full)
        if cm: cuit=cm.group(1)
    # En BBVA figura la razón social completa dentro de «Intervinientes».
    mov_months=[]
    all_candidates={}
    for p in pdf:
        for m in ACCOUNT_RE.finditer(p.get_text(sort=True)):
            all_candidates.setdefault(m.group(1),BankAccount(m.group(1)))
    if not all_candidates:
        raise ValueError('No se encontraron cuentas corrientes del BBVA en el PDF.')
    parsed_rows=[]
    active_account=None
    for pno, page in enumerate(pdf, start=1):
        ptxt=page.get_text(sort=True)
        words=page.get_text('words')
        # Encabezados de cuentas del detalle, no el listado de la carátula.
        # Posición vertical de la cuenta usada para saber a cuál pertenece cada tabla.
        header_positions=[]
        for w in words:
            if re.fullmatch(r'\d{3}-\d{6}/\d',w[4]) and w[4] in all_candidates:
                y=(w[1]+w[3])/2
                nearby=' '.join(a[4] for a in words if abs((a[1]+a[3])/2-y)<4 and 130<=a[0]<=500)
                # encabezado de movimientos dice «Iva-Responsable Inscripto»;
                # diferencia con listados de cuenta y con portadas.
                if 'Iva' in nearby and 'Inscripto' in nearby:
                    header_positions.append((y,w[4]))
        header_positions.sort()
        if header_positions: active_account=header_positions[0][1]
        for acc_y,acc in header_positions:
            acc_obj=all_candidates[acc]
            # Captura apertura / cierre en el segmento entre encabezados.
            next_y=min([h[0] for h in header_positions if h[0]>acc_y] or [900])
            for row in sorted(words,key=lambda v:v[1]):
                y=(row[1]+row[3])/2
                if not(acc_y<y<next_y):continue
                if row[4].upper()=='SALDO' and 130<=row[0]<170:
                    same=[x[4] for x in words if 130<=x[0]<340 and abs((x[1]+x[3])/2-y)<4]
                    phrase=' '.join(same).upper()
                    val=_get_summary_saldo(words,y)
                    if 'ANTERIOR' in phrase and val is not None:
                        acc_obj.original_opening=val
                    if 'SALDO AL' in phrase and val is not None:
                        acc_obj.closing=val
        candidates=rows_from_words(page)
        for row in candidates:
            if header_positions:
                choices=[(y,a) for y,a in header_positions if y<row['y']]
                if not choices:continue
                account=choices[-1][1]
            else:account=active_account
            if not account:continue
            mm=int(row['day_month'][3:5]);mov_months.append(mm)
            parsed_rows.append({**row,'account':account,'page':pno})
    month=None
    # Mes de cierre del extracto; se admite el sellado debitado del mes inmediato anterior.
    final=re.findall(r'SALDO\s+AL\s+\d{1,2}\s+DE\s+('+'|'.join(MONTHS)+r')',norm(full))
    if final:month=Counter(MONTHS[x] for x in final).most_common(1)[0][0]
    if not month and mov_months:month=Counter(mov_months).most_common(1)[0][0]
    if not month:
        dates=re.findall(r'\d{2}/(\d{2})/20\d{2}',full)
        month=Counter(int(x) for x in dates if 1<=int(x)<=12).most_common(1)[0][0] if dates else 0
    if not month:
        raise ValueError('No se pudo identificar el mes del extracto. Revisá que sea un resumen BBVA con texto seleccionable.')
    years=re.findall(r'20(?:2\d|3\d)',full)
    year=Counter(int(x) for x in years).most_common(1)[0][0] if years else 0
    if not year:
        raise ValueError('No se pudo determinar el año de este extracto BBVA.')
    relevant=[]
    included_by_account={acc: [] for acc in all_candidates}
    previous_month=12 if month==1 else month-1
    prior_stamp_count=0
    for row in parsed_rows:
        dm=row['day_month']
        day,mo=int(dm[:2]),int(dm[3:])
        prior_stamp=(mo==previous_month and is_stamp_tax(row['description'])
                     and bool(row['debit'] or row['credit']))
        if mo!=month and not prior_stamp:continue
        movement_year=year-1 if month==1 and prior_stamp else year
        try:dt=date(movement_year,mo,day)
        except ValueError:continue
        observation=''
        if prior_stamp:
            prior_stamp_count+=1
            observation='Sellado del mes anterior incluido en el extracto. Verificar que no se haya contabilizado previamente.'
        included_by_account[row['account']].append(row)
        relevant.append({'ID':len(relevant)+1,'Fecha':dt,'Cuenta':row['account'],
                         'Descripción':row['description'],'Origen':row['origin'],
                         'Débito':float(row['debit']),'Crédito':float(row['credit']),
                         'Saldo':float(row['balance']),'Categoría':classify(row['description'],row['debit'],row['credit']),
                         'Observaciones':observation,'Página PDF':row['page']})
    for acc,obj in all_candidates.items():
        ar=[r for r in parsed_rows if r['account']==acc]
        included=included_by_account[acc]
        obj.opening=obj.original_opening
        if included:
            # El saldo inicial debe preceder al primer movimiento efectivamente incluido.
            first=included[0]
            first_index=next(i for i,r in enumerate(ar) if r is first)
            if first_index>0:
                obj.opening=ar[first_index-1]['balance']
            if obj.opening is None:
                obj.opening=first['balance']+first['debit']-first['credit']
            if obj.closing is None:
                obj.closing=included[-1]['balance']
    cols=['ID','Fecha','Cuenta','Descripción','Origen','Débito','Crédito','Saldo','Categoría','Observaciones','Página PDF']
    df=pd.DataFrame(relevant,columns=cols)
    warnings=[]
    if prior_stamp_count:
        warnings.append(f'Se incluyeron {prior_stamp_count} movimiento(s) de sellado del mes anterior como gastos exentos. Verificá que no estén registrados previamente.')
    if not len(df): warnings.append('Las cuentas del período no registran movimientos. No se considerarán cargos de la carátula como gastos.')
    for acc,obj in all_candidates.items():
        if obj.opening is None or obj.closing is None:
            warnings.append(f'No se pudo leer apertura o cierre de la cuenta {acc}; revisá su conciliación manualmente.')
            continue
        dat=df.loc[df['Cuenta']==acc]
        actual=Decimal(str(obj.opening)) + sum((Decimal(str(v)) for v in dat['Crédito']),ZERO) - sum((Decimal(str(v)) for v in dat['Débito']),ZERO)
        if abs(actual - obj.closing)>Decimal('0.02'):
            warnings.append(f'Diferencia de saldo en cuenta {acc}: calculado {actual:,.2f} vs. PDF {obj.closing:,.2f}. Revisar movimientos extraídos.')
    return ParsedStatement(company,cuit,year,month,all_candidates,df,warnings,filename)


def breakdown(df:pd.DataFrame)->dict[str,float]:
    """Totales de débitos netos de reintegros; los brutos son solo subtotales."""
    totals={x:0.0 for x in CATEGORIES}
    if not df.empty:
        g=df.groupby('Categoría',dropna=False)[['Débito','Crédito']].sum()
        for cat,r in g.iterrows():
            totals[str(cat)]=round(float(r['Débito']-r['Crédito']),2)
    net21=totals.get('Gasto gravado 21%',0.0)
    net105=totals.get('Gasto gravado 10,5%',0.0)
    iva21=totals.get('IVA 21%',0.0)
    iva105=totals.get('IVA 10,5%',0.0)
    total=round(sum(totals.get(k,0.0) for k in OPERATIVE),2)
    totals.update({'Neto 21%':net21,'Bruto 21% (informativo)':round(net21+iva21,2),
                   'Neto 10,5%':net105,'Bruto 10,5% (informativo)':round(net105+iva105,2),
                   'Total operativo':total})
    return totals


def summary_rows(t:dict[str,float]):
    return [
        ('Neto gastos/comisiones 21%',t.get('Gasto gravado 21%',0)),
        ('IVA 21%',t.get('IVA 21%',0)),
        ('Bruto 21% (solo informativo)',t.get('Bruto 21% (informativo)',0)),
        ('Neto intereses y gastos 10,5%',t.get('Gasto gravado 10,5%',0)),
        ('IVA 10,5%',t.get('IVA 10,5%',0)),
        ('Bruto 10,5% (solo informativo)',t.get('Bruto 10,5% (informativo)',0)),
        ('Gastos exentos',t.get('Gastos exentos',0)),
        ('Impuesto de sellos (exento)',t.get('Impuesto de Sellos',0)),
        ('Percepciones IVA',t.get('Percepción IVA',0)),
        ('Percepciones IIBB',t.get('Percepción IIBB',0)),
        ('Ley 25.413 (débito-crédito)',t.get('Ley 25.413',0)),
        ('SIRCREB',t.get('SIRCREB',0)),
        ('Otros impuestos',t.get('Otros impuestos',0)),
        ('TOTAL GASTOS BANCARIOS',t.get('Total operativo',0)),
    ]
