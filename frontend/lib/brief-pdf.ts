import type { Content, TDocumentDefinitions } from "pdfmake/interfaces";

import { parseBriefText } from "./brief-document";

const TEAL = "#087f79";

export function buildBriefPdfDefinition(text: string, title: string, exported = new Date()): TDocumentDefinitions {
  const { title: documentTitle, facts, groups } = parseBriefText(text, title);
  const content: (Content & { id?: string })[] = [
    { columns: [
      { text: "BRIEFREADY", color: TEAL, bold: true, fontSize: 10, characterSpacing: 1.4 },
      { stack: [{ text: "EXPORTED", fontSize: 7, color: "#888888", characterSpacing: 1.2 },
        { text: exported.toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" }), fontSize: 9, margin: [0, 4, 0, 0] }], alignment: "right" },
    ] },
    { canvas: [{ type: "line", x1: 0, y1: 0, x2: 511, y2: 0, lineWidth: 0.6, lineColor: "#d1d5d8" }], margin: [0, 16, 0, 25] },
    { text: documentTitle, style: "title" },
    { canvas: [{ type: "line", x1: 0, y1: 0, x2: 44, y2: 0, lineWidth: 2, lineColor: TEAL }], margin: [0, 10, 0, 4] },
  ];
  for (const [label, value] of Object.entries(facts)) {
    content.push({ text: `${label}: ${value}`, color: "#555555", margin: [0, 4, 0, 0] });
  }
  for (const [sectionIndex, section] of groups.entries()) {
    const sectionId = `section-${sectionIndex}`;
    const keepId = `${sectionId}-keep`;
    content.push({ text: section.heading, style: "heading", headlineLevel: 1, id: sectionId });
    const { lines, table } = section;
    if (table) {
      content.push({
        id: keepId,
        table: {
          headerRows: 1, keepWithHeaderRows: 1, dontBreakRows: true,
          widths: table[0].map(() => "*"),
          body: table.map((row, index) => row.map((cell) => ({
            text: cell, bold: index === 0, fillColor: index === 0 ? "#eef5f4" : undefined,
          }))),
        },
        layout: {
          hLineWidth: () => 0.5, vLineWidth: () => 0.5,
          hLineColor: () => "#d7dedf", vLineColor: () => "#d7dedf",
          paddingTop: () => 5, paddingBottom: () => 5, paddingLeft: () => 8, paddingRight: () => 8,
        },
      });
    } else if (lines.every((line) => /^- \[[ x]\] /.test(line))) {
      for (const [index, line] of lines.entries()) {
        content.push({
          id: index === 0 ? keepId : undefined,
          columns: [
            { width: 16, text: line.slice(2, 5), color: TEAL },
            { width: "*", text: line.slice(6) },
          ],
          margin: [0, 0, 0, 3],
        });
      }
    } else if (lines.every((line) => /^\d+\. /.test(line))) {
      content.push({
        id: keepId, start: Number(lines[0].split(".")[0]),
        ol: lines.map((line) => ({ text: line.replace(/^\d+\. /, ""), margin: [0, 0, 0, 3] })),
      });
    } else if (lines.every((line) => line.startsWith("- "))) {
      content.push({
        id: keepId,
        ul: lines.map((line) => ({ text: line.slice(2), margin: [0, 0, 0, 3] })),
      });
    } else {
      for (const [index, line] of lines.entries()) {
        content.push({ id: index === 0 ? keepId : undefined, text: line, margin: [0, 0, 0, 3] });
      }
    }
  }
  return {
    pageSize: "A4", pageMargins: [42, 42, 42, 48],
    info: { title: documentTitle, author: "BriefReady" },
    defaultStyle: { font: "Roboto", fontSize: 9.5, lineHeight: 1.35, color: "#242424" },
    content,
    styles: {
      title: { fontSize: 22, bold: true, color: "#111111" },
      heading: { fontSize: 11, bold: true, color: TEAL, margin: [0, 13, 0, 4] },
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
