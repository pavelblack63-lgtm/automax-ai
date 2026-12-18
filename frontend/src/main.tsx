import React, {FormEvent, useEffect, useState} from 'react';
import {createRoot} from 'react-dom/client';
import './styles/admin.css';
import {getHealth, getOrganizations, getOverview, getBranches, getServices, getEmployees, getResources, getUsers, getIntegrations, getBookings, getAvailability, login, OrganizationOption, Overview, setOrganizationId} from './api/client';
import {DataPage} from './components/DataPage';

const nav = ['Обзор','Записи','Календарь','Услуги','Сотрудники','Филиалы','Посты обслуживания','Интеграции','Пользователи и доступ','Настройки'];

function App() {
  const [active, setActive] = useState('Обзор');
  const [health, setHealth] = useState<'loading'|'ok'|'error'>('loading');
  const [overview, setOverview] = useState<Overview | null>(null);
  const [overviewError, setOverviewError] = useState('');
  const [authenticated, setAuthenticated] = useState(false);
  const [organizations, setOrganizations] = useState<OrganizationOption[]>([]);
  const [selectedOrganizationId, setSelectedOrganizationId] = useState<number | null>(null);
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [loginError, setLoginError] = useState('');
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    getHealth().then(() => setHealth('ok')).catch(() => setHealth('error'));
  }, []);

  useEffect(() => {
    if (!authenticated || selectedOrganizationId === null) return;
    setLoading(true);
    setOverviewError('');
    getOverview().then(setOverview).catch(error => setOverviewError(error instanceof Error ? error.message : 'Не удалось загрузить обзор')).finally(() => setLoading(false));
  }, [authenticated, selectedOrganizationId]);

  async function submitLogin(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setLoading(true);
    setLoginError('');
    try {
      await login(email, password);
      const availableOrganizations = await getOrganizations();
      if (availableOrganizations.length === 0) throw new Error('Для пользователя не настроен доступ к организации');
      setOrganizations(availableOrganizations);
      if (availableOrganizations.length === 1) {
        setOrganizationId(availableOrganizations[0].id);
        setSelectedOrganizationId(availableOrganizations[0].id);
      }
      setAuthenticated(true);
    } catch (error) {
      setLoginError(error instanceof Error ? error.message : 'Ошибка входа');
    } finally {
      setLoading(false);
    }
  }

  if (!authenticated) return <main className="login-page">
    <form className="login-card" onSubmit={submitLogin}>
      <div className="brand">AutoMAX <span>AI</span></div>
      <h1>Вход в панель</h1>
      <label>Email<input type="email" autoComplete="username" required value={email} onChange={event => setEmail(event.target.value)} /></label>
      <label>Пароль<input type="password" autoComplete="current-password" required value={password} onChange={event => setPassword(event.target.value)} /></label>
      {loginError && <p className="error-message" role="alert">{loginError}</p>}
      <button className="primary" disabled={loading}>{loading ? 'Проверяем…' : 'Войти'}</button>
      <p className="api-note">API: {health === 'loading' ? 'проверка' : health === 'ok' ? 'доступен' : 'недоступен'}</p>
    </form>
  </main>;

  return <div className="shell">
    <aside>
      <div className="brand">AutoMAX <span>AI</span></div>
      <nav>{nav.map(item => <button key={item} className={active === item ? 'active' : ''} onClick={() => setActive(item)}>{item}</button>)}</nav>
    </aside>
    <main>
      <header><h1>{active}</h1><div className="header-actions">
        {organizations.length > 1 && <select aria-label="Организация" value={selectedOrganizationId ?? ''} onChange={event => {
          const id = Number(event.target.value);
          setOrganizationId(id);
          setSelectedOrganizationId(id);
        }}><option value="" disabled>Выберите организацию</option>{organizations.map(org => <option key={org.id} value={org.id}>{org.name}</option>)}</select>}
        <div className={`status ${health}`}>API: {health === 'loading' ? 'Проверка' : health === 'ok' ? 'Доступен' : 'Недоступен'}</div>
      </div></header>
      <section className="content">
        {selectedOrganizationId === null && <div className="empty">Выберите организацию для продолжения.</div>}
        {active === 'Обзор' ? <>
          {loading && <div className="empty">Загружаем данные…</div>}
          {overviewError && <div className="empty error-message" role="alert">Не удалось получить реальные данные: {overviewError}</div>}
          {overview && <>
            <div className="card"><h2>Записи сегодня</h2><strong>{overview.bookings_today}</strong><small>{overview.date} · {overview.timezone}</small></div>
            <div className="card"><h2>Подтверждённые</h2><strong>{overview.confirmed_today}</strong></div>
            <div className="card"><h2>Ожидают подтверждения</h2><strong>{overview.pending_today}</strong></div>
            <div className="card"><h2>Отменены сегодня</h2><strong>{overview.cancelled_today}</strong></div>
            <div className="card wide"><h2>Ближайшие записи</h2>{overview.upcoming.length ? <ul>{overview.upcoming.map(item => <li key={item.id}>#{item.id} · {new Date(item.starts_at).toLocaleString('ru-RU')} · {item.status}</li>)}</ul> : <p>Ближайших записей нет.</p>}</div>
            <div className="card wide"><h2>Подключения мессенджеров</h2>{overview.integrations.length ? <ul>{overview.integrations.map(item => <li key={item.provider}>{item.provider}: {item.is_active ? 'активно' : 'отключено'}{item.last_event_at ? ` · событие ${new Date(item.last_event_at).toLocaleString('ru-RU')}` : ''}</li>)}</ul> : <p>Подключения пока не настроены.</p>}</div>
          </>}
        </> : active === 'Филиалы' ? <DataPage title="Филиалы" load={getBranches} refreshKey={selectedOrganizationId ?? 0}/>
          : active === 'Услуги' ? <DataPage title="Услуги" load={() => getServices(true)} refreshKey={selectedOrganizationId ?? 0}/>
          : active === 'Сотрудники' ? <DataPage title="Сотрудники" load={() => getEmployees(true)} refreshKey={selectedOrganizationId ?? 0}/>
          : active === 'Посты обслуживания' ? <DataPage title="Посты обслуживания" load={() => getResources(true)} refreshKey={selectedOrganizationId ?? 0}/>
          : active === 'Пользователи и доступ' ? <DataPage title="Пользователи и доступ" load={getUsers} refreshKey={selectedOrganizationId ?? 0}/>
          : active === 'Интеграции' ? <DataPage title="Интеграции" load={getIntegrations} refreshKey={selectedOrganizationId ?? 0}/>
          : active === 'Записи' ? <DataPage title="Записи" load={() => getBookings()} refreshKey={selectedOrganizationId ?? 0}/>
          : active === 'Календарь' ? <div className="empty"><h2>Календарь</h2><p>Свободные слоты запрашиваются через <code>GET /availability</code>. Формирует office grid backend с учетом графика и буферов.</p></div>
          : active === 'Настройки' ? <div className="empty"><h2>Настройки</h2><p>Настройки интеграций и организации доступны через backend API.</p></div>
          : <div className="empty"><h2>{active}</h2><p>Раздел в разработке.</p></div>}
      </section>
    </main>
  </div>;
}

createRoot(document.getElementById('root')!).render(<App/>);
