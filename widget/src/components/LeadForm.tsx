import { useRef, useState, type FormEvent } from "react";
import type { LeadFields } from "../api/types";
import type { LeadResult } from "../hooks/useChat";
import { validateEmail, validateName, validatePhone } from "../validation";

type Field = "full_name" | "email" | "contact_number";

const META: Record<
  Field,
  { label: string; type: string; autoComplete: string; inputMode?: "tel" | "email"; check: (v: string) => string | null }
> = {
  full_name: { label: "Full name", type: "text", autoComplete: "name", check: validateName },
  email: { label: "Email", type: "email", autoComplete: "email", inputMode: "email", check: validateEmail },
  contact_number: { label: "Contact number", type: "tel", autoComplete: "tel", inputMode: "tel", check: validatePhone },
};

interface Props {
  missing: Field[];
  sending: boolean;
  onSubmit: (fields: LeadFields) => Promise<LeadResult>;
  onDismiss: () => void;
}

export function LeadForm({ missing, sending, onSubmit, onDismiss }: Props) {
  const [values, setValues] = useState<Record<string, string>>({});
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [formError, setFormError] = useState<string | null>(null);
  const refs = useRef<Record<string, HTMLInputElement | null>>({});

  const focusFirstError = (errs: Record<string, string>) => {
    const first = missing.find((f) => errs[f]);
    if (first) refs.current[first]?.focus();
  };

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (sending) return;
    const local: Record<string, string> = {};
    for (const f of missing) {
      const msg = META[f].check(values[f] ?? "");
      if (msg) local[f] = msg;
    }
    setErrors(local);
    setFormError(null);
    if (Object.keys(local).length) {
      focusFirstError(local);
      return;
    }
    const fields: LeadFields = {};
    for (const f of missing) fields[f] = (values[f] ?? "").trim();
    const result = await onSubmit(fields);
    if (!result.ok) {
      setErrors(result.fieldErrors);
      setFormError(result.formError);
      focusFirstError(result.fieldErrors);
    }
  };

  return (
    <form className="mc-lead" onSubmit={submit} noValidate aria-label="Contact details">
      <p className="mc-lead-title">Share your details so the team can follow up</p>
      {missing.map((f) => {
        const m = META[f];
        const id = `mc-lead-${f}`;
        return (
          <div className="mc-field" key={f}>
            <label htmlFor={id}>{m.label}</label>
            <input
              id={id}
              ref={(el) => {
                refs.current[f] = el;
              }}
              type={m.type}
              inputMode={m.inputMode}
              autoComplete={m.autoComplete}
              value={values[f] ?? ""}
              maxLength={f === "email" ? 320 : f === "contact_number" ? 50 : 200}
              aria-invalid={errors[f] ? true : undefined}
              aria-describedby={errors[f] ? `${id}-err` : undefined}
              onChange={(e) => {
                setValues((v) => ({ ...v, [f]: e.target.value }));
                if (errors[f]) setErrors((x) => ({ ...x, [f]: "" }));
              }}
            />
            {errors[f] && (
              <p className="mc-field-error" id={`${id}-err`}>
                {errors[f]}
              </p>
            )}
          </div>
        );
      })}
      {formError && (
        <p className="mc-field-error" role="alert">
          {formError}
        </p>
      )}
      <div className="mc-lead-actions">
        <button type="submit" className="mc-primary" disabled={sending}>
          {sending ? "Sending" : "Send my details"}
        </button>
        <button type="button" className="mc-quiet" onClick={onDismiss}>
          Not now
        </button>
      </div>
    </form>
  );
}
