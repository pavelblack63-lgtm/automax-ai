import React, {useEffect, useMemo, useState} from 'react';
import {getCalendar, getBranches, getServices, getEmployees, getResources} from '../api/client';

export function CalendarPage({refreshKey = 0}: {refreshKey?: number}) {
  const [month, setMonth] = useState(() => new Date(new Date().getFullYear(), new Date().getMonth(), 1));
  const [viewMode, setViewMode] = useState<'day'|'week'|'month'>('month');
  const [branches, setBranches] = useState<any[]>([]);
  const [branchId, setBranchId] = useState<number | null>(null);
  const [services, setServices] = useState<any[]>([]);
  const [employees, setEmployees] = useState<any[]>([]);
  const [resources, setResources] = useState<any[]>([]);
  const [serviceId, setServiceId] = useState<number | undefined>();
  const [employeeId, setEmployeeId] = useState<number | undefined>();
  const [resourceId, setResourceId] = useState<number | undefined>();
  const [calendar, setCalendar] = useState<{timezone: string; bookings: any[]; slots: string[]} | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    Promise.all([getBranches(), getServices(), getEmployees(), getResources()]).then(([branchRows, serviceRows, employeeRows, resourceRows]) => {
      setBranches(branchRows);
      setServices(serviceRows);
      setEmployees(employeeRows);
      setResources(resourceRows);
      setBranchId(current => current ?? branchRows[0]?.id ?? null);
    }).catch(error => setError(error instanceof Error ? error.message : 'Не удалось загрузить справочники'));
  }, [refreshKey]);

  useEffect(() => {
    if (!branchId) return;
    let dateFrom: Date;
    let dateTo: Date;
    if (viewMode === 'day') {
      dateFrom = new Date(month.getFullYear(), month.getMonth(), month.getDate());
      dateTo = new Date(month.getFullYear(), month.getMonth(), month.getDate() + 1);
    } else if (viewMode === 'week') {
      const weekdayOffset = (month.getDay() + 6) % 7;
      dateFrom = new Date(month.getFullYear(), month.getMonth(), month.getDate() - weekdayOffset);
      dateTo = new Date(dateFrom.getFullYear(), dateFrom.getMonth(), dateFrom.getDate() + 7);
    } else {
      dateFrom = new Date(month.getFullYear(), month.getMonth(), 1);
      dateTo = new Date(month.getFullYear(), month.getMonth() + 1, 1);
    }
    setLoading(true);
    setError('');
    getCalendar({branch_id: branchId, date_from: dateFrom.toISOString(), date_to: dateTo.toISOString(), service_id: serviceId, employee_id: employeeId, resource_id: resourceId})
      .then(setCalendar)
      .catch(error => setError(error instanceof Error ? error.message : 'Не удалось загрузить календарь'))
      .finally(() => setLoading(false));
  }, [month, viewMode, branchId, serviceId, employeeId, resourceId, refreshKey]);

  const days = useMemo(() => {
    if (viewMode === 'day') return [new Date(month.getFullYear(), month.getMonth(), month.getDate())];
    if (viewMode === 'week') {
      const offset = (month.getDay() + 6) % 7;
      const start = new Date(month.getFullYear(), month.getMonth(), month.getDate() - offset);
      return Array.from({length: 7}, (_, index) => new Date(start.getFullYear(), start.getMonth(), start.getDate() + index));
    }
    const year = month.getFullYear();
    const monthIndex = month.getMonth();
    const first = new Date(year, monthIndex, 1);
    const start = new Date(year, monthIndex, 1 - ((first.getDay() + 6) % 7));
    return Array.from({length: 42}, (_, index) => new Date(start.getFullYear(), start.getMonth(), start.getDate() + index));
  }, [month, viewMode]);

  function countForDay(day: Date) {
    return (calendar?.bookings ?? []).filter(item => {
      const date = new Date(item.starts_at);
      return date.getFullYear() === day.getFullYear() && date.getMonth() === day.getMonth() && date.getDate() === day.getDate();
    }).length;
  }

  function slotsForDay(day: Date) {
    return (calendar?.slots ?? []).filter(slot => {
      const date = new Date(slot);
      return date.getFullYear() === day.getFullYear() && date.getMonth() === day.getMonth() && date.getDate() === day.getDate();
    }).length;
  }

  return <div className="calendar-page">
    <div className="toolbar">
      <button onClick={() => setMonth(new Date(month.getFullYear(), month.getMonth() - 1, 1))}>←</button>
      <strong>{month.toLocaleString('ru-RU', viewMode === 'month' ? {month: 'long', year: 'numeric'} : {day: 'numeric', month: 'long', year: 'numeric'})}</strong>
      <button onClick={() => setMonth(new Date(month.getFullYear(), month.getMonth() + 1, 1))}>→</button>
      <div className="view-modes">
        {(['day','week','month'] as const).map(mode => <button key={mode} className={viewMode === mode ? 'active' : ''} onClick={() => setViewMode(mode)}>{mode === 'day' ? 'День' : mode === 'week' ? 'Неделя' : 'Месяц'}</button>)}
      </div>
    </div>
    <div className="toolbar filters">
      <select value={branchId ?? ''} onChange={event => setBranchId(Number(event.target.value))}><option value="" disabled>Филиал</option>{branches.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}</select>
      <select value={serviceId ?? ''} onChange={event => setServiceId(event.target.value ? Number(event.target.value) : undefined)}><option value="">Все услуги</option>{services.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}</select>
      <select value={employeeId ?? ''} onChange={event => setEmployeeId(event.target.value ? Number(event.target.value) : undefined)}><option value="">Все сотрудники</option>{employees.map(item => <option key={item.id} value={item.id}>{item.first_name} {item.last_name}</option>)}</select>
      <select value={resourceId ?? ''} onChange={event => setResourceId(event.target.value ? Number(event.target.value) : undefined)}><option value="">Все посты</option>{resources.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}</select>
    </div>
    {loading && <div className="empty">Загрузка календаря…</div>}
    {error && <div className="empty error-message" role="alert">{error}</div>}
    {!loading && !error && <div className="calendar-grid">
      {['Пн','Вт','Ср','Чт','Пт','Сб','Вс'].map(day => <div className="weekday" key={day}>{day}</div>)}
      {days.map(day => {
        const outside = day.getMonth() !== month.getMonth();
        const bookings = countForDay(day);
        const slots = slotsForDay(day);
        return <div className={`calendar-day${outside ? ' outside' : ''}`} key={day.toISOString()}>
          <strong>{day.getDate()}</strong>
          {bookings > 0 && <span className="badge booking">Записей: {bookings}</span>}
          {slots > 0 && <span className="badge slot">Слотов: {slots}</span>}
        </div>;
      })}
    </div>}
  </div>;
}
