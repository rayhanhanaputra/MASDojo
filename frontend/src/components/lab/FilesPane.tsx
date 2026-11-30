import { useCallback, useEffect, useState } from "react";
import { api } from "../../api/endpoints";

type Entry = { name: string; type: "dir" | "file" | "link"; size: number; mtime: number };
type Preview = { name: string; path: string; blob: Blob; text: string | null; image: string | null };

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

async function toPreview(name: string, path: string, blob: Blob): Promise<Preview> {
  if (/\.(png|jpe?g|gif|webp)$/i.test(name)) return { name, path, blob, text: null, image: URL.createObjectURL(blob) };
  const head = new Uint8Array(await blob.slice(0, 4096).arrayBuffer());
  const binary = head.includes(0);
  return { name, path, blob, text: binary ? null : await blob.text(), image: null };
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

/** File explorer over the learner's real lab workspace (what the terminal sees). */
export function FilesPane({ visible, onPaste }: { visible: boolean; onPaste: (c: string) => void }) {
  const [cwd, setCwd] = useState("");
  const [entries, setEntries] = useState<Entry[] | null>(null);
  const [error, setError] = useState("");
  const [sel, setSel] = useState<string | null>(null);
  const [preview, setPreview] = useState<Preview | null>(null);
  const [hex, setHex] = useState("");

  const load = useCallback(async (path: string) => {
    setError("");
    try {
      const r = await api.labWorkspace(path);
      setEntries(r.entries);
    } catch (e) {
      setEntries([]);
      setError(e instanceof Error ? e.message : "could not list files");
    }
  }, []);

  useEffect(() => {
    if (visible) load(cwd);
  }, [visible, cwd, load]);

  // Keep it in sync with what the learner does in the terminal.
  useEffect(() => {
    if (!visible) return;
    const t = window.setInterval(() => load(cwd), 4000);
    return () => window.clearInterval(t);
  }, [visible, cwd, load]);

  const join = (name: string) => (cwd ? `${cwd}/${name}` : name);

  async function open(e: Entry) {
    if (e.type === "dir") {
      setCwd(join(e.name));
      setSel(null);
      setPreview(null);
      return;
    }
    setSel(e.name);
    try {
      const path = join(e.name);
      const p = await toPreview(e.name, path, await api.labWorkspaceFile(path));
      setPreview(p);
      setHex(p.text === null && !p.image ? hexdump(new Uint8Array(await p.blob.slice(0, 1024).arrayBuffer())) : "");
    } catch (err) {
      setPreview(null);
      setError(err instanceof Error ? err.message : "could not open the file");
    }
  }

  function download() {
    if (!preview) return;
    const a = document.createElement("a");
    a.href = URL.createObjectURL(preview.blob);
    a.download = preview.name;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 2000);
  }

  const crumbs = cwd ? cwd.split("/") : [];

  return (
    <div className={`flex h-full min-h-0 flex-col ${visible ? "" : "hidden"}`}>
      <div className="flex items-center gap-1 border-b border-ink-500/60 px-3 py-1.5 text-xs">
        <button className="rounded px-1.5 py-0.5 text-zinc-300 hover:bg-ink-700" onClick={() => setCwd("")}>
          ~
        </button>
        {crumbs.map((c, i) => (
          <span key={i} className="flex items-center gap-1">
            <span className="text-zinc-600">/</span>
            <button
              className="rounded px-1.5 py-0.5 text-zinc-300 hover:bg-ink-700"
              onClick={() => setCwd(crumbs.slice(0, i + 1).join("/"))}
            >
              {c}
            </button>
          </span>
        ))}
        <button className="ml-auto rounded px-2 py-0.5 text-zinc-500 hover:text-zinc-200" onClick={() => load(cwd)} title="Refresh">
          ↻
        </button>
      </div>

      <div className="grid min-h-0 flex-1 grid-cols-[minmax(340px,1fr)_minmax(0,1.3fr)]">
        <div className="min-h-0 overflow-y-auto border-r border-ink-500/60">
          <table className="w-full table-fixed text-xs">
            <colgroup>
              <col />
              <col className="w-20" />
              <col className="w-32" />
            </colgroup>
            <thead className="sticky top-0 bg-ink-900 text-left text-zinc-500">
              <tr>
                <th className="px-3 py-1.5 font-normal">Name</th>
                <th className="px-3 py-1.5 text-right font-normal">Size</th>
                <th className="px-3 py-1.5 font-normal">Modified</th>
              </tr>
            </thead>
            <tbody>
              {cwd && (
                <tr className="cursor-pointer hover:bg-ink-800" onDoubleClick={() => setCwd(crumbs.slice(0, -1).join("/"))} onClick={() => setCwd(crumbs.slice(0, -1).join("/"))}>
                  <td className="px-3 py-1.5 text-zinc-400" colSpan={3}>
                    ↩ ..
                  </td>
                </tr>
              )}
              {entries?.map((e) => (
                <tr
                  key={e.name}
                  onClick={() => open(e)}
                  className={`cursor-pointer ${sel === e.name ? "bg-ink-700" : "hover:bg-ink-800"}`}
                >
                  <td className="truncate px-3 py-1.5 text-zinc-200" title={e.name}>
                    <span className="mr-2" aria-hidden>
                      {icon(e)}
                    </span>
                    {e.name}
                  </td>
                  <td className="whitespace-nowrap px-3 py-1.5 text-right tabular-nums text-zinc-500">
                    {e.type === "dir" ? "" : fmtSize(e.size)}
                  </td>
                  <td className="whitespace-nowrap px-3 py-1.5 text-zinc-500">{fmtTime(e.mtime)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {entries && entries.length === 0 && !error && <p className="p-4 text-xs text-zinc-500">This folder is empty.</p>}
          {error && <p className="p-4 text-xs text-signal-red">{error}</p>}
        </div>

        <div className="flex min-h-0 flex-col">
          {preview ? (
            <>
              <div className="flex items-center gap-3 border-b border-ink-500/60 px-3 py-1.5 text-xs">
                <span className="truncate text-zinc-300">{preview.name}</span>
                <span className="text-zinc-600">{fmtSize(preview.blob.size)}</span>
                <span className="ml-auto flex gap-3">
                  <button className="text-zinc-400 hover:text-zinc-100" onClick={() => onPaste(`cat ${preview.path}`)}>
                    Open in terminal
                  </button>
                  <button className="text-phosphor hover:underline" onClick={download}>
                    Download
                  </button>
                </span>
              </div>
              <div className="min-h-0 flex-1 overflow-auto">
                {preview.image ? (
                  <img src={preview.image} alt={preview.name} className="max-w-full p-3" />
                ) : preview.text !== null ? (
                  <pre className="whitespace-pre-wrap break-all p-3 font-mono text-xs leading-relaxed text-zinc-300">{preview.text}</pre>
                ) : (
                  <pre className="p-3 font-mono text-xs leading-relaxed text-zinc-400">{hex}</pre>
                )}
              </div>
            </>
          ) : (
            <div className="grid flex-1 place-items-center text-xs text-zinc-600">Select a file</div>
          )}
        </div>
      </div>
    </div>
  );
}
