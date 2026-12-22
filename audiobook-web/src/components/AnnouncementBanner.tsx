import { useEffect, useState } from 'react';

interface Announcement {
  id: string;
  title: string;
  body: string;
}

export function AnnouncementBanner() {
  const [items, setItems] = useState<Announcement[]>([]);

  useEffect(() => {
    let cancelled = false;
    fetch('/api/v1/announcements', { credentials: 'include' })
      .then((res) => (res.ok ? res.json() : null))
      .then((data) => {
        if (!cancelled && data && Array.isArray(data.items)) {
          setItems(data.items);
        }
      })
      .catch(() => {
        // ignore network errors; banner is non-critical
      });
    return () => {
      cancelled = true;
    };
  }, []);

  if (items.length === 0) return null;

  return (
    <div role="region" aria-label="Annonces" style={{ width: '100%' }}>
      {items.map((a) => (
        <div
          key={a.id}
          style={{
            padding: 'var(--aura-space-3) var(--aura-space-6)',
            background: 'var(--aura-surface-2, #f5f5f5)',
            borderBottom: '1px solid var(--aura-border, #e5e5e5)',
            textAlign: 'center',
          }}
        >
          <strong>{a.title}</strong>
          {a.body ? <span style={{ marginLeft: 'var(--aura-space-2)' }}>{a.body}</span> : null}
        </div>
      ))}
    </div>
  );
}
