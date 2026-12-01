import { lazy, Suspense, useCallback, useEffect, useRef, useState } from "react";
import { api } from "../../api/endpoints";
const CodeEditor = lazy(() => import("./CodeEditor").then((m) => ({ default: m.CodeEditor })));

type Entry = { name: string; type: "dir" | "file" | "link"; size: number; mtime: number };
type Open = {
  name: string;
  path: string;
  blob: Blob;
  /** Text files open in the editor; binaries and images are read-only previews. */
  text: string | null;
  image: string | null;
  hex: string;
};

const EDIT_MAX = 1024 * 1024;

function fmtSize(n: number): string {
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`;
  return `${(n / 1024 / 1024).toFixed(1)} MB`;
}

function fmtTime(t: number): string {
  if (!t) return "";
  const d = new Date(t * 1000);
  return d.toLocaleDateString(undefined, { month: "short", day: "numeric" }) + " " + d.toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit" });
}

function icon(e: Entry): string {
  if (e.type === "dir") return "📁";
  if (/\.apk$/i.test(e.name)) return "📦";
  if (/\.(png|jpe?g|gif|webp)$/i.test(e.name)) return "🖼";
  if (/\.(java|smali|kt|js|py|sh|xml|json|ya?ml)$/i.test(e.name)) return "📝";
  return "📄";
}

function hexdump(bytes: Uint8Array): string {
  const lines = [];
  for (let i = 0; i < bytes.length; i += 16) {
    const row = bytes.slice(i, i + 16);
    const hex = Array.from(row, (b) => b.toString(16).padStart(2, "0")).join(" ");
    const asc = Array.from(row, (b) => (b >= 32 && b < 127 ? String.fromCharCode(b) : ".")).join("");
    lines.push(`${i.toString(16).padStart(8, "0")}  ${hex.padEnd(47)}  ${asc}`);
  }
  return lines.join("\n");
}

async function load(name: string, path: string, blob: Blob): Promise<Open> {
  if (/\.(png|jpe?g|gif|webp)$/i.test(name)) return { name, path, blob, text: null, image: URL.createObjectURL(blob), hex: "" };
  const head = new Uint8Array(await blob.slice(0, 4096).arrayBuffer());
  if (head.includes(0) || blob.size > EDIT_MAX) {
    return { name, path, blob, text: null, image: null, hex: hexdump(new Uint8Array(await blob.slice(0, 1024).arrayBuffer())) };
  }
  return { name, path, blob, text: await blob.text(), image: null, hex: "" };
}

/** The terminal command that runs a script, by file type. */
function runCommand(path: string): string | null {
  if (/\.js$/i.test(path)) return `frida -U -F -l ${path}`;
  if (/\.py$/i.test(path)) return `python3 ${path}`;
  if (/\.sh$/i.test(path)) return `bash ${path}`;
  return null;
}

/** File explorer and editor over the learner's real lab workspace (what the terminal sees). */
export function FilesPane({ visible, onPaste }: { visible: boolean; onPaste: (c: string) => void }) {
  const [cwd, setCwd] = useState("");
  const [entries, setEntries] = useState<Entry[] | null>(null);
  const [error, setError] = useState("");
  const [file, setFile] = useState<Open | null>(null);
  const [draft, setDraft] = useState("");
  const [saved, setSaved] = useState("");
  const [saving, setSaving] = useState(false);
  const [flash, setFlash] = useState("");
  const [creating, setCreating] = useState<"file" | "dir" | null>(null);
  const [newName, setNewName] = useState("");
  const dirty = file?.text !== null && file !== null && draft !== saved;
  const draftRef = useRef(draft);
  draftRef.current = draft;

  const list = useCallback(async (path: string) => {
    try {
      const r = await api.labWorkspace(path);
      setEntries(r.entries);
      setError("");
    } catch (e) {
      setEntries([]);
      setError(e instanceof Error ? e.message : "could not list files");
    }
  }, []);

  useEffect(() => {
    if (visible) list(cwd);
  }, [visible, cwd, list]);

  // Keep it in sync with what the learner does in the terminal.
  useEffect(() => {
    if (!visible) return;
    const t = window.setInterval(() => list(cwd), 4000);
    return () => window.clearInterval(t);
  }, [visible, cwd, list]);

  const join = (name: string) => (cwd ? `${cwd}/${name}` : name);
  const crumbs = cwd ? cwd.split("/") : [];

  function leave(): boolean {
    return !dirty || window.confirm(`Discard unsaved changes to ${file?.name}?`);
  }

  async function openPath(name: string, path: string) {
    try {
      const f = await load(name, path, await api.labWorkspaceFile(path));
      setFile(f);
      setDraft(f.text ?? "");
      setSaved(f.text ?? "");
    } catch (err) {
      setError(err instanceof Error ? err.message : "could not open the file");
    }
  }

  function open(e: Entry) {
    if (e.type === "dir") {
      setCwd(join(e.name));
      return;
    }
    if (file?.path === join(e.name) || !leave()) return;
    openPath(e.name, join(e.name));
  }

  const save = useCallback(async () => {
    if (!file || file.text === null) return;
    const text = draftRef.current;
    setSaving(true);
    try {
      await api.labSaveFile(file.path, text);
      setSaved(text);
      setFlash("Saved");
      window.setTimeout(() => setFlash(""), 1500);
      list(cwd);
    } catch (e) {
      setFlash(e instanceof Error ? e.message : "save failed");
    } finally {
      setSaving(false);
    }
  }, [file, cwd, list]);

  async function create(ev: React.FormEvent) {
    ev.preventDefault();
    const name = newName.trim().replace(/^\/+/, "");
    if (!name) return setCreating(null);
    const path = join(name);
    try {
      if (creating === "dir") {
        await api.labMakeDir(path);
        setCwd(path);
      } else {
        if (!leave()) return;
        await api.labSaveFile(path, "");
        const leaf = name.split("/").pop() || name;
        setFile({ name: leaf, path, blob: new Blob([]), text: "", image: null, hex: "" });
        setDraft("");
        setSaved("");
        list(cwd);
      }
      setCreating(null);
      setNewName("");
    } catch (e) {
      setError(e instanceof Error ? e.message : "could not create it");
    }
  }

  async function remove() {
    if (!file || !window.confirm(`Delete ${file.path}?`)) return;
    try {
      await api.labDeletePath(file.path);
      setFile(null);
      list(cwd);
    } catch (e) {
      setError(e instanceof Error ? e.message : "could not delete it");
    }
  }

  function download() {
    if (!file) return;
    const a = document.createElement("a");
    a.href = URL.createObjectURL(file.text !== null ? new Blob([draft]) : file.blob);
    a.download = file.name;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 2000);
  }

  const run = file ? runCommand(file.path) : null;

  return (
    <div className={`flex h-full min-h-0 flex-col ${visible ? "" : "hidden"}`}>
      <div className="grid min-h-0 flex-1 grid-cols-[260px_minmax(0,1fr)]">
        {/* explorer */}
        <div className="flex min-h-0 flex-col border-r border-ink-500/60">
          <div className="flex items-center gap-0.5 border-b border-ink-500/60 px-2 py-1.5 text-xs">
            <div className="flex min-w-0 flex-1 items-center gap-0.5 overflow-hidden">
              <button className="rounded px-1.5 py-0.5 text-zinc-300 hover:bg-ink-700" onClick={() => setCwd("")}>
                ~
              </button>
              {crumbs.map((c, i) => (
                <span key={i} className="flex min-w-0 items-center gap-0.5">
                  <span className="text-zinc-600">/</span>
                  <button
                    className="truncate rounded px-1 py-0.5 text-zinc-300 hover:bg-ink-700"
                    onClick={() => setCwd(crumbs.slice(0, i + 1).join("/"))}
                  >
                    {c}
                  </button>
                </span>
              ))}
            </div>
            <button className="rounded px-1.5 py-0.5 text-zinc-500 hover:bg-ink-700 hover:text-zinc-100" title="New file" onClick={() => setCreating("file")}>
              +📄
            </button>
            <button className="rounded px-1.5 py-0.5 text-zinc-500 hover:bg-ink-700 hover:text-zinc-100" title="New folder" onClick={() => setCreating("dir")}>
              +📁
            </button>
            <button className="rounded px-1.5 py-0.5 text-zinc-500 hover:bg-ink-700 hover:text-zinc-100" title="Refresh" onClick={() => list(cwd)}>
              ↻
            </button>
          </div>

          <div className="min-h-0 flex-1 overflow-y-auto py-1 text-xs">
            {creating && (
              <form onSubmit={create} className="px-2 py-1">
                <input
                  autoFocus
                  className="w-full rounded border border-phosphor/50 bg-ink-900 px-2 py-1 font-mono text-xs text-zinc-100 outline-none"
                  placeholder={creating === "dir" ? "folder name" : "script.js"}
                  value={newName}
                  onChange={(e) => setNewName(e.target.value)}
                  onBlur={() => !newName && setCreating(null)}
                  onKeyDown={(e) => e.key === "Escape" && setCreating(null)}
                />
              </form>
            )}
            {cwd && (
              <button
                className="flex w-full items-center gap-2 px-3 py-1 text-left text-zinc-400 hover:bg-ink-800"
                onClick={() => setCwd(crumbs.slice(0, -1).join("/"))}
              >
                ↩ ..
              </button>
            )}
            {entries?.map((e) => {
              const active = file?.path === join(e.name);
              return (
                <button
                  key={e.name}
                  onClick={() => open(e)}
                  title={`${e.name}${e.type === "dir" ? "" : ` · ${fmtSize(e.size)}`} · ${fmtTime(e.mtime)}`}
                  className={`flex w-full items-center gap-2 px-3 py-1 text-left ${
                    active ? "bg-ink-700 text-zinc-50" : "text-zinc-300 hover:bg-ink-800"
                  }`}
                >
                  <span aria-hidden className="shrink-0">
                    {icon(e)}
                  </span>
                  <span className="min-w-0 flex-1 truncate">{e.name}</span>
                  {e.type !== "dir" && <span className="shrink-0 tabular-nums text-zinc-600">{fmtSize(e.size)}</span>}
                </button>
              );
            })}
            {entries && entries.length === 0 && !error && !creating && (
              <p className="px-3 py-2 text-zinc-500">Empty folder</p>
            )}
            {error && <p className="px-3 py-2 text-signal-red">{error}</p>}
          </div>
        </div>

        {/* editor / preview */}
        <div className="flex min-h-0 flex-col">
          {file ? (
            <>
              <div className="flex items-center gap-3 border-b border-ink-500/60 px-3 py-1.5 text-xs">
                <span className="flex min-w-0 items-center gap-1.5 text-zinc-200">
                  <span className="truncate font-mono">{file.path}</span>
                  {dirty && <span className="h-1.5 w-1.5 shrink-0 rounded-full bg-signal-amber" aria-label="unsaved changes" />}
                </span>
                {flash && <span className="text-phosphor">{flash}</span>}
                <span className="ml-auto flex shrink-0 items-center gap-3">
                  {file.text !== null && (
                    <button className="text-zinc-300 hover:text-zinc-50 disabled:text-zinc-600" onClick={save} disabled={!dirty || saving} title="Save (Ctrl/⌘ S)">
                      Save
                    </button>
                  )}
                  {run && (
                    <button
                      className="text-phosphor hover:underline"
                      title={`Save, then paste "${run}" into the terminal`}
                      onClick={async () => {
                        if (dirty) await save();
                        onPaste(run);
                      }}
                    >
                      ▶ Run
                    </button>
                  )}
                  {file.text === null && (
                    <button className="text-zinc-400 hover:text-zinc-100" onClick={() => onPaste(`xxd ${file.path} | head`)}>
                      Open in terminal
                    </button>
                  )}
                  <button className="text-zinc-400 hover:text-zinc-100" onClick={download}>
                    Download
                  </button>
                  <button className="text-zinc-500 hover:text-signal-red" onClick={remove}>
                    Delete
                  </button>
                </span>
              </div>
              <div className="min-h-0 flex-1 overflow-auto">
                {file.image ? (
                  <img src={file.image} alt={file.name} className="max-w-full p-3" />
                ) : file.text !== null ? (
                  <Suspense fallback={<p className="p-3 text-xs text-zinc-600">Loading editor…</p>}>
                    <CodeEditor key={file.path} name={file.name} initial={file.text} onChange={setDraft} onSave={save} />
                  </Suspense>
                ) : (
                  <pre className="p-3 font-mono text-xs leading-relaxed text-zinc-400">{file.hex}</pre>
                )}
              </div>
            </>
          ) : (
            <div className="grid flex-1 place-items-center text-center text-xs text-zinc-600">
              <div className="space-y-2">
                <p>Select a file to view or edit it</p>
                <button className="text-phosphor hover:underline" onClick={() => setCreating("file")}>
                  New file
                </button>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
