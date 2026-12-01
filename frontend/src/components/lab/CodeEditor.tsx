import { useEffect, useRef } from "react";
import { basicSetup } from "codemirror";
import { EditorState, type Extension } from "@codemirror/state";
import { EditorView, keymap } from "@codemirror/view";
import { indentWithTab } from "@codemirror/commands";
import { HighlightStyle, syntaxHighlighting, StreamLanguage } from "@codemirror/language";
import { tags as t } from "@lezer/highlight";
import { javascript, javascriptLanguage } from "@codemirror/lang-javascript";
import { completeFromList, snippetCompletion } from "@codemirror/autocomplete";
import { python } from "@codemirror/lang-python";
import { json } from "@codemirror/lang-json";
import { xml } from "@codemirror/lang-xml";
import { java } from "@codemirror/lang-java";
import { shell } from "@codemirror/legacy-modes/mode/shell";

// Frida's JavaScript API, offered as completions in .js files.
const FRIDA = [
  ["Java.perform", "Java.perform(() => {\n\t${}\n});"],
  ["Java.use", "Java.use(\"${className}\")"],
  ["Java.choose", "Java.choose(\"${className}\", {\n\tonMatch(instance) {\n\t\t${}\n\t},\n\tonComplete() {},\n});"],
  ["Java.available", "Java.available"],
  ["Interceptor.attach", "Interceptor.attach(${target}, {\n\tonEnter(args) {\n\t\t${}\n\t},\n\tonLeave(retval) {},\n});"],
  ["Interceptor.replace", "Interceptor.replace(${target}, new NativeCallback(() => ${0}, \"int\", []));"],
  ["Module.findExportByName", "Module.findExportByName(null, \"${name}\")"],
  ["Module.getExportByName", "Module.getExportByName(null, \"${name}\")"],
  ["Process.enumerateModules", "Process.enumerateModules()"],
  ["Memory.readUtf8String", "Memory.readUtf8String(${ptr})"],
  ["NativeCallback", "new NativeCallback(() => ${0}, \"int\", [])"],
  ["implementation", "implementation = function (...args) {\n\t${}\n\treturn this.${method}(...args);\n};"],
  ["overload", "overload(\"${java.lang.String}\")"],
  ["send", "send(${})"],
  ["console.log", "console.log(${})"],
  ["recv", "recv((message) => {\n\t${}\n});"],
].map(([label, body]) => snippetCompletion(body, { label, type: "function", detail: "frida" }));

const theme = EditorView.theme(
  {
    "&": { height: "100%", backgroundColor: "#070a09", color: "#d4d4d8", fontSize: "12.5px" },
    ".cm-scroller": { fontFamily: "'JetBrains Mono', ui-monospace, monospace", lineHeight: "1.6" },
    ".cm-content": { caretColor: "#39ff8b", padding: "8px 0" },
    ".cm-cursor, .cm-dropCursor": { borderLeftColor: "#39ff8b" },
    "&.cm-focused .cm-selectionBackground, .cm-selectionBackground, ::selection": {
      backgroundColor: "rgba(57,255,139,0.18) !important",
    },
    ".cm-gutters": { backgroundColor: "#070a09", color: "#3f5046", border: "none" },
    ".cm-activeLineGutter": { backgroundColor: "transparent", color: "#8affbd" },
    ".cm-activeLine": { backgroundColor: "rgba(255,255,255,0.025)" },
    ".cm-matchingBracket": { backgroundColor: "rgba(57,255,139,0.15)", outline: "none" },
    ".cm-tooltip": { backgroundColor: "#0c110f", border: "1px solid #243029", color: "#d4d4d8" },
    ".cm-tooltip-autocomplete ul li[aria-selected]": { backgroundColor: "#1a2420", color: "#f4f4f5" },
    ".cm-panels": { backgroundColor: "#0c110f", color: "#d4d4d8", borderColor: "#243029" },
    ".cm-searchMatch": { backgroundColor: "rgba(255,180,84,0.25)" },
    ".cm-foldPlaceholder": { backgroundColor: "#1a2420", border: "none", color: "#a1a1aa" },
  },
  { dark: true },
);

const colors = HighlightStyle.define([
  { tag: [t.keyword, t.controlKeyword, t.moduleKeyword, t.operatorKeyword], color: "#ff7ab8" },
  { tag: [t.string, t.special(t.string), t.regexp], color: "#8affbd" },
  { tag: [t.number, t.bool, t.null, t.atom], color: "#ffb454" },
  { tag: [t.comment, t.lineComment, t.blockComment], color: "#52525b", fontStyle: "italic" },
  { tag: [t.function(t.variableName), t.function(t.propertyName)], color: "#3fd0ff" },
  { tag: [t.typeName, t.className, t.tagName], color: "#c4a1ff" },
  { tag: [t.propertyName, t.attributeName], color: "#a5f3fc" },
  { tag: [t.definition(t.variableName)], color: "#f4f4f5" },
  { tag: t.invalid, color: "#ff5c5c" },
]);

function language(name: string): Extension {
  const n = name.toLowerCase();
  if (/\.(m?js|cjs|ts)$/.test(n)) return [javascript(), javascriptLanguage.data.of({ autocomplete: completeFromList(FRIDA) })];
  if (n.endsWith(".py")) return python();
  if (n.endsWith(".json")) return json();
  if (/\.(xml|html?|plist)$/.test(n)) return xml();
  if (/\.(java|kt|smali)$/.test(n)) return java();
  if (/\.(sh|bash)$/.test(n) || n === ".bashrc") return StreamLanguage.define(shell);
  return [];
}

/** A CodeMirror editor for one file. Remount (React `key`) to open another. */
export function CodeEditor({
  name,
  initial,
  onChange,
  onSave,
}: {
  name: string;
  initial: string;
  onChange: (text: string) => void;
  onSave: () => void;
}) {
  const host = useRef<HTMLDivElement>(null);
  const cb = useRef({ onChange, onSave });
  cb.current = { onChange, onSave };

  useEffect(() => {
    const view = new EditorView({
      parent: host.current!,
      state: EditorState.create({
        doc: initial,
        extensions: [
          basicSetup,
          keymap.of([
            indentWithTab,
            { key: "Mod-s", preventDefault: true, run: () => (cb.current.onSave(), true) },
          ]),
          EditorState.tabSize.of(2),
          theme,
          syntaxHighlighting(colors),
          language(name),
          EditorView.updateListener.of((u) => {
            if (u.docChanged) cb.current.onChange(u.state.doc.toString());
          }),
        ],
      }),
    });
    view.focus();
    return () => view.destroy();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return <div ref={host} className="h-full min-h-0 overflow-hidden" />;
}
