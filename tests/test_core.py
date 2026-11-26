"""Tests autocontenidos; no se incorporan PDFs privados al repositorio."""
import io
import unittest
from datetime import date
from decimal import Decimal
import pandas as pd
from reportlab.pdfgen import canvas
from core.bbva import parse_bbva,classify,breakdown
from core.reconciliation import normalize_ledger,reconcile,balance_control
from core.reports import xlsx_report,pdf_summary


def fake_bbva():
    buf=io.BytesIO()
    c=canvas.Canvas(buf)
    c.drawString(45,810,'BBVA Argentina - Resumen octubre 2026')
    c.drawString(62,730,'CC $ 100-000001/1 (Cta.Cte.Bancaria) - Iva-Responsable Inscripto')
    c.drawString(135,700,'SALDO ANTERIOR');c.drawRightString(570,700,'100,00')
    c.drawString(62,672,'01/10');c.drawString(135,672,'COMISION GESTION DE CHEQUES')
    c.drawRightString(429,672,'-10,00');c.drawRightString(575,672,'90,00')
    c.drawString(62,652,'01/10');c.drawString(135,652,'IVA TASA GENERAL')
    c.drawRightString(429,652,'-2,10');c.drawRightString(575,652,'87,90')
    c.drawString(135,630,'SALDO AL 30 DE OCTUBRE');c.drawRightString(575,630,'87,90')
    c.save()
    return buf.getvalue()


class TestBBVA(unittest.TestCase):
    def test_classification(self):
        self.assertEqual(classify('IMPUESTO DE SELLOS'), 'Impuesto de Sellos')
        self.assertEqual(classify('IVA R.I.'),'IVA 10,5%')
        self.assertEqual(classify('LEY NRO 25.413 SOBRE CREDIT'), 'Ley 25.413')
        self.assertEqual(classify('DEBITO CUOTA',Decimal(150),Decimal(0)),'Pago de préstamo')

    def test_synthetic_pdf(self):
        stmt=parse_bbva(fake_bbva(),'synthetic.pdf')
        self.assertEqual(len(stmt.movements),2)
        self.assertEqual(stmt.month,10)
        self.assertEqual(stmt.year,2026)
        self.assertFalse(any('Diferencia de saldo' in w for w in stmt.warnings))
        self.assertEqual(breakdown(stmt.movements)['Total operativo'],12.10)
        self.assertEqual(balance_control(stmt,stmt.movements).iloc[0]['Estado'],'OK')
        self.assertTrue(xlsx_report(stmt,stmt.movements).startswith(b'PK'))
        self.assertTrue(pdf_summary(stmt,stmt.movements).startswith(b'%PDF'))

    def test_reconcile_no_double_matching(self):
        bank=pd.DataFrame({'ID':[1,2], 'Fecha':[date(2026,10,1)]*2,
            'Débito':[100,100],'Crédito':[0,0]})
        ledger=pd.DataFrame({'ID mayor':[1], 'Fecha':[date(2026,10,1)],'Débito':[100],'Crédito':[0]})
        b,l=reconcile(bank,ledger)
        self.assertEqual((b['Estado']=='Conciliado').sum(),1)
        self.assertEqual((b['Estado']=='Pendiente en mayor').sum(),1)

    def test_ledger_senses(self):
        raw=pd.DataFrame({'Fecha':['01/10/2026'],'Debe':['5.000,00'],'Haber':['700,00']})
        v=normalize_ledger(raw,'Fecha','Debe','Haber')
        self.assertEqual(float(v.at[0,'Crédito']),5000)
        self.assertEqual(float(v.at[0,'Débito']),700)

if __name__=='__main__':unittest.main()
