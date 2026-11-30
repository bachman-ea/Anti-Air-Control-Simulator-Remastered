from abc import ABC, abstractmethod
import math
import os
import sys
import pygame as pg
from random import random, randint, choice
from pygame import Vector2

def resource_path(relative_path: str) -> str:
    base_dir = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base_dir, relative_path)

# PyGame Configuration
W, H = 740, 520
PANEL_WIDTH = 220
PLAYFIELD_WIDTH = W - PANEL_WIDTH
PANEL_X = PLAYFIELD_WIDTH + 12
RADAR_RADIUS = 250
RADAR_VISION_RADIUS = 245
CENTER_ZONE_RADIUS = 125
MAP_RADIUS = RADAR_VISION_RADIUS + 20
FPS = 60

# PyGame initializing
pg.init()
pg.font.init()

audio_available: bool = True
audio_muted: bool = False
audio_volume: float = 0.35
try:
    pg.mixer.init()
    pg.mixer.set_num_channels(16)
except pg.error:
    audio_available = False

screen = pg.display.set_mode((W, H))
pg.display.set_caption("Anti-Air Control Simulator Remastered")
pg.display.set_icon(pg.image.load(resource_path("assets/thumbnail.png")))
clock = pg.time.Clock()

def load_sound(relative_path: str):
    if not audio_available:
        return None
    sound = pg.mixer.Sound(resource_path(relative_path))
    sound.set_volume(audio_volume)
    return sound

sound_explosion = load_sound("assets/explosion.wav")
sound_selection = load_sound("assets/selection.wav")
sound_detection = load_sound("assets/detection.wav")
sound_rule_changed = load_sound("assets/rule_changed.wav")
sound_score_change = load_sound("assets/score_change.wav")

def play_sound(sound):
    if audio_available and not audio_muted and sound is not None:
        sound.play()

_FONT_CACHE: dict[tuple[int, bool], pg.font.Font] = {}

def get_font(size: int = 16, bold: bool = False) -> pg.font.Font:
    key = (size, bold)
    font = _FONT_CACHE.get(key)
    if font is None:
        font = pg.font.SysFont("consolas,couriernew,monospace", size, bold=bold)
        _FONT_CACHE[key] = font
    return font

# Functions

def renderText(text: str, color: tuple[int, int, int], position: Vector2, size: int = 16, bold: bool = False):
    content = get_font(size, bold=bold).render(text, True, color)
    screen.blit(content, position)

def safe_normalize(vec: Vector2) -> Vector2:
    if vec.length_squared() == 0:
        return Vector2(0, 0)
    return vec.normalize()

def turn_towards(current_dir: Vector2, target_dir: Vector2, max_angle_deg: float) -> Vector2:
    cur = safe_normalize(current_dir)
    tgt = safe_normalize(target_dir)
    if cur.length_squared() == 0:
        return tgt
    if tgt.length_squared() == 0:
        return cur
    delta = (cur.angle_to(tgt) + 180.0) % 360.0 - 180.0
    step = max(-max_angle_deg, min(max_angle_deg, delta))
    return safe_normalize(cur.rotate(step))

def compute_intercept_point(
    shooter_pos: Vector2,
    projectile_speed: float,
    target_pos: Vector2,
    target_vel: Vector2,
    delay_frames: float = 0.0,
) -> Vector2:
    delayed_pos = target_pos + target_vel * max(0.0, delay_frames)
    if projectile_speed <= 0:
        return delayed_pos
    rel = delayed_pos - shooter_pos
    a = target_vel.length_squared() - projectile_speed * projectile_speed
    b = 2.0 * rel.dot(target_vel)
    c = rel.length_squared()
    t = 0.0
    if abs(a) < 1e-6:
        if b < -1e-6:
            t = -c / b
    else:
        disc = b * b - 4.0 * a * c
        if disc >= 0:
            sqrt_d = math.sqrt(disc)
            t1 = (-b - sqrt_d) / (2.0 * a)
            t2 = (-b + sqrt_d) / (2.0 * a)
            positives = [root for root in (t1, t2) if root > 0]
            if positives:
                t = min(positives)
    t = min(max(t, 0.0), 600.0)
    return delayed_pos + target_vel * t

def get_intersection_points(center, radius, point, direction):
    px, py = point
    cx, cy = center
    dx, dy = direction
    a = dx**2 + dy**2
    if a == 0:
        return None, None
    b = 2 * ((px - cx) * dx + (py - cy) * dy)
    c = (px - cx)**2 + (py - cy)**2 - radius**2
    discriminant = b**2 - 4*a*c
    if discriminant < 0:
        return None, None
    t1 = (-b + math.sqrt(discriminant)) / (2*a)
    t2 = (-b - math.sqrt(discriminant)) / (2*a)
    point1 = Vector2(int(px + t1*dx), int(py + t1*dy))
    point2 = Vector2(int(px + t2*dx), int(py + t2*dy))
    return point1, point2

def is_point_in_triangle(P, A, B, C, epsilon=1e-6):
    def triangle_area(P1, P2, P3):
        return abs((P2.x - P1.x) * (P3.y - P1.y) - (P3.x - P1.x) * (P2.y - P1.y)) / 2
    area_PBC = triangle_area(P, B, C)
    area_PCA = triangle_area(P, C, A)
    area_PAB = triangle_area(P, A, B)
    area_ABC = triangle_area(A, B, C)
    if abs(area_ABC) < epsilon:
        return False
    alpha = area_PBC / area_ABC
    beta = area_PCA / area_ABC
    gamma = area_PAB / area_ABC
    return abs(alpha + beta + gamma - 1) < epsilon and alpha >= -epsilon and beta >= -epsilon and gamma >= -epsilon

# Classes
class GameObject(ABC):
    def __init__(self, position: Vector2, draw_priorety: int):
        super().__init__()
        self.position: Vector2 = position.copy()
        self.draw_priorety = draw_priorety

    @abstractmethod
    def update(self):
        pass

    @abstractmethod
    def draw(self):
        pass

    def on_unpause(self, pause_duration: int):
        pass

class GameHandler:
    def __init__(self):
        self.gameobjects = list()

    def get(self) -> list[GameObject]:
        return self.gameobjects

    def add(self, gameobject: GameObject):
        self.gameobjects.append(gameobject)

    def remove(self, gameobject: GameObject):
        if gameobject in self.gameobjects:
            self.gameobjects.remove(gameobject)

    def update(self):
        for obj in list(self.gameobjects):
            if obj in self.gameobjects:
                obj.update()

    def draw(self):
        sortedgameobjects = sorted(self.gameobjects, key=lambda x: x.draw_priorety)
        for object in sortedgameobjects:
            object.draw()

    def findClosest(self, _type: type, position: Vector2):
        objects = list(filter(lambda x: type(x) is _type, self.gameobjects))
        if len(objects) == 0: return None
        closest = choice(objects)
        for object in objects:
            if (position-object.position).length() < (position-closest.position).length(): closest = object
        return closest

class Plane(GameObject):
    ARMY_DEFENSE_CHANCE: float = 0.80
    ARMY_CHAFF_SHARE: float = 0.50
    ARMY_COUNTER_MISSILE_SHARE: float = 0.30

    def __init__(self):
        spawn_angle = random() * 2.0 * math.pi
        start_pos = window_center + Vector2(math.cos(spawn_angle), math.sin(spawn_angle)) * (MAP_RADIUS - 2)
        return_angle = spawn_angle + (random() - 0.5) * 0.7
        self.return_point: Vector2 = window_center + Vector2(math.cos(return_angle), math.sin(return_angle)) * (MAP_RADIUS + 10)
        super().__init__(start_pos, 3)
        dest_angle = spawn_angle + math.pi + (random() - 0.5) * (math.pi * 0.85)
        self.destination: Vector2 = window_center + Vector2(math.cos(dest_angle), math.sin(dest_angle)) * MAP_RADIUS
        self.direction = safe_normalize(self.destination - self.position)
        if self.direction.length_squared() == 0:
            self.direction = safe_normalize(window_center - self.position)
        self.speed = 0.04 + random() * 0.13
        self.selected = False
        self.default_color = (0, 255, 0)
        self.selected_color = (255, 255, 255)
        self.country = choice(FlyRuler.countryes_get())
        self.purpose = "CIVIL" if random() <= 0.8 else "ARMY"
        self.number = f"{randint(1,99999):05d}"
        self.spotted: bool = False
        self.allow_takedown: bool = False
        self.confirmed_violator: bool = False

        self.get_back: bool = False
        self.rerouted: bool = False
        self.reroute_waypoints: list[Vector2] = []
        self.refused_detour: bool = False
        self.allow_back: bool = True if random() <= (0.65 if self.purpose == "CIVIL" else 0.40) else False
        self.radio_attempted: bool = False
        self.chaff_ammo: int = 2
        self.counter_missiles_ammo: int = 1
        self.gun_bursts: int = 3
        self.defense_engaged: bool | None = None
        self.defense_mode: str | None = None
        self.defense_rocket: "Rocket | None" = None
        self.defense_until: int = 0
        self.defense_cooldown_until: int = 0
        self.evade_dir: Vector2 = Vector2(0, 0)
        self.jink_dir: Vector2 = Vector2(0, 0)
        self.jink_until: int = 0
        self.turn_rate: float = 0.0
        self.spawn_tick: int = pg.time.get_ticks()

    def steer_towards(self, target_dir: Vector2, max_rate: float, accel: float, k_p: float = 0.14):
        cur = safe_normalize(self.direction)
        tgt = safe_normalize(target_dir)
        if cur.length_squared() == 0:
            self.direction = tgt
            self.turn_rate = 0.0
            return
        if tgt.length_squared() == 0:
            return
        delta = (cur.angle_to(tgt) + 180.0) % 360.0 - 180.0
        desired_rate = max(-max_rate, min(max_rate, delta * k_p))
        rate_diff = desired_rate - self.turn_rate
        if rate_diff > accel:
            self.turn_rate += accel
        elif rate_diff < -accel:
            self.turn_rate -= accel
        else:
            self.turn_rate = desired_rate
        self.direction = safe_normalize(cur.rotate(self.turn_rate))

    def has_defense_ammo(self) -> bool:
        return (self.chaff_ammo > 0) or (self.counter_missiles_ammo > 0) or (self.gun_bursts > 0)

    def incoming_rockets(self) -> list["Rocket"]:
        threats = [
            obj for obj in gamehandler.get()
            if isinstance(obj, Rocket) and obj.target is self
        ]
        threats.sort(key=lambda r: (r.position - self.position).length_squared())
        return threats

    def will_enter_center(self) -> bool:
        to_center = window_center - self.position
        if to_center.length() <= CENTER_ZONE_RADIUS:
            return True
        proj = to_center.dot(self.direction)
        if proj <= 0:
            return False
        closest = self.position + self.direction * proj
        return (closest - window_center).length() <= CENTER_ZONE_RADIUS

    def start_return_to_nearest_border(self):
        radial_out = safe_normalize(self.position - window_center)
        if radial_out.length_squared() == 0:
            radial_out = safe_normalize(-self.direction)
            if radial_out.length_squared() == 0:
                radial_out = Vector2(0, -1)
        self.return_point = window_center + radial_out * (MAP_RADIUS + 10)
        self.rerouted = False
        self.reroute_waypoints.clear()
        self.get_back = True
        self.confirmed_violator = False

    def start_reroute(self):
        r_safe = CENTER_ZONE_RADIUS + 28
        p_vec = self.position - window_center
        d_vec = self.destination - window_center
        a_p = math.atan2(p_vec.y, p_vec.x)
        a_d = math.atan2(d_vec.y, d_vec.x)
        da = (a_d - a_p + math.pi) % (2 * math.pi) - math.pi
        if abs(abs(da) - math.pi) < 0.05:
            sign = 1 if self.position.x >= window_center.x else -1
        else:
            sign = 1 if da >= 0 else -1

        if p_vec.length() < r_safe:
            alpha_p = 0.38
        else:
            alpha_p = math.acos(min(1.0, r_safe / max(1.0, p_vec.length())))
        alpha_d = math.acos(min(1.0, r_safe / max(1.0, d_vec.length())))
        start_ang = a_p + sign * alpha_p
        end_ang = a_d - sign * alpha_d
        if sign > 0:
            arc_span = (end_ang - start_ang) % (2 * math.pi)
        else:
            arc_span = -((start_ang - end_ang) % (2 * math.pi))

        waypoints: list[Vector2] = []
        if abs(arc_span) <= math.pi:
            steps = max(2, int(math.ceil(abs(arc_span) / 0.4)))
            for k in range(steps + 1):
                ang = start_ang + arc_span * (k / steps)
                waypoints.append(window_center + Vector2(math.cos(ang), math.sin(ang)) * r_safe)
        else:
            mid_ang = a_p + sign * abs(da) * 0.5
            waypoints.append(window_center + Vector2(math.cos(mid_ang), math.sin(mid_ang)) * r_safe)

        radial_out = safe_normalize(self.destination - window_center)
        if radial_out.length_squared() == 0:
            radial_out = Vector2(0, 1)
        waypoints.append(window_center + radial_out * (MAP_RADIUS + 10))
        self.reroute_waypoints = waypoints
        self.rerouted = True

    def update(self):
        move_speed = self.speed * 1.35 if self.defense_mode is not None else self.speed
        self.position += self.direction * move_speed
        if (self.position - window_center).length() > MAP_RADIUS:
            if (self.get_back or (self.rerouted and not self.allow_takedown)):
                score.add(30)
                score.turned_back += 1
                spawn_score_popup(self.position, 30)
            else:
                if not self.allow_takedown or flyRuler.is_exit_in_grace(self):
                    score.add(10)
                    score.cleared_safe += 1
                    spawn_score_popup(self.position, 10)
                else:
                    score.sub(25)
                    score.mistakes += 1
                    spawn_score_popup(self.position, -25)
            gamehandler.remove(self)
            return
        if (not self.spotted):
            spotted = is_point_in_triangle(
            self.position, 
            window_center, 
            window_center+Vector2(math.cos(radar.radar_tick/Radar.radar_speed_tick), math.sin(radar.radar_tick/Radar.radar_speed_tick))*RADAR_VISION_RADIUS,
            window_center+Vector2(math.cos((radar.radar_tick-200)/Radar.radar_speed_tick), math.sin((radar.radar_tick-200)/Radar.radar_speed_tick))*RADAR_VISION_RADIUS)
            if (spotted): 
                play_sound(sound_detection)
                gamehandler.add(Detection(self.position))
            self.spotted = spotted
        if (not self.allow_takedown and (self.position-window_center).length()<=CENTER_ZONE_RADIUS): flyRuler.check_plane(self)
        now = pg.time.get_ticks()
        if self.defense_mode in ("intercept_missile", "intercept_guns"):
            if (
                self.defense_rocket is None
                or self.defense_rocket not in gamehandler.get()
                or self.defense_rocket.target is not self
                or now >= self.defense_until
            ):
                self.defense_mode = None
                self.defense_rocket = None
            else:
                to_rocket = safe_normalize(self.defense_rocket.position - self.position)
                if to_rocket.length_squared() > 0:
                    self.steer_towards(to_rocket, 0.55 + self.speed * 2.5, 0.09 + self.speed * 0.42)
                    angle_diff = abs((self.direction.angle_to(to_rocket) + 180.0) % 360.0 - 180.0)
                    dist = (self.defense_rocket.position - self.position).length()
                    if (
                        self.defense_mode == "intercept_missile"
                        and dist <= 165
                        and (angle_diff <= 25 or dist <= 28)
                        and self.counter_missiles_ammo > 0
                    ):
                        gamehandler.add(CounterRocket(self.position + self.direction * 6, self.defense_rocket))
                        self.counter_missiles_ammo -= 1
                        play_sound(sound_selection)
                        self.defense_mode = None
                        self.defense_rocket = None
                        self.defense_cooldown_until = now + 500
                        if self.incoming_rockets():
                            self.jink_dir = safe_normalize(self.direction.rotate(choice((-45, 45)))) or self.direction
                            self.jink_until = now + 480
                    elif (
                        self.defense_mode == "intercept_guns"
                        and dist <= 95
                        and (angle_diff <= 22 or dist <= 25)
                        and self.gun_bursts > 0
                    ):
                        gamehandler.add(TracerBurst(self.position, self.defense_rocket, will_hit=(random() < 0.5), shooter=self))
                        self.gun_bursts -= 1
                        self.defense_mode = None
                        self.defense_rocket = None
                        self.defense_cooldown_until = now + 450
                        if self.incoming_rockets():
                            self.jink_dir = safe_normalize(self.direction.rotate(choice((-40, 40)))) or self.direction
                            self.jink_until = now + 430
        elif self.defense_mode == "chaff_evade":
            if now >= self.defense_until:
                self.defense_mode = None
            elif self.evade_dir.length_squared() > 0:
                weave_dir = self.evade_dir.rotate(math.sin(now * 0.008) * 18.0)
                self.steer_towards(weave_dir, 0.45 + self.speed * 2.1, 0.07 + self.speed * 0.35)

        if (
            self.purpose == "ARMY"
            and self.defense_engaged
            and self.defense_mode is None
            and now >= self.defense_cooldown_until
            and self.has_defense_ammo()
        ):
            threats = self.incoming_rockets()
            if threats:
                self.on_missile_threat(threats[0])

        if self.defense_mode is not None:
            pass
        elif now < self.jink_until and self.jink_dir.length_squared() > 0:
            self.steer_towards(self.jink_dir, 0.50 + self.speed * 2.2, 0.08 + self.speed * 0.38)
        elif (self.get_back): 
            target = safe_normalize(self.return_point - self.position)
            if target.length_squared() > 0:
                max_r = (0.24 + self.speed * 1.3) if self.purpose == "ARMY" else (0.18 + self.speed * 1.05)
                self.steer_towards(target, max_r, 0.03 + self.speed * 0.14)
        elif (self.rerouted and self.reroute_waypoints):
            dist_center = (self.position - window_center).length()
            capture_r = max(14.0, self.speed * 60) if dist_center >= CENTER_ZONE_RADIUS + 20 else max(8.0, self.speed * 5)
            while len(self.reroute_waypoints) > 1 and (self.reroute_waypoints[0] - self.position).length() <= capture_r:
                self.reroute_waypoints.pop(0)
            target = safe_normalize(self.reroute_waypoints[0] - self.position)
            if target.length_squared() > 0:
                if dist_center < CENTER_ZONE_RADIUS + 20:
                    self.steer_towards(target, 0.95 + self.speed * 4.8, 0.25 + self.speed * 1.5, k_p=0.25)
                else:
                    self.steer_towards(target, 0.28 + self.speed * 1.6, 0.04 + self.speed * 0.20)
        else:
            dest_out = window_center + safe_normalize(self.destination - window_center) * (MAP_RADIUS + 10)
            target = safe_normalize(dest_out - self.position)
            if target.length_squared() > 0:
                max_r = (0.22 + self.speed * 1.2) if self.purpose == "ARMY" else (0.16 + self.speed * 0.95)
                self.steer_towards(target, max_r, 0.025 + self.speed * 0.12)

    def get_status_label(self) -> str:
        if self.confirmed_violator:
            return "HOSTILE"
        if self.get_back:
            return "RTB"
        if self.rerouted:
            return "REROUTED"
        if self.radio_attempted:
            return "CLEARED"
        return "UNKNOWN"

    def draw(self):
        if ((window_center-self.position).length() > RADAR_VISION_RADIUS or ((window_center-self.position).length() <= RADAR_VISION_RADIUS and not self.spotted)): return
        if self.get_back:
            pg.draw.line(screen, (0, 120, 0), self.position, self.return_point)
        elif self.rerouted and self.reroute_waypoints:
            pg.draw.lines(screen, (0, 140, 180), False, [self.position] + self.reroute_waypoints)
        if self.selected:
            out1, out2 = get_intersection_points(window_center, RADAR_RADIUS, self.position, self.direction)
            in1, in2 = get_intersection_points(window_center, CENTER_ZONE_RADIUS, self.position, self.direction)
            if (out1 is None or out2 is None):
                pg.draw.line(screen, (0, 200, 0), self.position, self.position+self.direction*20)
            elif (in1 is None or in2 is None):
                pg.draw.line(screen, (0, 200, 0), out1, out2)
            else:
                pg.draw.line(screen, (0, 200, 0), out1, in1)
                pg.draw.line(screen, (200, 0, 0), in1, in2)
                pg.draw.line(screen, (0, 200, 0), in2, out2)
        else:
            pg.draw.line(screen, (0, 180, 60), self.position, self.position+self.direction*18)

        blip_color = self.selected_color if self.selected else (
            (255, 195, 70) if self.purpose == "ARMY" else self.default_color
        )
        if self.purpose == "ARMY":
            fwd = self.direction if self.direction.length_squared() > 0 else Vector2(0, -1)
            side = fwd.rotate(90)
            pts = [
                self.position + fwd * 5,
                self.position - fwd * 3 + side * 3.5,
                self.position - fwd * 3 - side * 3.5,
            ]
            pg.draw.polygon(screen, blip_color, pts, 0 if self.selected else 1)
        else:
            px, py = int(self.position.x), int(self.position.y)
            pg.draw.rect(screen, blip_color, pg.Rect(px - 3, py - 3, 6, 6), 1)
            pg.draw.circle(screen, blip_color, self.position, 1.2)

        if self.selected:
            px, py = int(self.position.x), int(self.position.y)
            b = 7
            arm = 3
            for sx, sy in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
                cx, cy = px + sx * b, py + sy * b
                pg.draw.line(screen, (255, 255, 255), (cx, cy), (cx - sx * arm, cy), 1)
                pg.draw.line(screen, (255, 255, 255), (cx, cy), (cx, cy - sy * arm), 1)

        if self.confirmed_violator:
            pg.draw.circle(screen, (255, 0, 0), self.position, 10, 2)
            tag_color = (255, 110, 110)
        elif self.get_back or self.rerouted:
            tag_color = (0, 210, 240)
        else:
            tag_color = (0, 185, 75)
        spd = int(round(self.speed * 100))
        renderText(f"{self.country}·{spd}", tag_color, self.position + Vector2(8, -7), size=10)
    
    def takedown(self):
        if (self.position-window_center).length() <= RADAR_RADIUS and self.spotted:
            if self.allow_takedown:
                delta = 10 if self.purpose == "CIVIL" else 25
                score.add(delta)
                score.takedowns += 1
            else:
                delta = -(25 if self.purpose == "CIVIL" else 60)
                score.sub(abs(delta))
                score.mistakes += 1
            spawn_score_popup(self.position, delta)
        gamehandler.remove(self)

    def on_message(self):
        if self.get_back or (self.rerouted and not self.allow_takedown):
            return
        if self.confirmed_violator:
            gamehandler.add(FloatingText("HOSTILE", (255, 90, 90), self.position))
            return

        if self.allow_takedown:
            self.radio_attempted = True
            if self.purpose == "CIVIL" and self.allow_back:
                self.start_return_to_nearest_border()
                play_sound(sound_selection)
                gamehandler.add(FloatingText("RTB", (0, 220, 255), self.position))
            else:
                self.confirmed_violator = True
                msg = "HOSTILE" if self.purpose != "CIVIL" else "REFUSED"
                gamehandler.add(FloatingText(msg, (255, 90, 90), self.position))
            return

        # Pre-entry warning for CNR-restricted planes still outside the central zone
        if flyRuler.matches_center_rule(self) and self.will_enter_center():
            self.radio_attempted = True
            if self.allow_back:
                self.start_reroute()
                play_sound(sound_selection)
                gamehandler.add(FloatingText("REROUTED", (0, 220, 255), self.position))
            else:
                self.refused_detour = True
                self.allow_takedown = True
                self.confirmed_violator = True
                gamehandler.add(FloatingText("REFUSED", (255, 90, 90), self.position))
            return

        self.radio_attempted = True
        gamehandler.add(FloatingText("CLEARED", (180, 180, 180), self.position))

    def on_missile_threat(self, rocket: "Rocket", force_mode: str | None = None):
        if self.purpose != "ARMY" or self.defense_mode is not None or not self.has_defense_ammo():
            return
        if force_mode is not None:
            self.defense_engaged = True
        else:
            if self.defense_engaged is None:
                self.defense_engaged = (random() <= Plane.ARMY_DEFENSE_CHANCE)
            if not self.defense_engaged:
                return

        if force_mode == "chaff":
            if self.chaff_ammo <= 0:
                return
            chosen_mode = "chaff"
        elif force_mode == "intercept_missile":
            if self.counter_missiles_ammo <= 0:
                return
            chosen_mode = "intercept_missile"
        elif force_mode == "intercept_guns":
            if self.gun_bursts <= 0:
                return
            chosen_mode = "intercept_guns"
        else:
            options: list[tuple[str, float]] = []
            if self.chaff_ammo > 0:
                options.append(("chaff", Plane.ARMY_CHAFF_SHARE))
            if self.counter_missiles_ammo > 0:
                options.append(("intercept_missile", (1.0 - Plane.ARMY_CHAFF_SHARE) * Plane.ARMY_COUNTER_MISSILE_SHARE))
            if self.gun_bursts > 0:
                options.append(("intercept_guns", (1.0 - Plane.ARMY_CHAFF_SHARE) * (1.0 - Plane.ARMY_COUNTER_MISSILE_SHARE)))
            if not options:
                return
            total_w = sum(w for _, w in options)
            roll = random() * total_w
            acc = 0.0
            chosen_mode = options[-1][0]
            for m, w in options:
                acc += w
                if roll <= acc:
                    chosen_mode = m
                    break

        now = pg.time.get_ticks()
        if chosen_mode == "chaff":
            self.chaff_ammo -= 1
            chaff = ChaffCloud(self.position.copy(), drift_dir=-self.direction, source_plane=self)
            gamehandler.add(chaff)
            rocket.spoof_to_chaff(chaff)
            away = safe_normalize(self.position - rocket.position)
            if away.length_squared() == 0:
                away = self.direction
            break_angle = choice((45, 65, 85))
            opt1 = away.rotate(break_angle)
            opt2 = away.rotate(-break_angle)
            self.evade_dir = opt1 if opt1.dot(self.direction) >= opt2.dot(self.direction) else opt2
            self.defense_mode = "chaff_evade"
            self.defense_until = now + randint(1800, 2400)
            self.defense_cooldown_until = now + 700
            play_sound(sound_detection)
            return

        self.defense_rocket = rocket
        self.defense_until = now + 5000
        self.defense_mode = chosen_mode

    def on_unpause(self, pause_duration: int):
        self.spawn_tick += pause_duration
        if self.defense_mode is not None:
            self.defense_until += pause_duration
        if self.defense_cooldown_until > 0:
            self.defense_cooldown_until += pause_duration
        if self.jink_until > 0:
            self.jink_until += pause_duration

class Rocket(GameObject):
    IGNITION_MS: int = 2000
    COAST_MS: int = 6500
    BURNOUT_MS: int = 10500
    CRUISE_SPEED: float = 0.5
    COAST_SPEED: float = 0.175
    LEAD_ESTIMATE_SPEED: float = 0.42

    def __init__(self, target: Plane):
        super().__init__(window_center, 4)
        self.target: Plane = target
        self.direction: Vector2
        self.intercept_point: Vector2 = target.position.copy()
        self.target_speed: float = 0
        self.speed: float = 0
        self.launch_tick: float = pg.time.get_ticks()
        self.time_since_smoke: float = pg.time.get_ticks()
        self.stage = 0
        self.calculateDirection()

    def update(self):
        if self.target is not None and self.target not in gamehandler.get():
            self.target = None
        if ((self.speed <= 0.05 and self.stage >= 2) or (self.target is None) or ((self.target.position-self.position).length() <= 5)):
            self.explode()
            return
        else:
            self.calculateDirection()
            self.speed = pg.math.lerp(self.speed, self.target_speed, 0.04 if self.stage == 1 else 0.0035)
            self.position += self.direction*self.speed

        if (self.time_since_smoke + 50 <= pg.time.get_ticks() and not self.stage == 3):
            self.time_since_smoke = pg.time.get_ticks()
            gamehandler.add(Smoke(self.position - self.direction*5, random()*(3 if self.stage <= 2 else 1), randint(2000,5000)))
            
        if (self.launch_tick + Rocket.IGNITION_MS <= pg.time.get_ticks() and self.stage == 0):
            self.stage = 1
            self.target_speed = Rocket.CRUISE_SPEED
            if isinstance(self.target, Plane):
                self.target.on_missile_threat(self)
        elif (self.launch_tick + Rocket.COAST_MS <= pg.time.get_ticks() and self.stage == 1):
            self.stage = 2
            self.target_speed = Rocket.COAST_SPEED
        elif (self.launch_tick + Rocket.BURNOUT_MS <= pg.time.get_ticks() and self.stage == 2):
            self.stage = 3
            self.target_speed = 0

    def draw(self):
        pg.draw.line(screen, (160, 160, 160), self.position - self.direction*5, self.position + self.direction*5, 2)
        if self.target is not None:
            ix, iy = int(self.intercept_point.x), int(self.intercept_point.y)
            pg.draw.line(screen, (180, 140, 0), (ix - 3, iy), (ix + 3, iy), 1)
            pg.draw.line(screen, (180, 140, 0), (ix, iy - 3), (ix, iy + 3), 1)

    def explode(self):
        gamehandler.add(Explosion(self.position))
        gamehandler.remove(self)

    def destroy_by_countermeasure(self):
        gamehandler.add(Explosion(self.position, radius=7, damage_planes=False))
        gamehandler.remove(self)

    def calculateDirection(self):
        if self.target is None:
            return
        delay_frames = 0.0
        if self.stage == 0:
            remaining_ms = max(0.0, self.launch_tick + Rocket.IGNITION_MS - pg.time.get_ticks())
            delay_frames = remaining_ms / (1000.0 / FPS)
        eff_speed = max(self.speed, 0.25) if self.stage >= 1 else Rocket.LEAD_ESTIMATE_SPEED
        target_vel = self.target.direction * self.target.speed
        self.intercept_point = compute_intercept_point(
            self.position, eff_speed, self.target.position, target_vel, delay_frames
        )
        direction = safe_normalize(self.intercept_point - self.position)
        if direction.length_squared() > 0:
            self.direction = direction
        elif not hasattr(self, "direction"):
            self.direction = Vector2(0, -1)

    def spoof_to_chaff(self, chaff: "ChaffCloud"):
        self.target = chaff
        self.calculateDirection()

    def on_unpause(self, pause_duration: int):
        self.launch_tick += pause_duration
        self.time_since_smoke += pause_duration

class CounterRocket(GameObject):
    SPEED: float = 1.35
    LIFETIME_MS: int = 4500

    def __init__(self, position: Vector2, target_rocket: Rocket):
        super().__init__(position, 4)
        self.target_rocket: Rocket = target_rocket
        self.launch_tick: int = pg.time.get_ticks()
        self.time_since_smoke: int = pg.time.get_ticks()
        self.direction: Vector2 = Vector2(0, -1)
        self._update_direction()

    def _update_direction(self):
        if self.target_rocket is None:
            return
        target_vel = self.target_rocket.direction * self.target_rocket.speed
        aim = compute_intercept_point(self.position, CounterRocket.SPEED, self.target_rocket.position, target_vel)
        direction = safe_normalize(aim - self.position)
        if direction.length_squared() > 0:
            self.direction = direction

    def update(self):
        now = pg.time.get_ticks()
        if self.target_rocket not in gamehandler.get() or now - self.launch_tick >= CounterRocket.LIFETIME_MS:
            gamehandler.add(Explosion(self.position, radius=4, damage_planes=False))
            gamehandler.remove(self)
            return
        self._update_direction()
        self.position += self.direction * CounterRocket.SPEED
        if (self.target_rocket.position - self.position).length() <= 7:
            self.target_rocket.destroy_by_countermeasure()
            gamehandler.remove(self)
            return
        if self.time_since_smoke + 60 <= now:
            self.time_since_smoke = now
            gamehandler.add(Smoke(self.position - self.direction * 4, 1.5, randint(1000, 2200)))

    def draw(self):
        pg.draw.line(screen, (255, 100, 60), self.position - self.direction * 4, self.position + self.direction * 4, 2)

    def on_unpause(self, pause_duration: int):
        self.launch_tick += pause_duration
        self.time_since_smoke += pause_duration

class TracerBurst(GameObject):
    SPEED: float = 4.2
    FIRE_INTERVAL_MS: int = 48
    TOTAL_ROUNDS: int = 5
    MAX_RANGE: float = 125.0

    def __init__(
        self,
        start_pos: Vector2,
        target_rocket: Rocket,
        will_hit: bool = False,
        shooter: Plane | None = None,
    ):
        super().__init__(start_pos, 5)
        self.origin: Vector2 = start_pos.copy()
        self.target_rocket: Rocket = target_rocket
        self.shooter: Plane | None = shooter
        self.will_hit: bool = will_hit
        self.hit_triggered: bool = False
        self.rounds_fired: int = 0
        self.last_fire_tick: int = pg.time.get_ticks() - TracerBurst.FIRE_INTERVAL_MS
        self.rounds: list[dict] = []
        self.fallback_dir: Vector2 = safe_normalize(target_rocket.position - start_pos)
        if self.fallback_dir.length_squared() == 0:
            self.fallback_dir = Vector2(1, 0)

    def _spawn_round(self):
        spawn_pos = self.shooter.position.copy() if (self.shooter is not None and self.shooter in gamehandler.get()) else self.origin.copy()
        target_alive = self.target_rocket is not None and self.target_rocket in gamehandler.get()
        if target_alive:
            base_dir = safe_normalize(self.target_rocket.position - spawn_pos)
            if base_dir.length_squared() == 0:
                base_dir = self.fallback_dir
            else:
                self.fallback_dir = base_dir
        else:
            base_dir = self.fallback_dir

        # Keep hitting round on target line; misses scatter slightly off-axis
        if self.will_hit and self.rounds_fired == 1:
            spread = 0.0
        else:
            spread = (random() - 0.5) * (5.0 if self.will_hit else 11.0)
            if not self.will_hit and abs(spread) < 2.2:
                spread = 2.8 if spread >= 0 else -2.8
        direction = safe_normalize(base_dir.rotate(spread))
        self.rounds.append({
            "pos": spawn_pos,
            "dir": direction,
            "traveled": 0.0,
        })
        self.rounds_fired += 1

    def update(self):
        now = pg.time.get_ticks()
        while (
            self.rounds_fired < TracerBurst.TOTAL_ROUNDS
            and now - self.last_fire_tick >= TracerBurst.FIRE_INTERVAL_MS
        ):
            self.last_fire_tick += TracerBurst.FIRE_INTERVAL_MS
            self._spawn_round()

        target_alive = self.target_rocket is not None and self.target_rocket in gamehandler.get()
        active_rounds: list[dict] = []
        for r in self.rounds:
            r["pos"] += r["dir"] * TracerBurst.SPEED
            r["traveled"] += TracerBurst.SPEED
            if (
                self.will_hit
                and not self.hit_triggered
                and target_alive
                and (r["pos"] - self.target_rocket.position).length() <= 7.0
            ):
                self.hit_triggered = True
                self.target_rocket.destroy_by_countermeasure()
                target_alive = False
                continue
            if r["traveled"] < TracerBurst.MAX_RANGE and (r["pos"] - window_center).length() <= MAP_RADIUS:
                active_rounds.append(r)
        self.rounds = active_rounds

        if self.rounds_fired >= TracerBurst.TOTAL_ROUNDS and not self.rounds:
            gamehandler.remove(self)

    def draw(self):
        for r in self.rounds:
            tail = r["pos"] - r["dir"] * 10
            mid = r["pos"] - r["dir"] * 4
            pg.draw.line(screen, (255, 165, 50), tail, mid, 1)
            pg.draw.line(screen, (255, 250, 190), mid, r["pos"], 2)

    def on_unpause(self, pause_duration: int):
        self.last_fire_tick += pause_duration

class Explosion(GameObject):
    def __init__(self, position, radius: float = 10, damage_planes: bool = True):
        super().__init__(position, 2)
        play_sound(sound_explosion)
        self.radius = radius
        self.wave_radius = 2.0
        self.max_wave = radius * 2.4
        if damage_planes:
            targets = list(filter(lambda x: type(x) is Plane, gamehandler.get()))
            for target in targets:
                if (target.position - self.position).length() <= self.radius:
                    target.takedown()
        for i in range(25 if damage_planes else 12):
            gamehandler.add(Smoke(self.position+Vector2((random()-0.5)*20, (random()-0.5)*20), randint(2,5), randint(3500, 6000)))
    
    def update(self):
        self.radius /= 1.1
        self.wave_radius += 1.6
        if (self.radius <= 0.1 and self.wave_radius >= self.max_wave):
            gamehandler.remove(self)

    def draw(self):
        if self.wave_radius < self.max_wave:
            fade = max(0.0, 1.0 - self.wave_radius / self.max_wave)
            wave_col = (int(255 * fade), int(185 * fade), int(70 * fade))
            pg.draw.circle(screen, wave_col, self.position, int(self.wave_radius), 1)
        if self.radius > 0.2:
            pg.draw.circle(screen, (255, 165, 0), self.position, self.radius)

class Smoke(GameObject):
    def __init__(self, position: Vector2, radius: float, lifetime: float):
        super().__init__(position, 1)
        self.radius = radius
        self.lifetime = lifetime
        self.spawntick = pg.time.get_ticks()
        K = randint(140,240)
        self.color = (K, K, K)

    def update(self):
        if (self.spawntick+self.lifetime <= pg.time.get_ticks()):
            gamehandler.remove(self)
        else:
            self.position += Vector2(random()-0.5, random()-0.5)/4

    def draw(self):
        pg.draw.circle(screen, self.color, self.position, self.radius)

    def on_unpause(self, pause_duration: int):
        self.spawntick += pause_duration

class ChaffCloud(GameObject):
    PUFF_INTERVAL_MS: int = 90
    TOTAL_PUFFS: int = 3

    def __init__(
        self,
        position: Vector2,
        drift_dir: Vector2 | None = None,
        lifetime: int = 4200,
        source_plane: Plane | None = None,
    ):
        super().__init__(position, 2)
        self.direction: Vector2 = safe_normalize(drift_dir) if drift_dir is not None else Vector2(0, 0)
        self.speed: float = 0.03 if self.direction.length_squared() > 0 else 0.0
        self.lifetime: int = lifetime
        self.spawntick: int = pg.time.get_ticks()
        self.source_plane: Plane | None = source_plane
        self.puffs_spawned: int = 0
        self.last_puff_tick: int = self.spawntick - ChaffCloud.PUFF_INTERVAL_MS
        self.particles: list[dict] = []
        self._emit_puff(self.position)

    def _emit_puff(self, origin: Vector2):
        for _ in range(8):
            angle = random() * 2.0 * math.pi
            vel = Vector2(math.cos(angle), math.sin(angle)) * (0.05 + random() * 0.16)
            self.particles.append({
                "pos": origin.copy(),
                "vel": vel,
                "angle": random() * 180.0,
                "spin": (random() - 0.5) * 3.0,
                "len": 2.5 + random() * 4.0,
                "radius": 1.4 + random() * 2.4,
                "phase": random() * 10.0,
                "tone": choice(((210, 235, 255), (255, 255, 255), (140, 220, 240))),
            })
        self.puffs_spawned += 1

    def update(self):
        now = pg.time.get_ticks()
        age = now - self.spawntick
        if age >= self.lifetime:
            gamehandler.remove(self)
            return
        while (
            self.puffs_spawned < ChaffCloud.TOTAL_PUFFS
            and now - self.last_puff_tick >= ChaffCloud.PUFF_INTERVAL_MS
        ):
            self.last_puff_tick += ChaffCloud.PUFF_INTERVAL_MS
            origin = (
                self.source_plane.position.copy()
                if self.source_plane is not None and self.source_plane in gamehandler.get()
                else self.position
            )
            self._emit_puff(origin)
        self.position += self.direction * self.speed
        for p in self.particles:
            p["pos"] += p["vel"] + Vector2(random() - 0.5, random() - 0.5) * 0.12
            p["vel"] *= 0.985
            p["angle"] += p["spin"]

    def draw(self):
        now = pg.time.get_ticks()
        age = now - self.spawntick
        age_ratio = max(0.0, 1.0 - age / self.lifetime)
        if age < 600:
            bloom_r = 3 + (age / 600.0) * 14
            bloom_col = (int(90 * (1.0 - age / 600.0)), int(180 * (1.0 - age / 600.0)), int(210 * (1.0 - age / 600.0)))
            pg.draw.circle(screen, bloom_col, self.position, int(bloom_r), 1)
        for p in self.particles:
            shimmer = 0.5 + 0.5 * math.sin(now * 0.03 + p["phase"])
            scale = age_ratio * shimmer
            color = tuple(max(30, int(c * scale)) for c in p["tone"])
            smoke_val = max(20, int(105 * age_ratio))
            pg.draw.circle(screen, (smoke_val, smoke_val + 8, smoke_val + 14), p["pos"], max(1.0, p["radius"] * age_ratio))
            offset = Vector2(p["len"] * 0.5, 0).rotate(p["angle"])
            pg.draw.line(screen, color, p["pos"] - offset, p["pos"] + offset, 1)

    def on_unpause(self, pause_duration: int):
        self.spawntick += pause_duration
        self.last_puff_tick += pause_duration

class Detection(GameObject):
    def __init__(self, position):
        super().__init__(position, 1)
        self.radius = 15
        self.color = (0, 255, 0)

    def update(self):
        self.radius -= 0.35
        if (self.radius <= 1): gamehandler.remove(self)

    def draw(self):
        pg.draw.circle(screen, self.color, self.position, self.radius)

class FloatingText(GameObject):
    def __init__(self, text: str, color: tuple[int, int, int], position: Vector2, lifetime: int = 1200):
        clamped = Vector2(
            max(14, min(position.x, PLAYFIELD_WIDTH - 65)),
            max(14, min(position.y, H - 36)),
        )
        super().__init__(clamped, 6)
        self.text = text
        self.color = color
        self.lifetime = lifetime
        self.spawntick = pg.time.get_ticks()

    def update(self):
        if self.spawntick + self.lifetime <= pg.time.get_ticks():
            gamehandler.remove(self)
        else:
            self.position.y -= 0.25

    def draw(self):
        renderText(self.text, self.color, self.position, size=13)

    def on_unpause(self, pause_duration: int):
        self.spawntick += pause_duration

def spawn_score_popup(position: Vector2, delta: int):
    color = (0, 255, 120) if delta > 0 else (255, 90, 90)
    sign = "+" if delta > 0 else ""
    gamehandler.add(FloatingText(f"{sign}{delta}", color, position))

class Rule:
    GRACE_MS: int = 7000
    NEW_BLINK_MS: int = 5000

    def __init__(
        self,
        country: str,
        purpose: str,
        zone: str,
        action: str = "DENY",
        min_speed: float | None = None,
        permanent: bool = False,
        created_at: int | None = None,
    ):
        self.country: str = country
        self.purpose: str = purpose
        self.zone: str = zone
        self.action: str = action
        self.min_speed: float | None = min_speed
        self.permanent: bool = permanent
        self.created_at: int = pg.time.get_ticks() if created_at is None else created_at

    def overlaps(self, other: "Rule") -> bool:
        if self.permanent or other.permanent:
            return False
        if self.action != other.action or self.country != other.country:
            return False
        if self.min_speed != other.min_speed:
            return False
        purpose_overlap = self.purpose == other.purpose or self.purpose == "ALL" or other.purpose == "ALL"
        zone_overlap = self.zone == other.zone or self.zone == "ALL" or other.zone == "ALL"
        return purpose_overlap and zone_overlap

    def matches(self, plane: Plane, ignore_zone: bool = False) -> bool:
        if self.action == "DENY" and self.zone == "CNR" and plane.rerouted:
            return False
        if self.country != "*" and self.country != plane.country:
            return False
        if self.purpose != "ALL" and self.purpose != plane.purpose:
            return False
        if self.min_speed is not None and plane.speed < self.min_speed:
            return False
        if ignore_zone or self.zone == "ALL":
            return True
        return (window_center - plane.position).length() <= CENTER_ZONE_RADIUS

    def is_in_grace(self, now: int) -> bool:
        return not self.permanent and (now - self.created_at) < Rule.GRACE_MS

    def is_new(self, now: int) -> bool:
        return not self.permanent and (now - self.created_at) < Rule.NEW_BLINK_MS

    def format_label(self) -> str:
        prefix = "+" if self.action == "ALLOW" else ""
        suffix = f">{int(round(self.min_speed * 100))}" if self.min_speed is not None else ""
        return f"{prefix}{self.country}.{self.purpose}.{self.zone}{suffix}"

    def check(self, plane: Plane):
        if self.action == "DENY" and self.matches(plane):
            plane.allow_takedown = True

class FlyRuler:
    countryes: list[str] = "DE IT PT SI FR CZ RF UK BY TY AZ KZ".split()
    purposes: list[str] = "CIVIL ARMY".split()

    def __init__(self):
        self.rules: list[Rule] = list()
        self.draw_point: Vector2 = Vector2(W*0.85, 120)
        self.scenario_type: str | None = None
        self.scenario_country: str | None = None
        self.scenario_stage: int = 0

    def reset_scenarios(self):
        self.scenario_type = None
        self.scenario_country = None
        self.scenario_stage = 0

    def advance_scenario(self):
        if len(self.rules) >= 9:
            self.rule_remove_random()
            return

        if self.scenario_type is None:
            roll = random()
            if roll < 0.50:
                self.scenario_type = "escalation"
                self.scenario_country = choice(self.countryes)
                self.scenario_stage = 1
                if not self.rule_add(Rule(self.scenario_country, "ARMY", "ALL")):
                    self.rule_add_random()
            elif roll < 0.70:
                self.scenario_type = "corridor"
                self.scenario_country = choice(self.countryes)
                self.scenario_stage = 1
                if not self.rule_add(Rule(self.scenario_country, "ARMY", "CNR", action="ALLOW")):
                    self.rule_add_random()
            elif roll < 0.85:
                self.scenario_type = "exercise"
                self.scenario_country = None
                self.scenario_stage = 1
                if not self.rule_add(Rule("*", "CIVIL", "CNR")):
                    self.rule_add_random()
            else:
                self.scenario_type = "speed_limit"
                self.scenario_country = None
                self.scenario_stage = 1
                if not self.rule_add(Rule("*", "ALL", "CNR", min_speed=0.12)):
                    self.rule_add_random()
            return

        if self.scenario_type == "escalation" and self.scenario_country is not None:
            c = self.scenario_country
            if self.scenario_stage == 1:
                self.scenario_stage = 2
                self.rule_add(Rule(c, "CIVIL", "CNR"))
            elif self.scenario_stage == 2:
                if random() < 0.70:
                    self.scenario_stage = 3
                    self.rule_add(Rule(c, "ALL", "ALL"))
                else:
                    self.rules = [r for r in self.rules if r.permanent or r.country != c]
                    self.check_planes()
                    self.reset_scenarios()
            else:
                self.rules = [r for r in self.rules if r.permanent or r.country != c]
                self.check_planes()
                self.reset_scenarios()
            return

        if self.scenario_type == "corridor" and self.scenario_country is not None:
            c = self.scenario_country
            self.rules = [r for r in self.rules if not (r.action == "ALLOW" and r.country == c)]
            self.check_planes()
            self.reset_scenarios()
        elif self.scenario_type == "exercise":
            self.rules = [r for r in self.rules if not (not r.permanent and r.country == "*" and r.purpose == "CIVIL" and r.zone == "CNR")]
            self.check_planes()
            self.reset_scenarios()
        elif self.scenario_type == "speed_limit":
            self.rules = [r for r in self.rules if r.min_speed is None]
            self.check_planes()
            self.reset_scenarios()
        else:
            self.reset_scenarios()
            self.rule_add_random()

    @staticmethod
    def countryes_get() -> list[str]:
        return FlyRuler.countryes

    def init_baseline_rules(self):
        if not any(r.permanent and r.country == "*" and r.purpose == "ARMY" and r.zone == "CNR" for r in self.rules):
            self.rules.insert(0, Rule("*", "ARMY", "CNR", action="DENY", permanent=True, created_at=0))
            self.check_planes()

    def rule_add(self, rule: Rule) -> bool:
        if any(
            i.action == rule.action
            and i.country == rule.country
            and i.purpose == rule.purpose
            and i.zone == rule.zone
            and i.min_speed == rule.min_speed
            for i in self.rules
        ):
            return False
        self.rules = [i for i in self.rules if not i.overlaps(rule)]
        self.rules.append(rule)
        self.check_planes()
        return True
    
    def rule_add_random(self):
        for _ in range(50):
            rule = Rule(
                choice(self.countryes),
                choice(self.purposes) if random() <= 0.65 else "ALL",
                choice(("ALL", "CNR")),
            )
            if self.rule_add(rule):
                return

    def rule_remove_random(self):
        removable = [r for r in self.rules if not r.permanent]
        if len(removable) == 0:
            return
        self.rules.remove(choice(removable))
        self.check_planes()

    def is_plane_exempt(self, plane: Plane, ignore_zone: bool = False) -> bool:
        return any(r.action == "ALLOW" and r.matches(plane, ignore_zone=ignore_zone) for r in self.rules)

    def matches_center_rule(self, plane: Plane) -> bool:
        if self.is_plane_exempt(plane, ignore_zone=True):
            return False
        return any(
            rule.action == "DENY"
            and rule.zone == "CNR"
            and rule.matches(plane, ignore_zone=True)
            for rule in self.rules
        )

    def is_exit_in_grace(self, plane: Plane) -> bool:
        if plane.refused_detour:
            return False
        now = pg.time.get_ticks()
        matching_denies = [
            r for r in self.rules
            if r.action == "DENY" and r.matches(plane, ignore_zone=True)
        ]
        if not matching_denies:
            return False
        return all(r.is_in_grace(now) and plane.spawn_tick < r.created_at for r in matching_denies)

    def get_violation_reason(self, plane: Plane) -> str | None:
        if self.is_plane_exempt(plane):
            return None
        for r in self.rules:
            if r.action == "DENY" and r.matches(plane):
                return r.format_label()
        if plane.refused_detour:
            for r in self.rules:
                if r.action == "DENY" and r.zone == "CNR" and r.matches(plane, ignore_zone=True):
                    return r.format_label()
        return None

    def check_planes(self):
        planes = [x for x in gamehandler.get() if type(x) is Plane]
        for plane in planes:
            was_allowed = plane.allow_takedown
            plane.allow_takedown = False
            self.check_plane(plane)
            if plane.refused_detour and self.matches_center_rule(plane):
                plane.allow_takedown = True
            if not plane.allow_takedown:
                plane.confirmed_violator = False
                if was_allowed and not plane.get_back and not plane.rerouted:
                    plane.radio_attempted = False
            elif not was_allowed and not plane.get_back and not plane.rerouted and not plane.confirmed_violator:
                plane.radio_attempted = False

    def check_plane(self, plane: Plane):
        if self.is_plane_exempt(plane):
            return
        for rule in self.rules:
            rule.check(plane)

    
    def draw(self):
        now = pg.time.get_ticks()
        x = PANEL_X
        renderText("NO-FLY LIST", (255, 255, 255), Vector2(x, 158), size=14, bold=True)
        renderText("*NEW  +ALLOW  >SPD", (120, 155, 120), Vector2(x, 174), size=10)
        sorted_rules = sorted(
            self.rules,
            key=lambda r: (
                0 if r.action == "ALLOW" else 1,
                0 if r.zone == "ALL" else 1,
                0 if r.permanent else 1,
                r.country,
                r.purpose,
            ),
        )
        y = 192
        drawn = 0
        for rule in sorted_rules:
            if y + 20 > H - 18:
                break
            if rule.action == "ALLOW":
                color = (80, 235, 120)
            elif rule.zone == "ALL":
                color = (255, 100, 100)
            elif rule.purpose == "ARMY":
                color = (255, 175, 70)
            else:
                color = (210, 235, 255)
            label = rule.format_label()
            if rule.is_new(now):
                if (now // 350) % 2 == 0:
                    label = f"*{label}"
                    color = (255, 255, 140)
            renderText(label, color, Vector2(x, y), size=13)
            y += 20
            drawn += 1
        hidden = len(sorted_rules) - drawn
        if hidden > 0:
            renderText(f"+{hidden} MORE", (160, 160, 160), Vector2(x, H - 18), size=12)

class Score:
    def __init__(self):
        self.reset()

    def reset(self):
        self.score = 0
        self.takedowns = 0
        self.turned_back = 0
        self.cleared_safe = 0
        self.mistakes = 0
    
    def add(self, value: int):
        self.score += abs(value)
        play_sound(sound_score_change)

    def sub(self, value: int):
        self.score -= abs(value)
        play_sound(sound_score_change)

    def get(self) -> int:
        return self.score

class Radar:
    radar_speed_tick: int = 1200
    RADIO_COOLDOWN_MS: int = 3000

    def __init__(self):
        self.draw_priorety = 5
        self.selected_plane: Plane = None
        self.radar_tick: int = 0
        self.last_radio_tick: int = -Radar.RADIO_COOLDOWN_MS
        self.sweep_surface: pg.Surface = pg.Surface((PLAYFIELD_WIDTH, H), pg.SRCALPHA)

    def update(self):
        self.radar_tick += 1000/FPS
        if self.selected_plane is not None and self.selected_plane not in gamehandler.get():
            self.selected_plane.selected = False
            self.selected_plane = None

    def select_plane(self, position: Vector2):
        if (not self.selected_plane is None): 
            self.selected_plane.selected = False
            self.selected_plane = None
        pos = Vector2(position)
        visible_planes = [
            obj for obj in gamehandler.get()
            if type(obj) is Plane
            and obj.spotted
            and (obj.position - window_center).length() <= RADAR_VISION_RADIUS
        ]
        if not visible_planes:
            return
        plane = min(visible_planes, key=lambda p: (p.position - pos).length())
        if (plane.position - pos).length() <= 10:
            self.selected_plane = plane
            plane.selected = True
            play_sound(sound_selection)

    def launch_rocket(self):
        if self.selected_plane is None:
            return
        gamehandler.add(Rocket(self.selected_plane))
        self.selected_plane.selected = False
        self.selected_plane = None

    def destroy_rocket(self, position: Vector2):
        pos = Vector2(position)
        rocket = gamehandler.findClosest(Rocket, pos)
        if (not (rocket is None) and (rocket.position - pos).length() <= 10):
            rocket.explode()

    def radio_cooldown_remaining(self) -> float:
        elapsed = pg.time.get_ticks() - self.last_radio_tick
        return max(0.0, (Radar.RADIO_COOLDOWN_MS - elapsed) / 1000.0)

    def send_message(self):
        if self.selected_plane is None:
            return
        if self.radio_cooldown_remaining() > 0:
            gamehandler.add(FloatingText("RADIO CD", (255, 180, 0), self.selected_plane.position))
            return
        self.last_radio_tick = pg.time.get_ticks()
        self.selected_plane.on_message()

    def draw(self):
        # Polar grid lines and outer ring degree ticks
        for deg in range(0, 360, 45):
            rad = math.radians(deg)
            end = window_center + Vector2(math.cos(rad), math.sin(rad)) * RADAR_RADIUS
            pg.draw.line(screen, (0, 36, 0), window_center, end, 1)
        for deg in range(0, 360, 15):
            rad = math.radians(deg)
            p_in = window_center + Vector2(math.cos(rad), math.sin(rad)) * (RADAR_RADIUS - (6 if deg % 45 == 0 else 3))
            p_out = window_center + Vector2(math.cos(rad), math.sin(rad)) * RADAR_RADIUS
            pg.draw.line(screen, (0, 95, 0), p_in, p_out, 1)

        # Fading phosphor sweep trail
        self.sweep_surface.fill((0, 0, 0, 0))
        cur_ang = self.radar_tick / Radar.radar_speed_tick
        trail_span = 0.50
        slices = 10
        for i in range(slices):
            a0 = cur_ang - trail_span * ((i + 1) / slices)
            a1 = cur_ang - trail_span * (i / slices)
            alpha = int(70 * ((slices - i) / slices) ** 1.7)
            pts = [
                window_center,
                window_center + Vector2(math.cos(a0), math.sin(a0)) * RADAR_VISION_RADIUS,
                window_center + Vector2(math.cos(a1), math.sin(a1)) * RADAR_VISION_RADIUS,
            ]
            pg.draw.polygon(self.sweep_surface, (0, 210, 60, alpha), pts)
        screen.blit(self.sweep_surface, (0, 0))

        pg.draw.circle(screen, (0, 150, 0), window_center, 3)
        if (not self.selected_plane is None):
            p = self.selected_plane
            spd = int(round(p.speed * 100))
            hdg = int((math.degrees(math.atan2(p.direction.x, -p.direction.y))) % 360)
            type_col = (255, 195, 70) if p.purpose == "ARMY" else (210, 235, 255)
            status = p.get_status_label()
            stat_col = (
                (255, 100, 100) if status == "HOSTILE"
                else ((0, 220, 255) if status in ("RTB", "REROUTED")
                      else ((140, 230, 140) if status == "CLEARED" else (180, 180, 180)))
            )
            renderText(f"ID:   {p.country}-{p.number}", (255, 255, 255), Vector2(PANEL_X, 42), size=14, bold=True)
            renderText(f"TYPE: {p.purpose}", type_col, Vector2(PANEL_X, 60), size=13)
            renderText(f"POS:  [{int(p.position.x):3d}, {int(p.position.y):03d}]", (200, 220, 200), Vector2(PANEL_X, 76), size=13)
            renderText(f"SPD:  {spd:2d}  HDG:{hdg:03d}", (255, 185, 70) if spd >= 12 else (200, 220, 200), Vector2(PANEL_X, 92), size=13)
            renderText(f"STAT: {status}", stat_col, Vector2(PANEL_X, 108), size=13)
            if p.confirmed_violator:
                reason = flyRuler.get_violation_reason(p)
                if reason:
                    renderText(f"RULE: !{reason}", (255, 100, 100), Vector2(PANEL_X, 126), size=12)
            norm: Vector2 = safe_normalize(self.selected_plane.position - window_center)
            if norm.length_squared() > 0:
                dist: float = (self.selected_plane.position-window_center).length()+math.sin(pg.time.get_ticks()/100)*10
                pg.draw.lines(screen, (0, 150, 0), True, [window_center, norm*RADAR_RADIUS+window_center+norm.rotate(90)*5, norm*RADAR_RADIUS+window_center-norm.rotate(90)*5])
                pg.draw.line(screen, (0, 150, 0), window_center+norm*dist+norm.rotate(90)*dist*0.02, window_center+norm*dist-norm.rotate(90)*dist*0.02)
        else:
            renderText("NO TARGET SELECTED", (120, 150, 120), Vector2(PANEL_X, 52), size=13)
            renderText("Click blip on radar", (90, 120, 90), Vector2(PANEL_X, 72), size=12)
            renderText("[ ] CIVIL   <> ARMY", (90, 120, 90), Vector2(PANEL_X, 92), size=12)
            if not (mouse_position-window_center).length() == 0:
                norm: Vector2 = (mouse_position-window_center).normalize()
                dist: Vector2 = abs(math.sin(pg.time.get_ticks()/200))*RADAR_RADIUS
                pg.draw.lines(screen, (0, 150, 0), True, [window_center, norm*RADAR_RADIUS+window_center+norm.rotate(90)*5, norm*RADAR_RADIUS+window_center-norm.rotate(90)*5])
                pg.draw.line(screen, (0, 150, 0), window_center+norm*dist+norm.rotate(90)*dist*0.02, window_center+norm*dist-norm.rotate(90)*dist*0.02)
        pg.draw.circle(screen, (0, 150, 0), window_center, RADAR_RADIUS, 4)
        pg.draw.circle(screen, (0, 130, 0), window_center, CENTER_ZONE_RADIUS, 2)
        pg.draw.line(screen, (0, 200, 70), window_center, window_center+Vector2(math.cos(cur_ang), math.sin(cur_ang))*RADAR_VISION_RADIUS, 2)
    


# Game Configuration
window_center: Vector2 = Vector2(PLAYFIELD_WIDTH / 2, H / 2)
radar: Radar = Radar()
gamehandler: GameHandler = GameHandler()
flyRuler: FlyRuler = FlyRuler()
score: Score = Score()
mouse_position: Vector2 = Vector2(0, 0)

last_plane = 0
last_rule_change = 2500
paused: bool = False
paused_time: int = 0
show_help: bool = False
debug_mode: bool = "--debug" in sys.argv

def reset_game(include_baseline: bool = False):
    global last_plane, last_rule_change, paused, paused_time, show_help
    now = pg.time.get_ticks()
    radar.selected_plane = None
    radar.radar_tick = 0
    radar.last_radio_tick = now - Radar.RADIO_COOLDOWN_MS
    gamehandler.gameobjects.clear()
    flyRuler.rules.clear()
    flyRuler.reset_scenarios()
    if include_baseline:
        flyRuler.init_baseline_rules()
    score.reset()
    gamehandler.add(Plane())
    last_plane = now + randint(5000, 15000)
    last_rule_change = now + 2500
    paused = False
    paused_time = 0
    show_help = False

flyRuler.init_baseline_rules()
gamehandler.add(Plane())

def draw_help_overlay():
    box = pg.Rect(PLAYFIELD_WIDTH // 2 - 220, H // 2 - 190, 440, 380)
    pg.draw.rect(screen, (10, 20, 12), box)
    pg.draw.rect(screen, (0, 180, 0), box, 2)
    lines = [
        ("CONTROLS & RULES (H to close)", (0, 255, 120), 15),
        ("LMB: Select spotted plane on radar", (220, 220, 220), 13),
        ("ALT: Radio target (3s cooldown)", (220, 220, 220), 13),
        ("  - Identifies violator (red ring if hostile)", (180, 220, 180), 12),
        ("  - Warns CNR target before center (+30 RTB)", (180, 220, 180), 12),
        ("SPACE: Launch predictive intercept missile", (220, 220, 220), 13),
        ("RMB: Detonate missile near cursor", (220, 220, 220), 13),
        ("ESC: Pause   |   M: Mute   |   F5: Restart", (220, 220, 220), 13),
        ("", (220, 220, 220), 8),
        ("NO-FLY LIST: [+]COUNTRY.TYPE.ZONE[>SPD]", (0, 255, 120), 14),
        ("  Square = CIVIL   |   Triangle = ARMY", (200, 220, 200), 12),
        ("  +ALLOW = corridor  |  >12 = min speed", (80, 235, 120), 12),
        ("  *.ARMY.CNR is always active by doctrine", (255, 185, 70), 12),
        ("", (220, 220, 220), 8),
        ("Red ring appears only after radio check", (255, 120, 120), 13),
        ("Wrong shootdown: -25 CIVIL / -60 ARMY", (255, 120, 120), 13),
        ("Missed violator: -25   |   Legal exit: +10", (200, 200, 200), 13),
    ]
    y = box.y + 12
    for text, color, size in lines:
        if text:
            renderText(text, color, Vector2(box.x + 14, y), size=size)
        y += 21 if size >= 13 else (18 if size >= 12 else 8)

def draw_briefing_overlay():
    box = pg.Rect(PLAYFIELD_WIDTH // 2 - 210, H // 2 - 140, 420, 280)
    pg.draw.rect(screen, (8, 18, 10), box)
    pg.draw.rect(screen, (0, 200, 80), box, 2)
    lines = [
        ("ANTI-AIR CONTROL SIMULATOR", (0, 255, 120), 16, True),
        ("MISSION BRIEFING", (180, 220, 180), 12, False),
        ("", (0, 0, 0), 8, False),
        ("1. Watch the radar & NO-FLY LIST on right.", (220, 235, 220), 13, False),
        ("2. Select a plane (LMB) and hail via", (220, 235, 220), 13, False),
        ("   radio (ALT) to confirm or warn (CNR).", (220, 235, 220), 13, False),
        ("3. Fire interceptor (SPACE) at red-ring", (220, 235, 220), 13, False),
        ("   hostiles. Use RMB to detonate early.", (220, 235, 220), 13, False),
        ("4. ARMY jets may drop chaff or fire back!", (255, 185, 70), 13, False),
        ("", (0, 0, 0), 10, False),
        ("[ Press any key or click to start ]", (0, 255, 140), 13, True),
    ]
    y = box.y + 16
    for text, color, size, is_bold in lines:
        if text:
            renderText(text, color, Vector2(box.x + 18, y), size=size, bold=is_bold)
        y += 22 if size >= 13 else 12

def draw_pause_overlay():
    pause_box = pg.Rect(PLAYFIELD_WIDTH // 2 - 125, H // 2 - 75, 250, 150)
    pg.draw.rect(screen, (10, 20, 12), pause_box)
    pg.draw.rect(screen, (0, 180, 0), pause_box, 2)
    renderText("PAUSED", (255, 255, 255), Vector2(pause_box.x + 95, pause_box.y + 12), size=16, bold=True)
    renderText(f"Takedowns: {score.takedowns}", (0, 255, 120), Vector2(pause_box.x + 20, pause_box.y + 42), size=14)
    renderText(f"Turned back (RTB): {score.turned_back}", (0, 220, 255), Vector2(pause_box.x + 20, pause_box.y + 62), size=14)
    renderText(f"Cleared safe: {score.cleared_safe}", (200, 200, 200), Vector2(pause_box.x + 20, pause_box.y + 82), size=14)
    renderText(f"Mistakes: {score.mistakes}", (255, 90, 90), Vector2(pause_box.x + 20, pause_box.y + 102), size=14)
    renderText("[ESC] Resume  [F5] Restart", (180, 255, 180), Vector2(pause_box.x + 20, pause_box.y + 126), size=13)
# Game Cycle
def main():
    global last_plane, last_rule_change, paused, paused_time, show_help, audio_muted, mouse_position
    play = True
    briefing_active = True
    while play:
        while briefing_active:
            for event in pg.event.get():
                if event.type == pg.QUIT:
                    briefing_active = False
                    play = False
                elif event.type in (pg.KEYDOWN, pg.MOUSEBUTTONDOWN):
                    briefing_active = False
                    now = pg.time.get_ticks()
                    last_plane = now + randint(3000, 8000)
                    last_rule_change = now + 2500
                    radar.last_radio_tick = now - Radar.RADIO_COOLDOWN_MS

            screen.fill((0, 0, 0))
            pg.draw.rect(screen, (6, 12, 8), (PLAYFIELD_WIDTH, 0, PANEL_WIDTH, H))
            pg.draw.line(screen, (0, 150, 0), (PLAYFIELD_WIDTH, 0), (PLAYFIELD_WIDTH, H), 3)
            pg.draw.line(screen, (0, 150, 0), (PLAYFIELD_WIDTH, 34), (W, 34), 3)
            pg.draw.line(screen, (0, 150, 0), (PLAYFIELD_WIDTH, 152), (W, 152), 3)
            renderText("SCORE: 0", (255, 255, 255), Vector2(PANEL_X, 8), size=16, bold=True)
            radar.draw()
            flyRuler.draw()
            draw_briefing_overlay()
            clock.tick(FPS)
            pg.display.flip()

        if not play:
            break
        # Pause
        while paused:
            for event in pg.event.get():
                if event.type == pg.QUIT:
                    paused = False
                    play = False
                if event.type == pg.KEYDOWN:
                    if (event.key == pg.K_ESCAPE):
                        pause_duration = pg.time.get_ticks() - paused_time
                        last_plane += pause_duration
                        last_rule_change += pause_duration
                        radar.last_radio_tick += pause_duration
                        for r in flyRuler.rules:
                            if not r.permanent:
                                r.created_at += pause_duration
                        for obj in gamehandler.get():
                            obj.on_unpause(pause_duration)
                        paused = False
                    elif (event.key == pg.K_m):
                        audio_muted = not audio_muted
                    elif (event.key == pg.K_F5):
                        reset_game(include_baseline=True)

            draw_pause_overlay()
            clock.tick(FPS)
            pg.display.flip()

        if not play:
            break
    
        screen.fill((0, 0, 0))
        # Update
        mouse_position = Vector2(pg.mouse.get_pos())

        radar.update()
        # Plane Spawn
        if (last_plane <= pg.time.get_ticks()):
            last_plane = pg.time.get_ticks() + randint(5000, 15000)
            plane = Plane()
            gamehandler.add(plane)
            flyRuler.check_plane(plane)

        # Rule Assign
        if (last_rule_change <= pg.time.get_ticks()):
            last_rule_change = pg.time.get_ticks() + randint(30000, 60000)
            flyRuler.advance_scenario()
            play_sound(sound_rule_changed)

        gamehandler.update()

        for event in pg.event.get():
            if event.type == pg.QUIT:
                play = False
            if event.type == pg.MOUSEBUTTONDOWN:
                if (event.button == 1):
                    radar.select_plane(event.pos)
                if (event.button == 3):
                    radar.destroy_rocket(event.pos)
            if event.type == pg.KEYDOWN:
                if (not radar.selected_plane is None):
                    if (event.key == pg.K_SPACE):
                        radar.launch_rocket()
                    if (event.key == pg.K_LALT or event.key == pg.K_RALT):
                        radar.send_message()
                if (event.key == pg.K_ESCAPE):
                    paused = True
                    paused_time = pg.time.get_ticks()
                if (event.key == pg.K_m):
                    audio_muted = not audio_muted
                if (event.key == pg.K_h):
                    show_help = not show_help
                if (event.key == pg.K_F5):
                    reset_game(include_baseline=True)
                if debug_mode or (event.mod & pg.KMOD_SHIFT):
                    if (event.key == pg.K_r):
                        flyRuler.rule_add_random()
                    elif (event.key == pg.K_d):
                        flyRuler.rule_remove_random()
                    if (event.key == pg.K_s):
                        plane = Plane()
                        gamehandler.add(plane)
                        flyRuler.check_plane(plane)

        # Draw
        pg.draw.rect(screen, (6, 12, 8), (PLAYFIELD_WIDTH, 0, PANEL_WIDTH, H))
        pg.draw.line(screen, (0, 150, 0), (PLAYFIELD_WIDTH, 0), (PLAYFIELD_WIDTH, H), 3)
        score_val = score.get()
        score_str = f"SCORE: {score_val:+d}" if score_val != 0 else "SCORE: 0"
        renderText(score_str, (255, 255, 255), Vector2(PANEL_X, 8), size=16, bold=True)
        pg.draw.line(screen, (0, 150, 0), (PLAYFIELD_WIDTH, 34), (W, 34), 3)
        pg.draw.line(screen, (0, 150, 0), (PLAYFIELD_WIDTH, 152), (W, 152), 3)

        radar.draw()
        flyRuler.draw()
        screen.set_clip(pg.Rect(0, 0, PLAYFIELD_WIDTH - 2, H))
        gamehandler.draw()
        screen.set_clip(None)

        cd = radar.radio_cooldown_remaining()
        ratio = 1.0 - min(1.0, cd / (Radar.RADIO_COOLDOWN_MS / 1000.0))
        bar_col = (0, 210, 80) if cd <= 0 else (255, 180, 0)
        renderText("RADIO", bar_col, Vector2(10, H - 38), size=12)
        bar_rect = pg.Rect(52, H - 35, 84, 8)
        pg.draw.rect(screen, (20, 35, 20), bar_rect)
        if ratio > 0:
            pg.draw.rect(screen, bar_col, pg.Rect(bar_rect.x, bar_rect.y, int(bar_rect.width * ratio), bar_rect.height))
        pg.draw.rect(screen, (0, 130, 0), bar_rect, 1)

        renderText("[LMB]Sel [ALT]Radio [SPC]Fire [RMB]Det [H]Help [M]Mute [ESC]Pause", (0, 150, 0), Vector2(10, H - 18), size=11)
        if audio_muted:
            renderText("[MUTED]", (255, 90, 90), Vector2(10, 10), size=13, bold=True)
        if show_help:
            draw_help_overlay()

        clock.tick(FPS)
        pg.display.flip()

    pg.quit()

if __name__ == "__main__":
    main()