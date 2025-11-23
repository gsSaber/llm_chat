"""
游戏实体类：坦克、子弹、墙壁等
"""

import pygame
import random
from config import *


class Tank:
    """坦克基类"""
    
    def __init__(self, x, y, color, speed):
        """初始化坦克"""
        self.rect = pygame.Rect(x, y, TANK_SIZE, TANK_SIZE)
        self.color = color
        self.speed = speed
        self.direction = "UP"
        self.alive = True
        self.health = 1
        self.last_shot_time = 0
    
    def move(self, dx, dy, walls):
        """移动坦克"""
        # 保存原始位置
        old_x, old_y = self.rect.x, self.rect.y
        
        # 移动
        self.rect.x += dx
        self.rect.y += dy
        
        # 边界检测
        if self.rect.left < 0:
            self.rect.left = 0
        if self.rect.right > SCREEN_WIDTH:
            self.rect.right = SCREEN_WIDTH
        if self.rect.top < 0:
            self.rect.top = 0
        if self.rect.bottom > SCREEN_HEIGHT:
            self.rect.bottom = SCREEN_HEIGHT
        
        # 墙壁碰撞检测
        for wall in walls:
            if self.rect.colliderect(wall.rect):
                self.rect.x = old_x
                self.rect.y = old_y
                break
    
    def shoot(self):
        """射击"""
        current_time = pygame.time.get_ticks()
        if current_time - self.last_shot_time < BULLET_COOLDOWN:
            return None
        
        self.last_shot_time = current_time
        
        # 根据方向确定子弹位置
        if self.direction == "UP":
            x = self.rect.centerx
            y = self.rect.top
        elif self.direction == "DOWN":
            x = self.rect.centerx
            y = self.rect.bottom
        elif self.direction == "LEFT":
            x = self.rect.left
            y = self.rect.centery
        else:  # RIGHT
            x = self.rect.right
            y = self.rect.centery
        
        return Bullet(x, y, self.direction, self.get_owner())
    
    def get_owner(self):
        """获取所有者类型"""
        return "unknown"
    
    def hit(self):
        """被击中"""
        self.health -= 1
        if self.health <= 0:
            self.alive = False
    
    def draw(self, screen):
        """绘制坦克"""
        # 绘制坦克主体
        pygame.draw.rect(screen, self.color, self.rect)
        
        # 绘制炮管
        center_x, center_y = self.rect.center
        barrel_length = TANK_SIZE // 2
        
        if self.direction == "UP":
            end_x, end_y = center_x, center_y - barrel_length
        elif self.direction == "DOWN":
            end_x, end_y = center_x, center_y + barrel_length
        elif self.direction == "LEFT":
            end_x, end_y = center_x - barrel_length, center_y
        else:  # RIGHT
            end_x, end_y = center_x + barrel_length, center_y
        
        pygame.draw.line(screen, COLOR_WHITE, (center_x, center_y), (end_x, end_y), 3)


class PlayerTank(Tank):
    """玩家坦克"""
    
    def __init__(self, x, y):
        super().__init__(x, y, COLOR_GREEN, TANK_SPEED)
    
    def update(self, keys, walls):
        """更新玩家坦克"""
        dx, dy = 0, 0
        
        if keys[pygame.K_w] or keys[pygame.K_UP]:
            dy = -self.speed
            self.direction = "UP"
        elif keys[pygame.K_s] or keys[pygame.K_DOWN]:
            dy = self.speed
            self.direction = "DOWN"
        elif keys[pygame.K_a] or keys[pygame.K_LEFT]:
            dx = -self.speed
            self.direction = "LEFT"
        elif keys[pygame.K_d] or keys[pygame.K_RIGHT]:
            dx = self.speed
            self.direction = "RIGHT"
        
        if dx != 0 or dy != 0:
            self.move(dx, dy, walls)
    
    def get_owner(self):
        return "player"


class EnemyTank(Tank):
    """敌人坦克"""
    
    def __init__(self, x, y):
        super().__init__(x, y, COLOR_RED, ENEMY_SPEED)
        self.direction = random.choice(["UP", "DOWN", "LEFT", "RIGHT"])
        self.move_timer = 0
        self.move_duration = random.randint(30, 90)  # 帧数
    
    def update(self, walls, player):
        """更新敌人坦克（简单AI）"""
        self.move_timer += 1
        
        # 随机改变方向
        if self.move_timer >= self.move_duration:
            self.move_timer = 0
            self.move_duration = random.randint(30, 90)
            
            # 有时朝向玩家
            if random.random() < 0.3 and player.alive:
                if abs(player.rect.x - self.rect.x) > abs(player.rect.y - self.rect.y):
                    self.direction = "RIGHT" if player.rect.x > self.rect.x else "LEFT"
                else:
                    self.direction = "DOWN" if player.rect.y > self.rect.y else "UP"
            else:
                self.direction = random.choice(["UP", "DOWN", "LEFT", "RIGHT"])
        
        # 移动
        dx, dy = 0, 0
        if self.direction == "UP":
            dy = -self.speed
        elif self.direction == "DOWN":
            dy = self.speed
        elif self.direction == "LEFT":
            dx = -self.speed
        elif self.direction == "RIGHT":
            dx = self.speed
        
        self.move(dx, dy, walls)
    
    def get_owner(self):
        return "enemy"


class Bullet:
    """子弹"""
    
    def __init__(self, x, y, direction, owner):
        """初始化子弹"""
        self.rect = pygame.Rect(x - BULLET_SIZE // 2, y - BULLET_SIZE // 2, 
                                BULLET_SIZE, BULLET_SIZE)
        self.direction = direction
        self.speed = BULLET_SPEED
        self.owner = owner
        self.alive = True
        
        # 根据所有者设置颜色
        self.color = COLOR_YELLOW if owner == "player" else COLOR_ORANGE
    
    def update(self):
        """更新子弹位置"""
        if self.direction == "UP":
            self.rect.y -= self.speed
        elif self.direction == "DOWN":
            self.rect.y += self.speed
        elif self.direction == "LEFT":
            self.rect.x -= self.speed
        elif self.direction == "RIGHT":
            self.rect.x += self.speed
    
    def is_out_of_bounds(self):
        """检查是否超出屏幕"""
        return (self.rect.right < 0 or self.rect.left > SCREEN_WIDTH or
                self.rect.bottom < 0 or self.rect.top > SCREEN_HEIGHT)
    
    def draw(self, screen):
        """绘制子弹"""
        pygame.draw.circle(screen, self.color, self.rect.center, BULLET_SIZE // 2)


class Wall:
    """墙壁"""
    
    def __init__(self, x, y):
        """初始化墙壁"""
        self.rect = pygame.Rect(x, y, WALL_SIZE, WALL_SIZE)
        self.health = WALL_HEALTH
        self.alive = True
    
    def hit(self):
        """被击中"""
        self.health -= 1
        if self.health <= 0:
            self.alive = False
    
    def draw(self, screen):
        """绘制墙壁"""
        # 根据生命值改变颜色
        if self.health == 3:
            color = COLOR_GRAY
        elif self.health == 2:
            color = (160, 160, 160)
        else:
            color = (192, 192, 192)
        
        pygame.draw.rect(screen, color, self.rect)
        pygame.draw.rect(screen, COLOR_WHITE, self.rect, 1)


class Base:
    """基地"""
    
    def __init__(self, x, y):
        """初始化基地"""
        self.rect = pygame.Rect(x, y, BASE_SIZE, BASE_SIZE)
        self.health = 1
        self.alive = True
    
    def hit(self):
        """被击中"""
        self.health -= 1
        if self.health <= 0:
            self.alive = False
    
    def draw(self, screen):
        """绘制基地"""
        color = COLOR_BLUE if self.alive else COLOR_RED
        pygame.draw.rect(screen, color, self.rect)
        pygame.draw.rect(screen, COLOR_WHITE, self.rect, 2)
        
        # 绘制标志
        if self.alive:
            center_x, center_y = self.rect.center
            pygame.draw.circle(screen, COLOR_WHITE, (center_x, center_y), 10, 2)
