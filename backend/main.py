# =============================================================================
# main.py — ядро движка workflow (оркестратор Saga) и REST API.
#
# Движок последовательно выполняет шаги бизнес-процесса, вызывая внешние
# сервисы по HTTP. Ответ 202 Accepted переводит процесс в ожидание webhook
# (долгая транзакция). При ошибке любого шага для всех ранее успешных шагов
# в обратном порядке вызываются компенсирующие операции (Saga Rollback).
# Состояние каждого процесса хранится в БД, поэтому после перезапуска
# сервера незавершённые процессы восстанавливаются.
# Флаг simulate_error в контексте процесса выбирает сценарий контрольного
# примера: true — сбой склада и компенсация, false — успешное выполнение.
# =============================================================================
import threading
from contextlib import asynccontextmanager

import requests
from fastapi import FastAPI, Depends, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session

import database
import models
import schemas
from mock_services import router as mock_router

models.Base.metadata.create_all(bind=database.engine)

SERVICE_TIMEOUT = 10          # тайм-аут обращения к внешнему сервису, с
BASE_URL = "http://localhost:8000/mock"

# -----------------------------------------------------------------------------
# Описание процессов: url — прямая операция, comp_url — компенсирующая
# -----------------------------------------------------------------------------
WORKFLOWS = {
    "OrderProcessing": [
        {"name": "RequestPaymentApproval",
         "url": f"{BASE_URL}/payment/request_approval",
         "comp_url": f"{BASE_URL}/payment/refund"},
        {"name": "ReserveStock",
         "url": f"{BASE_URL}/warehouse/reserve",
         "comp_url": f"{BASE_URL}/warehouse/release"},
    ]
}


def get_db():
    """Зависимость FastAPI: открывает сессию БД на время запроса."""
    db = database.SessionLocal()
    try:
        yield db
    finally:
        db.close()


def build_payload(tx: models.WorkflowTransaction) -> dict:
    """Формирует тело запроса к внешнему сервису из контекста процесса."""
    ctx = tx.context_data or {}
    return {"transaction_id": tx.id,
            "amount": int(ctx.get("amount", 0)),
            "item_id": int(ctx.get("item_id", 1)),
            # сценарий контрольного примера; по умолчанию — сбой склада
            "simulate_error": bool(ctx.get("simulate_error", True))}


# =============================================================================
# Компенсация (Saga Rollback)
# =============================================================================
def run_compensation(db: Session, tx: models.WorkflowTransaction, steps: list):
    tx.status = "COMPENSATING"
    db.commit()

    # Успешные шаги откатываются в обратном порядке (от последнего к первому)
    completed_steps = db.query(models.TransactionStep).filter(
        models.TransactionStep.transaction_id == tx.id,
        models.TransactionStep.status == "SUCCESS",
    ).order_by(models.TransactionStep.id.desc()).all()

    for comp_step in completed_steps:
        step_def = next((s for s in steps if s["name"] == comp_step.step_name), None)
        if not step_def or not step_def.get("comp_url"):
            continue
        try:
            response = requests.post(step_def["comp_url"], json=build_payload(tx),
                                     timeout=SERVICE_TIMEOUT)
            comp_step.response_log = response.text[:500]
            if response.status_code != 200:
                raise RuntimeError(f"Compensation error: {response.status_code}")
            comp_step.status = "COMPENSATED"
            db.commit()
        except Exception:
            # Откат не удался — данные могут быть несогласованы,
            # требуется вмешательство администратора
            tx.status = "FAILED_CRITICAL"
            db.commit()
            return

    tx.status = "FAILED"   # процесс не выполнен, но система согласована
    db.commit()


# =============================================================================
# Выполнение процесса (запускается фоновой задачей)
# =============================================================================
def execute_workflow(transaction_id: int):
    db = database.SessionLocal()
    try:
        tx = db.get(models.WorkflowTransaction, transaction_id)
        if not tx:
            return
        steps = WORKFLOWS.get(tx.workflow_name, [])

        # Процесс уже помечен на откат (например, webhook сообщил об ошибке)
        if tx.status == "COMPENSATING":
            run_compensation(db, tx, steps)
            return

        for i in range(tx.current_step, len(steps)):
            step = steps[i]
            tx.current_step = i
            step_log = models.TransactionStep(transaction_id=tx.id,
                                              step_name=step["name"], status="RUNNING")
            db.add(step_log)
            db.commit()

            try:
                response = requests.post(step["url"], json=build_payload(tx),
                                         timeout=SERVICE_TIMEOUT)
                step_log.response_log = response.text[:500]
            except requests.RequestException as exc:
                response = None
                step_log.response_log = f"Network error: {exc}"[:500]

            if response is not None and response.status_code == 200:
                step_log.status = "SUCCESS"
                db.commit()
            elif response is not None and response.status_code == 202:
                # Долгая транзакция: сохраняем состояние и ждём webhook
                step_log.status = "WAITING"
                tx.status = "WAITING_FOR_CALLBACK"
                db.commit()
                return
            else:
                # Ошибка шага (4xx/5xx или сеть) — запускаем компенсацию
                step_log.status = "FAILED"
                db.commit()
                run_compensation(db, tx, steps)
                return

        tx.status = "COMPLETED"
        db.commit()
    finally:
        db.close()


# =============================================================================
# Восстановление незавершённых процессов после перезапуска (Checkpointing)
# =============================================================================
def recover_unfinished():
    db = database.SessionLocal()
    try:
        unfinished = db.query(models.WorkflowTransaction).filter(
            models.WorkflowTransaction.status.in_(["RUNNING", "COMPENSATING"])).all()
        ids = []
        for tx in unfinished:
            # Шаг, прерванный перезапуском, помечаем и выполняем заново
            db.query(models.TransactionStep).filter(
                models.TransactionStep.transaction_id == tx.id,
                models.TransactionStep.status == "RUNNING",
            ).update({"status": "INTERRUPTED"})
            ids.append(tx.id)
        db.commit()
    finally:
        db.close()
    for tx_id in ids:
        execute_workflow(tx_id)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # Запуск с задержкой: сервер должен успеть начать принимать запросы,
    # так как имитаторы сервисов работают в этом же приложении
    threading.Timer(2.0, recover_unfinished).start()
    yield


app = FastAPI(title="Saga Workflow Engine", lifespan=lifespan)
app.include_router(mock_router, prefix="/mock")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# =============================================================================
# REST API
# =============================================================================
@app.post("/api/workflows/start")
def start_workflow(req: schemas.StartWorkflowRequest, background_tasks: BackgroundTasks,
                   db: Session = Depends(get_db)):
    if req.workflow_name not in WORKFLOWS:
        raise HTTPException(status_code=404, detail="Workflow not found")

    tx = models.WorkflowTransaction(workflow_name=req.workflow_name,
                                    context_data=req.initial_data, status="RUNNING")
    db.add(tx)
    db.commit()
    db.refresh(tx)
    background_tasks.add_task(execute_workflow, tx.id)
    return {"transaction_id": tx.id, "status": "started"}


@app.get("/api/workflows")
def get_all_transactions(db: Session = Depends(get_db)):
    return db.query(models.WorkflowTransaction).order_by(
        models.WorkflowTransaction.id).all()


@app.get("/api/workflows/{tx_id}")
def get_transaction_details(tx_id: int, db: Session = Depends(get_db)):
    tx = db.get(models.WorkflowTransaction, tx_id)
    if not tx:
        raise HTTPException(status_code=404, detail="Not found")
    steps = db.query(models.TransactionStep).filter(
        models.TransactionStep.transaction_id == tx_id
    ).order_by(models.TransactionStep.id).all()
    return {"transaction": tx, "steps": steps}


# Webhook: внешняя система сообщает результат долгой операции
@app.post("/api/workflows/callback/{tx_id}")
def workflow_callback(tx_id: int, success: bool, background_tasks: BackgroundTasks,
                      db: Session = Depends(get_db)):
    tx = db.get(models.WorkflowTransaction, tx_id)
    if not tx:
        raise HTTPException(status_code=404, detail="Not found")
    if tx.status != "WAITING_FOR_CALLBACK":
        raise HTTPException(status_code=400, detail="Transaction is not waiting")

    waiting_step = db.query(models.TransactionStep).filter(
        models.TransactionStep.transaction_id == tx_id,
        models.TransactionStep.status == "WAITING",
    ).first()
    if not waiting_step:
        raise HTTPException(status_code=409, detail="Waiting step not found")

    if success:
        waiting_step.status = "SUCCESS"
        tx.status = "RUNNING"
        tx.current_step += 1          # продолжаем со следующего шага
    else:
        waiting_step.status = "FAILED"
        tx.status = "COMPENSATING"    # execute_workflow сразу перейдёт к откату
    db.commit()

    background_tasks.add_task(execute_workflow, tx.id)
    return {"status": "callback_processed"}
