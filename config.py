from dataclasses import dataclass
from environs import Env


@dataclass
class Config:
    bot_token: str
    db_path: str
    reminder_hour: int
    reminder_weeks_before: int
    backup_chat_id: int | None


def load_config() -> Config:
    env = Env()
    env.read_env()
    raw_backup_id = env.int("BACKUP_CHAT_ID", 0)
    return Config(
        bot_token=env.str("BOT_TOKEN"),
        db_path=env.str("DB_PATH", "wishlist.db"),
        reminder_hour=env.int("REMINDER_HOUR", 10),
        reminder_weeks_before=env.int("REMINDER_WEEKS_BEFORE", 2),
        backup_chat_id=raw_backup_id if raw_backup_id != 0 else None,
    )