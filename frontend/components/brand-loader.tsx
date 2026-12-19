"use client";

import * as React from "react";
import Image from "next/image";
import { cn } from "@/lib/utils";

/**
 * Branded loading state. Every blocking load shows the BriefReady logo with a
 * lightweight motion cue so waits feel intentional rather than blank.
 */
export function BrandLoader({
  label = "Loading…",
  inline = false,
  className,
}: {
  label?: string;
  inline?: boolean;
  className?: string;
}) {
  return (
    <div
      className={cn("br-loader", inline ? "br-loader-inline" : "br-loader-block", className)}
      role="status"
      aria-live="polite"
    >
      <span className="br-loader-mark">
        <Image
          src="/briefready-logo.png"
          alt="BriefReady"
          width={2172}
          height={724}
          sizes={inline ? "110px" : "(max-width: 640px) 170px, 208px"}
          priority
        />
      </span>
      <span className="br-loader-progress" aria-hidden="true">
        <i />
      </span>
      <span className="br-loader-label">{label}</span>
    </div>
  );
}
