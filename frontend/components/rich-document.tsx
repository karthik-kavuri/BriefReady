"use client";
import * as React from "react";
import type { JSONContent } from "@tiptap/react";

export function RichDocument({ document }: { document: JSONContent }) {
  const render = (node: JSONContent, key: React.Key): React.ReactNode => {
    const children = node.content?.map((n, i) => render(n, i));
    if (node.type === "text") {
      let content: React.ReactNode = node.text ?? "";
      for (const mark of node.marks ?? []) {
        if (mark.type === "bold") content = <strong>{content}</strong>;
        if (mark.type === "italic") content = <em>{content}</em>;
        if (mark.type === "strike") content = <s>{content}</s>;
        if (mark.type === "underline") content = <u>{content}</u>;
        if (mark.type === "code") content = <code>{content}</code>;
        if (mark.type === "link" && typeof mark.attrs?.href === "string") {
          const href = mark.attrs.href.trim();
          if (/^(https?:|mailto:|tel:|\/|#)/i.test(href)) {
            content = <a href={href} target="_blank" rel="noopener noreferrer">{content}</a>;
          }
        }
      }
      return <React.Fragment key={key}>{content}</React.Fragment>;
    }
    if (node.type === "heading") {
      const level = Number(node.attrs?.level);
      return React.createElement(`h${level >= 1 && level <= 6 && Number.isInteger(level) ? level : 2}`, { key }, children);
    }
    if (node.type === "bulletList") return <ul key={key}>{children}</ul>;
    if (node.type === "orderedList") return <ol key={key} start={node.attrs?.start}>{children}</ol>;
    if (node.type === "listItem") return <li key={key}>{children}</li>;
    if (node.type === "blockquote")
      return <blockquote key={key}>{children}</blockquote>;
    if (node.type === "hardBreak") return <br key={key} />;
    if (node.type === "horizontalRule") return <hr key={key} />;
    if (node.type === "codeBlock") return <pre key={key}>{children}</pre>;
    if (node.type === "paragraph") return <p key={key}>{children}</p>;
    if (node.type === "table") return <table key={key}><tbody>{children}</tbody></table>;
    if (node.type === "tableRow") return <tr key={key}>{children}</tr>;
    if (node.type === "tableHeader") return <th key={key} scope="col" colSpan={node.attrs?.colspan} rowSpan={node.attrs?.rowspan}>{children}</th>;
    if (node.type === "tableCell") return <td key={key} colSpan={node.attrs?.colspan} rowSpan={node.attrs?.rowspan}>{children}</td>;
    return <React.Fragment key={key}>{children}</React.Fragment>;
  };
  return <div className="brief-rich-editor">{render(document, "root")}</div>;
}
