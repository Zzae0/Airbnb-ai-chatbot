from pathlib import Path
import unittest
from engine import get_city_summary, load_airbnb_data, normalize_city, search_listings

DATA_PATH = Path(__file__).resolve().parent / "data" / "airbnb_cleaned.csv"


class TestAirbnbEngine(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.df = load_airbnb_data(DATA_PATH)

    def test_dataset_loaded_with_five_asian_cities(self):
        self.assertGreater(len(self.df), 3000)
        cities = set(self.df["city"].unique())
        self.assertEqual(cities, {"Bangkok", "Hong Kong", "Singapore", "Taipei", "Tokyo"})

    def test_city_normalization(self):
        self.assertEqual(normalize_city("도쿄"), "Tokyo")
        self.assertEqual(normalize_city("싱가폴"), "Singapore")
        self.assertEqual(normalize_city("홍콩"), "Hong Kong")

    def test_city_and_capacity_filter(self):
        res = search_listings(self.df, city="도쿄", guests=4, min_beds=2, limit=10)
        self.assertFalse(res.empty)
        self.assertTrue((res["city"] == "Tokyo").all())
        self.assertTrue((res["accommodates"] >= 4).all())
        self.assertTrue((res["beds"] >= 2).all())

    def test_budget_filter(self):
        res = search_listings(self.df, city="Bangkok", max_price_krw=120000, limit=10)
        self.assertFalse(res.empty)
        self.assertTrue((res["price_krw"] <= 120000).all())

    def test_amenity_filter(self):
        res = search_listings(self.df, city="Taipei", required_amenities=["주방", "와이파이"], limit=5)
        self.assertFalse(res.empty)
        for s in res["amenities_lower"]:
            self.assertIn("kitchen", s)
            self.assertIn("wifi", s)

    def test_best_grade_filter(self):
        res = search_listings(self.df, city="Tokyo", best_only=True, limit=5)
        self.assertFalse(res.empty)
        self.assertTrue((res["value_grade"] == "Best").all())

    def test_total_krw_calculation(self):
        res = search_listings(self.df, city="Singapore", nights=3, limit=1)
        self.assertEqual(len(res), 1)
        row = res.iloc[0]
        expected_base = int(round(row["price_krw"] * 3))
        expected_fee = int(round(expected_base * 0.14))
        self.assertEqual(row["nights_base_krw"], expected_base)
        self.assertEqual(row["service_fee_krw"], expected_fee)
        self.assertEqual(row["total_krw"], expected_base + expected_fee)

    def test_city_summary(self):
        summary = get_city_summary(self.df, "Tokyo")
        self.assertGreater(summary["count"], 0)
        self.assertGreater(summary["avg_price_krw"], 0)
        self.assertNotEqual(summary["top_neighbourhood"], "-")


if __name__ == "__main__":
    unittest.main()
