"""Control exclusivo de saldos bancarios del extracto PDF.

No requiere mayor contable ni coteja operaciones con registros externos.
"""
from __future__ import annotations
import pandas as pd


def balance_control(statement, df):
    """Valida, por cuenta, que inicial + créditos - débitos == final PDF."""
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
