import type { Content, TDocumentDefinitions } from "pdfmake/interfaces";

export async function downloadBriefPdf(text: string, title: string): Promise<void> {
  const [pdfModule, fontModule] = await Promise.all([
    import("pdfmake/build/pdfmake"),
    import("pdfmake/build/vfs_fonts"),
  ]);
  const pdfMake = pdfModule.default;
  // pdfmake 0.2 ships its font files as the CommonJS default export.
  const fonts = fontModule.default as unknown as Record<string, string>;
  const content: Content[] = text.split("\n").map((line) => {
    if (line.startsWith("# ")) return { text: line.slice(2), style: "title" };
    if (line.startsWith("## ")) return { text: line.slice(3), style: "heading" };
    if (line.startsWith("- ")) return { text: "•  " + line.slice(2), margin: [8, 0, 0, 5] };
    return { text: line || " ", margin: [0, 0, 0, line ? 5 : 2] };
  });
  const definition: TDocumentDefinitions = {
    pageSize: "A4",
    pageMargins: [42, 45, 42, 50],
    info: { title, author: "BriefReady" },
    defaultStyle: { font: "Roboto", fontSize: 10, lineHeight: 1.35, color: "#20222a" },
    content,
    styles: {
      title: { fontSize: 22, bold: true, color: "#344e99", margin: [0, 0, 0, 18] },
      heading: { fontSize: 13, bold: true, margin: [0, 15, 0, 8] },
    },
    footer: (page, pages) => ({ text: `BriefReady  •  ${page} / ${pages}`, alignment: "center", fontSize: 8, color: "#737b8d", margin: [0, 16, 0, 0] }),
  };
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
