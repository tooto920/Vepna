"use client";


import { useCallback, useEffect, useRef, useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import {
  DEPENDENCY_LABELS,
  OVERALL_LABELS,
  aggregateState,
  parseReadyPayload,
  type DependencyState,
  type OverallState,
} from "@/lib/status";

/** API base URL — override per environment with NEXT_PUBLIC_API_URL. */
const API_BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
const REFRESH_INTERVAL_MS = 30_000;

const overallTone: Record<OverallState, "neutral" | "success" | "warning" | "danger"> =
  {
    checking: "neutral",
    ok: "success",
    degraded: "warning",
    down: "danger",
  };

interface DependencyRow {
  name: string;
  description: string;
  state: DependencyState;
}

function formatTime(date: Date): string {
  return date.toLocaleTimeString("cs-CZ", {
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });
}

/**
 * Live system status, sourced from the real API health endpoints.
 * Status is always conveyed by text + icon; colour is only a reinforcement.
 * Polling pauses while the tab is hidden (no background network churn).
 */
export function StatusView() {
  const [apiState, setApiState] = useState<DependencyState>("checking");
  const [dbState, setDbState] = useState<DependencyState>("checking");
  const [checkedAt, setCheckedAt] = useState<Date | null>(null);
  const [refreshing, setRefreshing] = useState(false);
  const abortRef = useRef<AbortController | null>(null);

  const refresh = useCallback(async () => {
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;
    setRefreshing(true);
    try {
      // healthz → process liveness
      try {
        const response = await fetch(`${API_BASE}/healthz`, {
          cache: "no-store",
          signal: controller.signal,
        });
        setApiState(response.ok ? "up" : "down");
      } catch {
        if (controller.signal.aborted) return;
        setApiState("down");
      }

      // readyz → database reachability
      try {
        const response = await fetch(`${API_BASE}/readyz`, {
          cache: "no-store",
          signal: controller.signal,
        });
        let databaseUp: boolean | null = null;
        if (response.ok) {
          databaseUp = parseReadyPayload(await response.json());
        }
        setDbState(
          databaseUp === null ? "down" : databaseUp ? "up" : "down",
        );
      } catch {
        if (controller.signal.aborted) return;
        setDbState("down");
      }

      setCheckedAt(new Date());
    } finally {
      if (!controller.signal.aborted) setRefreshing(false);
    }
  }, []);

  useEffect(() => {
    void refresh();
    const interval = setInterval(() => {
      if (!document.hidden) void refresh();
    }, REFRESH_INTERVAL_MS);
    return () => {
      clearInterval(interval);
      abortRef.current?.abort();
    };
  }, [refresh]);

  const overall = aggregateState([apiState, dbState]);
  const rows: DependencyRow[] = [
    {
      name: "API služba",
      description: "Dostupnost backendu (healthz)",
      state: apiState,
    },
    {
      name: "Databáze",
      description: "Připojení k PostgreSQL (readyz)",
      state: dbState,
    },
  ];

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Badge tone={overallTone[overall]} className="text-body-sm">
          {OVERALL_LABELS[overall]}
        </Badge>
        <div className="flex items-center gap-3">
          <span className="text-caption text-ink-500">
            {checkedAt
              ? `Zkontrolováno v ${formatTime(checkedAt)}`
              : "Čekám na první kontrolu…"}
          </span>
          <Button
            variant="secondary"
            size="sm"
            loading={refreshing}
            onClick={() => void refresh()}
          >
            Obnovit
          </Button>
        </div>
      </div>

      <Card padding="none" className="overflow-hidden">
        <ul role="list" className="divide-y divide-line">
          {rows.map((row) => (
            <li
              key={row.name}
              className="flex items-center justify-between gap-4 px-6 py-4"
            >
              <div>
                <p className="font-medium text-body-sm text-ink-900">
                  {row.name}
                </p>
                <p className="mt-1 text-caption text-ink-500">
                  {row.description}
                </p>
              </div>
              <Badge
                tone={
                  row.state === "up"
                    ? "success"
                    : row.state === "down"
                      ? "danger"
                      : "neutral"
                }
              >
                {DEPENDENCY_LABELS[row.state]}
              </Badge>
            </li>
          ))}
        </ul>
      </Card>

      <p className="text-caption text-ink-500">
        Automatická kontrola každých 30 sekund (pouze při otevřeném panelu).
        Zdroj: <span className="tnum">{API_BASE}</span>
      </p>
    </div>
  );
}

