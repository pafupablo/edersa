import unittest

from model import classify_financial_status


class FinancialStatusTests(unittest.TestCase):
    def status(self, **changes):
        row = {
            "plan_pago": "",
            "estado_codigo": "CONE",
            "deuda_30": 0,
            "deuda_30_60": 0,
            "deuda_60_90": 0,
            "deuda_90_120": 0,
            "deuda_120_270": 0,
            "deuda_270_mas": 0,
        }
        row.update(changes)
        return classify_financial_status(row)

    def test_all_agreed_categories(self):
        self.assertEqual(self.status(), "Al día")
        self.assertEqual(self.status(plan_pago="Sí", deuda_270_mas=100), "En plan de pago")
        self.assertEqual(self.status(deuda_30=1), "Recuperable")
        self.assertEqual(self.status(deuda_60_90=1), "Recuperable")
        self.assertEqual(self.status(deuda_90_120=1), "Moroso")
        self.assertEqual(self.status(deuda_120_270=1), "Moroso")
        self.assertEqual(self.status(deuda_270_mas=1, estado_codigo="CONE"), "Crónico")
        self.assertEqual(self.status(deuda_270_mas=1, estado_codigo="AVIS"), "Crónico")
        self.assertEqual(self.status(deuda_270_mas=1, estado_codigo="CORT"), "Difícil recupero")
        self.assertEqual(self.status(deuda_270_mas=1, estado_codigo="SUSP"), "Difícil recupero")
        self.assertEqual(self.status(deuda_270_mas=1, estado_codigo=""), "Sin datos")

    def test_oldest_positive_bucket_has_priority(self):
        self.assertEqual(self.status(deuda_30=10, deuda_120_270=1), "Moroso")
        self.assertEqual(self.status(deuda_90_120=10, deuda_270_mas=1), "Crónico")


if __name__ == "__main__":
    unittest.main()
