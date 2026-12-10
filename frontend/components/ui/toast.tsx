"use client";

import * as React from "react";
import { AnimatePresence, motion } from "motion/react";
import { Check, Info, TriangleAlert, X } from "lucide-react";
import { cn } from "@/lib/utils";

type ToastTone = "success" | "error" | "info";
interface ToastItem {
  id: number;
  title: string;
  description?: string;
  tone: ToastTone;
}

const ToastCtx = React.createContext<{
  push: (t: Omit<ToastItem, "id">) => void;
}>({ push: () => {} });

export function useToast() {
  return React.useContext(ToastCtx);
}

export function ToastProvider({ children }: { children: React.ReactNode }) {
  const [items, setItems] = React.useState<ToastItem[]>([]);
  const idRef = React.useRef(0);

  const push = React.useCallback((t: Omit<ToastItem, "id">) => {
    const id = ++idRef.current;
    setItems((prev) => [...prev.slice(-3), { ...t, id }]);
    window.setTimeout(() => {
      setItems((prev) => prev.filter((i) => i.id !== id));
    }, 4200);
  }, []);

  const dismiss = (id: number) =>
    setItems((prev) => prev.filter((i) => i.id !== id));

  return (
    <ToastCtx.Provider value={{ push }}>
      {children}
      <div
        className="pointer-events-none fixed bottom-4 right-4 z-[70] flex w-[min(360px,calc(100vw-2rem))] flex-col gap-2"
        role="region"
        aria-label="Notifications"
      >
        <AnimatePresence initial={false}>
          {items.map((item) => (
            <motion.div
              layout
              initial={{ opacity: 0, y: 12, scale: 0.98 }}
              animate={{ opacity: 1, y: 0, scale: 1 }}
              exit={{ opacity: 0, x: 20, scale: 0.98 }}
              key={item.id}
              role="status"
              className={cn(
                "pointer-events-auto flex animate-fade-up items-start gap-3 rounded-xl border bg-panel/95 p-3 shadow-pop backdrop-blur",
                item.tone === "success" && "border-accent/30",
                item.tone === "error" && "border-danger/30",
                item.tone === "info" && "border-line-strong",
              )}
            >
              <span
                className={cn(
                  "mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full",
                  item.tone === "success" && "bg-accent/15 text-accent",
                  item.tone === "error" && "bg-danger/15 text-danger",
                  item.tone === "info" && "bg-raised text-muted",
                )}
              >
                {item.tone === "success" ? <Check className="h-3 w-3" /> : null}
                {item.tone === "error" ? (
                  <TriangleAlert className="h-3 w-3" />
                ) : null}
                {item.tone === "info" ? <Info className="h-3 w-3" /> : null}
              </span>
              <div className="min-w-0 flex-1">
                <p className="text-[13px] font-medium leading-5 text-ink">
                  {item.title}
                </p>
                {item.description ? (
                  <p className="mt-0.5 text-xs leading-relaxed text-muted">
                    {item.description}
                  </p>
                ) : null}
              </div>
              <button
                onClick={() => dismiss(item.id)}
                className="rounded p-1 text-faint hover:bg-raised hover:text-ink"
                aria-label="Dismiss notification"
              >
                <X className="h-3.5 w-3.5" />
              </button>
            </motion.div>
          ))}
        </AnimatePresence>
      </div>
    </ToastCtx.Provider>
  );
}
