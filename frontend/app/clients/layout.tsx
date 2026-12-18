import { ClientAppShell } from "@/components/client-app-shell";

export default function ClientWorkspaceLayout({ children }: { children: React.ReactNode }) {
  return <ClientAppShell>{children}</ClientAppShell>;
}
