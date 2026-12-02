import unittest

import pandas as pd

from model import group_debt_statistics


class GroupDebtStatisticsTests(unittest.TestCase):
    def test_average_uses_only_users_with_positive_debt_over_60_days(self):
        users = pd.DataFrame(
            [
                {"usuario_id": "a", "grupo": "Norte", "tiene_deuda": True, "deuda_60_mas": 100},
                {"usuario_id": "b", "grupo": "Norte", "tiene_deuda": True, "deuda_60_mas": 300},
                {"usuario_id": "c", "grupo": "Norte", "tiene_deuda": True, "deuda_60_mas": 0},
                {"usuario_id": "d", "grupo": "Norte", "tiene_deuda": False, "deuda_60_mas": 0},
                {"usuario_id": "e", "grupo": "Sur", "tiene_deuda": False, "deuda_60_mas": 0},
            ]
        )

        result = group_debt_statistics(users, "grupo").set_index("grupo")

        self.assertEqual(result.loc["Norte", "deuda_media_60_mas"], 200)
        self.assertEqual(result.loc["Norte", "usuarios_deuda_60_mas"], 2)
        self.assertEqual(result.loc["Norte", "usuarios_con_deuda"], 3)
        self.assertEqual(result.loc["Norte", "incidencia_deuda_pct"], 75)
        self.assertTrue(pd.isna(result.loc["Sur", "deuda_media_60_mas"]))


if __name__ == "__main__":
    unittest.main()
