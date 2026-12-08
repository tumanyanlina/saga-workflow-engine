// =============================================================================
// App.tsx — панель мониторинга движка workflow (React + TypeScript).
// Показывает список транзакций и пошаговый журнал выбранной транзакции,
// обновляет данные каждые 3 секунды, позволяет запустить тестовый процесс
// (успешный или со сбоем склада) и отправить webhook-сигнал для транзакции
// в статусе ожидания.
// =============================================================================
import { useState, useEffect, useRef } from 'react';
import axios from 'axios';
import './App.css';

const API_URL = 'http://localhost:8000/api/workflows';
const REFRESH_MS = 3000;

interface Step {
  id: number;
  step_name: string;
  status: string;
}

interface Transaction {
  id: number;
  workflow_name: string;
  status: string;
  current_step: number;
  steps?: Step[];
}

// Перевод системных статусов в короткие русские подписи
const STATUS_LABELS: Record<string, string> = {
  RUNNING: 'В РАБОТЕ',
  WAITING: 'ОЖИДАНИЕ',
  WAITING_FOR_CALLBACK: 'ОЖИДАНИЕ',
  SUCCESS: 'УСПЕХ',
  COMPLETED: 'ВЫПОЛНЕНО',
  COMPENSATING: 'ОТКАТ...',
  COMPENSATED: 'ОТКАТ',
  FAILED: 'ОШИБКА',
  FAILED_CRITICAL: 'КРИТИЧНО',
  INTERRUPTED: 'ПРЕРВАН',
};
const getStatusLabel = (status: string) => STATUS_LABELS[status] ?? status;

function App() {
  const [transactions, setTransactions] = useState<Transaction[]>([]);
  const [selectedTx, setSelectedTx] = useState<Transaction | null>(null);
  const [error, setError] = useState<string | null>(null);
  const selectedId = useRef<number | null>(null);   // id выбранной транзакции

  // --- Загрузка данных с сервера -------------------------------------------
  const fetchTransactions = async () => {
    try {
      const res = await axios.get<Transaction[]>(API_URL);
      setTransactions(res.data);
      setError(null);
    } catch (e) {
      console.error('Ошибка при загрузке транзакций', e);
      setError('Сервер недоступен. Проверьте, что backend запущен на порту 8000.');
    }
  };

  const fetchDetails = async (id: number) => {
    try {
      const res = await axios.get(`${API_URL}/${id}`);
      selectedId.current = id;
      setSelectedTx({ ...res.data.transaction, steps: res.data.steps });
    } catch (e) {
      console.error('Ошибка при загрузке деталей', e);
    }
  };

  // --- Действия пользователя ------------------------------------------------
  // simulateError выбирает сценарий: false — успешный процесс, true — сбой склада
  const startWorkflow = async (simulateError: boolean) => {
    try {
      await axios.post(`${API_URL}/start`, {
        workflow_name: 'OrderProcessing',
        initial_data: { order_id: 123, amount: 5000, item_id: 1, simulate_error: simulateError },
      });
      fetchTransactions();
    } catch (e) {
      console.error('Ошибка при запуске', e);
      setError('Не удалось запустить процесс.');
    }
  };

  // Имитация webhook от платёжной системы (success=true — платёж подтверждён)
  const sendCallback = async (id: number, success: boolean) => {
    try {
      await axios.post(`${API_URL}/callback/${id}`, null, { params: { success } });
      fetchTransactions();
      fetchDetails(id);
    } catch (e) {
      console.error('Ошибка при отправке сигнала', e);
      setError('Сигнал не принят: транзакция не находится в ожидании.');
    }
  };

  // --- Автообновление списка и деталей ---------------------------------------
  useEffect(() => {
    const refresh = () => {
      fetchTransactions();
      if (selectedId.current !== null) fetchDetails(selectedId.current);
    };
    refresh();
    const interval = setInterval(refresh, REFRESH_MS);
    return () => clearInterval(interval);
  }, []);

  return (
    <div className="container">
      <div className="header">
        <h1>Saga Workflow Engine</h1>
        <p className="subtitle">Управление распределенными транзакциями и компенсациями</p>
      </div>

      {/* Две кнопки — два сценария контрольного примера */}
      <div style={{ display: 'flex', gap: '15px', justifyContent: 'center', marginBottom: '40px' }}>
        <button onClick={() => startWorkflow(false)} className="start-btn" style={{ margin: 0, backgroundColor: '#2f5a41' }}>
          Запустить успешный процесс
        </button>
        <button onClick={() => startWorkflow(true)} className="start-btn" style={{ margin: 0, backgroundColor: '#8c3a33' }}>
          Запустить процесс с ошибкой
        </button>
      </div>

      {error && <div className="error">{error}</div>}

      <div className="layout">
        <div>
          <h2>История процессов</h2>
          <div className="list">
            {transactions.map(tx => (
              <div key={tx.id} className="card" onClick={() => fetchDetails(tx.id)}>
                <span className="card-title">Транзакция #{tx.id}</span>
                <span className={`badge badge-${tx.status}`}>{getStatusLabel(tx.status)}</span>
              </div>
            ))}
            {transactions.length === 0 && (
              <p style={{ color: 'var(--text-muted)', textAlign: 'center' }}>Нет запущенных процессов...</p>
            )}
          </div>
        </div>

        <div>
          <h2>Детали</h2>
          {selectedTx ? (
            <div className="details">
              <div className="details-header">
                <h3>Транзакция #{selectedTx.id}</h3>
                <span className={`badge badge-${selectedTx.status}`}>{getStatusLabel(selectedTx.status)}</span>
              </div>

              <div className="journal-title">ПОШАГОВЫЙ ЖУРНАЛ</div>
              <ul>
                {selectedTx.steps?.map(step => (
                  <li key={step.id} className={`step step-${step.status}`}>
                    <span>{step.step_name}</span>
                    <span style={{ flex: 1 }}></span>
                    <strong>{getStatusLabel(step.status)}</strong>
                  </li>
                ))}
              </ul>

              {/* Кнопки webhook доступны только для процесса в ожидании */}
              {selectedTx.status === 'WAITING_FOR_CALLBACK' && (
                <div className="callback-actions">
                  <button className="cb-btn cb-ok" onClick={() => sendCallback(selectedTx.id, true)}>
                    Подтвердить платёж
                  </button>
                  <button className="cb-btn cb-fail" onClick={() => sendCallback(selectedTx.id, false)}>
                    Отклонить платёж
                  </button>
                </div>
              )}
            </div>
          ) : (
            <div className="details" style={{ textAlign: 'center', color: 'var(--text-muted)', padding: '40px 20px' }}>
              Выберите транзакцию слева, чтобы увидеть детали
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

export default App;
