import React from 'react';
import styles from './Sidebar.module.css';

export interface SidebarItem {
  id: string;
  label: string;
  icon?: React.ReactNode;
  badge?: React.ReactNode;
}

export interface SidebarProps {
  items: SidebarItem[];
  value: string;
  onChange: (id: string) => void;
  title?: string;
  className?: string;
  ariaLabel?: string;
}

export const Sidebar: React.FC<SidebarProps> = ({
  items,
  value,
  onChange,
  title,
  className,
  ariaLabel = 'Navigation latérale',
}) => {
  return (
    <aside className={[styles.sidebar, className ?? ''].filter(Boolean).join(' ')}>
      {title && <h2 className={styles.title}>{title}</h2>}
      <nav aria-label={ariaLabel}>
        <ul className={styles.list}>
          {items.map((item) => {
            const active = item.id === value;
            return (
              <li key={item.id}>
                <button
                  type="button"
                  className={[styles.item, active ? styles.active : ''].filter(Boolean).join(' ')}
                  aria-current={active ? 'page' : undefined}
                  onClick={() => onChange(item.id)}
                >
                  {item.icon && <span className={styles.icon} aria-hidden="true">{item.icon}</span>}
                  <span className={styles.label}>{item.label}</span>
                  {item.badge && <span className={styles.badge}>{item.badge}</span>}
                </button>
              </li>
            );
          })}
        </ul>
      </nav>
    </aside>
  );
};

export default Sidebar;