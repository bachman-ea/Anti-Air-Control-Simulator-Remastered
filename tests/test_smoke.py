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
            self.assertAlmostEqual((p.position - game.window_center).length(), game.MAP_RADIUS - 2, delta=1.5)
            self.assertAlmostEqual((p.destination - game.window_center).length(), game.MAP_RADIUS, delta=1.5)
            self.assertGreater((p.return_point - game.window_center).length(), game.MAP_RADIUS)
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

        # Simulate safe exit beyond circular map boundary after rerouting
        p1.position = game.window_center + Vector2(game.MAP_RADIUS + 5, 0)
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

    def test_turn_towards_respects_max_angle(self):
        cur = Vector2(1, 0)
        tgt = Vector2(0, 1)
        stepped = game.turn_towards(cur, tgt, 10.0)
        self.assertAlmostEqual(cur.angle_to(stepped), 10.0, places=4)
        self.assertAlmostEqual(stepped.length(), 1.0, places=5)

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

        # Classic rocket acceleration & decay profile with extended cruise phase
        self.assertEqual(game.Rocket.IGNITION_MS, 2000)
        self.assertEqual(game.Rocket.COAST_MS, 6500)
        self.assertEqual(game.Rocket.CRUISE_SPEED, 0.5)
        self.assertEqual(game.Rocket.COAST_SPEED, 0.175)
        self.assertEqual(game.Rocket.BURNOUT_MS, 10500)

    def test_cnr_reroute_bypasses_center_to_original_destination(self):
        plane = game.Plane()
        plane.position = game.window_center + Vector2(0, -(game.MAP_RADIUS - 2))
        plane.destination = game.window_center + Vector2(0, game.MAP_RADIUS)
        plane.direction = Vector2(0, 1)
        plane.speed = 0.15
        plane.start_reroute()
        game.gamehandler.add(plane)

        min_dist = 999.0
        steps = 0
        while plane in game.gamehandler.get() and steps < 10000:
            min_dist = min(min_dist, (plane.position - game.window_center).length())
            plane.update()
            steps += 1

        self.assertNotIn(plane, game.gamehandler.get())
        self.assertGreater(min_dist, game.CENTER_ZONE_RADIUS)
        self.assertGreater((plane.position - game.window_center).length(), game.MAP_RADIUS)
        self.assertAlmostEqual(plane.position.x, plane.destination.x, delta=20)
        self.assertAlmostEqual(plane.position.y, plane.destination.y, delta=20)

    def test_overlapping_rules_replace_existing(self):
        r1 = game.Rule("KZ", "CIVIL", "CNR")
        r2 = game.Rule("KZ", "ARMY", "CNR")
        r3 = game.Rule("KZ", "CIVIL", "ALL")
        r4 = game.Rule("KZ", "ALL", "ALL")

        self.assertTrue(game.flyRuler.rule_add(r1))
        self.assertTrue(game.flyRuler.rule_add(r2))
        self.assertEqual(len(game.flyRuler.rules), 2)

        # Adding KZ.CIVIL.ALL replaces KZ.CIVIL.CNR while keeping KZ.ARMY.CNR
        self.assertTrue(game.flyRuler.rule_add(r3))
        self.assertEqual(game.flyRuler.rules, [r2, r3])

        # Adding KZ.ALL.ALL replaces both overlapping KZ rules
        self.assertTrue(game.flyRuler.rule_add(r4))
        self.assertEqual(game.flyRuler.rules, [r4])

        # Exact duplicate is ignored
        self.assertFalse(game.flyRuler.rule_add(game.Rule("KZ", "ALL", "ALL")))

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

        plane.position = game.window_center + Vector2(-(game.MAP_RADIUS + 5), 0)
        game.gamehandler.add(plane)
        plane.update()
        self.assertEqual(game.score.turned_back, 1)
        self.assertEqual(game.score.get(), 30)

    def test_army_chaff_spoofs_missile_and_consumes_charge(self):
        plane = game.Plane()
        plane.purpose = "ARMY"
        plane.defense_charges = 1
        plane.position = game.window_center + Vector2(120, 0)
        game.gamehandler.add(plane)

        rocket = game.Rocket(plane)
        game.gamehandler.add(rocket)
        plane.on_missile_threat(rocket, force_mode="chaff")

        self.assertEqual(plane.chaff_ammo, 1)
        self.assertEqual(plane.defense_mode, "chaff_evade")
        self.assertIsInstance(rocket.target, game.ChaffCloud)

        # Second missile can deploy the second chaff charge
        rocket2 = game.Rocket(plane)
        game.gamehandler.add(rocket2)
        plane.defense_mode = None
        plane.on_missile_threat(rocket2, force_mode="chaff")
        self.assertEqual(plane.chaff_ammo, 0)
        self.assertIsInstance(rocket2.target, game.ChaffCloud)

        # Third chaff attempt fails once chaff_ammo is exhausted
        rocket3 = game.Rocket(plane)
        game.gamehandler.add(rocket3)
        plane.defense_mode = None
        plane.on_missile_threat(rocket3, force_mode="chaff")
        self.assertIs(rocket3.target, plane)

        # CIVIL aircraft never deploy military countermeasures
        civil = game.Plane()
        civil.purpose = "CIVIL"
        civil.chaff_ammo = 2
        r_civil = game.Rocket(civil)
        civil.on_missile_threat(r_civil, force_mode="chaff")
        self.assertIs(r_civil.target, civil)

    def test_army_fights_multiple_missiles_until_ammo_exhausted(self):
        self.assertAlmostEqual(game.Plane.ARMY_DEFENSE_CHANCE, 0.80)

        plane = game.Plane()
        plane.purpose = "ARMY"
        plane.spotted = True
        plane.position = game.window_center + Vector2(120, 0)
        plane.direction = Vector2(-1, 0)
        plane.defense_engaged = True
        game.gamehandler.add(plane)

        r1 = game.Rocket(plane)
        r1.position = game.window_center + Vector2(80, 0)
        r2 = game.Rocket(plane)
        r2.position = game.window_center + Vector2(50, 0)
        game.gamehandler.add(r1)
        game.gamehandler.add(r2)

        # incoming_rockets sorts closest first (r1 is 40px away, r2 is 70px away)
        threats = plane.incoming_rockets()
        self.assertEqual(threats, [r1, r2])

        # Counter-missile consumes 1 counter_missiles_ammo
        plane.on_missile_threat(r1, force_mode="intercept_missile")
        self.assertEqual(plane.defense_mode, "intercept_missile")
        plane.update()
        self.assertEqual(plane.counter_missiles_ammo, 0)
        self.assertIsNone(plane.defense_mode)

        # Gun burst consumes 1 gun_bursts after turning to face r2
        plane.on_missile_threat(r2, force_mode="intercept_guns")
        self.assertEqual(plane.defense_mode, "intercept_guns")
        for _ in range(40):
            plane.update()
            if plane.gun_bursts < 3:
                break
        self.assertEqual(plane.gun_bursts, 2)
        self.assertIsNone(plane.defense_mode)

        # Exhausting all ammo stops defense
        plane.chaff_ammo = 0
        plane.counter_missiles_ammo = 0
        plane.gun_bursts = 0
        self.assertFalse(plane.has_defense_ammo())

    def test_counter_rocket_intercepts_missile_safely(self):
        plane = game.Plane()
        plane.purpose = "ARMY"
        plane.spotted = True
        plane.position = game.window_center + Vector2(150, 0)
        game.gamehandler.add(plane)

        rocket = game.Rocket(plane)
        rocket.position = game.window_center + Vector2(60, 0)
        game.gamehandler.add(rocket)

        counter = game.CounterRocket(plane.position - Vector2(6, 0), rocket)
        game.gamehandler.add(counter)

        for _ in range(120):
            if rocket not in game.gamehandler.get():
                break
            counter.update()

        self.assertNotIn(rocket, game.gamehandler.get())
        self.assertIn(plane, game.gamehandler.get())

    def test_animated_tracer_burst_hit_and_miss(self):
        plane = game.Plane()
        plane.purpose = "ARMY"
        plane.position = game.window_center + Vector2(120, 0)
        game.gamehandler.add(plane)

        rocket_hit = game.Rocket(plane)
        rocket_hit.position = game.window_center + Vector2(60, 0)
        game.gamehandler.add(rocket_hit)

        burst_hit = game.TracerBurst(plane.position, rocket_hit, will_hit=True, shooter=plane)
        game.gamehandler.add(burst_hit)
        for step in range(40):
            burst_hit.last_fire_tick -= 50
            burst_hit.update()
            if rocket_hit not in game.gamehandler.get():
                break
        self.assertNotIn(rocket_hit, game.gamehandler.get())

        rocket_miss = game.Rocket(plane)
        rocket_miss.position = game.window_center + Vector2(60, 0)
        game.gamehandler.add(rocket_miss)
        burst_miss = game.TracerBurst(plane.position, rocket_miss, will_hit=False, shooter=plane)
        game.gamehandler.add(burst_miss)
        for _ in range(50):
            burst_miss.last_fire_tick -= 50
            burst_miss.update()
        self.assertIn(rocket_miss, game.gamehandler.get())
        self.assertNotIn(burst_miss, game.gamehandler.get())

    def test_rtb_targets_nearest_boundary_point(self):
        plane = game.Plane()
        plane.purpose = "CIVIL"
        plane.allow_takedown = True
        plane.allow_back = True
        plane.return_point = game.window_center + Vector2(-game.MAP_RADIUS, 0)
        plane.position = game.window_center + Vector2(120, 40)
        plane.on_message()

        self.assertTrue(plane.get_back)
        self.assertGreater(plane.return_point.x, game.window_center.x)
        expected_dir = (plane.position - game.window_center).normalize()
        actual_dir = (plane.return_point - game.window_center).normalize()
        self.assertAlmostEqual(expected_dir.x, actual_dir.x, places=4)
        self.assertAlmostEqual(expected_dir.y, actual_dir.y, places=4)

    def test_close_range_cnr_reroute_stays_outside_center(self):
        plane = game.Plane()
        plane.position = game.window_center + Vector2(0, -132)
        plane.destination = game.window_center + Vector2(0, game.MAP_RADIUS)
        plane.direction = Vector2(0, 1)
        plane.speed = 0.16
        plane.start_reroute()
        game.gamehandler.add(plane)

        min_dist = 999.0
        for _ in range(5000):
            if plane not in game.gamehandler.get():
                break
            min_dist = min(min_dist, (plane.position - game.window_center).length())
            plane.update()

        self.assertNotIn(plane, game.gamehandler.get())
        self.assertGreater(min_dist, game.CENTER_ZONE_RADIUS)

    def test_rerouted_plane_accepts_rtb_if_all_rule_added(self):
        plane = game.Plane()
        plane.country = "DE"
        plane.purpose = "CIVIL"
        plane.allow_back = True
        plane.position = game.window_center + Vector2(0, -180)
        plane.rerouted = True
        game.gamehandler.add(plane)

        game.flyRuler.rule_add(game.Rule("DE", "CIVIL", "ALL"))
        self.assertTrue(plane.allow_takedown)

        plane.on_message()
        self.assertTrue(plane.get_back)
        self.assertFalse(plane.rerouted)

    def test_select_plane_ignores_unspotted_and_minimum_speed(self):
        hidden = game.Plane()
        self.assertGreaterEqual(hidden.speed, 0.04)
        hidden.spotted = False
        hidden.position = game.window_center + Vector2(50, 0)
        game.gamehandler.add(hidden)

        game.radar.select_plane(hidden.position)
        self.assertIsNone(game.radar.selected_plane)

        hidden.spotted = True
        game.radar.select_plane(hidden.position)
        self.assertIs(game.radar.selected_plane, hidden)

    def test_baseline_doctrine_and_allow_corridor_exception(self):
        game.reset_game(include_baseline=True)
        self.assertEqual(len(game.flyRuler.rules), 1)
        self.assertEqual(game.flyRuler.rules[0].format_label(), "*.ARMY.CNR")

        jet = game.Plane()
        jet.country = "DE"
        jet.purpose = "ARMY"
        jet.position = game.window_center.copy()
        game.gamehandler.add(jet)
        game.flyRuler.check_planes()
        self.assertTrue(jet.allow_takedown)

        # Green corridor ALLOW exempts DE military aircraft from *.ARMY.CNR
        game.flyRuler.rule_add(game.Rule("DE", "ARMY", "CNR", action="ALLOW"))
        self.assertFalse(jet.allow_takedown)

        # Permanent baseline cannot be removed by random removal
        game.flyRuler.rule_remove_random()
        self.assertTrue(any(r.permanent for r in game.flyRuler.rules))

    def test_speed_limit_rule_and_grace_period(self):
        slow = game.Plane()
        slow.country = "FR"
        slow.purpose = "CIVIL"
        slow.speed = 0.08
        slow.position = game.window_center.copy()

        fast = game.Plane()
        fast.country = "FR"
        fast.purpose = "CIVIL"
        fast.speed = 0.15
        fast.position = game.window_center.copy()

        game.gamehandler.add(slow)
        game.gamehandler.add(fast)

        rule = game.Rule("*", "ALL", "CNR", min_speed=0.12)
        rule.created_at = game.pg.time.get_ticks() + 100
        # Ensure plane spawned before rule for grace period check
        fast.spawn_tick = rule.created_at - 1000
        game.flyRuler.rule_add(rule)

        self.assertFalse(slow.allow_takedown)
        self.assertTrue(fast.allow_takedown)
        self.assertTrue(game.flyRuler.is_exit_in_grace(fast))

        # Exiting during grace period awards safe exit (+10) instead of -25 penalty
        fast.position = game.window_center + Vector2(game.MAP_RADIUS + 5, 0)
        fast.update()
        self.assertEqual(game.score.get(), 10)
        self.assertEqual(game.score.mistakes, 0)

    def test_scenario_escalation_progression(self):
        game.flyRuler.init_baseline_rules()
        game.flyRuler.scenario_type = "escalation"
        game.flyRuler.scenario_country = "KZ"
        game.flyRuler.scenario_stage = 1
        game.flyRuler.rule_add(game.Rule("KZ", "ARMY", "ALL"))

        game.flyRuler.advance_scenario()
        self.assertEqual(game.flyRuler.scenario_stage, 2)
        self.assertTrue(any(r.country == "KZ" and r.purpose == "CIVIL" and r.zone == "CNR" for r in game.flyRuler.rules))

    def test_plane_status_labels_and_explosion_shockwave(self):
        plane = game.Plane()
        self.assertEqual(plane.get_status_label(), "UNKNOWN")
        plane.radio_attempted = True
        self.assertEqual(plane.get_status_label(), "CLEARED")
        plane.rerouted = True
        self.assertEqual(plane.get_status_label(), "REROUTED")
        plane.get_back = True
        self.assertEqual(plane.get_status_label(), "RTB")
        plane.confirmed_violator = True
        self.assertEqual(plane.get_status_label(), "HOSTILE")

        exp = game.Explosion(game.window_center.copy(), radius=10, damage_planes=False)
        game.gamehandler.add(exp)
        for _ in range(60):
            if exp not in game.gamehandler.get():
                break
            exp.update()
        self.assertNotIn(exp, game.gamehandler.get())

    def test_smooth_plane_turning_inertia_and_no_heading_snap(self):
        plane = game.Plane()
        plane.direction = Vector2(1, 0)
        plane.turn_rate = 0.0

        # Bank-in ramps turn_rate by at most accel per frame instead of jumping to max_rate
        plane.steer_towards(Vector2(0, 1), max_rate=0.40, accel=0.05)
        self.assertAlmostEqual(plane.turn_rate, 0.05, places=5)
        plane.steer_towards(Vector2(0, 1), max_rate=0.40, accel=0.05)
        self.assertAlmostEqual(plane.turn_rate, 0.10, places=5)

        # Eventually reaches target heading and settles turn_rate near 0
        for _ in range(400):
            plane.steer_towards(Vector2(0, 1), max_rate=0.40, accel=0.05)
        self.assertAlmostEqual(plane.direction.x, 0.0, places=2)
        self.assertAlmostEqual(plane.direction.y, 1.0, places=2)
        self.assertLess(abs(plane.turn_rate), 0.05)

    def test_reset_game(self):
        game.score.add(50)
        game.flyRuler.rule_add_random()
        game.reset_game()
        self.assertEqual(game.score.get(), 0)
        self.assertEqual(len(game.flyRuler.rules), 0)
        self.assertIsNone(game.radar.selected_plane)


if __name__ == "__main__":
    unittest.main()
