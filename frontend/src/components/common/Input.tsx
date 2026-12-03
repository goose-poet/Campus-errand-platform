import { useId } from 'react';

interface InputProps {
  label?: string;
  /** 字段级错误，直接显示后端 fields 里的第一句中文 */
  error?: string;
  hint?: string;
  value: string;
  onValueChange: (value: string) => void;
  type?: 'text' | 'password' | 'email' | 'number' | 'tel' | 'datetime-local';
  placeholder?: string;
  min?: number | string;
  max?: number | string;
  step?: number | string;
  maxLength?: number;
  disabled?: boolean;
  required?: boolean;
  id?: string;
}

export default function Input({
  label,
  error,
  hint,
  value,
  onValueChange,
  type = 'text',
  placeholder,
  min,
  max,
  step,
  maxLength,
  disabled = false,
  required = false,
  id,
}: InputProps) {
  const autoId = useId();
  const inputId = id ?? `input-${autoId}`;
  const describedBy = error ? `${inputId}-error` : hint ? `${inputId}-hint` : undefined;

  return (
    <div className="flex flex-col gap-1.5">
      {label && (
        <label htmlFor={inputId} className="text-sm font-medium text-slate-700">
          {label}
          {required && <span className="ml-0.5 text-rose-500">*</span>}
        </label>
      )}

      <input
        id={inputId}
        type={type}
        value={value}
        onChange={(event) => onValueChange(event.target.value)}
        placeholder={placeholder}
        min={min}
        max={max}
        step={step}
        maxLength={maxLength}
        disabled={disabled}
        aria-invalid={error ? true : undefined}
        aria-describedby={describedBy}
        className={`w-full rounded-lg border bg-white px-3 py-2 text-sm text-slate-800 outline-none transition
          placeholder:text-slate-400 focus:ring-2 disabled:cursor-not-allowed disabled:bg-slate-100
          ${
            error
              ? 'border-rose-300 focus:border-rose-400 focus:ring-rose-100'
              : 'border-slate-300 focus:border-brand-500 focus:ring-brand-100'
          }`}
      />

      {error ? (
        <p id={`${inputId}-error`} className="text-xs text-rose-600">
          {error}
        </p>
      ) : hint ? (
        <p id={`${inputId}-hint`} className="text-xs text-slate-500">
          {hint}
        </p>
      ) : null}
    </div>
  );
}
