import React from 'react';
import styles from './BarChart.module.css';

export interface BarChartProps {
  values: number[];
  labels: string[];
  title?: string;
}

export const BarChart: React.FC<BarChartProps> = ({ values, labels, title }) => {
  const max = Math.max(1, ...values);
  return (
    <div className={styles.chart}>
      {title && <h3 className={styles.title}>{title}</h3>}
      <div className={styles.bars} role="img" aria-label={title ?? 'Graphique'}>
        {values.map((v, i) => (
          <div key={i} className={styles.barGroup}>
            <div className={styles.barTrack}>
              <div
                className={styles.bar}
                style={{ height: `${(v / max) * 100}%` }}
                aria-label={`${labels[i] ?? ''}: ${v}`}
              />
            </div>
            <span className={styles.label}>{labels[i]}</span>
            <span className={styles.value}>{v}</span>
          </div>
        ))}
      </div>
    </div>
  );
};

export default BarChart;