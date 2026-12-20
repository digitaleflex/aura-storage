import React from 'react';
import styles from './Tabs.module.css';

export interface TabItem {
  id: string;
  label: string;
  content?: React.ReactNode;
  disabled?: boolean;
}

export interface TabsProps {
  tabs: TabItem[];
  value?: string;
  defaultValue?: string;
  onChange?: (id: string) => void;
  className?: string;
  ariaLabel?: string;
}

export const Tabs: React.FC<TabsProps> = ({
  tabs,
  value,
  defaultValue,
  onChange,
  className,
  ariaLabel = 'Onglets',
}) => {
  const [internal, setInternal] = React.useState<string>(
    defaultValue ?? (tabs[0]?.id ?? ''),
  );
  const active = value !== undefined ? value : internal;

  const tabRefs = React.useRef<Record<string, HTMLButtonElement | null>>({});

  const setActive = (id: string) => {
    if (value === undefined) setInternal(id);
    onChange?.(id);
  };

  const onKeyDown = (e: React.KeyboardEvent<HTMLButtonElement>, index: number) => {
    const enabled = tabs.filter((t) => !t.disabled);
    if (enabled.length === 0) return;
    let nextIndex = index;
    if (e.key === 'ArrowRight') {
      e.preventDefault();
      nextIndex = (index + 1) % tabs.length;
      while (tabs[nextIndex]?.disabled) nextIndex = (nextIndex + 1) % tabs.length;
    } else if (e.key === 'ArrowLeft') {
      e.preventDefault();
      nextIndex = (index - 1 + tabs.length) % tabs.length;
      while (tabs[nextIndex]?.disabled) nextIndex = (nextIndex - 1 + tabs.length) % tabs.length;
    } else if (e.key === 'Home') {
      e.preventDefault();
      nextIndex = tabs.findIndex((t) => !t.disabled);
    } else if (e.key === 'End') {
      e.preventDefault();
      for (let i = tabs.length - 1; i >= 0; i--) {
        if (!tabs[i].disabled) {
          nextIndex = i;
          break;
        }
      }
    } else {
      return;
    }
    const next = tabs[nextIndex];
    if (!next || next.disabled) return;
    setActive(next.id);
    tabRefs.current[next.id]?.focus();
  };

  const activeTab = tabs.find((t) => t.id === active);

  return (
    <div className={[styles.wrapper, className ?? ''].filter(Boolean).join(' ')}>
      <div role="tablist" aria-label={ariaLabel} className={styles.tablist}>
        {tabs.map((tab, index) => {
          const selected = tab.id === active;
          return (
            <button
              key={tab.id}
              ref={(el) => {
                tabRefs.current[tab.id] = el;
              }}
              type="button"
              role="tab"
              id={`tab-${tab.id}`}
              aria-selected={selected}
              aria-controls={`panel-${tab.id}`}
              tabIndex={selected ? 0 : -1}
              disabled={tab.disabled}
              className={[styles.tab, selected ? styles.selected : ''].filter(Boolean).join(' ')}
              onClick={() => !tab.disabled && setActive(tab.id)}
              onKeyDown={(e) => onKeyDown(e, index)}
            >
              {tab.label}
            </button>
          );
        })}
      </div>
      {activeTab && (
        <div
          role="tabpanel"
          id={`panel-${activeTab.id}`}
          aria-labelledby={`tab-${activeTab.id}`}
          tabIndex={0}
          className={styles.panel}
        >
          {activeTab.content}
        </div>
      )}
    </div>
  );
};

export default Tabs;