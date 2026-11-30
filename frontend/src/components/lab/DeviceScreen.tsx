import { useCallback, useEffect, useRef, useState } from "react";
import { API_BASE, getToken } from "../../api/client";
import type { LabAgent } from "../../api/types";

type Props = {
  sessionId: number;
  onAction: (a: "relaunch" | "reset") => Promise<void>;
  busy: string | null;
};

// Phone bezel around the screen (padding + notch + nav row + toolbar below).
const BEZEL_W = 28;
const BEZEL_H = 120;

const SPECIAL: Record<string, string> = {
  Enter: "enter",
  Backspace: "backspace",
  Tab: "tab",
  ArrowUp: "up",
  ArrowDown: "down",
  ArrowLeft: "left",
  ArrowRight: "right",
  Escape: "back",
};

/** The live emulator, in the page: frames over a WebSocket, your mouse and keyboard back to it. */
export function DeviceScreen({ sessionId, onAction, busy }: Props) {
  const imgRef = useRef<HTMLImageElement | null>(null);
  const boxRef = useRef<HTMLDivElement | null>(null);
  const [box, setBox] = useState({ w: 360, h: 700 });
  useEffect(() => {
    const el = boxRef.current;
    if (!el) return;
    const ro = new ResizeObserver(([e]) => setBox({ w: e.contentRect.width, h: e.contentRect.height }));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  const wsRef = useRef<WebSocket | null>(null);
  const urlRef = useRef<string | null>(null);
  const pressed = useRef(false);
  const lastMove = useRef(0);
  const [hasFrame, setHasFrame] = useState(false);
  const [conn, setConn] = useState<"connecting" | "live" | "closed">("connecting");
  const [agent, setAgent] = useState<LabAgent | null>(null);
  const [focused, setFocused] = useState(false);

  useEffect(() => {
    let alive = true;
    let retry: number | undefined;
    function connect() {
      const token = getToken();
      const q = token ? `&token=${encodeURIComponent(token)}` : "";
      const ws = new WebSocket(`${API_BASE.replace(/^http/, "ws")}/lab/screen?session_id=${sessionId}${q}`);
      ws.binaryType = "blob";
      wsRef.current = ws;
      ws.onopen = () => alive && setConn("live");
      ws.onmessage = (ev) => {
        if (typeof ev.data === "string") {
          try {
            const msg = JSON.parse(ev.data);
            if (msg.type === "agent") setAgent(msg.agent);
          } catch {
            /* ignore */
          }
          return;
        }
        const url = URL.createObjectURL(ev.data as Blob);
        const img = imgRef.current;
        if (!img) return URL.revokeObjectURL(url);
        const prev = urlRef.current;
        urlRef.current = url;
        img.src = url;
        if (prev) setTimeout(() => URL.revokeObjectURL(prev), 1000);
        setHasFrame(true);
      };
      ws.onclose = () => {
        if (!alive) return;
        setConn("closed");
        retry = window.setTimeout(connect, 2000);
      };
    }
    connect();
    return () => {
      alive = false;
      window.clearTimeout(retry);
      wsRef.current?.close();
      if (urlRef.current) URL.revokeObjectURL(urlRef.current);
    };
  }, [sessionId]);

  const send = useCallback((ev: Record<string, unknown>) => {
    const ws = wsRef.current;
    if (ws && ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify(ev));
  }, []);

  // Batch keystrokes: each text event is one `input text` on the device.
  const textBuf = useRef("");
  const textTimer = useRef<number | undefined>(undefined);
  function flushText() {
    window.clearTimeout(textTimer.current);
    if (textBuf.current) send({ t: "text", text: textBuf.current });
    textBuf.current = "";
  }
  function typeText(ch: string) {
    textBuf.current += ch;
    window.clearTimeout(textTimer.current);
    textTimer.current = window.setTimeout(flushText, 150);
  }

  function point(e: React.PointerEvent) {
    const r = imgRef.current!.getBoundingClientRect();
    return { x: (e.clientX - r.left) / r.width, y: (e.clientY - r.top) / r.height };
  }

  // Fit the phone to the column: as tall as it can be, never wider than the column.
  const ratio = agent?.width ? agent.width / agent.height : 0.5;
  const screenW = Math.max(160, Math.min(box.w - BEZEL_W, (box.h - BEZEL_H) * ratio, 420));
  const screenH = screenW / ratio;

  return (
    <div className="flex h-full min-h-0 flex-col items-center gap-3">
      <div ref={boxRef} className="flex min-h-0 w-full flex-1 flex-col items-center justify-center gap-3">
        <div
          tabIndex={0}
          onFocus={() => setFocused(true)}
          onBlur={() => setFocused(false)}
          onKeyDown={(e) => {
            if (e.metaKey || e.ctrlKey) return;
            if (SPECIAL[e.key]) {
              e.preventDefault();
              flushText();
              send({ t: "key", key: SPECIAL[e.key] });
            } else if (e.key.length === 1) {
              e.preventDefault();
              typeText(e.key);
            }
          }}
          onPaste={(e) => {
            const text = e.clipboardData.getData("text");
            if (text) send({ t: "text", text });
          }}
          className={`relative flex flex-col rounded-[2.4rem] border-[3px] bg-black p-2.5 shadow-[0_40px_80px_-40px_rgba(0,0,0,0.95)] outline-none transition-colors ${
            focused ? "border-phosphor/70" : "border-ink-400"
          }`}
        >
          <div className="mx-auto mb-2 h-1.5 w-16 shrink-0 rounded-full bg-ink-600" aria-hidden />
          <div className="relative overflow-hidden rounded-[1.8rem] bg-ink-950" style={{ width: screenW, height: screenH }}>
            <img
              ref={imgRef}
              alt="live device screen"
              draggable={false}
              className={`h-full w-full select-none object-contain ${hasFrame ? "" : "invisible"}`}
              style={{ touchAction: "none", cursor: "pointer" }}
              onPointerDown={(e) => {
                flushText();
                (e.target as HTMLElement).setPointerCapture(e.pointerId);
                pressed.current = true;
                send({ t: "down", ...point(e) });
              }}
              onPointerMove={(e) => {
                if (!pressed.current) return;
                const now = performance.now();
                if (now - lastMove.current < 30) return;
                lastMove.current = now;
                send({ t: "move", ...point(e) });
              }}
              onPointerUp={(e) => {
                if (!pressed.current) return;
                pressed.current = false;
                send({ t: "up", ...point(e) });
              }}
            />
            {!hasFrame && (
              <div className="absolute inset-0 grid place-items-center p-6 text-center">
                <div>
                  <div className="mx-auto mb-3 h-6 w-6 animate-spin rounded-full border-2 border-ink-400 border-t-phosphor" />
                  <p className="text-xs text-zinc-500">
                    {conn === "closed" ? "Reconnecting…" : "Connecting to the device…"}
                  </p>
                </div>
              </div>
            )}
            {focused && (
              <span className="pointer-events-none absolute left-1/2 top-2 -translate-x-1/2 rounded-full bg-phosphor/90 px-2 py-0.5 font-mono text-[10px] text-ink-950">
                Typing to phone
              </span>
            )}
          </div>
          <div className="mt-1.5 flex shrink-0 items-center justify-center gap-8 text-zinc-500">
            <NavBtn label="Back" onClick={() => send({ t: "key", key: "back" })}>◀</NavBtn>
            <NavBtn label="Home" onClick={() => send({ t: "key", key: "home" })}>●</NavBtn>
            <NavBtn label="Recent apps" onClick={() => send({ t: "key", key: "recents" })}>■</NavBtn>
          </div>
        </div>

        <div className="flex shrink-0 items-center gap-1 rounded-full border border-ink-500/70 bg-ink-900/80 p-1">
        <ToolBtn disabled={!!busy} onClick={() => onAction("relaunch")} title="Restart the app (it re-sends its startup traffic)">
          {busy === "relaunch" ? "Relaunching…" : "Relaunch"}
        </ToolBtn>
        <span className="h-4 w-px bg-ink-500" aria-hidden />
        <ToolBtn disabled={!!busy} onClick={() => onAction("reset")} title="Wipe the app's data, re-plant your challenge data, relaunch">
          {busy === "reset" ? "Resetting…" : "Reset data"}
        </ToolBtn>
        </div>
      </div>
    </div>
  );
}

function ToolBtn({ onClick, disabled, title, children }: { onClick: () => void; disabled?: boolean; title: string; children: React.ReactNode }) {
  return (
    <button
      onClick={onClick}
      disabled={disabled}
      title={title}
      className="rounded-full px-3 py-1 text-xs text-zinc-300 transition-colors hover:bg-ink-700 hover:text-phosphor disabled:opacity-50"
    >
      {children}
    </button>
  );
}

function NavBtn({ label, onClick, children }: { label: string; onClick: () => void; children: React.ReactNode }) {
  return (
    <button
      aria-label={label}
      title={label}
      onClick={onClick}
      className="grid h-7 w-10 place-items-center rounded-md text-xs transition-colors hover:bg-ink-700 hover:text-phosphor"
    >
      {children}
    </button>
  );
}
