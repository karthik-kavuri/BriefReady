import type { Metadata, Viewport } from "next";
import "./globals.css";
import { ToastProvider } from "@/components/ui/toast";
import { WorkspaceMotion } from "@/components/workspace-motion";
import { SkipLink } from "@/components/skip-link";
import { AppShell } from "@/components/app-shell";

export const metadata: Metadata = {
  other: { "briefready-revision": process.env.BRIEFREADY_REVISION || "development", "page-type": "software", "site-kind": "software" },
  title: "BriefReady — turn vague requests into agreed briefs",
  description:
    "Paste a client request and get an evidence-backed project brief: confirmed requirements, unclear wording, missing decisions, a deliverables checklist and questions to send.",
};

export const viewport: Viewport = {
  themeColor: "#f1f6fd",
  width: "device-width",
  initialScale: 1,
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en" data-type="software">
      <body>
        <SkipLink />
        <WorkspaceMotion>
          <ToastProvider>
            <AppShell>{children}</AppShell>
          </ToastProvider>
        </WorkspaceMotion>
      </body>
    </html>
  );
}
