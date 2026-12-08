# =============================================================================
# models.py — модели базы данных (ORM SQLAlchemy).
# WorkflowTransaction — экземпляр бизнес-процесса (таблица transactions);
# TransactionStep     — журнал выполнения шагов процесса (таблица steps).
# Связь между таблицами — «один ко многим» по полю transaction_id.
# =============================================================================
from datetime import datetime, timezone

from sqlalchemy import Column, Integer, String, DateTime, JSON, ForeignKey

from database import Base


def utc_now():
    """Текущие дата и время в UTC (замена устаревшего datetime.utcnow)."""
    return datetime.now(timezone.utc)


class WorkflowTransaction(Base):
    __tablename__ = "transactions"

    id = Column(Integer, primary_key=True, index=True)
    workflow_name = Column(String, index=True)
    # RUNNING, WAITING_FOR_CALLBACK, COMPLETED, COMPENSATING, FAILED, FAILED_CRITICAL
    status = Column(String, default="RUNNING")
    current_step = Column(Integer, default=0)       # индекс выполняемого шага
    context_data = Column(JSON, default=dict)       # данные, передаваемые между шагами
    created_at = Column(DateTime, default=utc_now)


class TransactionStep(Base):
    __tablename__ = "steps"

    id = Column(Integer, primary_key=True, index=True)
    transaction_id = Column(Integer, ForeignKey("transactions.id"), index=True)
    step_name = Column(String)
    # RUNNING, WAITING, SUCCESS, FAILED, COMPENSATED, INTERRUPTED
    status = Column(String)
    response_log = Column(String, nullable=True)    # ответ внешнего сервиса (для отладки)
