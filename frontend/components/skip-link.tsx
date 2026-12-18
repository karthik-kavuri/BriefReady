"use client";

import { usePathname } from "next/navigation";

export function SkipLink() {
  if (usePathname() === "/") return null;
  return <a href="#main" className="br-skip-link">Skip to content</a>;
}
