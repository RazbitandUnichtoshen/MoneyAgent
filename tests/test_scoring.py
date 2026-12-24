import unittest

from moneyagent.scoring import calculate_score, validate_opportunity


class OpportunityScoringTests(unittest.TestCase):
    def test_perfect_score_is_one_hundred(self):
        values = {
            "demand": 5, "competition": 5, "time_to_revenue": 5,
            "cost": 5, "risk": 5,
        }
        self.assertEqual(calculate_score(values), 100)

    def test_weighted_score(self):
        values = {
            "demand": 5, "competition": 4, "time_to_revenue": 3,
            "cost": 2, "risk": 1,
        }
        self.assertEqual(calculate_score(values), 66)

    def test_rejects_out_of_range_score(self):
        values = {
            "demand": 6, "competition": 4, "time_to_revenue": 3,
            "cost": 2, "risk": 1,
        }
        with self.assertRaises(ValueError):
            calculate_score(values)

    def test_validates_and_calculates_opportunity(self):
        item = {
            "name": "Монтаж коротких видео",
            "summary": "Услуга для небольших авторов",
            "demand": 4, "competition": 3, "time_to_revenue": 4,
            "cost": 5, "risk": 4, "confidence": 2,
            "evidence_count": 3, "next_test": "Сравнить спрос на открытых площадках",
        }
        result = validate_opportunity(item)
        self.assertEqual(result["score"], 79)
        self.assertEqual(result["confidence"], 2)

    def test_rejects_missing_next_test(self):
        item = {
            "name": "Направление", "summary": "Описание",
            "demand": 3, "competition": 3, "time_to_revenue": 3,
            "cost": 3, "risk": 3, "confidence": 1,
            "evidence_count": 1,
        }
        with self.assertRaises(ValueError):
            validate_opportunity(item)


if __name__ == "__main__":
    unittest.main()
