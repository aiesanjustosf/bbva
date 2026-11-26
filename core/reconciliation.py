"""Conciliación contable uno a uno, sin perder operaciones repetidas."""
from __future__ import annotations
from collections import defaultdict
from datetime import datetime, date
import io
import pandas as pd


def read_ledger(data: bytes, filename: str) -> pd.DataFrame:
    if filename.lower().endswith('.csv'):
        for enc in ('utf-8-sig','latin-1'):
            try:
                try: return pd.read_csv(io.BytesIO(data), sep=None, engine='python', encoding=enc)
                except Exception: return pd.read_csv(io.BytesIO(data), sep=';', encoding=enc)
            except UnicodeDecodeError:continue
        raise ValueError('No se pudo leer el CSV.')
    if filename.lower().endswith('.xlsx'):
        return pd.read_excel(io.BytesIO(data), sheet_name=0)
    raise ValueError('Subí un mayor en formato .xlsx o .csv.')


def normalize_ledger(df, date_col, debit_col, credit_col, desc_col=None, reverse=False):
    """Mayor contable: Debe=acreditación bancaria; Haber=débito bancario.
    Para extractos bancarios directos se puede invertir.
    """
    if df is None or len(df)==0:return pd.DataFrame(columns=['ID mayor','Fecha','Descripción','Débito','Crédito'])
    out=pd.DataFrame()
    out['ID mayor']=[i+1 for i in range(len(df))]
    out['Fecha']=pd.to_datetime(df[date_col],dayfirst=True,errors='coerce').dt.date
    out['Descripción']=df[desc_col].fillna('').astype(str) if desc_col else ''
    def num(col):
        s=df[col]
        if pd.api.types.is_numeric_dtype(s):return pd.to_numeric(s,errors='coerce').fillna(0).abs().round(2)
        s=s.fillna('0').astype(str).str.replace('$','',regex=False).str.strip()
        # Brasil / Argentina 1.234,56, o formatos 1234.56 de exportación.
        local=s.str.contains(',',regex=False)
        s.loc[local]=s.loc[local].str.replace('.','',regex=False).str.replace(',','.',regex=False)
        return pd.to_numeric(s,errors='coerce').fillna(0).abs().round(2)
    d=num(debit_col);c=num(credit_col)
    if reverse:
        out['Débito']=d.to_numpy();out['Crédito']=c.to_numpy()
    else:
        out['Débito']=c.to_numpy();out['Crédito']=d.to_numpy()
    out=out.loc[out['Fecha'].notna()].reset_index(drop=True)
    return out


def reconcile(bank:pd.DataFrame, ledger:pd.DataFrame, tolerance_days:int=0):
    """Emparejamiento de montos exactos por sentido y fecha (± días), sin duplicar matches.
    El motor no hace neteo ni compensación de movimientos múltiples. Se revisan por separado.
    """
    bank=bank.copy().reset_index(drop=True)
    ledger=ledger.copy().reset_index(drop=True)
    bank['Estado']='Pendiente en mayor'
    bank['ID mayor relacionado']=''
    ledger['Estado']='Pendiente en banco'
    ledger['ID bancario relacionado']=''
    used=set()
    for i,r in bank.iterrows():
        amount_d=int(round(float(r['Débito'])*100));amount_c=int(round(float(r['Crédito'])*100))
        if amount_d==0 and amount_c==0:continue
        bdt=pd.Timestamp(r['Fecha'])
        candidates=[]
        for j,l in ledger.iterrows():
            if j in used: continue
            ld=int(round(float(l['Débito'])*100));lc=int(round(float(l['Crédito'])*100))
            if amount_d!=ld or amount_c!=lc:continue
            days=abs((bdt-pd.Timestamp(l['Fecha'])).days)
            if days<=tolerance_days:candidates.append((days,j))
        if candidates:
            _,j=min(candidates)
            used.add(j)
            bank.at[i,'Estado']='Conciliado'
            bank.at[i,'ID mayor relacionado']=str(ledger.at[j,'ID mayor'])
            ledger.at[j,'Estado']='Conciliado'
            ledger.at[j,'ID bancario relacionado']=str(r['ID'])
    return bank, ledger


def balance_control(statement, df):
    rows=[]
    for key, a in statement.accounts.items():
        x=df[df['Cuenta']==key]
        db=round(float(x['Débito'].sum()),2)
        cr=round(float(x['Crédito'].sum()),2)
        start=round(float(a.opening),2) if a.opening is not None else None
        end=round(float(a.closing),2) if a.closing is not None else None
        calc=round(start+cr-db,2) if start is not None else None
        diff=round(calc-end,2) if calc is not None and end is not None else None
        rows.append({'Cuenta':key, 'Saldo inicial':start,'Débitos':db,'Créditos':cr,
                     'Saldo calculado':calc,'Saldo final PDF':end,
                     'Diferencia':diff,'Estado':'OK' if diff is not None and abs(diff)<=0.02 else 'Revisar'})
    return pd.DataFrame(rows)
