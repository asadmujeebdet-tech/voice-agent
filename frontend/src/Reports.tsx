import { useState } from "react";
import { ArrowRight, AudioLines, Info } from "lucide-react";
import {
  type Report,
  type Resource,
  metrics,
  mediationMetrics,
  source,
  label,
} from "./api";
function Chart({ items }: { items: Report["series"] }) {
  const [hover, set] = useState<number | null>(null);
  const vals = items.flatMap((i) => (i.y === null ? [] : [i.y]));
  if (!vals.length) return null;
  const min = Math.min(...vals),
    max = Math.max(...vals);
  const x = (i: number) =>
    items.length === 1 ? 400 : 8 + (784 * i) / (items.length - 1);
  const y = (v: number) =>
    max === min ? 82 : 145 - (125 * (v - min)) / (max - min);
  let path = "";
  items.forEach((d, i) => {
    if (d.y !== null)
      path +=
        (i > 0 && items[i - 1].y !== null ? "L" : "M") + x(i) + " " + y(d.y);
  });
  const item = items[hover ?? items.length - 1];
  return (
    <div className="chart">
      <div className="flex justify-between">
        <b>Daily trend</b>
        <span>
          {item?.date}　{item?.value}
        </span>
      </div>
      <svg
        viewBox="0 0 800 165"
        preserveAspectRatio="none"
        role="img"
        aria-label="Daily trend, see daily details for values"
        onMouseLeave={() => set(null)}
        onMouseMove={(e) => {
          const r = e.currentTarget.getBoundingClientRect();
          set(
            Math.max(
              0,
              Math.min(
                items.length - 1,
                Math.round(
                  ((((e.clientX - r.left) / r.width) * 800 - 8) / 784) *
                    (items.length - 1),
                ),
              ),
            ),
          );
        }}
      >
        {[20, 62, 104, 145].map((n) => (
          <path
            key={n}
            d={"M0 " + n + "H800"}
            stroke="#263342"
            strokeDasharray="4 6"
          />
        ))}
        <path d={path} stroke="#44dece" strokeWidth="2.8" fill="none" />
        {items.map((d, i) =>
          d.y === null ? null : (
            <circle
              key={i}
              cx={x(i)}
              cy={y(d.y)}
              r={hover === i ? 6 : d.flag ? 5 : items.length > 50 ? 1.6 : 3.5}
              fill={d.flag ? "#ffae68" : "#67eed8"}
            />
          ),
        )}
      </svg>
      <div className="flex justify-between">
        <small>{items[0].date}</small>
        <small>{items.at(-1)?.date}</small>
      </div>
    </div>
  );
}
export function Result({
  r,
  speak,
}: {
  r: Report;
  speak: (r: Report) => void;
}) {
  if (r.type === "message")
    return (
      <article className="panel results space-y-4">
        <div className="between">
          <span className="eyebrow">{r.source}</span>
          <button
            className="icon"
            title="Speak answer"
            onClick={() => speak(r)}
          >
            <AudioLines />
          </button>
        </div>
        <p dir="auto">{r.answer}</p>
      </article>
    );
  const p = r.plan;
  return (
    <article className="panel results space-y-4">
      <header className="flex items-center justify-between gap-2">
        <div>
          <div className="eyebrow">
            {r.source}　/　{label(p.metric)}　/　{p.group}
          </div>
          <h3 dir="auto">{r.answer}</h3>
        </div>
        <button className="icon" title="Speak answer" onClick={() => speak(r)}>
          <AudioLines />
        </button>
      </header>
      <div className="meta">
        {r.identity} · {r.resource} ({r.id}) · {r.zone}
        <br />
        {r.range}
        {r.comparison ? " vs " + r.comparison : ""} · Retrieved{" "}
        {new Date(r.fetched).toLocaleString()}
      </div>
      <div className="cards">
        {r.multi_tasks?.length
          ? r.multi_tasks.map((task) => (
              <div className="stat" key={task.source + "-" + task.metric}>
                <small>
                  {source[task.source] || task.source} · {label(task.metric)}
                </small>
                <h3>{task.value}</h3>
                <small>
                  {task.date_range}
                  {task.comparison_range ? " vs " + task.comparison_range : ""}
                </small>
                {task.prior_value !== "—" && (
                  <small>Prior {task.prior_value}</small>
                )}
                {task.status === "partial" && <small>Partial coverage</small>}
              </div>
            ))
          : r.cards.map((c) => (
              <div className="stat" key={c.key}>
                <small>{label(c.key)}</small>
                <h3>{c.value}</h3>
                {r.comparison && (
                  <small>
                    Prior {c.prior}
                    <br />Δ {c.delta} · {c.change}
                  </small>
                )}
              </div>
            ))}
      </div>
      {r.ranking.length > 0 && (
        <div className="scroll">
          <table>
            <thead>
              <tr>
                <th>{label(p.group)}</th>
                <th>{label(p.metric)}</th>
                {r.comparison && (
                  <>
                    <th>Prior</th>
                    <th>Change</th>
                  </>
                )}
              </tr>
            </thead>
            <tbody>
              {r.ranking.map((a) => (
                <tr key={a.id}>
                  <td>
                    {a.name}
                    {a.id !== a.name && <small> · {a.id}</small>}
                  </td>
                  <td>{a.value}</td>
                  {r.comparison && (
                    <>
                      <td>{a.prior}</td>
                      <td>{a.change}</td>
                    </>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {r.series.length > 0 && (
        <>
          <Chart items={r.series} />
          <details open={p.action === "anomaly"}>
            <summary>Daily details · {label(p.metric)}</summary>
            <div className="scroll">
              <table>
                <thead>
                  <tr>
                    <th>Date</th>
                    <th>Value</th>
                    <th>Daily Δ</th>
                    <th>Change</th>
                    <th>Outlier</th>
                  </tr>
                </thead>
                <tbody>
                  {r.series.map((d) => (
                    <tr key={d.date}>
                      <td>{d.date}</td>
                      <td>{d.value}</td>
                      <td>{d.delta}</td>
                      <td>{d.change}</td>
                      <td>
                        {d.flag === null ? "—" : d.flag ? "Flagged" : "No"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </details>
        </>
      )}
      {r.portfolio?.map((bucket) => (
        <section
          className="panel space-y-3"
          key={(bucket.source || "source") + "-" + bucket.currency}
        >
          <h3>
            {bucket.source || "Currency"} subtotal · {bucket.currency}
          </h3>
          <div className="cards">
            {bucket.cards.map((c) => (
              <div className="stat" key={c.key}>
                <small>{label(c.key)}</small>
                <h3>{c.value}</h3>
                {c.prior !== "—" && (
                  <small>
                    Prior {c.prior} · {c.change}
                  </small>
                )}
              </div>
            ))}
          </div>
          {bucket.top_account && (
            <p>
              Top account by {label(bucket.top_account.metric)}:{" "}
              <b>{bucket.top_account.name}</b> · {bucket.top_account.value}
            </p>
          )}
          <div className="scroll">
            <table>
              <thead>
                <tr>
                  <th>Account</th>
                  <th>Result</th>
                  <th>Time zone</th>
                  <th>Range</th>
                </tr>
              </thead>
              <tbody>
                {bucket.accounts.map((a) => (
                  <tr key={a.id}>
                    <td>
                      {a.name} · {a.id}
                    </td>
                    <td>
                      <span dir="auto">{a.answer}</span>
                      {!!a.ranking?.length && (
                        <details>
                          <summary>Breakdown</summary>
                          {a.ranking.map((x) => (
                            <p key={x.id}>
                              {x.name} · {x.value}
                            </p>
                          ))}
                        </details>
                      )}
                    </td>
                    <td>{a.zone}</td>
                    <td>
                      {a.range} {a.comparison && "vs " + a.comparison}
                      <small>
                        {a.fetched && new Date(a.fetched).toLocaleString()}
                      </small>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      ))}
      {r.warnings.map((w) => (
        <div className="note" key={w}>
          <Info size={15} />
          {w}
        </div>
      ))}
    </article>
  );
}
type Props = {
  page: string;
  resource?: Resource;
  report: (plan: object) => void;
  connect: () => void;
  busy: boolean;
};
export function Filters({ page, resource: r, report, connect, busy }: Props) {
  const group =
    page === "Apps"
      ? "app"
      : page === "Campaigns"
        ? "campaign"
        : page === "Mediation"
          ? "mediation"
          : "total";
  const [period, setPeriod] = useState("last7");
  const [metric, setMetric] = useState("");
  const [compare, setCompare] = useState("none");
  if (
    !r ||
    (group === "campaign" && r.source === "admob") ||
    (group === "mediation" && r.source !== "admob")
  )
    return (
      <section className="panel space-y-4">
        <h3>Choose a reporting account</h3>
        <p>
          Select {group === "campaign" ? "GA4 or Google Ads" : "a source"} in
          the top bar. Each report uses one account and one currency.
        </p>
        <button onClick={connect} className="primary">
          Google Accounts <ArrowRight />
        </button>
      </section>
    );
  const tool = period === "now" ? "realtime" : r.source;
  return (
    <form
      className="panel space-y-5"
      onSubmit={(e) => {
        e.preventDefault();
        const fields = Object.fromEntries(new FormData(e.currentTarget));
        report({
          ...fields,
          tool,
          group,
          action: group === "total" ? "trend" : "rank",
          ...(period === "now" ? { action: "summary" } : {}),
        });
      }}
    >
      <div className="flex gap-4 flex-wrap items-end">
        <label>
          Metric
          <select
            name="metric"
            value={metric || metrics[tool][0]}
            onChange={(e) => setMetric(e.target.value)}
          >
            {(group === "mediation" ? mediationMetrics : metrics[tool]).map(
              (m) => (
                <option key={m} value={m}>
                  {label(m)}
                </option>
              ),
            )}
          </select>
        </label>
        <label>
          Period
          <select
            name="period"
            value={period}
            onChange={(e) => {
              setPeriod(e.target.value);
              setMetric("");
              setCompare("none");
            }}
          >
            {Object.entries({
              last7: "Last 7 days",
              today: "Today",
              yesterday: "Yesterday",
              last28: "Last 28 days",
              last30: "Last 30 days",
              this_week: "This week",
              last_week: "Last week",
              this_month: "This month",
              last_month: "Last month",
              custom: "Custom",
              ...(group === "total" && r.source === "ga4"
                ? { now: "Realtime" }
                : {}),
            }).map(([v, l]) => (
              <option key={v} value={v}>
                {l}
              </option>
            ))}
          </select>
        </label>
        {period === "custom" && (
          <>
            <label>
              Start
              <input name="start" type="date" required />
            </label>
            <label>
              End
              <input name="end" type="date" required />
            </label>
          </>
        )}
        {period !== "now" && (
          <label>
            Compare with
            <select
              name="compare"
              value={compare}
              onChange={(e) => setCompare(e.target.value)}
            >
              <option value="none">No comparison</option>
              <option value="previous">Previous period</option>
              <option value="week">Week earlier</option>
              <option value="month">Month earlier</option>
              <option value="custom">Custom dates</option>
            </select>
          </label>
        )}
        {compare === "custom" && (
          <>
            <label>
              Prior start
              <input name="compare_start" type="date" required />
            </label>
            <label>
              Prior end
              <input name="compare_end" type="date" required />
            </label>
          </>
        )}
        {group !== "total" && (
          <>
            <label>
              Filter
              <input name="match" placeholder="Unique name or ID" />
            </label>
            <label>
              Order
              <select name="order">
                <option value="high">Highest first</option>
                <option value="low">Lowest first</option>
              </select>
            </label>
          </>
        )}
        <button disabled={busy} className="primary">
          Run report <ArrowRight />
        </button>
      </div>
      <small>
        {source[r.source]} · {r.zone} · {r.currency}{" "}
        {group !== "total" && " · Up to 10 results"}
      </small>
    </form>
  );
}
