import { useState } from "react";

export function Num({
  label,
  value,
  change,
  min,
  max,
  step = 1,
  positive,
  help,
}: {
  label: string;
  value: number;
  change: (value: number) => void;
  min?: number;
  max?: number;
  step?: number;
  positive?: boolean;
  help?: string;
}) {
  const [draft, setDraft] = useState<string | null>(null);
  return (
    <label className="field">
      {label}
      <input
        type="number"
        aria-label={label}
        min={min ?? (positive ? 0 : undefined)}
        max={max}
        step={step}
        value={draft ?? (Number.isFinite(value) ? value : "")}
        onFocus={(e) => setDraft(e.currentTarget.value)}
        onBlur={() => setDraft(null)}
        onKeyDown={(e) => {
          if (e.key === "Enter") e.currentTarget.blur();
        }}
        onChange={(e) => {
          const input = e.currentTarget;
          setDraft(input.value);
          const n = input.valueAsNumber;
          if (
            Number.isFinite(n) &&
            (!positive || n > 0) &&
            (min === undefined || n >= min) &&
            (max === undefined || n <= max)
          )
            change(n);
        }}
      />
      {help && <small className="field-help">{help}</small>}
    </label>
  );
}
