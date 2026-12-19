import type { JSONContent } from "@tiptap/react";
import type { BriefSections, Project } from "@/lib/types";

const unknown = "To be confirmed";
const decisionLabels: Record<string, string> = {
  deadline: "Delivery deadline",
  page_count: "Pages or screens",
  payment_gateway: "Online payments",
  content_ownership: "Who supplies text and images",
  hosting: "Hosting and domain",
  acceptance_criteria: "What to show for approval",
  definition_of_done: "What to hand over",
  design_direction: "Visual style",
};
const factLabels: Record<string, string> = {
  "content ownership": decisionLabels.content_ownership,
  "acceptance criteria": decisionLabels.acceptance_criteria,
  "definition of done": decisionLabels.definition_of_done,
  hosting: decisionLabels.hosting,
  deadline: decisionLabels.deadline,
};

const unique = (items: string[]) => [...new Set(items.map((item) => item.trim()).filter(Boolean))];
const known = (value?: string) => Boolean(value?.trim() && value.trim().toLowerCase() !== unknown.toLowerCase());
const withReason = (label: string, explanation: string) =>
  explanation?.trim() ? `${label} — ${explanation.trim()}` : label;

export function briefText(sections: BriefSections, projectName: string, project?: Project): string {
  const title = sections.title || projectName;
  if (sections.rich_document && typeof sections.rich_document === "object") {
    return richText(sections.rich_document as JSONContent);
  }
  if (sections.rich_document_text) return String(sections.rich_document_text);

  const open = project
    ? project.requirements.filter((item) => item.status === "active" && (item.category === "unclear" || item.category === "missing"))
    : sections.open_requirements;
  const questions = project
    ? project.questions.filter((item) => item.status === "open" && !item.dismissed)
        .sort((a, b) => b.priority - a.priority).map((item) => item.text)
    : sections.client_questions ?? [];
  const deliverables = project?.deliverables ?? sections.deliverables ?? [];
  const budgetConflict = project
    ? project.conflicts.find((item) => item.field === "budget" && item.status === "open")
    : sections.budget_conflict;
  const formatBudget = (value: string) => value.replace(/^INR\s+(?=\d)/i, "₹");
  const objective = sections.features?.find((item) => item.title === "Project objective");
  const overview = objective?.evidence && sections.overview === "Build project objective."
    ? objective.evidence
    : sections.overview;
  const lines = [`# ${/^project brief\b/i.test(title) ? title : `Project Brief — ${title}`}`];
  if (known(sections.client)) lines.push("", `Client: ${sections.client}`);
  lines.push("", "## Project objective", overview || unknown);
  const list = (heading: string, items: string[], ordered = false) => {
    if (items.length) lines.push("", `## ${heading}`, ...items.map((item, index) =>
      `${ordered ? `${index + 1}.` : "-"} ${item.replace(/\s+/g, " ")}`,
    ));
  };

  const facts = [
    ["Budget", !budgetConflict && sections.budget ? formatBudget(sections.budget) : undefined],
    ["Delivery deadline", sections.deadline],
    ["Hosting and domain", sections.hosting],
    ["Who supplies text and images", sections.content_ownership],
    ["What to show for approval", sections.acceptance_criteria],
    ["What to hand over", sections.definition_of_done],
  ].filter(([, value]) => known(value));
  const details = [
    ...(sections.confirmed_requirements ?? []).filter((item) => !/^(client budget|budget)$/i.test(item.title)),
    ...(sections.technical_requirements ?? []),
    ...(sections.constraints ?? []),
  ];
  const confirmed = unique([
    ...(sections.features ?? []).filter((item) => item !== objective).map((item) => item.title),
    ...facts.map(([label, value]) => `${label}: ${value}`),
    ...details.map((item) => {
      const label = factLabels[item.title.toLowerCase()] ?? item.title;
      return item.value && label !== item.value ? `${label}: ${item.value}` : label;
    }),
  ]);
  list("Confirmed requirements", confirmed);
  list("Unclear requirements", unique((open ?? [])
    .filter((item) => item.category === "unclear" && item.origin === "ai_reviewed")
    .map((item) => withReason(item.title, item.explanation))));
  list("Scope to review", unique((open ?? [])
    .filter((item) => item.category === "unclear" && item.origin === "scope_review")
    .map((item) => withReason(item.title, item.explanation || (item.quote ? `“${item.quote}”` : "")))));

  if (budgetConflict) {
    const pending = "new_value" in budgetConflict ? budgetConflict.new_value : budgetConflict.proposed;
    const previous = "previous_value" in budgetConflict ? budgetConflict.previous_value : budgetConflict.previous;
    list("Budget decision pending", [
      `Previous client budget: ${formatBudget(previous)}.`,
      `Latest client request: ${formatBudget(pending)}. Confirm the revised budget before updating the estimate.`,
    ]);
  }

  const resolved: Record<string, string | undefined> = {
    budget: sections.budget,
    deadline: sections.deadline,
    hosting: sections.hosting,
    content_ownership: sections.content_ownership,
    acceptance_criteria: sections.acceptance_criteria,
    definition_of_done: sections.definition_of_done,
  };
  const missing = open
    ? open.filter((item) => (item.category === "missing" ||
      (item.field === "deadline" && item.origin === "ai_reviewed")) &&
      !known(resolved[item.field]))
      .map((item) => decisionLabels[item.field] ?? item.title)
    : (sections.outstanding_decisions ?? []).map((label) => ({
        "Acceptance criteria": decisionLabels.acceptance_criteria,
        "Definition of done": decisionLabels.definition_of_done,
      })[label] ?? label);
  const missingLabels = unique(missing);
  if (missingLabels.length) lines.push(
    "", "## Missing decisions", "| Requirement | Details |", "| --- | --- |",
    ...missingLabels.map((label) => tableLine([label, unknown])),
  );

  list("Deliverables checklist", unique(deliverables.filter((item) => item.origin === "confirmed")
    .map((item) => `[${item.done ? "x" : " "}] ${item.text}`)));
  list("Questions for the client", unique(questions), true);
  list("Out of scope", sections.out_of_scope ?? []);
  list("Proposed changes", (sections.proposed_scope ?? []).map((item) => {
    const action = item.type === "remove" ? "Remove" : item.type === "modify" ? "Change" : "Add";
    return `${action} ${item.feature}${item.detail ? ` — ${item.detail}` : ""}${item.price_impact ? ` (${item.price_impact})` : ""}`;
  }));
  list("Proposed deliverables", unique(deliverables.filter((item) => item.origin !== "confirmed").map((item) => item.text)));
  if (sections.commercial_terms?.trim()) {
    lines.push("", "## Draft commercial terms", sections.commercial_terms.trim());
  }
  return lines.join("\n");
}

function tableLine(cells: string[]) {
  return `| ${cells.map((cell) => cell.replace(/\s+/g, " ").replace(/\|/g, "\\|")).join(" | ")} |`;
}

function tableCells(line: string): string[] {
  return line.trim().slice(1, -1).split(/(?<!\\)\|/).map((cell) => cell.trim().replace(/\\\|/g, "|"));
}

export function briefEditorDocument(text: string): JSONContent {
  const content: JSONContent[] = [];
  const paragraph = (line: string): JSONContent => ({
    type: "paragraph", content: [{ type: "text", text: line }],
  });
  const lines = text.split("\n").filter((line) => line.trim());
  for (let index = 0; index < lines.length; index++) {
    const line = lines[index];
    if (/^#{1,2} /.test(line)) {
      content.push({
        type: "heading",
        attrs: { level: index === 0 ? 1 : 2 },
        content: [{ type: "text", text: line.replace(/^#{1,2} /, "") }],
      });
    } else if (line.startsWith("|") && /^\|\s*-/.test(lines[index + 1] ?? "")) {
      const row = (cells: string[], type: string) => ({
        type: "tableRow",
        content: cells.map((cell) => ({ type, content: [cell ? paragraph(cell) : { type: "paragraph" }] })),
      });
      const rows = [row(tableCells(line), "tableHeader")];
      index++;
      while (lines[index + 1]?.startsWith("|")) rows.push(row(tableCells(lines[++index]), "tableCell"));
      content.push({ type: "table", content: rows });
    } else if (/^(?:-|\d+\.) /.test(line)) {
      const previous = content.at(-1);
      const ordered = line.match(/^(\d+)\. /);
      const type = ordered ? "orderedList" : "bulletList";
      const item = { type: "listItem", content: [paragraph(line.replace(/^(?:-|\d+\.) /, ""))] };
      if (previous?.type === type) previous.content?.push(item);
      else content.push({ type, attrs: ordered ? { start: Number(ordered[1]) } : undefined, content: [item] });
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

export function richDocumentText(doc: JSONContent): string {
  return richText(doc);
}

function richText(doc: JSONContent): string {
  return (doc.content ?? []).flatMap((node, index) => {
    if (node.type === "heading") return [`${index === 0 ? "#" : "##"} ${inlineText(node)}`];
    if (node.type === "bulletList" || node.type === "orderedList") {
      return (node.content ?? []).map((item, i) =>
        `${node.type === "bulletList" ? "-" : `${Number(node.attrs?.start ?? 1) + i}.`} ${(item.content ?? []).map(inlineText).join(" ")}`,
      );
    }
    if (node.type === "table") {
      const rows = (node.content ?? []).map((row) => (row.content ?? []).map((cell) =>
        (cell.content ?? []).map(inlineText).join(" "),
      ));
      const [header, ...body] = rows;
      return header ? [tableLine(header), tableLine(header.map(() => "---")), ...body.map(tableLine)] : [];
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
  return {
    title: name, facts,
    groups: groups.map(({ heading, lines }) => {
      const table = lines[0]?.startsWith("|") && /^\|\s*-/.test(lines[1] ?? "") &&
        lines.slice(2).every((line) => line.startsWith("|"))
        ? [tableCells(lines[0]), ...lines.slice(2).map(tableCells)]
        : undefined;
      const columns = table ? Math.max(...table.map((row) => row.length)) : 0;
      return { heading, lines, table: table?.map((row) =>
        Array.from({ length: columns }, (_, index) => row[index] ?? ""),
      ) };
    }),
  };
}
