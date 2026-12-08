# Saga Workflow Engine (Курсовая работа)

Прототип распределенного движка для выполнения workflow с поддержкой долгих транзакций и компенсаций (Паттерн Saga).

## Стек технологий:
* **Backend:** Python 3.11, FastAPI, SQLAlchemy, SQLite.
* **Frontend:** React, TypeScript, Vite, Axios.

## Особенности реализации:
* **Долгие транзакции:** Ожидание Webhook через статус `WAITING`. Движок не блокирует сервер, а сохраняет состояние в БД.
* **Компенсации (Saga Rollback):** Автоматический откат успешных шагов при сбое на любом этапе.
* **Два сценария:** Переключение между успешным выполнением и сбоем реализовано через флаг `simulate_error`.

## Как запустить проект локально:

### Запуск бэкенда:
1. Перейдите в папку backend: `cd backend`
2. Создайте виртуальное окружение: `python -m venv venv`
3. Активируйте его (Windows): `.\venv\Scripts\activate`
4. Установите зависимости: `python -m pip install -r requirements.txt`
5. Запустите сервер: `python -m uvicorn main:app --reload --port 8000`

### Запуск фронтенда:
1. Перейдите в папку frontend: `cd frontend`
2. Установите зависимости: `npm install`
3. Запустите сервер разработки: `npm run dev`
4. Откройте в браузере: `http://localhost:5173`

## Документация
Пояснительная записка находится в репозитории: [coursework-docs](https://github.com/tumanyanlina/coursework-docs)
