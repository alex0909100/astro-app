import unittest

import app


class NatalCalculationTests(unittest.TestCase):
    def test_moscow_winter_time_and_sun_sign(self):
        chart = app.calculate({
            "birthDate": "1990-01-01", "birthTime": "12:00", "placeName": "Москва",
            "latitude": 55.75, "longitude": 37.62,
        })
        self.assertEqual(chart["birthTimezone"], "Europe/Moscow")
        self.assertEqual(chart["birthUtc"], "1990-01-01T09:00+00:00")
        self.assertEqual(chart["zodiac"], "Козерог")
        self.assertEqual(chart["houses"]["system"], "Placidus")
        self.assertEqual(len(chart["houses"]["cusps"]), 12)
        self.assertTrue(all(1 <= planet["house"] <= 12 for planet in chart["planets"]))

    def test_paris_daylight_saving_time(self):
        chart = app.calculate({
            "birthDate": "2020-07-01", "birthTime": "12:00", "placeName": "Paris",
            "latitude": 48.8566, "longitude": 2.3522,
        })
        self.assertEqual(chart["birthUtc"], "2020-07-01T10:00+00:00")
        self.assertEqual(chart["zodiac"], "Рак")

    def test_nonexistent_and_ambiguous_local_times(self):
        with self.assertRaisesRegex(ValueError, "не существовало"):
            app.birth_utc({"birthDate": "2020-03-29", "birthTime": "02:30"}, "Europe/Paris")
        payload = {"birthDate": "2020-10-25", "birthTime": "02:30"}
        with self.assertRaisesRegex(ValueError, "неоднозначно"):
            app.birth_utc(payload, "Europe/Paris")
        self.assertEqual(app.birth_utc({**payload, "birthFold": "0"}, "Europe/Paris").hour, 0)
        self.assertEqual(app.birth_utc({**payload, "birthFold": "1"}, "Europe/Paris").hour, 1)

    def test_timed_chart_requires_selected_location(self):
        with self.assertRaisesRegex(ValueError, "выберите город"):
            app.calculate({"birthDate": "1990-01-01", "birthTime": "12:00", "placeName": "Москва"})

    def test_aspects_follow_planet_separation(self):
        chart = app.calculate({
            "birthDate": "1990-01-01", "birthTime": "12:00", "placeName": "Москва",
            "latitude": 55.75, "longitude": 37.62,
        })
        self.assertTrue(chart["aspects"])
        planet_names = {planet["name"] for planet in chart["planets"]}
        for aspect in chart["aspects"]:
            self.assertIn(aspect["first"], planet_names)
            self.assertIn(aspect["second"], planet_names)
            self.assertIn(aspect["type"], {"соединение", "секстиль", "квадрат", "тригон", "оппозиция"})
            self.assertGreaterEqual(aspect["orb"], 0)


if __name__ == "__main__":
    unittest.main()
