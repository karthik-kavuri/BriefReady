import type { Metadata, Viewport } from "next";
import "./globals.css";
import { ToastProvider } from "@/components/ui/toast";
import { WorkspaceMotion } from "@/components/workspace-motion";
import { AppShell } from "@/components/app-shell";

export const metadata: Metadata = {
  other: { "briefready-revision": process.env.BRIEFREADY_REVISION || "development" },
  title: "BriefReady — turn vague requests into agreed briefs",
  description:
    "Paste a client request and get an evidence-backed project brief: confirmed requirements, unclear wording, missing decisions, a deliverables checklist and questions to send.",
};

export const viewport: Viewport = {
  themeColor: "#F3F3F5",
  width: "device-width",
  initialScale: 1,
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en">
      <body>
        <a
          href="#main"
          className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-[80] focus:rounded-md focus:bg-accent focus:px-3 focus:py-2 focus:text-sm focus:text-accent-ink"
        >
          Skip to content
        </a>
        <WorkspaceMotion>
          <ToastProvider>
            <AppShell>{children}</AppShell>
          </ToastProvider>
        </WorkspaceMotion>
      </body>
    </html>
  );
}
