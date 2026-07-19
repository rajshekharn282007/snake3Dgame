import sys
import math
import random
import pygame
 
# numpy is optional -- only needed for runtime sound synthesis.
try:
    import numpy as np
    NUMPY_AVAILABLE = True
except ImportError:
    NUMPY_AVAILABLE = False
 
 
# ---------------------------------------------------------------------------
#  GLOBAL CONSTANTS
# ---------------------------------------------------------------------------
SCREEN_W, SCREEN_H = 1100, 750
FPS = 60
CUBE_HEIGHT = 20        # base pseudo-3D extrusion height, in pixels
FONT_NAME = None          # None = pygame default font
 
# Difficulty presets: grid dimensions, base speed (seconds per grid-step,
# smaller = faster), number of wall obstacles, and whether food expires.
DIFFICULTIES = {
    "EASY":    {"grid": 45, "base_speed": 0.160, "walls": 0,  "timed_food": False},
    "MEDIUM":  {"grid": 45, "base_speed": 0.115, "walls": 0,  "timed_food": False},
    "HARD":    {"grid": 45, "base_speed": 0.090, "walls": 8,  "timed_food": False},
    "EXTREME": {"grid": 45, "base_speed": 0.070, "walls": 12, "timed_food": True},
}
 
 
# ---------------------------------------------------------------------------
#  THEME MANAGER  --  swaps color palettes for Light / Dark modes
# ---------------------------------------------------------------------------
class ThemeManager:
    """Holds two full color palettes and lets the game swap between them
    instantly (menu toggle button, or the 'T' hotkey in-game)."""
 
    THEMES = {
        "DARK": {
            "bg_top":       (10, 12, 25),
            "bg_bottom":    (26, 20, 46),
            "tile_a":       (42, 47, 74),
            "tile_b":       (33, 37, 60),
            "grid_line":    (62, 68, 98),
            "snake_head":   (90, 235, 165),
            "snake_body":   (50, 190, 130),
            "snake_side":   (28, 125, 88),
            "food_normal":  (240, 90, 90),
            "food_bonus":   (250, 200, 60),
            "wall":         (120, 120, 140),
            "wall_side":    (75, 75, 95),
            "text":         (235, 235, 245),
            "panel":        (24, 26, 42),
            "panel_border": (95, 105, 155),
            "shadow":       (0, 0, 0),
        },
        "LIGHT": {
            "bg_top":       (205, 228, 245),
            "bg_bottom":    (236, 246, 250),
            "tile_a":       (226, 226, 236),
            "tile_b":       (204, 205, 220),
            "grid_line":    (168, 174, 190),
            "snake_head":   (25, 140, 90),
            "snake_body":   (38, 168, 110),
            "snake_side":   (18, 108, 70),
            "food_normal":  (205, 50, 50),
            "food_bonus":   (222, 150, 20),
            "wall":         (95, 95, 105),
            "wall_side":    (60, 60, 72),
            "text":         (28, 30, 40),
            "panel":        (250, 250, 255),
            "panel_border": (120, 130, 165),
            "shadow":       (120, 120, 130),
        },
    }
 
    def __init__(self):
        self.current = "DARK"
 
    def toggle(self):
        self.current = "LIGHT" if self.current == "DARK" else "DARK"
 
    def c(self, key):
        return self.THEMES[self.current][key]
 
 
# ---------------------------------------------------------------------------
#  SOUND MANAGER  --  synthesizes beeps/tones on the fly, no .wav files
# ---------------------------------------------------------------------------
class SoundManager:
    """Generates all sound effects procedurally using simple sine/square
    wave synthesis (needs numpy). If numpy or the audio device is not
    available, the game simply plays silently instead of crashing."""
 
    def __init__(self):
        self.enabled = False
        self.sounds = {}
        try:
            pygame.mixer.init(frequency=44100, size=-16, channels=2, buffer=512)
            self.enabled = True
        except pygame.error:
            self.enabled = False
 
        if self.enabled and NUMPY_AVAILABLE:
            self._build_sounds()
        else:
            self.enabled = False  # silent fallback -- game still fully playable
 
    def _tone(self, freq, duration, volume=0.4, wave="sine", sweep_to=None):
        sr = 44100
        n = max(1, int(sr * duration))
        t = np.linspace(0, duration, n, False)
        if sweep_to is not None:
            freqs = np.linspace(freq, sweep_to, n)
            phase = 2 * np.pi * np.cumsum(freqs) / sr
        else:
            phase = 2 * np.pi * freq * t
        if wave == "square":
            samp = np.sign(np.sin(phase))
        else:
            samp = np.sin(phase)
        fade = np.linspace(1, 0, n) ** 2  # avoid clicky cutoff
        samp = samp * fade
        audio = (samp * volume * 32767).astype(np.int16)
        stereo = np.column_stack([audio, audio])
        return pygame.sndarray.make_sound(np.ascontiguousarray(stereo))
 
    def _build_sounds(self):
        self.sounds["eat"] = self._tone(660, 0.09, 0.35, "sine")
        self.sounds["bonus"] = self._tone(880, 0.16, 0.40, "sine", sweep_to=1300)
        self.sounds["life_lost"] = self._tone(260, 0.35, 0.40, "square", sweep_to=100)
        self.sounds["game_over"] = self._tone(190, 0.65, 0.40, "square", sweep_to=55)
        self.sounds["click"] = self._tone(520, 0.05, 0.25, "sine")
 
    def play(self, name):
        if self.enabled and name in self.sounds:
            self.sounds[name].play()
 
 
# ---------------------------------------------------------------------------
#  PARTICLE  --  small burst effects when food is eaten
# ---------------------------------------------------------------------------
class Particle:
    def __init__(self, x, y, color):
        self.x, self.y = x, y
        angle = random.uniform(0, math.tau)
        speed = random.uniform(50, 150)
        self.vx = math.cos(angle) * speed
        self.vy = math.sin(angle) * speed - 70
        self.life = random.uniform(0.35, 0.75)
        self.age = 0.0
        self.color = color
        self.size = random.uniform(2, 4.5)
 
    def update(self, dt):
        self.age += dt
        self.x += self.vx * dt
        self.y += self.vy * dt
        self.vy += 260 * dt  # gravity pulls sparks back down
        return self.age < self.life
 
    def draw(self, surf):
        t = max(0.0, 1 - self.age / self.life)
        alpha = int(255 * t)
        radius = max(1, int(self.size * t) + 1)
        d = radius * 2 + 2
        spot = pygame.Surface((d, d), pygame.SRCALPHA)
        pygame.draw.circle(spot, (*self.color, alpha), (d // 2, d // 2), radius)
        surf.blit(spot, (self.x - d / 2, self.y - d / 2))
 
 
# ---------------------------------------------------------------------------
#  SNAKE  --  grid logic + smooth interpolation for fluid rendering
# ---------------------------------------------------------------------------
class Snake:
    def __init__(self, grid_size):
        self.grid_size = grid_size
        self.reset()
 
    def reset(self):
        c = self.grid_size // 2
        # Head first, body trailing behind along -x since we start moving +x
        self.segments = [(c, c), (c - 1, c), (c - 2, c)]
        self.prev_segments = list(self.segments)
        self.direction = (1, 0)
        self.pending_direction = (1, 0)
        self.grow_pending = 0
        self.move_timer = 0.0
 
    def set_direction(self, d):
        # Disallow reversing directly into the neck -- instant death otherwise
        if d[0] == -self.direction[0] and d[1] == -self.direction[1]:
            return
        self.pending_direction = d
 
    def step(self):
        """Advance one full grid cell. Called on a fixed timer, independent
        of frame-rate, so speed is consistent regardless of FPS."""
        self.prev_segments = list(self.segments)
        self.direction = self.pending_direction
        hx, hy = self.segments[0]
        dx, dy = self.direction
        new_head = (hx + dx, hy + dy)
        new_segments = [new_head] + self.segments
        if self.grow_pending > 0:
            self.grow_pending -= 1
        else:
            new_segments.pop()  # tail moves forward normally
        self.segments = new_segments
        return new_head
 
    def grow(self, amount=1):
        self.grow_pending += amount
 
    def collides_with_self(self):
        head = self.segments[0]
        return head in self.segments[1:]
 
    def get_interpolated(self, t):
        """Blend between the previous and current grid positions so the
        snake glides smoothly between cells instead of snapping."""
        result = []
        n_prev = len(self.prev_segments)
        for i, (cx, cy) in enumerate(self.segments):
            if i < n_prev:
                px, py = self.prev_segments[i]
                fx = px + (cx - px) * t
                fy = py + (cy - py) * t
            else:
                fx, fy = cx, cy  # brand-new tail segment from growth
            result.append((fx, fy))
        return result
 
 
# ---------------------------------------------------------------------------
#  FOOD
# ---------------------------------------------------------------------------
class Food:
    def __init__(self, ftype, pos, ttl=None):
        self.type = ftype          # "normal" or "bonus"
        self.pos = pos
        self.age = 0.0
        self.ttl = ttl              # seconds until it vanishes (Extreme mode)
        self.bob_phase = random.uniform(0, math.tau)
 
 
# ---------------------------------------------------------------------------
#  GAME  --  the state machine: MENU / DIFFICULTY / GAME / PAUSE / GAMEOVER
# ---------------------------------------------------------------------------
class Game:
    def __init__(self):
        pygame.init()
        self.screen = pygame.display.set_mode((SCREEN_W, SCREEN_H))
        pygame.display.set_caption("Iso Snake 3D")
        self.clock = pygame.time.Clock()
 
        self.theme = ThemeManager()
        self.sound = SoundManager()
 
        self.font_big = pygame.font.SysFont(FONT_NAME, 60, bold=True)
        self.font_med = pygame.font.SysFont(FONT_NAME, 32, bold=True)
        self.font_small = pygame.font.SysFont(FONT_NAME, 22)
        self.font_tiny = pygame.font.SysFont(FONT_NAME, 16)
 
        # ---- state machine ----
        self.state = "MENU"     # MENU | DIFFICULTY | GAME | PAUSE | GAMEOVER
        self.running = True
 
        self.menu_selection = 0
        self.diff_selection = 0
        self.pause_selection = 0
        self.gameover_selection = 0
        self.current_buttons = []   # (rect, callback) pairs for mouse clicks
 
        self.difficulty = "MEDIUM"
 
        # ---- gameplay state (populated by start_game) ----
        self.snake = None
        self.walls = set()
        self.foods = []
        self.particles = []
        self.score = 0
        self.lives = 3
        self.grid_size = 18
        self.base_speed = 0.115
        self.move_interval = 0.115
        self.timed_food = False
        self.tile_w = 44
        self.tile_h = 22
        self.origin_x = SCREEN_W // 2
        self.origin_y = 140
        self.game_time = 0.0
        self.last_bonus_time = 0.0
        self.next_bonus_delay = random.uniform(8, 14)
        self.screen_shake = 0.0
 
    # =========================================================
    #  MAIN LOOP
    # =========================================================
    def run(self):
        while self.running:
            dt = self.clock.tick(FPS) / 1000.0
            dt = min(dt, 0.05)  # clamp so a lag spike can't cause huge jumps
            self.handle_events()
            self.update(dt)
            self.draw()
            pygame.display.flip()
        pygame.quit()
        sys.exit()
 
    # =========================================================
    #  EVENT HANDLING  (dispatches by current state)
    # =========================================================
    def handle_events(self):
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                self.running = False
            elif event.type == pygame.KEYDOWN:
                self.handle_keydown(event.key)
            elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                self.handle_mouse_click(event.pos)
 
    def handle_keydown(self, key):
        if self.state == "MENU":
            self.menu_keydown(key)
        elif self.state == "DIFFICULTY":
            self.difficulty_keydown(key)
        elif self.state == "GAME":
            self.game_keydown(key)
        elif self.state == "PAUSE":
            self.pause_keydown(key)
        elif self.state == "GAMEOVER":
            self.gameover_keydown(key)
 
    def handle_mouse_click(self, pos):
        for rect, callback in self.current_buttons:
            if rect.collidepoint(pos):
                callback()
                return
 
    # ---- MENU state ----
    def menu_keydown(self, key):
        if key in (pygame.K_UP, pygame.K_w):
            self.menu_selection = (self.menu_selection - 1) % 4
            self.sound.play("click")
        elif key in (pygame.K_DOWN, pygame.K_s):
            self.menu_selection = (self.menu_selection + 1) % 4
            self.sound.play("click")
        elif key in (pygame.K_RETURN, pygame.K_SPACE):
            self.activate_menu_item(self.menu_selection)
 
    def activate_menu_item(self, idx):
        self.sound.play("click")
        if idx == 0:
            self.start_game()
        elif idx == 1:
            self.state = "DIFFICULTY"
            self.diff_selection = 0
        elif idx == 2:
            self.theme.toggle()
        elif idx == 3:
            self.running = False
 
    # ---- DIFFICULTY state ----
    def difficulty_keydown(self, key):
        if key in (pygame.K_UP, pygame.K_w):
            self.diff_selection = (self.diff_selection - 1) % 5
        elif key in (pygame.K_DOWN, pygame.K_s):
            self.diff_selection = (self.diff_selection + 1) % 5
        elif key in (pygame.K_RETURN, pygame.K_SPACE):
            names = ["EASY", "MEDIUM", "HARD", "EXTREME"]
            if self.diff_selection < 4:
                self.choose_difficulty(names[self.diff_selection])
            else:
                self.go_to_menu()
        elif key == pygame.K_ESCAPE:
            self.go_to_menu()
 
    def choose_difficulty(self, name):
        self.sound.play("click")
        self.difficulty = name
        self.state = "MENU"
 
    def go_to_menu(self):
        self.sound.play("click")
        self.state = "MENU"
 
    # ---- GAME state ----
    def game_keydown(self, key):
        if key in (pygame.K_UP, pygame.K_w):
            self.snake.set_direction((0, -1))
        elif key in (pygame.K_DOWN, pygame.K_s):
            self.snake.set_direction((0, 1))
        elif key in (pygame.K_LEFT, pygame.K_a):
            self.snake.set_direction((-1, 0))
        elif key in (pygame.K_RIGHT, pygame.K_d):
            self.snake.set_direction((1, 0))
        elif key in (pygame.K_p, pygame.K_ESCAPE):
            self.sound.play("click")
            self.state = "PAUSE"
            self.pause_selection = 0
        elif key == pygame.K_t:
            self.theme.toggle()
 
    # ---- PAUSE state ----
    def pause_keydown(self, key):
        if key in (pygame.K_UP, pygame.K_w):
            self.pause_selection = (self.pause_selection - 1) % 3
        elif key in (pygame.K_DOWN, pygame.K_s):
            self.pause_selection = (self.pause_selection + 1) % 3
        elif key in (pygame.K_RETURN, pygame.K_SPACE):
            self.activate_pause_item(self.pause_selection)
        elif key in (pygame.K_p, pygame.K_ESCAPE):
            self.sound.play("click")
            self.state = "GAME"  # ESC/P again resumes
 
    def activate_pause_item(self, idx):
        self.sound.play("click")
        if idx == 0:
            self.state = "GAME"                     # Resume
        elif idx == 1:
            self.start_game(self.difficulty)        # Restart
        elif idx == 2:
            self.state = "MENU"                     # Exit to Main Menu
 
    # ---- GAMEOVER state ----
    def gameover_keydown(self, key):
        if key in (pygame.K_UP, pygame.K_w, pygame.K_DOWN, pygame.K_s):
            self.gameover_selection = 1 - self.gameover_selection
        elif key in (pygame.K_RETURN, pygame.K_SPACE):
            self.sound.play("click")
            if self.gameover_selection == 0:
                self.start_game(self.difficulty)
            else:
                self.state = "MENU"
 
    # =========================================================
    #  GAME SETUP
    # =========================================================
    def start_game(self, difficulty=None):
        if difficulty:
            self.difficulty = difficulty
        cfg = DIFFICULTIES[self.difficulty]
 
        self.grid_size = cfg["grid"]
        self.base_speed = cfg["base_speed"]
        self.move_interval = cfg["base_speed"]
        self.timed_food = cfg["timed_food"]
        num_walls = cfg["walls"]
 
        # Scale tile size to the available screen area so every difficulty's
        # grid (which vary in cell-count) still fits nicely on screen.
        avail_w, avail_h = 880, 460
        self.tile_w = max(18, min(46, avail_w // self.grid_size))
        self.tile_h = self.tile_w // 2
        self.origin_x = SCREEN_W // 2
        self.origin_y = 140
 
        self.snake = Snake(self.grid_size)
        self.walls = self.generate_walls(num_walls)
        self.foods = []
        self.particles = []
        self.score = 0
        self.lives = 3
        self.game_time = 0.0
        self.last_bonus_time = 0.0
        self.next_bonus_delay = random.uniform(8, 14)
        self.screen_shake = 0.0
 
        self.spawn_food("normal")
        self.state = "GAME"
 
    def generate_walls(self, n):
        """Randomly scatter obstacle blocks, keeping a safe zone clear
        around the snake's spawn point so a run can never start dead."""
        walls = set()
        c = self.grid_size // 2
        forbidden = {(x, y) for x in range(c - 3, c + 3) for y in range(c - 2, c + 3)}
        attempts = 0
        while len(walls) < n and attempts < 500:
            attempts += 1
            pos = (random.randint(1, self.grid_size - 2), random.randint(1, self.grid_size - 2))
            if pos in forbidden or pos in walls:
                continue
            walls.add(pos)
        return walls
 
    def spawn_food(self, ftype=None):
        occupied = set(self.snake.segments) | self.walls | {f.pos for f in self.foods}
        empty_cells = [
            (x, y)
            for x in range(self.grid_size)
            for y in range(self.grid_size)
            if (x, y) not in occupied
        ]
        if not empty_cells:
            return
        pos = random.choice(empty_cells)
        if ftype is None:
            ftype = "bonus" if random.random() < 0.15 else "normal"
        ttl = None
        if self.timed_food:
            ttl = random.uniform(3.0, 4.5) if ftype == "bonus" else random.uniform(4.5, 7.0)
        self.foods.append(Food(ftype, pos, ttl))
 
    # =========================================================
    #  UPDATE
    # =========================================================
    def update(self, dt):
        if self.state == "GAME":
            self.update_game(dt)
        if self.screen_shake > 0:
            self.screen_shake = max(0.0, self.screen_shake - dt)
 
    def update_game(self, dt):
        self.game_time += dt
        self.snake.move_timer += dt
 
        # ---- Dynamic difficulty scaling ----
        # As the score grows the move interval shrinks (snake gets faster),
        # but never below a sane floor so the game stays playable.
        self.move_interval = max(0.045, self.base_speed - self.score * 0.0015)
 
        if self.snake.move_timer >= self.move_interval:
            self.snake.move_timer -= self.move_interval
            self.advance_snake()
 
        # ---- particles ----
        self.particles = [p for p in self.particles if p.update(dt)]
 
        # ---- ensure a normal food is always present ----
        if not any(f.type == "normal" for f in self.foods):
            self.spawn_food("normal")
 
        # ---- occasional bonus food ----
        self.last_bonus_time += dt
        if not any(f.type == "bonus" for f in self.foods) and self.last_bonus_time > self.next_bonus_delay:
            self.spawn_food("bonus")
            self.last_bonus_time = 0.0
            self.next_bonus_delay = random.uniform(8, 14)
 
        # ---- timed food expiry (Extreme difficulty) ----
        if self.timed_food:
            survivors = []
            for f in self.foods:
                f.age += dt
                if f.ttl is not None and f.age > f.ttl:
                    continue  # vanished -- too slow!
                survivors.append(f)
            self.foods = survivors
 
    def advance_snake(self):
        new_head = self.snake.step()
        gs = self.grid_size
        hx, hy = new_head
 
        out_of_bounds = not (0 <= hx < gs and 0 <= hy < gs)
        hit_wall = new_head in self.walls
        hit_self = self.snake.collides_with_self()
 
        if out_of_bounds or hit_wall or hit_self:
            self.lose_life()
            return
 
        eaten = None
        for f in self.foods:
            if f.pos == new_head:
                eaten = f
                break
        if eaten:
            self.eat_food(eaten)
 
    def eat_food(self, food):
        self.foods.remove(food)
        sx, sy = self.grid_to_screen(*food.pos)
        if food.type == "normal":
            self.score += 10
            self.snake.grow(1)
            self.sound.play("eat")
            color = self.theme.c("food_normal")
            burst = 14
        else:
            self.score += 40
            self.snake.grow(2)
            self.sound.play("bonus")
            color = self.theme.c("food_bonus")
            burst = 24
 
        for _ in range(burst):
            self.particles.append(Particle(sx, sy - CUBE_HEIGHT, color))
 
    def lose_life(self):
        self.lives -= 1
        self.sound.play("life_lost")
        self.screen_shake = 0.35
        if self.lives <= 0:
            self.sound.play("game_over")
            self.state = "GAMEOVER"
            self.gameover_selection = 0
        else:
            # Reset the snake's position/length but keep the score --
            # a forgiving "extra life" rather than a full restart.
            self.snake.reset()
            self.foods = []
            self.spawn_food("normal")
 
    # =========================================================
    #  ISOMETRIC PROJECTION HELPERS
    # =========================================================
    def grid_to_screen(self, gx, gy):
        sx = self.origin_x + (gx - gy) * (self.tile_w / 2)
        sy = self.origin_y + (gx + gy) * (self.tile_h / 2)
        return sx, sy
 
    def draw_tile(self, gx, gy, color):
        sx, sy = self.grid_to_screen(gx, gy)
        hw, hh = self.tile_w / 2, self.tile_h / 2
        points = [(sx, sy - hh), (sx + hw, sy), (sx, sy + hh), (sx - hw, sy)]
        pygame.draw.polygon(self.screen, color, points)
        pygame.draw.polygon(self.screen, self.theme.c("grid_line"), points, 1)
 
    def draw_cube(self, fx, fy, top_color, side_color, height=CUBE_HEIGHT, scale=1.0):
        """Draws a single pseudo-3D 'voxel': a soft ground shadow, two
        shaded side faces, and a lit top face -- the core visual trick
        that sells the isometric 3D look for snake segments/food/walls."""
        sx, sy = self.grid_to_screen(fx, fy)
        hw = (self.tile_w / 2) * scale
        hh = (self.tile_h / 2) * scale
 
        # drop shadow on the floor beneath the cube
        shadow_w, shadow_h = int(hw * 1.8), int(hh * 1.3)
        shadow_w, shadow_h = max(1, shadow_w), max(1, shadow_h)
        shadow_surf = pygame.Surface((shadow_w, shadow_h), pygame.SRCALPHA)
        pygame.draw.ellipse(shadow_surf, (*self.theme.c("shadow"), 70), shadow_surf.get_rect())
        self.screen.blit(shadow_surf, (sx - shadow_w / 2, sy - shadow_h / 2))
 
        top_pts = [(sx, sy - hh - height), (sx + hw, sy - height), (sx, sy + hh - height), (sx - hw, sy - height)]
        left_pts = [(sx - hw, sy - height), (sx, sy + hh - height), (sx, sy + hh), (sx - hw, sy)]
        right_pts = [(sx, sy + hh - height), (sx + hw, sy - height), (sx + hw, sy), (sx, sy + hh)]
 
        left_color = tuple(max(0, ch - 25) for ch in side_color)
        pygame.draw.polygon(self.screen, left_color, left_pts)
        pygame.draw.polygon(self.screen, side_color, right_pts)
        pygame.draw.polygon(self.screen, top_color, top_pts)
        pygame.draw.polygon(self.screen, (0, 0, 0), top_pts, 1)
 
    # =========================================================
    #  DRAW
    # =========================================================
    def draw(self):
        self.draw_background()
        if self.state == "MENU":
            self.draw_menu()
        elif self.state == "DIFFICULTY":
            self.draw_difficulty()
        elif self.state == "GAME":
            self.draw_game()
        elif self.state == "PAUSE":
            self.draw_game()
            self.draw_pause_overlay()
        elif self.state == "GAMEOVER":
            self.draw_game()
            self.draw_gameover_overlay()
 
    def draw_background(self):
        top = self.theme.c("bg_top")
        bottom = self.theme.c("bg_bottom")
        step = 4
        for y in range(0, SCREEN_H, step):
            t = y / SCREEN_H
            color = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
            pygame.draw.rect(self.screen, color, (0, y, SCREEN_W, step))
 
    def draw_game(self):
        # ---- screen shake only visually applies during live gameplay ----
        applied_shake = (0, 0)
        if self.state == "GAME" and self.screen_shake > 0:
            mag = max(1, int(8 * (self.screen_shake / 0.35)))
            applied_shake = (random.randint(-mag, mag), random.randint(-mag, mag))
        ox, oy = self.origin_x, self.origin_y
        self.origin_x += applied_shake[0]
        self.origin_y += applied_shake[1]
 
        gs = self.grid_size
 
        # ---- floor: checkerboard of diamond tiles ----
        for gx in range(gs):
            for gy in range(gs):
                color = self.theme.c("tile_a") if (gx + gy) % 2 == 0 else self.theme.c("tile_b")
                self.draw_tile(gx, gy, color)
 
        # ---- collect every raised object, then paint back-to-front ----
        drawables = []
        for wpos in self.walls:
            drawables.append((wpos[0] + wpos[1], "wall", wpos))
        for f in self.foods:
            drawables.append((f.pos[0] + f.pos[1] + 0.5, "food", f))
 
        t = 1.0
        if self.move_interval > 0:
            t = min(1.0, self.snake.move_timer / self.move_interval)
        interp = self.snake.get_interpolated(t)
        for i, (fx, fy) in enumerate(interp):
            drawables.append((fx + fy + 0.6, "snake", (i, fx, fy)))
 
        drawables.sort(key=lambda d: d[0])
 
        for _, kind, data in drawables:
            if kind == "wall":
                self.draw_cube(data[0], data[1], self.theme.c("wall"), self.theme.c("wall_side"),
                                height=CUBE_HEIGHT + 6)
            elif kind == "food":
                f = data
                bob = math.sin(self.game_time * 4 + f.bob_phase) * 3
                if f.type == "normal":
                    color = self.theme.c("food_normal")
                    h, scale = CUBE_HEIGHT - bob, 0.6
                else:
                    color = self.theme.c("food_bonus")
                    h, scale = CUBE_HEIGHT + 8 - bob, 0.8
                side = tuple(max(0, ch - 40) for ch in color)
                self.draw_cube(f.pos[0], f.pos[1], color, side, height=h, scale=scale)
            else:  # snake segment
                i, fx, fy = data
                is_head = (i == 0)
                color = self.theme.c("snake_head") if is_head else self.theme.c("snake_body")
                side = self.theme.c("snake_side")
                h = CUBE_HEIGHT + (6 if is_head else 0)
                self.draw_cube(fx, fy, color, side, height=h, scale=0.92)
 
        for p in self.particles:
            p.draw(self.screen)
 
        self.origin_x, self.origin_y = ox, oy  # restore un-shaken origin
        self.draw_hud()
 
    def draw_hud(self):
        text_color = self.theme.c("text")
        self.screen.blit(self.font_med.render(f"Score: {self.score}", True, text_color), (20, 16))
        self.screen.blit(
            self.font_small.render(f"Difficulty: {self.difficulty}", True, text_color), (20, 56)
        )
 
        # lives shown as simple heart shapes
        for i in range(3):
            color = (220, 60, 60) if i < self.lives else (95, 95, 95)
            cx = SCREEN_W - 40 - i * 36
            pygame.draw.circle(self.screen, color, (cx - 6, 26), 9)
            pygame.draw.circle(self.screen, color, (cx + 6, 26), 9)
            pygame.draw.polygon(self.screen, color, [(cx - 14, 29), (cx + 14, 29), (cx, 48)])
 
        hint = self.font_tiny.render(
            "WASD / Arrows: Move    P or ESC: Pause    T: Toggle Theme", True, text_color
        )
        self.screen.blit(hint, (20, SCREEN_H - 30))
 
        if self.timed_food:
            warn = self.font_tiny.render("EXTREME: food will vanish if you're too slow!", True, (255, 120, 120))
            self.screen.blit(warn, (SCREEN_W - warn.get_width() - 20, SCREEN_H - 30))
 
    # ---- reusable button widget (keyboard + mouse both work) ----
    def draw_panel_button(self, rect, label, selected):
        panel = self.theme.c("panel")
        border = self.theme.c("panel_border")
        text_color = self.theme.c("text")
        hovered = rect.collidepoint(pygame.mouse.get_pos())
        color = tuple(min(255, ch + 25) for ch in panel) if (selected or hovered) else panel
        pygame.draw.rect(self.screen, color, rect, border_radius=10)
        pygame.draw.rect(self.screen, border, rect, 2, border_radius=10)
        label_surf = self.font_med.render(label, True, text_color)
        self.screen.blit(label_surf, label_surf.get_rect(center=rect.center))
 
    def draw_menu(self):
        title = self.font_big.render("ISO SNAKE 3D", True, self.theme.c("text"))
        self.screen.blit(title, title.get_rect(center=(SCREEN_W // 2, 140)))
        subtitle = self.font_small.render(
            "A Pseudo-3D Isometric Snake Adventure", True, self.theme.c("text")
        )
        self.screen.blit(subtitle, subtitle.get_rect(center=(SCREEN_W // 2, 188)))
 
        labels = [
            "Start Game",
            f"Select Difficulty  ({self.difficulty})",
            f"Toggle Theme  ({self.theme.current})",
            "Exit",
        ]
        self.current_buttons = []
        start_y = 280
        for i, label in enumerate(labels):
            rect = pygame.Rect(0, 0, 420, 60)
            rect.center = (SCREEN_W // 2, start_y + i * 80)
            self.draw_panel_button(rect, label, self.menu_selection == i)
            self.current_buttons.append((rect, (lambda idx=i: self.activate_menu_item(idx))))
 
    def draw_difficulty(self):
        title = self.font_big.render("SELECT DIFFICULTY", True, self.theme.c("text"))
        self.screen.blit(title, title.get_rect(center=(SCREEN_W // 2, 110)))
 
        descs = {
            "EASY": "Slower speed, larger arena, no obstacles",
            "MEDIUM": "Standard speed and rules",
            "HARD": "Fast speed, wall obstacles appear",
            "EXTREME": "Very fast, obstacles, food expires quickly!",
        }
        names = ["EASY", "MEDIUM", "HARD", "EXTREME"]
        self.current_buttons = []
        start_y = 210
        for i, name in enumerate(names):
            rect = pygame.Rect(0, 0, 560, 60)
            rect.center = (SCREEN_W // 2, start_y + i * 85)
            self.draw_panel_button(rect, f"{name}  --  {descs[name]}", self.diff_selection == i)
            self.current_buttons.append((rect, (lambda n=name: self.choose_difficulty(n))))
 
        back_rect = pygame.Rect(0, 0, 220, 50)
        back_rect.center = (SCREEN_W // 2, start_y + 4 * 85 + 20)
        self.draw_panel_button(back_rect, "Back", self.diff_selection == 4)
        self.current_buttons.append((back_rect, self.go_to_menu))
 
    def draw_pause_overlay(self):
        overlay = pygame.Surface((SCREEN_W, SCREEN_H), pygame.SRCALPHA)
        overlay.fill((0, 0, 0, 150))
        self.screen.blit(overlay, (0, 0))
 
        title = self.font_big.render("PAUSED", True, (255, 255, 255))
        self.screen.blit(title, title.get_rect(center=(SCREEN_W // 2, 220)))
 
        labels = ["Resume", "Restart", "Exit to Main Menu"]
        self.current_buttons = []
        for i, label in enumerate(labels):
            rect = pygame.Rect(0, 0, 320, 60)
            rect.center = (SCREEN_W // 2, 340 + i * 80)
            self.draw_panel_button(rect, label, self.pause_selection == i)
            self.current_buttons.append((rect, (lambda idx=i: self.activate_pause_item(idx))))
 
    def draw_gameover_overlay(self):
        overlay = pygame.Surface((SCREEN_W, SCREEN_H), pygame.SRCALPHA)
        overlay.fill((0, 0, 0, 170))
        self.screen.blit(overlay, (0, 0))
 
        title = self.font_big.render("GAME OVER", True, (255, 90, 90))
        self.screen.blit(title, title.get_rect(center=(SCREEN_W // 2, 220)))
        score_surf = self.font_med.render(f"Final Score: {self.score}", True, (255, 255, 255))
        self.screen.blit(score_surf, score_surf.get_rect(center=(SCREEN_W // 2, 280)))
 
        labels = ["Play Again", "Main Menu"]
        self.current_buttons = []
        for i, label in enumerate(labels):
            rect = pygame.Rect(0, 0, 300, 60)
            rect.center = (SCREEN_W // 2, 360 + i * 80)
            self.draw_panel_button(rect, label, self.gameover_selection == i)
            action = (lambda: self.start_game(self.difficulty)) if i == 0 else (lambda: self.go_to_menu())
            self.current_buttons.append((rect, action))
 
 
# ---------------------------------------------------------------------------
#  ENTRY POINT
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    Game().run()