import React from 'react';
import styles from './BottomNav.module.css';

export interface BottomNavItem {
  id: string;
  label: string;
  icon: React.ReactNode;
}

export interface BottomNavProps {
  items: BottomNavItem[];
  value: string;
  onChange: (id: string) => void;
  className?: string;
  ariaLabel?: string;
}

export const BottomNav: React.FC<BottomNavProps> = ({
  items,
  value,
  onChange,
  className,
  ariaLabel = 'Navigation principale',
}) => {
  return (
    <nav
      className={[styles.nav, className ?? ''].filter(Boolean).join(' ')}
      aria-label={ariaLabel}
    >
      <ul className={styles.list}>
        {items.map((item) => {
          const active = item.id === value;
          return (
            <li key={item.id} className={styles.item}>
              <button
                type="button"
                className={[styles.button, active ? styles.active : ''].filter(Boolean).join(' ')}
                aria-current={active ? 'page' : undefined}
                onClick={() => onChange(item.id)}
              >
                <span className={styles.icon} aria-hidden="true">
                  {item.icon}
                </span>
                <span className={styles.label}>{item.label}</span>
              </button>
            </li>
          );
        })}
      </ul>
    </nav>
  );
};

export default BottomNav;