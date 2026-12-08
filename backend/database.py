# =============================================================================
# database.py — настройка подключения к базе данных.
# Создаёт движок SQLAlchemy для файла SQLite workflow.db, фабрику сессий
# SessionLocal и базовый класс Base для описания моделей (таблиц).
# =============================================================================
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base

SQLALCHEMY_DATABASE_URL = "sqlite:///./workflow.db"

# check_same_thread=False: SQLite по умолчанию запрещает использовать одно
# соединение из разных потоков, а FastAPI выполняет фоновые задачи в пуле потоков
engine = create_engine(SQLALCHEMY_DATABASE_URL, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()
