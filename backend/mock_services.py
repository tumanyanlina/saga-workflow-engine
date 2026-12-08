# =============================================================================
# mock_services.py — имитаторы внешних сервисов для контрольного примера.
# Платёжный шлюз отвечает 202 Accepted (долгая операция, ждём webhook).
# Склад резервирует товар либо, если в запросе simulate_error = true,
# отвечает ошибкой 500 «Out of stock», чтобы продемонстрировать компенсацию.
# =============================================================================
from fastapi import APIRouter
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

router = APIRouter()


class ServiceRequest(BaseModel):
    """Данные, которые движок передаёт во внешние сервисы."""
    transaction_id: int
    amount: int = Field(ge=0)
    item_id: int = Field(ge=1)
    simulate_error: bool = False    # переключатель сценария: true — ошибка, false — успех


# --- Платёжный шлюз (долгая операция) ---------------------------------------
@router.post("/payment/request_approval")
def request_approval(req: ServiceRequest):
    # 202 Accepted — запрос принят, результат придёт позже через webhook
    return JSONResponse(status_code=202,
                        content={"status": "processing", "message": "Wait for callback"})


@router.post("/payment/refund")
def refund_money(req: ServiceRequest):
    return {"status": "refunded", "transaction_id": req.transaction_id, "amount": req.amount}


# --- Склад ------------------------------------------------------------------
@router.post("/warehouse/reserve")
def reserve_stock(req: ServiceRequest):
    if req.simulate_error:
        # Имитация отсутствия товара: сервис возвращает ошибку 500
        return JSONResponse(status_code=500, content={"error": "Out of stock"})
    return {"status": "reserved", "message": "Item reserved successfully"}


@router.post("/warehouse/release")
def release_stock(req: ServiceRequest):
    return {"status": "released", "transaction_id": req.transaction_id}
