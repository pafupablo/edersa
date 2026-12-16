import unittest

import pandas as pd

from model import user_average_consumption_bands


class UserAverageConsumptionBandsTests(unittest.TestCase):
    def test_groups_each_user_once_and_excludes_values_below_100(self):
        consumption = pd.DataFrame([
            {"usuario_id": "a", "periodo": pd.Timestamp("2026-01-01"), "consumo": 50},
            {"usuario_id": "a", "periodo": pd.Timestamp("2026-03-01"), "consumo": 300},
            {"usuario_id": "b", "periodo": pd.Timestamp("2026-01-01"), "consumo": 400},
            {"usuario_id": "b", "periodo": pd.Timestamp("2026-03-01"), "consumo": 800},
            {"usuario_id": "c", "periodo": pd.Timestamp("2026-01-01"), "consumo": 1199},
            {"usuario_id": "d", "periodo": pd.Timestamp("2026-01-01"), "consumo": 1200},
            {"usuario_id": "e", "periodo": pd.Timestamp("2026-01-01"), "consumo": 1600},
            {"usuario_id": "f", "periodo": pd.Timestamp("2026-01-01"), "consumo": 2000},
            {"usuario_id": "solo_bajo", "periodo": pd.Timestamp("2026-01-01"), "consumo": 99},
            {"usuario_id": "fuera_periodo", "periodo": pd.Timestamp("2026-05-01"), "consumo": 500},
        ])
        periods = [pd.Timestamp("2026-01-01"), pd.Timestamp("2026-03-01")]

        result = user_average_consumption_bands(
            consumption,
            ["a", "b", "c", "d", "e", "f", "solo_bajo", "fuera_periodo"],
            periods,
        )

        self.assertEqual(
            result.set_index("rango").usuarios.to_dict(),
            {
                "100–399": 1,
                "400–799": 1,
                "800–1.199": 1,
                "1.200–1.599": 1,
                "1.600–1.999": 1,
                "2.000 o más": 1,
            },
        )


if __name__ == "__main__":
    unittest.main()
