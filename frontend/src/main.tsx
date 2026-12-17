import React, {useEffect, useState} from 'react';
import {createRoot} from 'react-dom/client';
import './styles/admin.css';
import {getHealth} from './api/client';

const nav = ['Обзор','Записи','Календарь','Услуги','Сотрудники','Филиалы','Посты обслуживания','Интеграции','Пользователи и доступ','Настройки'];

function App() {
  const [active, setActive] = useState('Обзор');
  const [health, setHealth] = useState<'loading'|'ok'|'error'>('loading');

  useEffect(() => {
    getHealth().then(() => setHealth('ok')).catch(() => setHealth('error'));
  }, []);

  return <div className="shell">
    <aside>
      <div className="brand">AutoMAX <span>AI</span></div>
      <nav>{nav.map(item => <button key={item} className={active === item ? 'active' : ''} onClick={() => setActive(item)}>{item}</button>)}</nav>
    </aside>
    <main>
      <header><h1>{active}</h1><div className={`status ${health}`}>API: {health === 'loading' ? 'Проверка' : health === 'ok' ? 'Доступен' : 'Недоступен'}</div></header>
      <section className="content">
        {active === 'Обзор' ? <><div className="card"><h2>Записи на сегодня</h2><strong>0</strong></div><div className="card"><h2>Ожидающие подтверждения</h2><strong>0</strong></div><div className="card"><h2>Отмены</h2><strong>0</strong></div><div className="card"><h2>Telegram / MAX</h2><strong>Проверяется</strong></div></> : <div className="empty"><h2>{active}</h2><p>Раздел подключается к реальному backend API.</p></div>}
      </section>
    </main>
  </div>;
}

createRoot(document.getElementById('root')!).render(<App/>);
