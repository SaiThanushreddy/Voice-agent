"use client";

import { useEffect, useState } from "react";

type Stage = {
  name: string;
  icon: string;
  status: "waiting" | "active" | "done";
  time_ms?: number;
  detail?: string;
};

const STAGES: Omit<Stage, "status" | "time_ms" | "detail">[] = [
  { name: "STT", icon: "🎤" },
  { name: "Routing", icon: "🧠" },
  { name: "SQL", icon: "🗄️" },
  { name: "RAG", icon: "📚" },
  { name: "Answer", icon: "✨" },
  { name: "TTS", icon: "🔊" },
];

type Props = {
  transcript?: string;
  route?: string;
  confidence?: number;
  sqlRows?: number;
  ragHits?: number;
  answerPreview?: string;
  stageTimings: Record<string, number>;
  activeStage: string;
  isStreaming: boolean;
};

export function PipelineVisualizer({
  transcript,
  route,
  confidence,
  sqlRows,
  ragHits,
  answerPreview,
  stageTimings,
  activeStage,
  isStreaming,
}: Props) {
  if (!isStreaming && !activeStage) return null;

  return (
    <div
      style={{
        marginTop: 16,
        padding: "16px 20px",
        borderRadius: "var(--radius-lg)",
        background: "var(--bg-card)",
        border: "1px solid var(--border)",
        animation: "fade-in 200ms ease-out",
      }}
    >
      {}
      <div
        style={{
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
          gap: 4,
          marginBottom: 16,
        }}
      >
        {STAGES.map((stage, i) => {
          const isActive = activeStage === stage.name.toLowerCase();
          const timing = stageTimings[stage.name.toLowerCase()];
          const isDone = timing !== undefined;
          const status = isActive ? "active" : isDone ? "done" : "waiting";

          return (
            <div key={stage.name} style={{ display: "flex", alignItems: "center" }}>
              {i > 0 && (
                <div
                  style={{
                    width: 24,
                    height: 2,
                    background:
                      status === "done"
                        ? "var(--primary)"
                        : "var(--border)",
                    borderRadius: 1,
                    transition: "background 300ms",
                  }}
                />
              )}
              <div
                style={{
                  display: "flex",
                  flexDirection: "column",
                  alignItems: "center",
                  gap: 4,
                }}
              >
                <div
                  style={{
                    width: 40,
                    height: 40,
                    borderRadius: "var(--radius-md)",
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "center",
                    fontSize: "1rem",
                    transition: "all 300ms",
                    background:
                      status === "active"
                        ? "var(--primary-muted)"
                        : status === "done"
                          ? "var(--success-bg)"
                          : "var(--bg-elevated)",
                    border:
                      status === "active"
                        ? "2px solid var(--primary)"
                        : status === "done"
                          ? "1px solid var(--success)"
                          : "1px solid var(--border)",
                    transform: status === "active" ? "scale(1.1)" : "scale(1)",
                    animation:
                      status === "active"
                        ? "pulse-glow 1.5s ease-in-out infinite"
                        : "none",
                  }}
                  title={stage.name}
                >
                  {stage.icon}
                </div>
                <span
                  style={{
                    fontSize: "0.6rem",
                    fontWeight: 600,
                    fontFamily: "'Figtree', sans-serif",
                    textTransform: "uppercase",
                    letterSpacing: "0.04em",
                    color:
                      status === "active"
                        ? "var(--primary)"
                        : status === "done"
                          ? "var(--text-secondary)"
                          : "var(--text-muted)",
                  }}
                >
                  {stage.name}
                </span>
                {timing !== undefined && (
                  <span
                    style={{
                      fontSize: "0.55rem",
                      fontFamily: "'Figtree', sans-serif",
                      color: "var(--accent)",
                      fontWeight: 600,
                    }}
                  >
                    {Math.round(timing)}ms
                  </span>
                )}
              </div>
            </div>
          );
        })}
      </div>

      {}
      <div
        style={{
          display: "flex",
          flexDirection: "column",
          gap: 8,
          fontSize: "0.8rem",
        }}
      >
        {transcript && (
          <PipelineRow
            label="Heard"
            value={transcript}
            color="var(--text-secondary)"
          />
        )}
        {route && (
          <PipelineRow
            label="Route"
            value={
              <span
                style={{
                  display: "inline-flex",
                  alignItems: "center",
                  gap: 6,
                  padding: "2px 10px",
                  borderRadius: 40,
                  fontSize: "0.7rem",
                  fontWeight: 700,
                  fontFamily: "'Figtree', sans-serif",
                  textTransform: "uppercase",
                  letterSpacing: "0.04em",
                  background:
                    route === "sql"
                      ? "var(--info-bg)"
                      : route === "rag"
                        ? "var(--success-bg)"
                        : "var(--warning-bg)",
                  color:
                    route === "sql"
                      ? "var(--info)"
                      : route === "rag"
                        ? "var(--success)"
                        : "var(--warning)",
                  border: "1px solid rgba(0,0,0,0.06)",
                }}
              >
                {route}
                {confidence !== undefined && ` (${(confidence * 100).toFixed(0)}%)`}
              </span>
            }
          />
        )}
        {(sqlRows !== undefined || ragHits !== undefined) && (
          <PipelineRow
            label="Data"
            value={[
              sqlRows !== undefined && `SQL: ${sqlRows} rows`,
              ragHits !== undefined && `RAG: ${ragHits} docs`,
            ]
              .filter(Boolean)
              .join(" · ")}
            color="var(--text-muted)"
          />
        )}
        {answerPreview && (
          <PipelineRow
            label="Answer"
            value={
              <span style={{ color: "var(--text)" }}>
                {answerPreview.length > 120
                  ? answerPreview.slice(0, 120) + "..."
                  : answerPreview}
                {isStreaming && (
                  <span
                    style={{
                      display: "inline-block",
                      width: 2,
                      height: 14,
                      background: "var(--primary)",
                      marginLeft: 4,
                      verticalAlign: "text-bottom",
                      animation: "blink 1s step-end infinite",
                    }}
                  />
                )}
              </span>
            }
          />
        )}
      </div>
    </div>
  );
}

function PipelineRow({
  label,
  value,
  color,
}: {
  label: string;
  value: React.ReactNode;
  color?: string;
}) {
  return (
    <div style={{ display: "flex", gap: 12, alignItems: "baseline" }}>
      <span
        style={{
          fontSize: "0.65rem",
          fontWeight: 700,
          fontFamily: "'Figtree', sans-serif",
          textTransform: "uppercase",
          letterSpacing: "0.06em",
          color: "var(--text-muted)",
          minWidth: 52,
          flexShrink: 0,
        }}
      >
        {label}
      </span>
      <span
        style={{
          color: color || "var(--text)",
          lineHeight: 1.5,
          wordBreak: "break-word",
        }}
      >
        {value}
      </span>
    </div>
  );
}
