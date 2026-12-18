"use client";
import * as React from "react";
import { EditorContent, useEditor, type JSONContent } from "@tiptap/react";
import StarterKit from "@tiptap/starter-kit";
import Placeholder from "@tiptap/extension-placeholder";
import { TableKit } from "@tiptap/extension-table";
import {
  Bold,
  Italic,
  List,
  ListOrdered,
  Heading2,
  Undo2,
  Redo2,
  Save,
  X,
} from "lucide-react";
import { Button } from "@/components/ui/primitives";

export function BriefEditor({
  initial,
  onSave,
  onCancel,
  saving,
  onChange,
}: {
  initial: JSONContent;
  onSave: (doc: JSONContent, text: string) => void;
  onCancel: () => void;
  saving: boolean;
  onChange?: (doc: JSONContent, text: string) => void;
}) {
  const editor = useEditor({
    extensions: [
      StarterKit,
      TableKit,
      Placeholder.configure({ placeholder: "Write your project brief…" }),
    ],
    content: initial,
    immediatelyRender: false,
    onUpdate: ({ editor }) => onChange?.(editor.getJSON(), editor.getText({ blockSeparator: "\n\n" })),
    editorProps: {
      attributes: {
        class: "brief-rich-editor",
        "aria-label": "Project brief rich text editor",
      },
    },
  });
  const [, update] = React.useReducer((n) => n + 1, 0);
  const onChangeRef = React.useRef(onChange);
  onChangeRef.current = onChange;
  React.useEffect(() => {
    if (!editor) return;
    onChangeRef.current?.(
      editor.getJSON(),
      editor.getText({ blockSeparator: "\n\n" }),
    );
    editor.on("transaction", update);
    return () => {
      editor.off("transaction", update);
    };
  }, [editor]);
  if (!editor) return <p className="p-5 text-sm text-muted">Opening editor…</p>;
  const tools = [
    {
      label: "Bold",
      icon: Bold,
      active: editor.isActive("bold"),
      action: () => editor.chain().focus().toggleBold().run(),
    },
    {
      label: "Italic",
      icon: Italic,
      active: editor.isActive("italic"),
      action: () => editor.chain().focus().toggleItalic().run(),
    },
    {
      label: "Heading",
      icon: Heading2,
      active: editor.isActive("heading", { level: 2 }),
      action: () => editor.chain().focus().toggleHeading({ level: 2 }).run(),
    },
    {
      label: "Bullet list",
      icon: List,
      active: editor.isActive("bulletList"),
      action: () => editor.chain().focus().toggleBulletList().run(),
    },
    {
      label: "Numbered list",
      icon: ListOrdered,
      active: editor.isActive("orderedList"),
      action: () => editor.chain().focus().toggleOrderedList().run(),
    },
    {
      label: "Undo",
      icon: Undo2,
      active: false,
      action: () => editor.chain().focus().undo().run(),
    },
    {
      label: "Redo",
      icon: Redo2,
      active: false,
      action: () => editor.chain().focus().redo().run(),
    },
  ];
  return (
    <div className="rounded-xl border border-line bg-white">
      <div
        className="sticky top-14 lg:top-[74px] z-10 flex flex-wrap gap-1 border-b border-line bg-white p-2"
        role="toolbar"
        aria-label="Document formatting"
      >
        {tools.map((t) => (
          <button
            type="button"
            aria-label={t.label}
            title={t.label}
            aria-pressed={t.active}
            key={t.label}
            className={`min-h-11 min-w-11 rounded-lg p-2 lg:min-h-0 lg:min-w-0 ${t.active ? "bg-[#e7edfc] text-info" : "text-muted hover:bg-raised"}`}
            onClick={t.action}
          >
            <t.icon className="h-4 w-4" />
          </button>
        ))}
      </div>
      <EditorContent editor={editor} />
      <div className="flex flex-wrap items-center gap-2 border-t border-line p-3">
        <Button
          variant="primary"
          loading={saving}
          onClick={() =>
            onSave(editor.getJSON(), editor.getText({ blockSeparator: "\n\n" }))
          }
        >
          <Save className="h-4 w-4" />
          Save draft
        </Button>
        <Button variant="ghost" onClick={onCancel}>
          <X className="h-4 w-4" />
          Cancel
        </Button>
        <span className="text-xs text-muted">
          Manual document · review client facts in the evidence panel.
        </span>
      </div>
    </div>
  );
}
