import React from 'react';
import styles from './Input.module.css';

export interface InputProps
  extends React.InputHTMLAttributes<HTMLInputElement> {
  label?: string;
  helperText?: string;
  errorText?: string;
}

export const Input = React.forwardRef<HTMLInputElement, InputProps>(
  ({ label, helperText, errorText, id, className, ...rest }, ref) => {
    const generatedId = React.useId();
    const inputId = id ?? generatedId;
    const describedBy = errorText ? `${inputId}-error` : helperText ? `${inputId}-helper` : undefined;

    return (
      <div className={styles.field}>
        {label && (
          <label className={styles.label} htmlFor={inputId}>
            {label}
          </label>
        )}
        <input
          ref={ref}
          id={inputId}
          className={[styles.input, className ?? ''].filter(Boolean).join(' ')}
          aria-invalid={Boolean(errorText)}
          aria-describedby={describedBy}
          {...rest}
        />
        {errorText && (
          <span id={`${inputId}-error`} className={styles.error} role="alert">
            {errorText}
          </span>
        )}
        {!errorText && helperText && (
          <span id={`${inputId}-helper`} className={styles.helper}>
            {helperText}
          </span>
        )}
      </div>
    );
  },
);

Input.displayName = 'Input';

export default Input;