import { forwardRef, useEffect, useImperativeHandle, useRef, useState } from "react";
import { Terminal } from "@xterm/xterm";
import { FitAddon } from "@xterm/addon-fit";
import "@xterm/xterm/css/xterm.css";
import { API_BASE, getToken } from "../../api/client";

export type TerminalHandle = {
  /** Type text at the prompt (no Enter), and focus the terminal. */
  paste: (text: string) => void;
  focus: () => void;
};

/** The lab shell: a real PTY in the lab workstation, wired to the device over adb. */
export const TerminalPane = forwardRef<TerminalHandle, { sessionId: number; visible: boolean }>(
  function TerminalPane({ sessionId, visible }, ref) {
    const hostRef = useRef<HTMLDivElement | null>(null);
    const termRef = useRef<Terminal | null>(null);
    const wsRef = useRef<WebSocket | null>(null);
    const fitRef = useRef<FitAddon | null>(null);
    const [state, setState] = useState<"connecting" | "live" | "closed">("connecting");

    useImperativeHandle(ref, () => ({
      paste: (text: string) => {
        const ws = wsRef.current;
        if (ws && ws.readyState === WebSocket.OPEN) ws.send(text);
        termRef.current?.focus();
      },
      focus: () => termRef.current?.focus(),
    }));

    useEffect(() => {
      if (!hostRef.current) return;
      const term = new Terminal({
        fontSize: 13,
        lineHeight: 1.15,
        fontFamily: "'JetBrains Mono', ui-monospace, monospace",
        theme: {
          background: "#070a09",
          foreground: "#d4f5df",
          cursor: "#39ff8b",
          selectionBackground: "#27b56655",
          green: "#39ff8b",
          brightGreen: "#8affbd",
          cyan: "#3fd0ff",
          yellow: "#ffb454",
          red: "#ff5c5c",
          magenta: "#ff7ab8",
        },
        cursorBlink: true,
        scrollback: 5000,
        allowProposedApi: true,
      });
      const fit = new FitAddon();
      term.loadAddon(fit);
      term.open(hostRef.current);
      termRef.current = term;
      fitRef.current = fit;
      try {
        fit.fit();
      } catch {
        /* hidden */
      }

      const token = getToken();
      const q = token ? `&token=${encodeURIComponent(token)}` : "";
      const ws = new WebSocket(`${API_BASE.replace(/^http/, "ws")}/lab/terminal?session_id=${sessionId}${q}`);
      wsRef.current = ws;
      const sendResize = () => {
        if (ws.readyState === WebSocket.OPEN) ws.send(`\x00resize:${term.cols},${term.rows}`);
      };
      ws.onopen = () => {
        setState("live");
        sendResize();
      };
      ws.onmessage = (ev) => term.write(typeof ev.data === "string" ? ev.data : "");
      ws.onclose = () => {
        setState("closed");
        term.write("\r\n\x1b[90mDisconnected. Reload to reconnect.\x1b[0m\r\n");
      };
      const sub = term.onData((d) => ws.readyState === WebSocket.OPEN && ws.send(d));

      const ro = new ResizeObserver(() => {
        try {
          fit.fit();
          sendResize();
        } catch {
          /* not laid out yet */
        }
      });
      ro.observe(hostRef.current);
      return () => {
        ro.disconnect();
        sub.dispose();
        ws.close();
        term.dispose();
      };
    }, [sessionId]);

    useEffect(() => {
      if (visible) {
        setTimeout(() => {
          try {
            fitRef.current?.fit();
          } catch {
            /* ignore */
          }
          termRef.current?.focus();
        }, 30);
      }
    }, [visible]);

    return (
      <div className={`relative h-full min-h-0 ${visible ? "" : "hidden"}`}>
        {state === "connecting" && (
          <div className="absolute inset-0 z-10 grid place-items-center bg-ink-900/80 text-xs text-zinc-500">
            Connecting…
          </div>
        )}
        <div ref={hostRef} className="h-full w-full px-2 py-1.5" />
      </div>
    );
  },
);
