import math
import random
import sys
from dataclasses import dataclass

import pygame


SCREEN_WIDTH = 1280
SCREEN_HEIGHT = 720
FPS = 60

BALL_RADIUS = 0.62
GRAVITY = -52.0
START_SPEED = 34.0
MAX_SPEED = 92.0
SPEED_GROWTH = 1.55
LATERAL_ACCEL = 62.0
LATERAL_DAMPING = 5.5

SKY_TOP = (20, 22, 40)
SKY_BOTTOM = (4, 4, 8)
TRACK_A = (66, 66, 74)
TRACK_B = (52, 52, 60)
EDGE_GLOW = (92, 255, 225)
OBSTACLE_COLOR = (230, 46, 54)
UI_WHITE = (240, 240, 245)


@dataclass
class Segment:
    z0: float
    z1: float
    x0: float
    x1: float
    y0: float
    y1: float
    w0: float
    w1: float
    stripe: int


@dataclass
class Obstacle:
    x: float
    y: float
    z: float
    size: float


def clamp(value: float, lo: float, hi: float) -> float:
    return lo if value < lo else hi if value > hi else value


def lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def blend(c1: tuple[int, int, int], c2: tuple[int, int, int], t: float) -> tuple[int, int, int]:
    t = clamp(t, 0.0, 1.0)
    return (
        int(c1[0] + (c2[0] - c1[0]) * t),
        int(c1[1] + (c2[1] - c1[1]) * t),
        int(c1[2] + (c2[2] - c1[2]) * t),
    )


class Terrain:
    def __init__(self, seed: int | None = None) -> None:
        self.rng = random.Random(seed)
        self.segments: list[Segment] = []
        self.obstacles: list[Obstacle] = []
        self.query_index = 0
        self.reset()

    def reset(self) -> None:
        self.segments.clear()
        self.obstacles.clear()
        self.query_index = 0

        z = 0.0
        x = 0.0
        y = 7.0
        w = 6.2
        for i in range(180):
            self._append_segment(z, x, y, w, i < 8)
            prev = self.segments[-1]
            z, x, y, w = prev.z1, prev.x1, prev.y1, prev.w1

    def _append_segment(self, z0: float, x0: float, y0: float, w0: float, intro: bool) -> None:
        length = self.rng.uniform(9.0, 17.0)
        x_range = 0.2 if intro else 1.5
        drop_lo = 0.25 if intro else 0.9
        drop_hi = 0.6 if intro else 2.3

        z1 = z0 + length
        x1 = x0 + self.rng.uniform(-x_range, x_range)
        y1 = y0 - self.rng.uniform(drop_lo, drop_hi)
        w1 = clamp(w0 + self.rng.uniform(-0.45, 0.45), 4.8, 7.0)
        stripe = 1 - self.segments[-1].stripe if self.segments else 0

        seg = Segment(z0, z1, x0, x1, y0, y1, w0, w1, stripe)
        self.segments.append(seg)

        if intro:
            return

        if self.rng.random() < 0.34:
            t = self.rng.uniform(0.35, 0.82)
            center_x = lerp(seg.x0, seg.x1, t)
            width = lerp(seg.w0, seg.w1, t)
            size = self.rng.uniform(1.0, 1.7)
            x = center_x + self.rng.uniform(-0.55, 0.55) * max(1.8, width - 1.25)
            y = lerp(seg.y0, seg.y1, t) + size * 0.5
            z = lerp(seg.z0, seg.z1, t)

            if self.obstacles and abs(self.obstacles[-1].z - z) < 6.0:
                return
            self.obstacles.append(Obstacle(x, y, z, size))

    def ensure_ahead(self, z: float, ahead: float = 300.0) -> None:
        while self.segments[-1].z1 < z + ahead:
            prev = self.segments[-1]
            self._append_segment(prev.z1, prev.x1, prev.y1, prev.w1, False)

    def prune_behind(self, z: float, keep_back: float = 65.0) -> None:
        cutoff = z - keep_back
        trim = 0
        while trim + 1 < len(self.segments) and self.segments[trim + 1].z1 < cutoff:
            trim += 1
        if trim:
            self.segments = self.segments[trim:]
            self.query_index = max(0, self.query_index - trim)
        self.obstacles = [o for o in self.obstacles if o.z > cutoff - 8.0]

    def sample(self, z: float) -> tuple[float, float, float]:
        if z > self.segments[-1].z1:
            self.ensure_ahead(z, 40.0)

        i = self.query_index
        while i < len(self.segments) - 1 and z > self.segments[i].z1:
            i += 1
        while i > 0 and z < self.segments[i].z0:
            i -= 1
        self.query_index = i

        seg = self.segments[i]
        span = max(seg.z1 - seg.z0, 0.0001)
        t = clamp((z - seg.z0) / span, 0.0, 1.0)
        x = lerp(seg.x0, seg.x1, t)
        y = lerp(seg.y0, seg.y1, t)
        w = lerp(seg.w0, seg.w1, t)
        return x, y, w

    def visible_segments(self, z_min: float, z_max: float) -> list[Segment]:
        return [s for s in self.segments if s.z1 >= z_min and s.z0 <= z_max]

    def near_obstacles(self, z_min: float, z_max: float) -> list[Obstacle]:
        return [o for o in self.obstacles if z_min <= o.z <= z_max]


class Game:
    def __init__(self) -> None:
        pygame.init()
        pygame.display.set_caption("Slope (Pygame Port)")
        self.screen = pygame.display.set_mode((SCREEN_WIDTH, SCREEN_HEIGHT))
        self.clock = pygame.time.Clock()
        self.background = self._build_background()

        self.font_small = pygame.font.SysFont("consolas", 24)
        self.font_mid = pygame.font.SysFont("bahnschrift", 42, bold=True)
        self.font_big = pygame.font.SysFont("bahnschrift", 74, bold=True)

        self.focal = SCREEN_WIDTH * 0.90
        self.terrain = Terrain()

        self.state = "menu"
        self.high_score = 0
        self.reset_run()

    def _build_background(self) -> pygame.Surface:
        surf = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT))
        for y in range(SCREEN_HEIGHT):
            t = y / max(1, SCREEN_HEIGHT - 1)
            color = blend(SKY_TOP, SKY_BOTTOM, t)
            pygame.draw.line(surf, color, (0, y), (SCREEN_WIDTH, y))

        center = (SCREEN_WIDTH * 0.75, SCREEN_HEIGHT * 0.08)
        radius = int(min(SCREEN_WIDTH, SCREEN_HEIGHT) * 0.18)
        for i in range(radius, 0, -1):
            a = i / max(1, radius)
            color = blend((62, 130, 255), SKY_TOP, a)
            pygame.draw.circle(surf, color, (int(center[0]), int(center[1])), i)
        return surf

    def reset_run(self) -> None:
        self.terrain.reset()
        self.ball_x = 0.0
        self.ball_z = 15.0

        _, gy, _ = self.terrain.sample(self.ball_z)
        self.ball_y = gy + BALL_RADIUS

        self.vx = 0.0
        self.vy = 0.0
        self.speed = START_SPEED
        self.falling = False
        self.dead_timer = 0.0
        self.score = 0

    def start(self) -> None:
        self.reset_run()
        self.state = "playing"

    def crash(self) -> None:
        if self.state != "playing":
            return
        self.state = "game_over"
        self.dead_timer = 0.0
        self.high_score = max(self.high_score, self.score)

    def camera(self) -> tuple[float, float, float]:
        if self.falling:
            cam_y = self.ball_y + 6.7
        else:
            _, gy, _ = self.terrain.sample(self.ball_z + 4.0)
            cam_y = gy + 7.6
        cam_x = self.ball_x * 0.32
        cam_z = self.ball_z - 16.5
        return cam_x, cam_y, cam_z

    def project(self, point: tuple[float, float, float], cam: tuple[float, float, float]) -> tuple[float, float, float] | None:
        x, y, z = point
        cx, cy, cz = cam
        dz = z - cz
        if dz <= 0.25:
            return None
        sx = SCREEN_WIDTH * 0.5 + (x - cx) * self.focal / dz
        sy = SCREEN_HEIGHT * 0.63 - (y - cy) * self.focal / dz
        return sx, sy, dz

    def _draw_track(self, surf: pygame.Surface, cam: tuple[float, float, float]) -> None:
        z_near = self.ball_z - 14.0
        z_far = self.ball_z + 260.0
        segments = self.terrain.visible_segments(z_near, z_far)

        for seg in reversed(segments):
            p0 = self.project((seg.x0 - seg.w0, seg.y0, seg.z0), cam)
            p1 = self.project((seg.x0 + seg.w0, seg.y0, seg.z0), cam)
            p2 = self.project((seg.x1 + seg.w1, seg.y1, seg.z1), cam)
            p3 = self.project((seg.x1 - seg.w1, seg.y1, seg.z1), cam)
            if not (p0 and p1 and p2 and p3):
                continue

            avg_dz = (p0[2] + p1[2] + p2[2] + p3[2]) * 0.25
            fog = clamp((avg_dz - 24.0) / 250.0, 0.0, 1.0)
            base = TRACK_A if seg.stripe == 0 else TRACK_B
            color = blend(base, SKY_TOP, fog * 0.68)
            edge_color = blend(EDGE_GLOW, SKY_TOP, fog * 0.7)

            pts = [(p0[0], p0[1]), (p1[0], p1[1]), (p2[0], p2[1]), (p3[0], p3[1])]
            pygame.draw.polygon(surf, color, pts)

            pygame.draw.line(surf, edge_color, (p0[0], p0[1]), (p3[0], p3[1]), 1)
            pygame.draw.line(surf, edge_color, (p1[0], p1[1]), (p2[0], p2[1]), 1)

            lane_fracs = (0.25, 0.5, 0.75)
            lane_color = blend((112, 208, 188), SKY_TOP, fog * 0.76)
            for frac in lane_fracs:
                x0 = lerp(seg.x0 - seg.w0, seg.x0 + seg.w0, frac)
                x1 = lerp(seg.x1 - seg.w1, seg.x1 + seg.w1, frac)
                lp0 = self.project((x0, seg.y0 + 0.01, seg.z0), cam)
                lp1 = self.project((x1, seg.y1 + 0.01, seg.z1), cam)
                if lp0 and lp1:
                    pygame.draw.line(surf, lane_color, (lp0[0], lp0[1]), (lp1[0], lp1[1]), 1)

    def _box_faces(self, obs: Obstacle) -> list[tuple[list[tuple[float, float, float]], float, tuple[int, int, int]]]:
        h = obs.size * 0.5
        x0, x1 = obs.x - h, obs.x + h
        y0, y1 = obs.y - h, obs.y + h
        z0, z1 = obs.z - h, obs.z + h

        faces = [
            ([(x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)], 1.0),
            ([(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0)], 0.55),
            ([(x0, y0, z0), (x0, y0, z1), (x0, y1, z1), (x0, y1, z0)], 0.72),
            ([(x1, y0, z0), (x1, y0, z1), (x1, y1, z1), (x1, y1, z0)], 0.82),
            ([(x0, y1, z0), (x1, y1, z0), (x1, y1, z1), (x0, y1, z1)], 0.9),
            ([(x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1)], 0.45),
        ]
        out = []
        for verts, shade in faces:
            color = (
                int(OBSTACLE_COLOR[0] * shade),
                int(OBSTACLE_COLOR[1] * shade),
                int(OBSTACLE_COLOR[2] * shade),
            )
            out.append((verts, shade, color))
        return out

    def _draw_obstacles(self, surf: pygame.Surface, cam: tuple[float, float, float]) -> None:
        candidates = self.terrain.near_obstacles(self.ball_z - 10.0, self.ball_z + 220.0)
        draw_faces: list[tuple[float, list[tuple[float, float]], tuple[int, int, int]]] = []

        for obs in candidates:
            for verts, _shade, base_color in self._box_faces(obs):
                projected = []
                depths = []
                for v in verts:
                    p = self.project(v, cam)
                    if not p:
                        projected = []
                        break
                    projected.append((p[0], p[1]))
                    depths.append(p[2])
                if not projected:
                    continue
                depth = sum(depths) / len(depths)
                fog = clamp((depth - 24.0) / 250.0, 0.0, 1.0)
                color = blend(base_color, SKY_TOP, fog * 0.64)
                draw_faces.append((depth, projected, color))

        draw_faces.sort(key=lambda item: item[0], reverse=True)
        for _, points, color in draw_faces:
            pygame.draw.polygon(surf, color, points)

    def _draw_ball(self, surf: pygame.Surface, cam: tuple[float, float, float]) -> None:
        p = self.project((self.ball_x, self.ball_y, self.ball_z), cam)
        if not p:
            return
        sx, sy, dz = p
        r = max(3, int(self.focal * BALL_RADIUS / dz))

        _, gy, _ = self.terrain.sample(self.ball_z)
        shadow = self.project((self.ball_x, gy + 0.04, self.ball_z), cam)
        if shadow:
            shx, shy, _ = shadow
            sr = max(2, int(r * 1.1))
            pygame.draw.ellipse(surf, (8, 8, 10), (int(shx - sr), int(shy - sr * 0.38), sr * 2, int(sr * 0.76)))

        pygame.draw.circle(surf, (214, 214, 220), (int(sx), int(sy)), r)
        pygame.draw.circle(surf, (170, 170, 180), (int(sx - r * 0.23), int(sy - r * 0.23)), int(r * 0.64))
        pygame.draw.circle(surf, (255, 255, 255), (int(sx - r * 0.45), int(sy - r * 0.45)), max(1, int(r * 0.17)))

    def _draw_ui(self, surf: pygame.Surface) -> None:
        score_text = self.font_mid.render(f"{self.score}", True, UI_WHITE)
        surf.blit(score_text, (24, 18))

        high_text = self.font_small.render(f"HIGH {self.high_score}", True, (196, 200, 214))
        surf.blit(high_text, (28, 64))

        speed_text = self.font_small.render(f"SPEED {int(self.speed)}", True, (196, 200, 214))
        surf.blit(speed_text, (28, 94))

        if self.state == "menu":
            t1 = self.font_big.render("SLOPE", True, UI_WHITE)
            t2 = self.font_small.render("Press Space to Start", True, UI_WHITE)
            t3 = self.font_small.render("Move: A/D or Left/Right", True, (178, 188, 210))
            surf.blit(t1, (SCREEN_WIDTH // 2 - t1.get_width() // 2, SCREEN_HEIGHT // 2 - 110))
            surf.blit(t2, (SCREEN_WIDTH // 2 - t2.get_width() // 2, SCREEN_HEIGHT // 2 + 2))
            surf.blit(t3, (SCREEN_WIDTH // 2 - t3.get_width() // 2, SCREEN_HEIGHT // 2 + 36))

        if self.state == "game_over":
            t1 = self.font_big.render("GAME OVER", True, UI_WHITE)
            t2 = self.font_small.render("Press Space to Restart", True, UI_WHITE)
            surf.blit(t1, (SCREEN_WIDTH // 2 - t1.get_width() // 2, SCREEN_HEIGHT // 2 - 100))
            surf.blit(t2, (SCREEN_WIDTH // 2 - t2.get_width() // 2, SCREEN_HEIGHT // 2 + 16))

    def _check_collisions(self) -> None:
        z_min = self.ball_z - 1.2
        z_max = self.ball_z + 1.8
        for obs in self.terrain.near_obstacles(z_min, z_max):
            h = obs.size * 0.5
            cx = clamp(self.ball_x, obs.x - h, obs.x + h)
            cy = clamp(self.ball_y, obs.y - h, obs.y + h)
            cz = clamp(self.ball_z, obs.z - h, obs.z + h)
            dx = self.ball_x - cx
            dy = self.ball_y - cy
            dz = self.ball_z - cz
            if dx * dx + dy * dy + dz * dz < BALL_RADIUS * BALL_RADIUS:
                self.crash()
                return

    def update(self, dt: float) -> None:
        keys = pygame.key.get_pressed()
        if self.state == "playing":
            move = 0.0
            if keys[pygame.K_LEFT] or keys[pygame.K_a]:
                move -= 1.0
            if keys[pygame.K_RIGHT] or keys[pygame.K_d]:
                move += 1.0

            self.vx += move * LATERAL_ACCEL * dt
            self.vx *= math.exp(-LATERAL_DAMPING * dt)
            self.ball_x += self.vx * dt

            self.speed = min(MAX_SPEED, self.speed + SPEED_GROWTH * dt)
            self.ball_z += self.speed * dt
            self.terrain.ensure_ahead(self.ball_z)

            track_x, track_y, track_w = self.terrain.sample(self.ball_z)
            if not self.falling and abs(self.ball_x - track_x) > track_w - BALL_RADIUS * 0.72:
                self.falling = True

            self.vy += GRAVITY * dt
            self.ball_y += self.vy * dt
            if not self.falling:
                ground = track_y + BALL_RADIUS
                if self.ball_y <= ground:
                    impact = abs(self.vy)
                    self.ball_y = ground
                    self.vy = impact * 0.34 if impact > 2.5 else 0.0

            if self.falling and self.ball_y < track_y - 32.0:
                self.crash()
                return

            self._check_collisions()
            self.score = max(self.score, int((self.ball_z - 15.0) * 9.5))
            self.terrain.prune_behind(self.ball_z)

        elif self.state == "game_over":
            self.dead_timer += dt
            self.vy += GRAVITY * dt
            self.ball_y += self.vy * dt

    def draw(self) -> None:
        self.screen.blit(self.background, (0, 0))
        cam = self.camera()
        self._draw_track(self.screen, cam)
        self._draw_obstacles(self.screen, cam)
        self._draw_ball(self.screen, cam)
        self._draw_ui(self.screen)
        pygame.display.flip()

    def run(self) -> None:
        while True:
            dt = self.clock.tick(FPS) / 1000.0
            dt = min(dt, 1.0 / 30.0)

            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    pygame.quit()
                    sys.exit(0)
                if event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_ESCAPE:
                        pygame.quit()
                        sys.exit(0)
                    if event.key == pygame.K_SPACE:
                        if self.state == "menu":
                            self.start()
                        elif self.state == "game_over":
                            self.start()

            self.update(dt)
            self.draw()


def main() -> None:
    Game().run()


if __name__ == "__main__":
    main()
