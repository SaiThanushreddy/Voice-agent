"use client";

import { useState, useCallback, useEffect, useRef } from "react";
import {
  LiveKitRoom,
  RoomAudioRenderer,
  VoiceAssistantControlBar,
  useVoiceAssistant,
  BarVisualizer,
  AgentState,
  DisconnectButton,
  useLocalParticipant,
} from "@livekit/components-react";
import "@livekit/components-styles";
import type { ConnectionDetails } from "./types";
import { PipelineVisualizer } from "./PipelineVisualizer";

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

const LIVEKIT_URL = process.env.NEXT_PUBLIC_LIVEKIT_URL || "ws://localhost:7880";

export default function Home() {
  const [connectionDetails, setConnectionDetails] =
    useState<ConnectionDetails | null>(null);
  const [voiceConnecting, setVoiceConnecting] = useState(false);
  const [voiceError, setVoiceError] = useState<string | null>(null);

  const onConnect = useCallback(async () => {
    setVoiceConnecting(true);
    setVoiceError(null);

    try {
      const res = await fetch(`${API_URL}/query/voice-token`);
      const data = await res.json();
      const token = data.token;
      const url = data.url || LIVEKIT_URL;

      if (!token) {
        setVoiceError(
          "No voice token available. Make sure the LiveKit agent is running."
        );
        setVoiceConnecting(false);
        return;
      }

      setConnectionDetails({ serverUrl: url, participantToken: token });
    } catch {
      setVoiceError(
        "Failed to connect to voice agent. Is the server running on port 8000?"
      );
      setVoiceConnecting(false);
    }
  }, []);

  const onDisconnect = useCallback(() => {
    setConnectionDetails(null);
    setVoiceConnecting(false);
    setVoiceError(null);
  }, []);

  return (
    <main
      style={{
        minHeight: "100dvh",
        display: "flex",
        flexDirection: "column",
        alignItems: "center",
        padding: "clamp(16px, 4vw, 48px) 16px",
      }}
    >
      {}
      <header
        style={{
          textAlign: "center",
          marginBottom: 40,
          animation: "fade-in 400ms cubic-bezier(0.16, 1, 0.3, 1) forwards",
        }}
      >
        {}
        <div
          style={{
            width: 48,
            height: 48,
            borderRadius: 14,
            background: "var(--primary)",
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            margin: "0 auto 16px",
            boxShadow: "0 0 0 6px rgba(8, 145, 178, 0.1)",
          }}
        >
          <svg
            width="24"
            height="24"
            viewBox="0 0 24 24"
            fill="none"
            stroke="white"
            strokeWidth="2"
            strokeLinecap="round"
            strokeLinejoin="round"
          >
            <path d="M4.5 12.5l3 3 5-5" />
            <path d="M12 3c4.97 0 9 4.03 9 9s-4.03 9-9 9" />
            <path d="M3 12c0 4.97 4.03 9 9 9" />
            <circle cx="12" cy="12" r="1" fill="white" />
          </svg>
        </div>

        <h1 style={{ marginBottom: 4, fontSize: "clamp(1.5rem, 4vw, 2rem)" }}>
          Synthio Labs
        </h1>
        <p
          style={{
            color: "var(--text-secondary)",
            fontSize: "clamp(0.9rem, 2vw, 1.05rem)",
            fontWeight: 400,
          }}
        >
          Pharma Voice AI Agent
        </p>
      </header>

      {}
      <div style={{ width: "100%", maxWidth: 720 }}>
        {!connectionDetails ? (
          <VoiceConnect
            onConnect={onConnect}
            connecting={voiceConnecting}
            error={voiceError}
          />
        ) : (
          <VoiceRoom connectionDetails={connectionDetails} onDisconnect={onDisconnect} />
        )}
      </div>

      {}
      <footer
        style={{
          marginTop: 64,
          textAlign: "center",
          color: "var(--text-muted)",
          fontSize: "0.75rem",
        }}
      >
        <p style={{ margin: 0 }}>
          Voice mode requires LiveKit Agent running locally
        </p>
      </footer>
    </main>
  );
}



function VoiceConnect({
  onConnect,
  connecting,
  error,
}: {
  onConnect: () => void;
  connecting: boolean;
  error: string | null;
}) {
  return (
    <div
      className="animate-fade-in-scale"
      style={{
        background: "var(--bg-card)",
        border: "1px solid var(--border)",
        borderRadius: "var(--radius-xl)",
        padding: "clamp(24px, 5vw, 40px)",
        textAlign: "center",
        boxShadow: "var(--shadow-lg)",
      }}
    >
      {}
      <div
        style={{
          position: "relative",
          width: 72,
          height: 72,
          margin: "0 auto 20px",
        }}
      >
        <div
          className="animate-pulse-glow"
          style={{
            position: "absolute",
            inset: -8,
            borderRadius: "50%",
            background: "rgba(8, 145, 178, 0.06)",
          }}
        />
        <div
          style={{
            width: 72,
            height: 72,
            borderRadius: "50%",
            background: "var(--primary-muted)",
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            position: "relative",
            zIndex: 1,
          }}
        >
          <svg width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="var(--primary)" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
            <path d="M12 1a3 3 0 00-3 3v8a3 3 0 006 0V4a3 3 0 00-3-3z"/>
            <path d="M19 10v2a7 7 0 01-14 0v-2"/>
            <line x1="12" y1="19" x2="12" y2="23"/>
            <line x1="8" y1="23" x2="16" y2="23"/>
          </svg>
        </div>
      </div>

      <h2 style={{ marginBottom: 8 }}>Connect Voice Agent</h2>
      <p style={{ color: "var(--text-secondary)", marginBottom: 24, fontSize: "0.925rem" }}>
        Speak to the pharma assistant using your microphone. Ask about drug sales,
        side effects, and clinical information.
      </p>

      <button
        onClick={onConnect}
        disabled={connecting}
        aria-label="Start voice session"
        style={{
          width: "100%",
          padding: "14px 24px",
          borderRadius: "var(--radius-lg)",
          background: connecting ? "var(--bg-elevated)" : "var(--primary)",
          color: connecting ? "var(--text-muted)" : "white",
          fontWeight: 600,
          fontFamily: "'Figtree', sans-serif",
          fontSize: "0.95rem",
          border: "none",
          cursor: connecting ? "default" : "pointer",
          transition: `background var(--duration-fast) var(--ease-out), box-shadow var(--duration-fast) var(--ease-out)`,
          boxShadow: connecting
            ? "none"
            : "0 2px 8px rgba(8, 145, 178, 0.25)",
        }}
        onMouseEnter={(e) => {
          if (connecting) return;
          e.currentTarget.style.background = "var(--primary-hover)";
          e.currentTarget.style.boxShadow = "0 4px 16px rgba(8, 145, 178, 0.35)";
        }}
        onMouseLeave={(e) => {
          if (connecting) return;
          e.currentTarget.style.background = "var(--primary)";
          e.currentTarget.style.boxShadow = "0 2px 8px rgba(8, 145, 178, 0.25)";
        }}
      >
        {connecting ? "Connecting..." : "Start Voice Session"}
      </button>
      {error && (
        <p
          style={{
            marginTop: 16,
            color: "var(--danger)",
            fontSize: "0.85rem",
            textAlign: "center",
          }}
          role="alert"
        >
          {error}
        </p>
      )}
    </div>
  );
}



function VoiceRoom({
  connectionDetails,
  onDisconnect,
}: {
  connectionDetails: ConnectionDetails;
  onDisconnect: () => void;
}) {
  return (
    <LiveKitRoom
      token={connectionDetails.participantToken}
      serverUrl={connectionDetails.serverUrl}
      connect={true}
      audio={true}
      video={false}
      style={{ width: "100%" }}
      onDisconnected={onDisconnect}
    >
      <VoiceRoomContent />
      <RoomAudioRenderer />
    </LiveKitRoom>
  );
}

function VoiceRoomContent() {
  const { state, audioTrack } = useVoiceAssistant();
  const { localParticipant } = useLocalParticipant();

  
  const [pipeActive, setPipeActive] = useState(false);
  const [pipeStage, setPipeStage] = useState("");
  const [pipeTimings, setPipeTimings] = useState<Record<string, number>>({});
  const [pipeRoute, setPipeRoute] = useState("");
  const [pipeAnswer, setPipeAnswer] = useState("");
  const [pipeSqlRows, setPipeSqlRows] = useState<number>(0);
  const [pipeRagHits, setPipeRagHits] = useState<number>(0);
  const stageStarts = useRef<Record<string, number>>({});
  const prevState = useRef<string>("idle");

  useEffect(() => {
    const now = performance.now();
    const prev = prevState.current;
    prevState.current = state;

    
    if (prev !== state && stageStarts.current[prev]) {
      const elapsed = now - stageStarts.current[prev];
      setPipeTimings((t) => ({ ...t, [prev]: elapsed }));
    }

    
    stageStarts.current[state] = now;

    
    const stageMap: Record<string, string> = {
      listening: "stt",
      thinking: "routing",
      speaking: "tts",
    };
    const visualStage = stageMap[state] || "";
    setPipeStage(visualStage);

    if (state === "listening" || state === "thinking" || state === "speaking") {
      setPipeActive(true);
    }

    
    if (state === "idle" && prev === "speaking") {
      setTimeout(() => setPipeActive(false), 3000);
      localParticipant
        ?.performRpc({ destinationIdentity: localParticipant.identity, method: "get_pipeline_timings", payload: "" })
        .then((resp: string) => {
          try {
            const t = JSON.parse(resp);
            setPipeTimings({
              routing: t.route_ms || 0,
              data: t.data_ms || 0,
              total: t.total_pipeline_ms || 0,
            });
            setPipeRoute(t.route || "");
            setPipeSqlRows(t.sql_rows || 0);
            setPipeRagHits(t.rag_hits || 0);
          } catch {}
        })
        .catch(() => {});
    }
  }, [state, localParticipant]);

  const stateLabel: Record<string, { label: string; color: string; bg: string }> = {
    connecting: { label: "Connecting", color: "var(--warning)", bg: "var(--warning-bg)" },
    listening: { label: "Listening", color: "var(--success)", bg: "var(--success-bg)" },
    thinking: { label: "Processing query", color: "var(--info)", bg: "var(--info-bg)" },
    speaking: { label: "Speaking", color: "var(--primary)", bg: "var(--primary-muted)" },
    idle: { label: "Ready", color: "var(--text-muted)", bg: "var(--bg-elevated)" },
  };

  const current = stateLabel[state] || stateLabel.idle;

  return (
    <div
      className="animate-fade-in-scale"
      style={{
        background: "var(--bg-card)",
        border: "1px solid var(--border)",
        borderRadius: "var(--radius-xl)",
        padding: "clamp(24px, 5vw, 40px)",
        boxShadow: "var(--shadow-lg)",
      }}
    >
        <div style={{ display: "flex", justifyContent: "center", marginBottom: 28 }}>
          <span
            style={{
              display: "inline-flex",
              alignItems: "center",
              gap: 8,
              padding: "6px 16px",
              borderRadius: 40,
              fontSize: "0.8rem",
              fontWeight: 600,
              fontFamily: "'Figtree', sans-serif",
              letterSpacing: "0.02em",
              textTransform: "uppercase",
              background: current.bg,
              color: current.color,
              border: `1px solid ${current.color}20`,
            }}
          >
            <span
              style={{
                width: 8,
                height: 8,
                borderRadius: "50%",
                background: current.color,
                display: "inline-block",
              }}
            />
            {current.label}
          </span>
        </div>

        {}
        <PipelineVisualizer
          route={pipeRoute}
          answerPreview={pipeAnswer}
          stageTimings={pipeTimings}
          activeStage={pipeStage}
          isStreaming={pipeActive}
          sqlRows={pipeSqlRows || undefined}
          ragHits={pipeRagHits || undefined}
        />

        {}
        <div style={{ display: "flex", justifyContent: "center", marginBottom: 32 }}>
          <BarVisualizer
            state={state}
            barCount={5}
            trackRef={audioTrack}
            style={{ height: 64, width: 256 }}
          />
        </div>

        {}
        <div style={{ display: "flex", justifyContent: "center", gap: 12 }}>
          <VoiceAssistantControlBar />
          <DisconnectButton
            style={{
              padding: "10px 20px",
              borderRadius: "var(--radius-lg)",
              background: "var(--bg-elevated)",
              border: "1px solid var(--border)",
              color: "var(--text-secondary)",
              fontWeight: 600,
              fontFamily: "'Figtree', sans-serif",
              fontSize: "0.85rem",
              cursor: "pointer",
            }}
          >
            End Session
          </DisconnectButton>
      </div>
    </div>
  );
}
