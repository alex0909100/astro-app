import json
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

import app
import destiny_matrix


class DestinyMatrixTests(unittest.TestCase):
    def test_published_example(self):
        result = destiny_matrix.calculate("1993-11-25")
        values = {key: item["number"] for key, item in result["positions"].items()}
        expected = {"A": 7, "B": 11, "C": 22, "D": 4, "E": 8,
                    "F": 18, "G": 6, "H": 8, "I": 11,
                    "D1": 12, "D2": 16, "C1": 3,
                    "balance": 15, "heart": 9, "money": 18,
                    "personalPurpose": 8, "socialPurpose": 7,
                    "spiritualPurpose": 15, "planetaryPurpose": 22}
        for key, number in expected.items():
            self.assertEqual(values[key], number, key)
        self.assertEqual(result["relationships"], ["D1", "heart", "balance"])
        self.assertEqual(result["finance"], ["balance", "money", "C1"])

    def test_boundaries_and_arcana_range(self):
        for birth in ("0001-01-01", "1999-12-31", "2000-02-29", "2022-02-22", "2023-02-23"):
            result = destiny_matrix.calculate(birth)
            self.assertTrue(all(1 <= point["number"] <= 22 and point["arcana"] for point in result["positions"].values()))
        for invalid in ("", "1900-02-29", "2024-13-01", "2024-02-30", "20240229"):
            with self.assertRaises(ValueError):
                destiny_matrix.calculate(invalid)
        self.assertEqual(destiny_matrix.reduce_22(22), 22)
        self.assertEqual(destiny_matrix.reduce_22(29), 11)
        self.assertEqual(destiny_matrix.reduce_22(44), 8)
        self.assertEqual(destiny_matrix.reduce_22(0), 22)

    def test_api_valid_and_invalid_dates(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), app.Handler)
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            url = f"http://127.0.0.1:{server.server_port}/api/destiny-matrix?birthDate="
            with urllib.request.urlopen(url + "1993-11-25") as response:
                self.assertEqual(response.status, 200)
                self.assertEqual(json.load(response)["positions"]["E"]["number"], 8)
            with self.assertRaises(urllib.error.HTTPError) as error:
                urllib.request.urlopen(url + "1900-02-29")
            self.assertEqual(error.exception.code, 400)
            error.exception.close()
        finally:
            server.shutdown()
            server.server_close()
            worker.join()
