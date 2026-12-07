"""main.py - entry point.  Run with:  python main.py

The loop does three things every frame, always in this order:
  1. handle_events()  - read mouse/keyboard (so the window never freezes)
  2. update(dt)       - advance the simulation by the real time that passed
  3. draw()           - paint the frame
"""
import argparse

import pygame

import config as cfg
from interface import Interface


def main():
    parser = argparse.ArgumentParser(description="AI Agent Society")
    parser.add_argument("--seed", type=int, default=7, help="random seed (same seed = same society)")
    args = parser.parse_args()

    pygame.init()
    screen = pygame.display.set_mode((cfg.WINDOW_W, cfg.WINDOW_H))
    pygame.display.set_caption("AI Agent Society - Intelligent Multi-Agent Simulation")
    clock = pygame.time.Clock()
    ui = Interface(screen, seed=args.seed)

    while ui.running:
        dt = min(clock.tick(cfg.FPS) / 1000.0, 0.1)   # cap so a lag spike cannot teleport agents
        ui.handle_events()
        ui.update(dt)
        ui.draw()
        pygame.display.flip()

    pygame.quit()


if __name__ == "__main__":
    main()
