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
        if (mark.type === "code") content = <code>{content}</code>;
      }
      return <React.Fragment key={key}>{content}</React.Fragment>;
    }
    if (node.type === "heading") return <h2 key={key}>{children}</h2>;
    if (node.type === "bulletList") return <ul key={key}>{children}</ul>;
    if (node.type === "orderedList") return <ol key={key}>{children}</ol>;
    if (node.type === "listItem") return <li key={key}>{children}</li>;
    if (node.type === "blockquote")
      return <blockquote key={key}>{children}</blockquote>;
    if (node.type === "hardBreak") return <br key={key} />;
    if (node.type === "horizontalRule") return <hr key={key} />;
    if (node.type === "codeBlock") return <pre key={key}>{children}</pre>;
    if (node.type === "paragraph") return <p key={key}>{children}</p>;
    return <React.Fragment key={key}>{children}</React.Fragment>;
  };
  return <div className="brief-rich-editor">{render(document, "root")}</div>;
}
