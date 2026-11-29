import os
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

from pygame import Vector2
import main as game


class SmokeTests(unittest.TestCase):
    def setUp(self):
        game.reset_game()

    def test_safe_normalize(self):
        self.assertEqual(game.safe_normalize(Vector2(0, 0)), Vector2(0, 0))
        norm = game.safe_normalize(Vector2(3, 4))
        self.assertAlmostEqual(norm.length(), 1.0, places=5)

    def test_plane_creation_and_bounds(self):
        for _ in range(25):
            p = game.Plane()
            self.assertGreaterEqual(p.return_point.x, 0)
            self.assertLessEqual(p.return_point.x, game.W - 100)
            self.assertGreater(p.direction.length(), 0)

    def test_rule_reevaluation_adds_and_clears_takedown(self):
        plane = game.Plane()
        plane.country = "DE"
        plane.purpose = "CIVIL"
        plane.position = game.window_center.copy()
        game.gamehandler.add(plane)

        rule = game.Rule("DE", "CIVIL", "ALL")
        game.flyRuler.rules.append(rule)
        game.flyRuler.check_planes()
        self.assertTrue(plane.allow_takedown)

        game.flyRuler.rules.remove(rule)
        game.flyRuler.check_planes()
        self.assertFalse(plane.allow_takedown)

    def test_rocket_handles_removed_target(self):
        target = game.Plane()
        target.position = game.window_center + Vector2(80, 0)
        game.gamehandler.add(target)

        rocket = game.Rocket(target)
        game.gamehandler.add(rocket)
        game.gamehandler.remove(target)

        # Updating after target is removed should explode cleanly without raising.
        game.gamehandler.update()
        self.assertNotIn(rocket, game.gamehandler.get())

    def test_radio_rtb_and_stats(self):
        plane = game.Plane()
        plane.purpose = "CIVIL"
        plane.allow_takedown = True
        plane.allow_back = True
        plane.on_message()
        self.assertTrue(plane.get_back)

        plane.position = Vector2(-1, plane.start_side)
        game.gamehandler.add(plane)
        plane.update()
        self.assertEqual(game.score.turned_back, 1)
        self.assertEqual(game.score.get(), 30)

    def test_reset_game(self):
        game.score.add(50)
        game.flyRuler.rule_add_random()
        game.reset_game()
        self.assertEqual(game.score.get(), 0)
        self.assertEqual(len(game.flyRuler.rules), 0)
        self.assertIsNone(game.radar.selected_plane)


if __name__ == "__main__":
    unittest.main()
