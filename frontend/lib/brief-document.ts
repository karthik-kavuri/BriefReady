import type { JSONContent } from "@tiptap/react";
import type { BriefSections } from "@/lib/types";

const unknown = "To be confirmed";
const plainDecision: Record<string, string> = {
  "Acceptance criteria": "What to show at sign-off",
  "Definition of done": "What to hand over",
  "Content ownership": "Who will supply the content",
  "Page count": "Which pages are needed",
};

export function briefText(sections: BriefSections, projectName: string): string {
  const title = sections.title || projectName;
  if (sections.rich_document && typeof sections.rich_document === "object") {
    return richText(sections.rich_document as JSONContent);
  }
  if (sections.rich_document_text) return String(sections.rich_document_text);

  const lines = [
    `# ${title}`, "",
    `Client: ${sections.client || unknown}`,
    `Deadline: ${sections.deadline || unknown}`,
    `Client budget: ${sections.budget || unknown}`,
    "",
    String(sections.overview || unknown),
  ];
  const list = (heading: string, items: string[]) => {
    if (items.length) lines.push("", `## ${heading}`, ...items.map((item) => `- ${item}`));
  };
  const scope = (sections.features ?? []).map((feature) => feature.title);
  list("Scope of work", scope.length ? scope : [unknown]);
  const deliverables = sections.deliverables ?? [];
  list("Deliverables", deliverables.filter((d) => d.origin === "confirmed").map((d) => d.text));
  const responsibilities = (sections.responsibilities ?? []).filter(
    (item) => !/hosting|content|assets/i.test(item.title),
  );
  const savedHosting = sections.responsibilities?.find((item) => /hosting/i.test(item.title));
  list("What we need from you", [
    `Hosting and domain: ${sections.hosting || savedHosting?.value || unknown}`,
    `Content and assets: ${sections.content_ownership || unknown}`,
    ...responsibilities.map((item) => `${item.title}: ${item.value}`),
  ]);
  list("Review and handover", [
    `For sign-off: ${sections.acceptance_criteria || unknown}`,
    `At handover: ${sections.definition_of_done || unknown}`,
  ]);
  const detailFields = [
    sections.confirmed_requirements?.filter((item) => item.title.toLowerCase() !== "client budget"),
    sections.constraints,
    sections.technical_requirements,
  ];
  list("Other confirmed details", [...new Set(detailFields.flatMap((items) =>
    (items ?? []).map((item) => item.value ? `${item.title}: ${item.value}` : item.title),
  ))]);
  list("Not included", sections.out_of_scope ?? []);
  list("Still to agree", (sections.outstanding_decisions ?? []).map(
    (decision) => plainDecision[decision] ?? decision,
  ));
  list("Proposed changes", (sections.proposed_scope ?? []).map((item) =>
    `${item.type === "remove" ? "Remove" : "Add"} ${item.feature}${item.price_impact ? ` (${item.price_impact})` : ""}`,
  ));
  list("Proposed deliverables", deliverables.filter((item) => item.origin !== "confirmed").map((item) => item.text));
  if (sections.commercial_terms?.trim()) {
    lines.push("", "## Draft commercial terms", sections.commercial_terms.trim());
  }
  return lines.join("\n");
}

export function briefEditorDocument(text: string): JSONContent {
  const content: JSONContent[] = [];
  const paragraph = (line: string): JSONContent => ({
    type: "paragraph", content: [{ type: "text", text: line }],
  });
  for (const line of text.split("\n").filter((line) => line.trim())) {
    if (/^#{1,2} /.test(line)) {
      content.push({
        type: "heading",
        attrs: { level: 2 },
        content: [{ type: "text", text: line.replace(/^#{1,2} /, "") }],
      });
    } else if (line.startsWith("- ")) {
      const previous = content.at(-1);
      const item = { type: "listItem", content: [paragraph(line.slice(2))] };
      if (previous?.type === "bulletList") previous.content?.push(item);
      else content.push({ type: "bulletList", content: [item] });
    } else {
      content.push(paragraph(line));
    }
  }
  return { type: "doc", content };
}

function inlineText(node: JSONContent): string {
  if (node.type === "hardBreak") return "\n";
  return node.text ?? (node.content ?? []).map(inlineText).join("");
}

function richText(doc: JSONContent): string {
  return (doc.content ?? []).flatMap((node, index) => {
    if (node.type === "heading") return [`${index === 0 ? "#" : "##"} ${inlineText(node)}`];
    if (node.type === "bulletList" || node.type === "orderedList") {
      return (node.content ?? []).map((item, i) =>
        `${node.type === "bulletList" ? "-" : `${Number(node.attrs?.start ?? 1) + i}.`} ${(item.content ?? []).map(inlineText).join(" ")}`,
      );
    }
    return [inlineText(node)];
  }).join("\n");
}

export function parseBriefText(text: string, title: string) {
  const lines = text.split("\n");
  const name = lines[0]?.startsWith("# ") ? lines.shift()!.slice(2) : title;
  const facts: Record<string, string> = {};
  while (lines[0] === "") lines.shift();
  while (/^(Client|Deadline|Budget|Client budget): /.test(lines[0] || "")) {
    const line = lines.shift()!;
    const colon = line.indexOf(":");
    const label = line.slice(0, colon);
    facts[label === "Client budget" ? "Budget" : label] = line.slice(colon + 1).trim();
  }
  const groups: { heading: string; lines: string[] }[] = [];
  let group = { heading: "Summary", lines: [] as string[] };
  for (const line of lines) {
    if (line.startsWith("## ")) {
      if (group.lines.some(Boolean)) groups.push(group);
      group = { heading: line.slice(3), lines: [] };
    } else if (line.trim()) {
      group.lines.push(line);
    }
  }
  if (group.lines.some(Boolean)) groups.push(group);
  return { title: name, facts, groups };
}
