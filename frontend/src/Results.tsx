import {
  AreaChart,
  Area,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
  ResponsiveContainer,
} from "recharts";
import { Download, ChartNoAxesCombined } from "lucide-react";
import type { Result } from "./types";
import { operatorControls } from "./GeneticOperators";
const fields: [string, (r: Result) => string | number][] = [
  ["Solution status", (r) => (r.feasible ? "Feasible" : "Infeasible")],
  ["Active sensors", (r) => r.count],
  ["Monitoring mode", (r) => r.monitoring_mode],
  [
    "Covered / required points",
    (r) => r.monitoring_count - r.holes.length + " / " + r.monitoring_count,
  ],
  ["Monitoring coverage", (r) => r.coverage.toFixed(2) + "%"],
  ["Connectivity", (r) => r.connectivity.toFixed(2) + "%"],
  ["Disconnected sensors", (r) => r.unreachable.length],
  ["Execution time", (r) => r.seconds.toFixed(4) + " s"],
  ["Unique fitness evaluations", (r) => r.evaluations],
  ["Evaluation budget", (r) => r.settings.budget],
  ["Initialization evaluations", (r) => r.initial_evaluations],
  ["Generations completed", (r) => r.generations],
  ["Termination reason", (r) => r.termination],
  ["Best cost", (r) => r.cost],
  ["MA local evaluations", (r) => r.algorithm === "MA" ? r.local.evaluations : "—"],
  ["MA local share", (r) =>
    r.algorithm === "MA" ? (100 * r.local.share).toFixed(2) + "%" : "—"],
  [
    "MA local improvements",
    (r) => (r.algorithm === "MA" ? r.local.improvements : "—"),
  ],
];
const parameterFields: [string, (r: Result) => string | number][] = [
  ["Algorithm seed", (r) => r.settings.seed],
  ["Population", (r) => r.settings.population],
  ["Generation limit", (r) => r.settings.generations],
  ...operatorControls.map(([key, label, choices]): [string, (r: Result) => string] => [
    label, (r) => choices.find(([value]) => value === r.settings[key])?.[1] ?? "",
  ]),
  ["Elitism", (r) => r.settings.elitism ? "Enabled" : "Disabled"],
  ["Elite count", (r) => r.settings.elitism ? r.settings.elites : 0],
  ["Local fraction", (r) => r.algorithm === "MA" ? r.settings.local_fraction : "—"],
  ["Local Search Budget Fraction", (r) => r.algorithm === "MA" ? r.settings.local_budget_fraction : "—"],
  ["Local search evaluation cap", (r) => r.algorithm === "MA" ? r.local.budget : "—"],
];

function Convergence({
  data,
  methods,
  axis,
  partial,
}: {
  data: Record<string, number | undefined>[];
  methods: string[];
  axis: "evaluations" | "generation";
  partial?: number;
}) {
  const byGeneration = axis === "generation";
  const axisLabel = byGeneration ? "Generation checkpoint" : "Unique fitness evaluations";
  return (
    <div className="chart">
      <ResponsiveContainer width="100%" height={240}>
        <AreaChart data={data} margin={{ bottom: 8, left: 8, right: 12 }}>
          <CartesianGrid strokeDasharray="3 3" />
          <XAxis
            dataKey={axis}
            type="number"
            domain={byGeneration ? [0, "dataMax"] : [1, "dataMax"]}
            allowDecimals={false}
            label={{ value: axisLabel, position: "insideBottom", offset: -5 }}
            height={38}
          />
          <YAxis width={64} domain={["auto", "auto"]}
            label={{ value: "Best cost", angle: -90, position: "insideLeft" }} />
          <Tooltip labelFormatter={(value) =>
            byGeneration && value === partial
              ? `Generation ${value} (partial)`
              : `${axisLabel}: ${value}`
          } />
          {methods.length > 1 && <Legend verticalAlign="top" height={24} />}
          {methods.map((method) => (
            <Area key={method} type="stepAfter" dataKey={method}
              stroke={method === "MA" ? "#a76934" : "#167461"}
              fill={method === "MA" ? "#eedbc7" : "#d8ebe2"}
              fillOpacity={0.3} isAnimationActive={false} />
          ))}
        </AreaChart>
      </ResponsiveContainer>
    </div>
  );
}
export function Results({
  results,
  format,
  setFormat,
  download,
}: {
  results: Result[];
  format: string;
  setFormat: (s: string) => void;
  download: () => void;
}) {
  const data = Array.from(
    { length: Math.max(0, ...results.map((r) => r.evaluations)) },
    (_, i) => Object.fromEntries([
      ["evaluations", i + 1],
      ...results.map((r) => [r.algorithm, r.evaluation_history[i]]),
    ]),
  );
  return (
    <section className="panel report">
      <div className="section-heading">
        <h2>
          <ChartNoAxesCombined />
          Best found solutions
        </h2>
      </div>
      {results.length ? (
        <>
          <table>
            <thead>
              <tr>
                <th>Metric</th>
                {results.map((r) => (
                  <th key={r.algorithm}>{r.algorithm}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {fields.map(([label, get]) => (
                <tr key={label}>
                  <td>{label}</td>
                  {results.map((r) => (
                    <td key={r.algorithm}>{get(r)}</td>
                  ))}
                </tr>
              ))}
              <tr><th colSpan={results.length + 1} scope="rowgroup">Run settings</th></tr>
              {parameterFields.map(([label, get]) => (
                <tr key={label}>
                  <td>{label}</td>
                  {results.map((r) => <td key={r.algorithm}>{get(r)}</td>)}
                </tr>
              ))}
            </tbody>
          </table>
          <h3>Convergence by evaluation</h3>
          <p className="hint">
            Lower cost is better. The curves include initialization and end at each method’s last new score.
          </p>
          <Convergence data={data} methods={results.map((r) => r.algorithm)} axis="evaluations" />
          {results.map((r) => (
            <section key={r.algorithm}>
              <h3>{r.algorithm} performance by generation</h3>
              <p className="hint">
                {r.generations} completed · {r.termination}.
                {r.history.at(-1)?.partial && " The last checkpoint is a partial generation."}
              </p>
              <Convergence axis="generation" methods={[r.algorithm]}
                data={r.history.map((h) => ({ generation: h.generation, [r.algorithm]: h.cost }))}
                partial={r.history.find((h) => h.partial)?.generation} />
            </section>
          ))}
        </>
      ) : (
        <p>
          Run GA, MA, or a comparison in the environment to see measured results
          here.
        </p>
      )}
      <div className="row">
        <select
          aria-label="Comparison export format"
          value={format}
          onChange={(e) => setFormat(e.target.value)}
        >
          {["csv", "pdf", "png"].map((f) => (
            <option key={f} value={f}>
              {f.toUpperCase()}
            </option>
          ))}
        </select>
        <button
          className="primary"
          disabled={results.length !== 2}
          onClick={download}
        >
          <Download />
          Download Comparison
        </button>
      </div>
    </section>
  );
}
