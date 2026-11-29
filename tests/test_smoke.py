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
            self.assertFalse(p.confirmed_violator)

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
        self.assertFalse(plane.confirmed_violator)

        plane.allow_back = False
        plane.on_message()
        self.assertTrue(plane.confirmed_violator)

        game.flyRuler.rules.remove(rule)
        game.flyRuler.check_planes()
        self.assertFalse(plane.allow_takedown)
        self.assertFalse(plane.confirmed_violator)

    def test_cnr_preentry_reroute_and_refusal(self):
        rule = game.Rule("FR", "ALL", "CNR")
        game.flyRuler.rules.append(rule)

        # Plane outside CNR heading directly toward center -> accepts reroute
        p1 = game.Plane()
        p1.country = "FR"
        p1.purpose = "CIVIL"
        p1.position = Vector2(game.window_center.x, 20)
        p1.direction = Vector2(0, 1)
        p1.allow_back = True
        self.assertTrue(p1.will_enter_center())
        p1.on_message()
        self.assertTrue(p1.rerouted)
        self.assertFalse(p1.allow_takedown)

        # Simulate safe exit after rerouting
        p1.position = Vector2(-1, p1.start_side)
        game.gamehandler.add(p1)
        p1.update()
        self.assertEqual(game.score.get(), 30)
        self.assertEqual(game.score.turned_back, 1)

        # Plane outside CNR heading toward center -> refuses detour -> authorized takedown
        p2 = game.Plane()
        p2.country = "FR"
        p2.purpose = "ARMY"
        p2.position = Vector2(game.window_center.x, 20)
        p2.direction = Vector2(0, 1)
        p2.allow_back = False
        p2.on_message()
        self.assertFalse(p2.rerouted)
        self.assertTrue(p2.allow_takedown)
        self.assertTrue(p2.confirmed_violator)

    def test_radio_cooldown_blocks_spam(self):
        p1 = game.Plane()
        p1.country = "DE"
        p1.purpose = "CIVIL"
        p1.allow_takedown = True
        p1.allow_back = True

        p2 = game.Plane()
        p2.country = "IT"
        p2.purpose = "CIVIL"
        p2.allow_takedown = True
        p2.allow_back = True

        game.radar.selected_plane = p1
        game.radar.send_message()
        self.assertTrue(p1.get_back)
        self.assertGreater(game.radar.radio_cooldown_remaining(), 0)

        # Immediate second call should be blocked by cooldown
        game.radar.selected_plane = p2
        game.radar.send_message()
        self.assertFalse(p2.get_back)

    def test_predictive_lead_interception(self):
        shooter = Vector2(250, 250)
        target_pos = Vector2(100, 100)
        target_vel = Vector2(0.15, 0.0)
        missile_speed = 1.05

        intercept = game.compute_intercept_point(shooter, missile_speed, target_pos, target_vel)
        self.assertGreater(intercept.x, target_pos.x)
        self.assertAlmostEqual(intercept.y, target_pos.y, places=4)

        # Verify straight-line flight time matches target travel time
        t_missile = (intercept - shooter).length() / missile_speed
        t_target = (intercept.x - target_pos.x) / target_vel.x
        self.assertAlmostEqual(t_missile, t_target, places=3)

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
