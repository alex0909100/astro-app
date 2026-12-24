import unittest
from pathlib import Path
from unittest.mock import patch

import app


class TarotArtTests(unittest.TestCase):
    def test_every_card_has_a_local_illustration(self):
        root = Path(__file__).resolve().parents[1] / "static" / "tarot"
        deck = app.tarot_deck()
        self.assertEqual(len(deck), 78)
        self.assertEqual(len(list(root.glob("*.jpg"))), 78)
        for card in deck:
            self.assertTrue((root / f"{card['id']}.jpg").is_file(), card["id"])

    def test_spread_remains_readable_without_ai_credentials(self):
        spread = app.tarot_spread({"question": "Какие шаги я могу сделать?", "spreadType": "three"})
        with patch.object(app, "cache_ai_text", side_effect=ValueError("missing credentials")):
            interpretation, cached = app.tarot_ai_interpretation(spread)
        self.assertFalse(cached)
        for card in spread["cards"]:
            self.assertIn(card["name"], interpretation)


if __name__ == "__main__":
    unittest.main()
