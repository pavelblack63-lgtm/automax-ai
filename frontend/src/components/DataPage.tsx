import React, {useEffect, useState} from 'react';

interface DataPageProps {
  title: string;
  load: () => Promise<any[]>;
  refreshKey?: number;
}

export function DataPage({title, load, refreshKey = 0}: DataPageProps) {
  const [items, setItems] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    setLoading(true);
    setError('');
    load()
      .then(setItems)
      .catch(error => setError(error instanceof Error ? error.message : 'Не удалось загрузить данные'))
      .finally(() => setLoading(false));
  }, [load, refreshKey]);

  if (loading) return <div className="empty">Загрузка…</div>;
  if (error) return <div className="empty error-message" role="alert">{error}</div>;
  if (!items.length) return <div className="empty"><h2>{title}</h2><p>Записей пока нет.</p></div>;

  return <div className="data-list"><h2>{title}</h2><table><thead><tr>{Object.keys(items[0]).map(key => <th key={key}>{key}</th>)}</tr></thead><tbody>{items.map((item, index) => <tr key={item.id ?? index}>{Object.entries(item).map(([key, value]) => <td key={key}>{typeof value === 'boolean' ? (value ? 'Да' : 'Нет') : value == null ? '—' : String(value)}</td>)}</tr>)}</tbody></table></div>;
}
