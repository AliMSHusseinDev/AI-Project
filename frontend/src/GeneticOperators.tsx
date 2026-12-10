import { useId, useState } from "react";
import { NumberField } from "./Controls";

export const operatorControls = [
  ["parent_selection", "Parent Selection", [
    ["tournament", "Tournament Selection"],
    ["roulette", "Roulette Wheel Selection"],
    ["rank", "Rank Selection"],
  ]],
  ["crossover", "Crossover", [
    ["geographic", "Geographic Crossover"],
    ["single_point", "Single-point Crossover"],
    ["two_point", "Two-point Crossover"],
    ["uniform", "Uniform Crossover"],
  ]],
  ["mutation", "Mutation", [
    ["mixed", "Add / Remove / Move"],
    ["add", "Add Sensor"],
    ["remove", "Remove Sensor"],
    ["move", "Move Sensor"],
  ]],
  ["survivor_selection", "Survivor Selection", [
    ["generational", "Generational Replacement"],
    ["fitness", "Fitness-based Selection"],
    ["age", "Age-based Selection"],
  ]],
] as const;

type Operator = typeof operatorControls[number];
type OperatorSettings = { [O in Operator as O[0]]: O[2][number][0] } & {
  elitism: boolean;
  elites: number;
};
export type OptimizationSettings = OperatorSettings & {
  seed: number;
  budget: number;
  population: number;
  generations: number;
  local_fraction: number;
  local_budget_fraction: number;
};

export const operatorDefaults = {
  parent_selection: "tournament",
  crossover: "geographic",
  mutation: "mixed",
  survivor_selection: "generational",
  elitism: true,
  elites: 2,
} satisfies OperatorSettings;

function SearchableSelect({
  label, options, value, disabled, change,
}: {
  label: string;
  options: readonly (readonly [string, string])[];
  value: string;
  disabled: boolean;
  change: (value: string) => void;
}) {
  const id = useId();
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [highlight, setHighlight] = useState(0);
  const selected = options.find(([key]) => key === value)?.[1] ?? "";
  const search = query.trim().toLowerCase();
  const matches = options
    .filter(([, text]) => text.toLowerCase().includes(search))
    .sort(([, a], [, b]) =>
      Number(b.toLowerCase().startsWith(search)) - Number(a.toLowerCase().startsWith(search)));
  const expanded = open && !disabled;
  function choose(key: string) {
    change(key);
    setOpen(false);
  }
  function show() {
    setQuery("");
    setHighlight(0);
    setOpen(true);
  }
  return (
    <div className="operator-picker" onBlur={(e) => {
      if (!e.currentTarget.contains(e.relatedTarget)) setOpen(false);
    }}>
      <label htmlFor={id}>{label}</label>
      <input
        id={id}
        role="combobox"
        aria-autocomplete="list"
        aria-expanded={expanded}
        aria-controls={expanded ? id + "-list" : undefined}
        aria-activedescendant={expanded && matches[highlight] ? id + "-" + highlight : undefined}
        autoComplete="off"
        disabled={disabled}
        value={expanded ? query : selected}
        placeholder={selected}
        onFocus={show}
        onClick={() => { if (!expanded) show(); }}
        onChange={(e) => {
          setOpen(true);
          setQuery(e.target.value);
          setHighlight(0);
        }}
        onKeyDown={(e) => {
          if (e.key === "Escape" && expanded) {
            e.stopPropagation();
            setOpen(false);
          } else if (e.key === "ArrowDown" || e.key === "ArrowUp") {
            e.preventDefault();
            if (!expanded) show();
            else setHighlight(Math.max(0, Math.min(matches.length - 1,
              highlight + (e.key === "ArrowDown" ? 1 : -1))));
          } else if (e.key === "Enter" && expanded) {
            e.preventDefault();
            if (matches[highlight]) choose(matches[highlight][0]);
          }
        }}
      />
      {expanded && (
        <ul id={id + "-list"} role="listbox" aria-label={label}>
          {matches.length === 0 && <li role="presentation">No matching options</li>}
          {matches.map(([key, text], index) => (
            <li key={key} id={id + "-" + index} role="option" aria-selected={key === value}
              className={index === highlight ? "highlight" : undefined}
              onMouseDown={(e) => e.preventDefault()} onClick={() => choose(key)}>
              {text}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

export function GeneticOperators({
  settings, disabled, update,
}: {
  settings: OptimizationSettings;
  disabled: boolean;
  update: (patch: Partial<OptimizationSettings>) => void;
}) {
  return (
    <details className="genetic-operators">
      <summary>Genetic Operators</summary>
      <div className="two">
        {operatorControls.map(([key, label, options]) => (
          <SearchableSelect key={key} label={label} options={options} value={settings[key]}
            disabled={disabled} change={(value) => update({ [key]: value })} />
        ))}
        <label className="row">
          <input type="checkbox" checked={settings.elitism} disabled={disabled}
            onChange={(e) => update({ elitism: e.target.checked })} />
          Enable Elitism
        </label>
        <NumberField label="Elite Count" min={0} max={settings.population - 1}
          value={settings.elites} disabled={disabled || !settings.elitism}
          set={(elites) => update({ elites })} />
      </div>
      <button type="button" disabled={disabled} onClick={() => update(operatorDefaults)}>
        Reset to Defaults
      </button>
    </details>
  );
}
