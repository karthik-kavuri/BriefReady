"use client";

import { MotionConfig } from "motion/react";
import * as TooltipPrimitive from "@radix-ui/react-tooltip";
import * as React from "react";

export function WorkspaceMotion({ children }: { children: React.ReactNode }) {
  return (
    <MotionConfig
      reducedMotion="user"
      transition={{ duration: 0.22, ease: [0.22, 1, 0.36, 1] }}
    >
      <TooltipPrimitive.Provider delayDuration={250}>
        {children}
      </TooltipPrimitive.Provider>
    </MotionConfig>
  );
}

export function WorkspaceTooltip({
  label,
  children,
}: {
  label: string;
  children: React.ReactNode;
}) {
  return (
    <TooltipPrimitive.Root>
      <TooltipPrimitive.Trigger asChild>{children}</TooltipPrimitive.Trigger>
      <TooltipPrimitive.Portal>
        <TooltipPrimitive.Content
          sideOffset={7}
          className="z-[90] max-w-64 rounded-xl bg-[#293044] px-3 py-2 text-xs leading-relaxed text-white shadow-lg animate-fade-in"
        >
          {label}
          <TooltipPrimitive.Arrow className="fill-[#293044]" />
        </TooltipPrimitive.Content>
      </TooltipPrimitive.Portal>
    </TooltipPrimitive.Root>
  );
}
