import unittest

from user_table import (
    debt_in_thousands,
    short_barrio,
    short_consumption,
    short_pase,
    short_solutions,
    short_supply,
)


class UserTableFormattingTests(unittest.TestCase):
    def test_debt_is_expressed_in_thousands(self):
        self.assertEqual(debt_in_thousands(714000), 714)
        self.assertAlmostEqual(debt_in_thousands(109348.84), 109.34884)

    def test_common_values_are_abbreviated(self):
        self.assertEqual(short_barrio("Sin barrio vinculado"), "Sin barrio")
        self.assertEqual(short_pase("No es PASE"), "No PASE")
        self.assertEqual(short_supply("Sin información"), "Sin info.")
        self.assertEqual(short_consumption("Consumo crítico"), "Crítico")

    def test_solutions_are_short_or_summarized(self):
        self.assertEqual(short_solutions("Sin registros vinculados"), "Sin registros")
        self.assertEqual(short_solutions("Relevamiento de electrodomésticos"), "Relev. electrodom.")
        self.assertEqual(short_solutions("Estufa a leña; Intra Eléctrica"), "2 soluciones")
        self.assertEqual(short_solutions("Estufa a leña; Intra Eléctrica", "ejecuciones"), "2 ejecuciones")


if __name__ == "__main__":
    unittest.main()
