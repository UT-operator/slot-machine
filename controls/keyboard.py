import pygame

from controls.actions import Action

KEYS = {
    pygame.K_SPACE: Action.PULL,
    pygame.K_RETURN: Action.STOP,
    pygame.K_KP_ENTER: Action.STOP,
    pygame.K_TAB: Action.ODDS,
    pygame.K_F1: Action.STATS,
    pygame.K_F2: Action.MENU,
    pygame.K_UP: Action.UP,
    pygame.K_DOWN: Action.DOWN,
    pygame.K_LEFT: Action.LEFT,
    pygame.K_RIGHT: Action.RIGHT,
    pygame.K_ESCAPE: Action.CLOSE,
    pygame.K_F11: Action.FULLSCREEN,
    pygame.K_F12: Action.RESET,
}


def held_arrow():
    """지금 누르고 있는 좌우 키."""
    keys = pygame.key.get_pressed()
    return Action.LEFT if keys[pygame.K_LEFT] else Action.RIGHT if keys[pygame.K_RIGHT] else None


def to_action(event):
    if event.type == pygame.QUIT:
        return Action.QUIT
    if event.type == pygame.KEYDOWN:
        # 손님이 실수로 끄지 못하게 종료는 Ctrl+Q로만
        if event.key == pygame.K_q and event.mod & pygame.KMOD_CTRL:
            return Action.QUIT
        return KEYS.get(event.key)
    return None
