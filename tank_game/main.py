#!/usr/bin/env python3
"""
坦克大战游戏 - 主程序
使用 Pygame 实现的单人坦克大战游戏
"""

import pygame
import sys
from game import Game


def main():
    """主函数"""
    pygame.init()
    
    # 创建游戏实例
    game = Game()
    
    # 运行游戏
    game.run()
    
    # 退出
    pygame.quit()
    sys.exit()


if __name__ == "__main__":
    main()
