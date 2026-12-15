"""코인을 보상 등급으로 바꾸기."""
from config import settings as cfg
from config.texts import NO_TIER


def set_goals(goals):
    """등급별 목표 코인을 바꾼다. 낮은 등급부터. 맨 위 목표에 도달하면 판이 끝난다."""
    cfg.REWARD_TIERS = [(need, name) for need, (_, name) in zip(goals, cfg.REWARD_TIERS)]
    cfg.MAX_COINS = goals[-1]


def tier_for(coins):
    name = NO_TIER
    for need, tier in cfg.REWARD_TIERS:
        if coins >= need:
            name = tier
    return name


def next_tier(coins):
    """(등급 이름, 남은 코인). 이미 최고 등급이면 None."""
    for need, tier in cfg.REWARD_TIERS:
        if coins < need:
            return tier, need - coins
    return None
