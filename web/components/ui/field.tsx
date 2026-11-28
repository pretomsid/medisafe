"use client";

import { useId, useState } from "react";
import { Eye, EyeOff } from "lucide-react";
import { cn } from "@/lib/utils";

const control =
  "w-full rounded-xl border bg-white px-3.5 text-[15px] text-ink placeholder:text-slate-400 transition-colors " +
  "focus:border-brand-500 focus:outline-none focus:ring-4 focus:ring-brand-100 disabled:bg-slate-50 disabled:text-slate-500";

type FieldProps = { label?: React.ReactNode; hint?: React.ReactNode; error?: string; className?: string; optional?: boolean };

function Wrap({ id, label, hint, error, className, optional, children }: FieldProps & { id: string; children: React.ReactNode }) {
  return (
    <div className={className}>
      {label && (
        <label htmlFor={id} className="mb-1.5 flex items-center gap-1.5 text-sm font-medium text-slate-700">
          {label}
          {optional && <span className="text-xs font-normal text-slate-400">(optional)</span>}
        </label>
      )}
      {children}
      {error ? (
        <p id={`${id}-err`} className="mt-1.5 text-sm text-rose-600">{error}</p>
      ) : hint ? (
        <p className="mt-1.5 text-sm text-slate-500">{hint}</p>
      ) : null}
    </div>
  );
}

export function Input({ label, hint, error, className, optional, type, ...rest }: FieldProps & React.InputHTMLAttributes<HTMLInputElement>) {
  const id = useId();
  const [show, setShow] = useState(false);
  const isPw = type === "password";
  return (
    <Wrap id={rest.id || id} {...{ label, hint, error, className, optional }}>
      <div className="relative">
        <input
          id={rest.id || id}
          type={isPw && show ? "text" : type}
          aria-invalid={!!error || undefined}
          aria-describedby={error ? `${rest.id || id}-err` : undefined}
          className={cn(control, "h-11", error ? "border-rose-300" : "border-slate-200", isPw && "pr-11")}
          {...rest}
        />
        {isPw && (
          <button
            type="button"
            onClick={() => setShow((s) => !s)}
            className="absolute inset-y-0 right-0 grid w-11 place-items-center text-slate-400 hover:text-slate-600"
            aria-label={show ? "Hide password" : "Show password"}
          >
            {show ? <EyeOff className="size-4.5" /> : <Eye className="size-4.5" />}
          </button>
        )}
      </div>
    </Wrap>
  );
}

export function Textarea({ label, hint, error, className, optional, ...rest }: FieldProps & React.TextareaHTMLAttributes<HTMLTextAreaElement>) {
  const id = useId();
  return (
    <Wrap id={rest.id || id} {...{ label, hint, error, className, optional }}>
      <textarea id={rest.id || id} aria-invalid={!!error || undefined}
        className={cn(control, "min-h-24 py-2.5", error ? "border-rose-300" : "border-slate-200")} {...rest} />
    </Wrap>
  );
}

export function Select({ label, hint, error, className, optional, children, ...rest }: FieldProps & React.SelectHTMLAttributes<HTMLSelectElement>) {
  const id = useId();
  return (
    <Wrap id={rest.id || id} {...{ label, hint, error, className, optional }}>
      <select id={rest.id || id} className={cn(control, "h-11 pr-8", error ? "border-rose-300" : "border-slate-200")} {...rest}>
        {children}
      </select>
    </Wrap>
  );
}
