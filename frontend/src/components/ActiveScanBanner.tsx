import { useEffect, useRef, useState } from "react";
import { Loader2 } from "lucide-react";
import { api } from "../lib/api";

export function ActiveScanBanner({
  refreshKey,
  onDone,
}: {
  refreshKey: number;
  onDone: () => void;
}) {
  const [runningId, setRunningId] = useState<number | null>(null);
  const onDoneRef = useRef(onDone);
  onDoneRef.current = onDone;

  useEffect(() => {
    let active = true;
    void api
      .listRuns(1)
      .then((res) => {
        if (!active) return;
        const latest = res.runs?.[0];
        if (latest && latest.status === "running") {
          setRunningId(latest.id);
        }
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [refreshKey]);

  useEffect(() => {
    if (runningId === null) return;
    let cancelled = false;
    let ticks = 0;
    const timer = window.setInterval(() => {
      ticks += 1;
      void api
        .getRun(runningId)
        .then((run) => {
          if (cancelled) return;
          if (run.status !== "running" || ticks >= 180) {
            window.clearInterval(timer);
            setRunningId(null);
            onDoneRef.current();
          }
        })
        .catch(() => {
          if (!cancelled) {
            window.clearInterval(timer);
            setRunningId(null);
          }
        });
    }, 1500);
    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, [runningId]);

  if (runningId === null) return null;
  return (
    <div
      role="status"
      className="flex items-center gap-2 rounded-md border border-editorial/30 bg-surface px-4 py-2.5 text-xs text-editorial"
    >
      <Loader2 className="h-3.5 w-3.5 shrink-0 motion-safe:animate-spin" />
      <span>
        Collecte d&apos;offres en cours en arrière-plan… Les résultats apparaîtront automatiquement.
      </span>
    </div>
  );
}
