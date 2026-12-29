import { useCallback, useEffect, useState } from "react";
import { ApiError, UNAUTHORIZED_EVENT } from "../lib/api";
const REFRESH_MS = 10_000;

/**
 * Loads /api/usage while `active` is true, and only then.
 * Closed panel = zero requests. Polling also pauses while the browser tab is hidden.
 * The endpoint reads local counters, so refreshing never spends provider quota.
 *
 * check() asks the backend to verify that each configured model is still offered
 * (a model-list lookup, not a chat request). It only runs when you press the button.
 */
export function useUsage(active) {
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const [checking, setChecking] = useState(false);

  useEffect(() => {
    if (!active) return undefined;
    let timer;
    let controller;

    const load = async () => {
      if (document.visibilityState === "hidden") return;
      controller?.abort();
      controller = new AbortController();
      try {
        const res = await fetch("/api/usage", { signal: controller.signal, credentials: "same-origin" });
        if (res.status === 401) window.dispatchEvent(new Event(UNAUTHORIZED_EVENT));
        if (!res.ok) throw new ApiError(res.status, `HTTP ${res.status}`);
        setData(await res.json());
        setError(null);
      } catch (e) {
        if (e.name !== "AbortError") setError("Can't reach the Archon server.");
      }
    };

    load();
    timer = setInterval(load, REFRESH_MS);
    document.addEventListener("visibilitychange", load);
    return () => {
      clearInterval(timer);
      controller?.abort();
      document.removeEventListener("visibilitychange", load);
    };
  }, [active]);

  const check = useCallback(async () => {
    setChecking(true);
    try {
      const res = await fetch("/api/usage/check", { method: "POST", credentials: "same-origin" });
      if (res.status === 401) window.dispatchEvent(new Event(UNAUTHORIZED_EVENT));
      if (!res.ok) throw new ApiError(res.status, `HTTP ${res.status}`);
      setData(await res.json());
      setError(null);
    } catch {
      setError("Couldn't run the model check. Is the backend up to date?");
    } finally {
      setChecking(false);
    }
  }, []);

  return { data, error, check, checking };
}