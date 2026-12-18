import Link from "next/link";
import { ArrowUpRight, FolderKanban } from "lucide-react";
import { Badge, Progress } from "@/components/ui/primitives";

export function ProjectSummaryCard({ href, title, contact, status, tone, progress, detail, attention }: {
  href: string;
  title: string;
  contact?: string;
  status: string;
  tone: "neutral" | "accent" | "warn";
  progress?: number;
  detail?: string;
  attention?: string;
}) {
  return (
    <Link href={href} className="studio-project-card">
      <div className="studio-project-top">
        <span className="studio-project-icon"><FolderKanban size={18} aria-hidden="true" /></span>
        <Badge tone={tone}>{status}</Badge>
        <ArrowUpRight size={17} aria-hidden="true" className="studio-project-arrow" />
      </div>
      <h3>{title}</h3>
      {contact && <p className="studio-project-contact">{contact}</p>}
      {progress !== undefined && (
        <div className="studio-project-progress">
          <div><span>Progress</span><strong>{progress}%</strong></div>
          <Progress value={progress} />
        </div>
      )}
      {(detail || attention) && <div className="studio-project-meta">
        {detail && <p>{detail}</p>}
        {attention && <p className="studio-project-attention">{attention}</p>}
      </div>}
    </Link>
  );
}
