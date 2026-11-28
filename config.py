from dataclasses import dataclass
from environs import Env


@dataclass
class Config:
    bot_token: str
    db_path: str
    reminder_hour: int
    reminder_weeks_before: int


def load_config() -> Config:
    env = Env()
    env.read_env()
    return Config(
        bot_token=env.str("BOT_TOKEN"),
        db_path=env.str("DB_PATH", "wishlist.db"),
        reminder_hour=env.int("REMINDER_HOUR", 10),
        reminder_weeks_before=env.int("REMINDER_WEEKS_BEFORE", 2),
    )