import { useEffect, useRef, useState } from "react";
import { useUsage } from "../hooks/useUsage";
import "./usage.css";

const ROLE_LABEL = { primary: "Primary", secondary: "Secondary", fallback1: "Fallback 1", fallback2: "Fallback 2" };
const ROLE_NOTE = {
  primary: "Everyday chat",
  secondary: "Heavier tasks",
  fallback1: "Backup",
  fallback2: "Backup",
};
const STATUS = {
  ready: { label: "Ready", tone: "ok" },
  near_limit: { label: "Near limit", tone: "warn" },
  rate_limited: { label: "Pausing briefly", tone: "wait" },
  cooling_down: { label: "Cooling down", tone: "wait" },
  exhausted: { label: "Limit reached", tone: "bad" },
  discontinued: { label: "Discontinued", tone: "gone" },
  blocked: { label: "Blocked", tone: "bad" },
  no_key: { label: "Not set up", tone: "off" },
};

const fmtNum = (n) => (n >= 10_000 ? `${Math.round(n / 1000)}k` : n >= 1000 ? `${(n / 1000).toFixed(1)}k` : String(n));

function fmtIn(epochSeconds, now) {
  const s = Math.max(0, Math.round(epochSeconds - now / 1000));
  if (s < 60) return `${s}s`;
  const mins = Math.round(s / 60); // round once, so 2h 59.9m can never print as "2h 60m"
  if (mins < 60) return `${mins}m`;
  const h = Math.floor(mins / 60);
  const m = mins % 60;
  return m ? `${h}h ${m}m` : `${h}h`;
}

function fmtAgo(epochSeconds, now) {
  const s = Math.max(0, Math.round(now / 1000 - epochSeconds));
  if (s < 20) return "just now";
  if (s < 3600) return `${Math.max(1, Math.round(s / 60))} min ago`;
  if (s < 86400) return `${Math.round(s / 3600)} h ago`;
  return `${Math.round(s / 86400)} d ago`;
}

const tzName = (tz) => (tz === "America/Los_Angeles" ? "Pacific" : tz);

function Meter({ label, used, limit }) {
  const pct = Math.min(100, Math.round((used / limit) * 100));
  const tone = pct >= 100 ? "bad" : pct >= 90 ? "warn" : "ok";
  return (
    <div className="u-meter-row">
      <div className="u-meter-text">
        <span>{label}</span>
        <span className="u-num">
          {fmtNum(used)} / {fmtNum(limit)}
        </span>
      </div>
      <div
        className="u-meter"
        role="meter"
        aria-label={label}
        aria-valuemin={0}
        aria-valuemax={limit}
        aria-valuenow={Math.min(used, limit)}
      >
        <span className={`u-fill ${tone}`} style={{ width: `${pct}%` }} />
      </div>
    </div>
  );
}

function Catalog({ catalog, now }) {
  if (!catalog) return null;
  const { listed, note, checked_at: at } = catalog;
  const verdict = listed === true ? "Model check: still offered" : listed === false ? "Model check: no longer offered" : "Model check: couldn't tell";
  return (
    <p className={`u-catalog ${listed === true ? "ok" : listed === false ? "bad" : ""}`}>
      <b>{verdict}</b> · {note} · {fmtAgo(at, now)}
    </p>
  );
}

function ProviderCard({ p, now }) {
  const st = STATUS[p.status] ?? { label: p.status, tone: "off" };
  const off = p.status === "no_key";
  const hasMinute = p.requests_per_minute_limit || p.tokens_per_minute_limit;
  return (
    <li className={`u-card ${off ? "is-off" : ""} ${p.discontinued ? "is-gone" : ""}`}>
      <div className="u-head">
        <div>
          <p className="u-role">
            {ROLE_LABEL[p.role]} <span>· {ROLE_NOTE[p.role]}</span>
          </p>
          <h3 className="u-name">{p.name}</h3>
          <p className="u-model">{p.model}</p>
        </div>
        <span className={`u-chip ${st.tone}`}>
          <i aria-hidden="true" />
          {st.label}
        </span>
      </div>

      {!off && (
        <>
          {/* Daily requests */}
          {p.requests_limit ? (
            <Meter label="Requests today" used={p.requests_used} limit={p.requests_limit} />
          ) : (
            <p className="u-line">
              Requests today <b className="u-num">{p.requests_used}</b> <span>(no daily limit set)</span>
            </p>
          )}

          {/* Per minute: only what is actually configured */}
          {hasMinute && (
            <>
              {p.requests_per_minute_limit && (
                <Meter label="Requests this minute" used={p.requests_last_minute} limit={p.requests_per_minute_limit} />
              )}
              {p.tokens_per_minute_limit && (
                <Meter label="Tokens this minute" used={p.tokens_last_minute} limit={p.tokens_per_minute_limit} />
              )}
            </>
          )}

          {/* Daily tokens: a bar only when a daily token limit exists (Gemini has none) */}
          {p.tokens_limit ? (
            <Meter label="Tokens today" used={p.tokens_used} limit={p.tokens_limit} />
          ) : (
            <p className="u-line">
              Tokens today <b className="u-num">{fmtNum(p.tokens_used)}</b>
              {p.token_limit_unset && <span> · no token limit set</span>}
            </p>
          )}

          <p className="u-line">
            {p.tokens_remaining != null && (
              <>
                Tokens left <b className="u-num">{fmtNum(p.tokens_remaining)}</b> ·{" "}
              </>
            )}
            Resets in <b className="u-num">{fmtIn(p.resets_at, now)}</b>{" "}
            <span>({tzName(p.reset_tz)} midnight)</span>
          </p>

          {p.reported && (
            <p className="u-line">
              Provider reports{" "}
              {p.reported.remaining_requests != null && (
                <b className="u-num">{fmtNum(p.reported.remaining_requests)} requests</b>
              )}
              {p.reported.remaining_requests != null && p.reported.remaining_tokens != null && " and "}
              {p.reported.remaining_tokens != null && (
                <b className="u-num">{fmtNum(p.reported.remaining_tokens)} tokens</b>
              )}{" "}
              left
            </p>
          )}

          <Catalog catalog={p.catalog} now={now} />
        </>
      )}

      {p.status !== "ready" && (p.status_reason || p.last_error) && (
        <p className="u-note">
          {p.status_reason}
          {p.available_at && p.status !== "blocked" && p.status !== "discontinued" ? ` · back in ${fmtIn(p.available_at, now)}` : ""}
          {p.last_error && <span className="u-err">{p.last_error}</span>}
        </p>
      )}
    </li>
  );
}

export default function UsagePanel({ open, onClose }) {
  const { data, error, check, checking } = useUsage(open);
  const [now, setNow] = useState(() => Date.now());
  const closeRef = useRef(null);

  // Keep countdowns fresh while the panel is open (no network involved).
  useEffect(() => {
    if (!open) return undefined;
    setNow(Date.now());
    const t = setInterval(() => setNow(Date.now()), 15_000);
    return () => clearInterval(t);
  }, [open, data]);

  useEffect(() => {
    if (!open) return undefined;
    closeRef.current?.focus();
    const onKey = (e) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  if (!open) return null;

  const order = ["primary", "secondary", "fallback1", "fallback2"];
  const providers = data ? [...data.providers].sort((a, b) => order.indexOf(a.role) - order.indexOf(b.role)) : [];
  const live = providers.filter((p) => p.status !== "no_key");
  const readyCount = live.filter((p) => p.status === "ready" || p.status === "near_limit").length;

  return (
    <div className="u-overlay" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <aside className="u-panel select-text" role="dialog" aria-modal="true" aria-labelledby="u-title">
        <header className="u-top">
          <div>
            <h2 id="u-title">Providers</h2>
            <p className="u-sub">
              {data
                ? `${readyCount} of ${live.length} available · next reset in ${data.next_reset_at ? fmtIn(data.next_reset_at, now) : "—"}`
                : "Loading…"}
            </p>
          </div>
          <button ref={closeRef} className="u-close" onClick={onClose} aria-label="Close providers panel">
            <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round">
              <path d="M6 6l12 12M18 6L6 18" />
            </svg>
          </button>
        </header>

        <div className="u-actions">
          <button className="u-btn" onClick={check} disabled={checking}>
            {checking ? "Checking…" : "Check models"}
          </button>
          <span className="u-hint">Looks up each model in its provider's list. Uses no chat quota.</span>
        </div>

        {error && <p className="u-error">{error}</p>}

        <ul className="u-list">
          {providers.map((p) => (
            <ProviderCard key={p.id} p={p} now={now} />
          ))}
        </ul>

        <p className="u-foot">
          Archon only uses free tiers and switches provider before a limit is hit. Counts are kept on this
          server; some numbers are estimates until a provider reports its own.
        </p>
      </aside>
    </div>
  );
}
