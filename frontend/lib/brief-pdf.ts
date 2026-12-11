import type { Content, TDocumentDefinitions } from "pdfmake/interfaces";

const TEAL = "#087f79";

export function buildBriefPdfDefinition(text: string, title: string, exported = new Date()): TDocumentDefinitions {
  const lines = text.split("\n");
  const documentTitle = lines[0]?.startsWith("# ") ? lines.shift()!.slice(2) : title;
  const facts: Record<string, string> = {};
  // Only lift the generated metadata block, never matching text elsewhere.
  while (lines[0] === "") lines.shift();
  while (/^(Client|Deadline|Budget): /.test(lines[0] || "")) {
    const line = lines.shift()!;
    const colon = line.indexOf(":");
    facts[line.slice(0, colon)] = line.slice(colon + 1).trim();
  }
  const groups: { heading: string; lines: string[] }[] = [];
  let group = { heading: "Summary", lines: [] as string[] };
  for (const line of lines) {
    if (line.startsWith("## ")) {
      if (group.lines.some(Boolean)) groups.push(group);
      group = { heading: line.slice(3), lines: [] };
    } else group.lines.push(line);
  }
  if (group.lines.some(Boolean)) groups.push(group);
  const content: Content[] = [
    { columns: [
      { text: "BRIEFREADY", color: TEAL, bold: true, fontSize: 10, characterSpacing: 1.4 },
      { stack: [{ text: "EXPORTED", fontSize: 7, color: "#888888", characterSpacing: 1.2 },
        { text: exported.toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" }), fontSize: 9, margin: [0, 4, 0, 0] }], alignment: "right" },
    ] },
    { canvas: [{ type: "line", x1: 0, y1: 0, x2: 511, y2: 0, lineWidth: 0.6, lineColor: "#d1d5d8" }], margin: [0, 16, 0, 25] },
    { text: documentTitle, style: "title" },
    { text: "Project brief", fontSize: 11, color: "#777777", margin: [0, 5, 0, 11] },
    { canvas: [{ type: "line", x1: 0, y1: 0, x2: 44, y2: 0, lineWidth: 2, lineColor: TEAL }], margin: [0, 0, 0, 20] },
  ];
  if (facts.Client) content.push({ text: `Client: ${facts.Client}`, color: "#555555", margin: [0, 0, 0, 14] });
  if (facts.Deadline || facts.Budget) content.push({
    table: { widths: ["*", "*"], body: [[
      { stack: [{ text: "DELIVERY", style: "metricLabel" }, { text: facts.Deadline || "To be confirmed", style: "metricValue" }], margin: [10, 10, 10, 10] },
      { stack: [{ text: "CLIENT BUDGET", style: "metricLabel", color: TEAL }, { text: facts.Budget || "To be confirmed", style: "metricValue", color: TEAL }], fillColor: "#f0f7f6", margin: [10, 10, 10, 10] },
    ]] }, layout: { hLineWidth: () => 0.6, vLineWidth: () => 0.6, hLineColor: () => "#d1d5d8", vLineColor: () => "#d1d5d8" }, margin: [0, 0, 0, 4],
  });
  for (const [sectionIndex, section] of groups.entries()) {
    const sectionId = `section-${sectionIndex}`;
    content.push({ text: section.heading.toUpperCase(), style: "heading", headlineLevel: 1, id: sectionId });
    content.push({ canvas: [{ type: "line", x1: 0, y1: 0, x2: 511, y2: 0, lineWidth: 0.5, lineColor: "#d1d5d8" }], margin: [0, 0, 0, 9] });
    const items = section.lines.filter(line => line.trim());
    if (items.length && items.every(line => line.startsWith("- ")) && /^(features|deliverables|confirmed requirements)$/i.test(section.heading)) {
      content.push({ table: { headerRows: 1, keepWithHeaderRows: 2, widths: [24, "*"], dontBreakRows: true,
        body: [[{ text: "#", style: "tableLabel" }, { text: section.heading.toUpperCase(), style: "tableLabel" }],
          ...items.map((line, index) => [
            { text: String(index + 1), color: TEAL, bold: true },
            { id: index === Math.min(1, items.length - 1) ? `${sectionId}-keep` : undefined, text: line.slice(2), bold: /^features$/i.test(section.heading) },
          ])],
      }, layout: { hLineWidth: () => 0.5, vLineWidth: () => 0.5, hLineColor: () => "#dddddd", vLineColor: () => "#dddddd", fillColor: (row: number) => row === 0 ? "#f5f5f5" : null, paddingTop: () => 9, paddingBottom: () => 9, paddingLeft: () => 10, paddingRight: () => 10 } });
    } else {
      for (const [index, line] of items.entries()) content.push({ id: index === Math.min(1, items.length - 1) ? `${sectionId}-keep` : undefined, text: line.startsWith("- ") ? "•  " + line.slice(2) : line,
        margin: [line.startsWith("- ") ? 5 : 0, 0, 0, 6] });
    }
  }
  return {
    pageSize: "A4", pageMargins: [42, 42, 42, 48],
    info: { title, author: "BriefReady" },
    defaultStyle: { font: "Roboto", fontSize: 9.5, lineHeight: 1.35, color: "#242424" },
    content,
    styles: {
      title: { fontSize: 22, bold: true, color: "#111111" },
      heading: { fontSize: 9, bold: true, color: TEAL, characterSpacing: 0.8, margin: [0, 22, 0, 6] },
      metricLabel: { fontSize: 7, characterSpacing: 1, color: "#888888", margin: [0, 0, 0, 6] },
      metricValue: { fontSize: 14, bold: true },
      tableLabel: { fontSize: 7, color: "#888888", characterSpacing: 1 },
    },
    pageBreakBefore: (node, following) => node.headlineLevel === 1 && !following.some(item => item.id === `${node.id}-keep`),
    footer: (page, pages) => ({ margin: [42, 15, 42, 0], stack: [
      { canvas: [{ type: "line", x1: 0, y1: 0, x2: 511, y2: 0, lineWidth: 0.5, lineColor: "#d1d5d8" }] },
      { columns: [{ text: "Prepared with BriefReady", bold: true }, { text: `Project brief  •  ${page} / ${pages}`, alignment: "right" }], fontSize: 7, color: "#69717d", margin: [0, 7, 0, 0] },
    ] }),
  };
}

export async function downloadBriefPdf(text: string, title: string): Promise<void> {
  const [pdfModule, fontModule] = await Promise.all([
    import("pdfmake/build/pdfmake"),
    import("pdfmake/build/vfs_fonts"),
  ]);
  const pdfMake = pdfModule.default;
  // pdfmake 0.2 ships its font files as the CommonJS default export.
  const fonts = fontModule.default as unknown as Record<string, string>;
  const definition = buildBriefPdfDefinition(text, title);
  const blob = await new Promise<Blob>((resolve) => {
    pdfMake.createPdf(definition, undefined, undefined, fonts).getBlob(resolve);
  });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = `${title.replace(/[^a-z0-9]+/gi, "-").replace(/^-|-$/g, "").slice(0, 90) || "BriefReady"}-brief.pdf`;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 60_000);
}
