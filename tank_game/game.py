"""
游戏主逻辑
"""

import pygame
import random
from config import *
from entities import PlayerTank, EnemyTank, Bullet, Wall, Base


class Game:
    """游戏主类"""
    
    def __init__(self):
        """初始化游戏"""
        self.screen = pygame.display.set_mode((SCREEN_WIDTH, SCREEN_HEIGHT))
        pygame.display.set_caption("坦克大战")
        self.clock = pygame.time.Clock()
        self.running = True
        self.game_over = False
        self.victory = False
        
        # 游戏状态
        self.level = 1
        self.score = 0
        self.lives = 3
        
        # 游戏对象
        self.player = None
        self.enemies = []
        self.bullets = []
        self.walls = []
        self.base = None
        
        # 敌人生成
        self.max_enemies_on_screen = 4
        self.total_enemies = 20
        self.enemies_spawned = 0
        self.spawn_timer = 0
        self.spawn_delay = 2000  # 毫秒
        
        self.init_level()
    
    def init_level(self):
        """初始化关卡"""
        self.enemies.clear()
        self.bullets.clear()
        self.walls.clear()
        self.enemies_spawned = 0
        self.game_over = False
        self.victory = False
        
        # 创建玩家
        self.player = PlayerTank(SCREEN_WIDTH // 2, SCREEN_HEIGHT - 100)
        
        # 创建基地
        self.base = Base(SCREEN_WIDTH // 2 - 25, SCREEN_HEIGHT - 50)
        
        # 创建墙壁
        self.create_walls()
    
    def create_walls(self):
        """创建墙壁布局"""
        # 保护基地的墙壁
        base_x = SCREEN_WIDTH // 2 - 25
        base_y = SCREEN_HEIGHT - 50
        
        for x in range(base_x - 60, base_x + 110, 30):
            self.walls.append(Wall(x, base_y - 30))
        for y in range(base_y - 30, base_y + 60, 30):
            self.walls.append(Wall(base_x - 60, y))
            self.walls.append(Wall(base_x + 80, y))
        
        # 随机墙壁
        for _ in range(30):
            x = random.randint(0, SCREEN_WIDTH - WALL_SIZE) // WALL_SIZE * WALL_SIZE
            y = random.randint(0, SCREEN_HEIGHT - 200) // WALL_SIZE * WALL_SIZE
            wall = Wall(x, y)
            
            # 确保不与其他墙壁重叠
            if not any(wall.rect.colliderect(w.rect) for w in self.walls):
                self.walls.append(wall)
    
    def spawn_enemy(self):
        """生成敌人坦克"""
        if (self.enemies_spawned < self.total_enemies and 
            len(self.enemies) < self.max_enemies_on_screen):
            
            # 随机生成位置（顶部区域）
            x = random.choice([50, SCREEN_WIDTH // 2, SCREEN_WIDTH - 50])
            enemy = EnemyTank(x, 50)
            
            # 确保不与其他敌人重叠
            if not any(enemy.rect.colliderect(e.rect) for e in self.enemies):
                self.enemies.append(enemy)
                self.enemies_spawned += 1
    
    def handle_events(self):
        """处理事件"""
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                self.running = False
            
            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_SPACE and not self.game_over:
                    bullet = self.player.shoot()
                    if bullet:
                        self.bullets.append(bullet)
                
                if event.key == pygame.K_r and (self.game_over or self.victory):
                    self.init_level()
                
                if event.key == pygame.K_ESCAPE:
                    self.running = False
    
    def update(self):
        """更新游戏状态"""
        if self.game_over or self.victory:
            return
        
        # 获取按键状态
        keys = pygame.key.get_pressed()
        
        # 更新玩家
        if self.player.alive:
            self.player.update(keys, self.walls)
        
        # 生成敌人
        current_time = pygame.time.get_ticks()
        if current_time - self.spawn_timer > self.spawn_delay:
            self.spawn_enemy()
            self.spawn_timer = current_time
        
        # 更新敌人
        for enemy in self.enemies[:]:
            if enemy.alive:
                enemy.update(self.walls, self.player)
                
                # 敌人射击
                if random.random() < 0.02:  # 2% 概率每帧
                    bullet = enemy.shoot()
                    if bullet:
                        self.bullets.append(bullet)
            else:
                self.enemies.remove(enemy)
                self.score += 100
        
        # 更新子弹
        for bullet in self.bullets[:]:
            bullet.update()
            
            # 子弹超出屏幕
            if not bullet.alive or bullet.is_out_of_bounds():
                self.bullets.remove(bullet)
                continue
            
            # 子弹碰撞墙壁
            for wall in self.walls[:]:
                if bullet.rect.colliderect(wall.rect):
                    wall.hit()
                    bullet.alive = False
                    if not wall.alive:
                        self.walls.remove(wall)
                    break
            
            # 玩家子弹碰撞敌人
            if bullet.owner == "player":
                for enemy in self.enemies:
                    if enemy.alive and bullet.rect.colliderect(enemy.rect):
                        enemy.hit()
                        bullet.alive = False
                        break
            
            # 敌人子弹碰撞玩家
            elif bullet.owner == "enemy":
                if self.player.alive and bullet.rect.colliderect(self.player.rect):
                    self.player.hit()
                    bullet.alive = False
                    
                    if not self.player.alive:
                        self.lives -= 1
                        if self.lives > 0:
                            self.player = PlayerTank(SCREEN_WIDTH // 2, SCREEN_HEIGHT - 100)
                        else:
                            self.game_over = True
                
                # 敌人子弹碰撞基地
                if self.base.alive and bullet.rect.colliderect(self.base.rect):
                    self.base.hit()
                    bullet.alive = False
                    if not self.base.alive:
                        self.game_over = True
        
        # 检查胜利条件
        if self.enemies_spawned >= self.total_enemies and len(self.enemies) == 0:
            self.victory = True
    
    def draw(self):
        """绘制游戏画面"""
        self.screen.fill(COLOR_BLACK)
        
        # 绘制墙壁
        for wall in self.walls:
            wall.draw(self.screen)
        
        # 绘制基地
        if self.base.alive:
            self.base.draw(self.screen)
        
        # 绘制玩家
        if self.player.alive:
            self.player.draw(self.screen)
        
        # 绘制敌人
        for enemy in self.enemies:
            if enemy.alive:
                enemy.draw(self.screen)
        
        # 绘制子弹
        for bullet in self.bullets:
            if bullet.alive:
                bullet.draw(self.screen)
        
        # 绘制UI
        self.draw_ui()
        
        # 游戏结束/胜利画面
        if self.game_over:
            self.draw_game_over()
        elif self.victory:
            self.draw_victory()
        
        pygame.display.flip()
    
    def draw_ui(self):
        """绘制用户界面"""
        font = pygame.font.Font(None, 36)
        
        # 分数
        score_text = font.render(f"Score: {self.score}", True, COLOR_WHITE)
        self.screen.blit(score_text, (10, 10))
        
        # 生命
        lives_text = font.render(f"Lives: {self.lives}", True, COLOR_WHITE)
        self.screen.blit(lives_text, (10, 50))
        
        # 敌人数量
        enemies_text = font.render(f"Enemies: {self.total_enemies - self.enemies_spawned + len(self.enemies)}", 
                                   True, COLOR_WHITE)
        self.screen.blit(enemies_text, (SCREEN_WIDTH - 200, 10))
    
    def draw_game_over(self):
        """绘制游戏结束画面"""
        font_large = pygame.font.Font(None, 72)
        font_small = pygame.font.Font(None, 36)
        
        game_over_text = font_large.render("GAME OVER", True, COLOR_RED)
        restart_text = font_small.render("Press R to Restart or ESC to Quit", True, COLOR_WHITE)
        
        text_rect = game_over_text.get_rect(center=(SCREEN_WIDTH // 2, SCREEN_HEIGHT // 2 - 50))
        restart_rect = restart_text.get_rect(center=(SCREEN_WIDTH // 2, SCREEN_HEIGHT // 2 + 50))
        
        self.screen.blit(game_over_text, text_rect)
        self.screen.blit(restart_text, restart_rect)
    
    def draw_victory(self):
        """绘制胜利画面"""
        font_large = pygame.font.Font(None, 72)
        font_small = pygame.font.Font(None, 36)
        
        victory_text = font_large.render("VICTORY!", True, COLOR_GREEN)
        score_text = font_small.render(f"Final Score: {self.score}", True, COLOR_WHITE)
        restart_text = font_small.render("Press R to Restart or ESC to Quit", True, COLOR_WHITE)
        
        victory_rect = victory_text.get_rect(center=(SCREEN_WIDTH // 2, SCREEN_HEIGHT // 2 - 80))
        score_rect = score_text.get_rect(center=(SCREEN_WIDTH // 2, SCREEN_HEIGHT // 2 - 20))
        restart_rect = restart_text.get_rect(center=(SCREEN_WIDTH // 2, SCREEN_HEIGHT // 2 + 40))
        
        self.screen.blit(victory_text, victory_rect)
        self.screen.blit(score_text, score_rect)
        self.screen.blit(restart_text, restart_rect)
    
    def run(self):
        """运行游戏主循环"""
        while self.running:
            self.handle_events()
            self.update()
            self.draw()
            self.clock.tick(FPS)
