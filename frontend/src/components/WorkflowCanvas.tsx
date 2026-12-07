import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type KeyboardEvent,
  type PointerEvent,
} from "react";
import type { Action, Execution } from "../contracts";
import { Icon } from "./Icons";
import { StatusBadge } from "./StatusBadge";
import { buildWorkflowGraph, type GraphNode } from "./workflowModel";

/**
 * Interactive SVG Workflow Graph Canvas.
 * Uses pure SVG viewBox transforms (CSP-safe, zero inline CSS transform styles),
 * real pointer drag pan, wheel zoom, ResizeObserver Fit-to-View accounting for
 * open inspector/summary rails, keyboard pan/zoom/node selection, and a mobile vertical flow.
 */
export function WorkflowCanvas({
  execution,
  actions,
  selectedNodeId,
  onSelectNode,
  inspectorOpen,
  summaryOpen,
}: {
  execution: Execution;
  actions: Action[];
  selectedNodeId: string;
  onSelectNode: (nodeId: string) => void;
  inspectorOpen: boolean;
  summaryOpen: boolean;
}) {
  const graph = useMemo(
    () => buildWorkflowGraph(execution, actions),
    [execution, actions],
  );
  const viewportRef = useRef<HTMLDivElement>(null);
  const [viewportSize, setViewportSize] = useState({ width: 820, height: 540 });
  const [zoomPct, setZoomPct] = useState(100);
  const [pan, setPan] = useState({ x: 0, y: 0 });
  const [fitMode, setFitMode] = useState(true);
  const [dragging, setDragging] = useState<{
    startX: number;
    startY: number;
    origPanX: number;
    origPanY: number;
  } | null>(null);

  const computeFitView = useCallback(
    (vpW: number, vpH: number) => {
      const safeW = Math.max(vpW, 320);
      const safeH = Math.max(vpH, 320);
      const gw = graph.bounds.width;
      const gh = graph.bounds.height;
      const rawScale = Math.min(
        1.1,
        Math.max(0.26, Math.min((safeW - 44) / gw, (safeH - 84) / gh)),
      );
      const zoom = Math.max(26, Math.floor(rawScale * 100));
      const scale = zoom / 100;
      const viewW = safeW / scale;
      const viewH = safeH / scale;
      const offsetX = graph.bounds.minX - (viewW - gw) / 2;
      const offsetY = graph.bounds.minY - (viewH - gh) / 2 - 20;
      return {
        zoom,
        panX: offsetX,
        panY: offsetY,
      };
    },
    [graph],
  );

  // Measure available canvas box whenever panels open/close or window resizes
  useEffect(() => {
    const el = viewportRef.current;
    if (!el) return;

    const updateSize = () => {
      const rect = el.getBoundingClientRect();
      if (rect.width > 0 && rect.height > 0) {
        setViewportSize({ width: rect.width, height: rect.height });
      }
    };
    updateSize();

    if (typeof ResizeObserver !== "undefined") {
      const ro = new ResizeObserver(updateSize);
      ro.observe(el);
      return () => ro.disconnect();
    }
    window.addEventListener("resize", updateSize);
    return () => window.removeEventListener("resize", updateSize);
  }, [inspectorOpen, summaryOpen]);

  // Apply Fit-to-View automatically when in fit mode and graph/viewport changes
  useEffect(() => {
    if (!fitMode) return;
    const fitted = computeFitView(viewportSize.width, viewportSize.height);
    setZoomPct(fitted.zoom);
    setPan({ x: fitted.panX, y: fitted.panY });
  }, [fitMode, viewportSize, computeFitView]);

  const scale = zoomPct / 100;
  const viewWidth = Math.max(320, viewportSize.width / scale);
  const viewHeight = Math.max(240, viewportSize.height / scale);
  const viewBox = `${pan.x.toFixed(1)} ${pan.y.toFixed(1)} ${viewWidth.toFixed(1)} ${viewHeight.toFixed(1)}`;

  const handleFit = () => {
    setFitMode(true);
    const rect = viewportRef.current?.getBoundingClientRect();
    const w = rect && rect.width > 0 ? rect.width : viewportSize.width;
    const h = rect && rect.height > 0 ? rect.height : viewportSize.height;
    if (rect && rect.width > 0 && rect.height > 0) {
      setViewportSize({ width: w, height: h });
    }
    const fitted = computeFitView(w, h);
    setZoomPct(fitted.zoom);
    setPan({ x: fitted.panX, y: fitted.panY });
  };

  const handleReset = () => {
    setFitMode(false);
    setZoomPct(100);
    setPan({ x: graph.bounds.minX, y: graph.bounds.minY - 24 });
  };

  const adjustZoom = useCallback(
    (delta: number) => {
      setFitMode(false);
      const nextZoom = Math.min(180, Math.max(26, zoomPct + delta));
      const oldScale = zoomPct / 100;
      const newScale = nextZoom / 100;
      const centerX = pan.x + viewportSize.width / (2 * oldScale);
      const centerY = pan.y + viewportSize.height / (2 * oldScale);
      setZoomPct(nextZoom);
      setPan({
        x: centerX - viewportSize.width / (2 * newScale),
        y: centerY - viewportSize.height / (2 * newScale),
      });
    },
    [zoomPct, pan, viewportSize],
  );

  // Attach non-passive wheel listener so Ctrl/Meta+wheel cleanly suppresses page zoom
  useEffect(() => {
    const el = viewportRef.current;
    if (!el) return;
    const handleWheel = (event: globalThis.WheelEvent) => {
      if (!event.ctrlKey && !event.metaKey) return;
      event.preventDefault();
      adjustZoom(event.deltaY < 0 ? 10 : -10);
    };
    el.addEventListener("wheel", handleWheel, { passive: false });
    return () => el.removeEventListener("wheel", handleWheel);
  }, [adjustZoom]);

  const onPointerDown = (event: PointerEvent<HTMLDivElement>) => {
    if ((event.target as Element).closest(".wf-node")) return;
    event.currentTarget.setPointerCapture?.(event.pointerId);
    setFitMode(false);
    setDragging({
      startX: event.clientX,
      startY: event.clientY,
      origPanX: pan.x,
      origPanY: pan.y,
    });
  };

  const onPointerMove = (event: PointerEvent<HTMLDivElement>) => {
    if (!dragging) return;
    const dx = (event.clientX - dragging.startX) / scale;
    const dy = (event.clientY - dragging.startY) / scale;
    setPan({ x: dragging.origPanX - dx, y: dragging.origPanY - dy });
  };

  const onPointerUp = () => setDragging(null);

  const onCanvasKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    if (event.target !== event.currentTarget) return;
    if (event.key === "+" || event.key === "=") {
      event.preventDefault();
      adjustZoom(10);
    } else if (event.key === "-") {
      event.preventDefault();
      adjustZoom(-10);
    } else if (event.key === "0") {
      event.preventDefault();
      handleFit();
    } else if (event.key === "ArrowLeft") {
      event.preventDefault();
      setFitMode(false);
      setPan((p) => ({ ...p, x: p.x - 40 }));
    } else if (event.key === "ArrowRight") {
      event.preventDefault();
      setFitMode(false);
      setPan((p) => ({ ...p, x: p.x + 40 }));
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      setFitMode(false);
      setPan((p) => ({ ...p, y: p.y - 40 }));
    } else if (event.key === "ArrowDown") {
      event.preventDefault();
      setFitMode(false);
      setPan((p) => ({ ...p, y: p.y + 40 }));
    }
  };

  const renderSvgNode = (node: GraphNode) => {
    const selected = selectedNodeId === node.id;
    const pillW = Math.min(node.w - 24, Math.max(76, node.statusLabel.length * 6.8 + 18));
    const displaySub =
      node.subtitle.length > 29 ? node.subtitle.slice(0, 28) + "…" : node.subtitle;

    return (
      <g
        key={node.id}
        className={`wf-node tone-${node.tone} ${selected ? "selected" : ""} ${
          node.kind === "phase" ? "is-phase" : "is-action"
        }`}
        transform={`translate(${node.x}, ${node.y})`}
        role="button"
        tabIndex={0}
        aria-pressed={selected}
        aria-label={`${node.title} — ${node.statusLabel}`}
        onClick={() => onSelectNode(node.id)}
        onKeyDown={(e) => {
          if (e.key === "Enter" || e.key === " ") {
            e.preventDefault();
            onSelectNode(node.id);
          }
        }}
      >
        <rect
          className="wf-node-box"
          x={0}
          y={0}
          width={node.w}
          height={node.h}
          rx={10}
        />
        <text className="wf-node-kind" x={12} y={19}>
          {node.kind === "phase"
            ? "CONCEPTUAL PHASE"
            : node.isRecovery
              ? "RECOVERY ACTION"
              : `ACTION #${node.action?.ordinal ?? ""}`}
        </text>
        <text className="wf-node-title" x={12} y={38}>
          {node.title}
        </text>
        <text className="wf-node-sub" x={12} y={55}>
          {displaySub}
        </text>
        <rect
          className={`wf-status-pill tone-${node.tone}`}
          x={12}
          y={64}
          width={pillW}
          height={19}
          rx={9.5}
        />
        <text className={`wf-status-text tone-${node.tone}`} x={21} y={77}>
          {node.statusLabel}
        </text>
      </g>
    );
  };

  return (
    <div className="studio-main">
      {/* Desktop / Tablet Interactive SVG Canvas */}
      <div
        ref={viewportRef}
        className={`canvas-viewport ${dragging ? "panning" : ""}`}
        tabIndex={0}
        role="region"
        aria-label="Interactive execution workflow canvas. Drag to pan, +/- to zoom, 0 to fit, Tab to select nodes."
        onPointerDown={onPointerDown}
        onPointerMove={onPointerMove}
        onPointerUp={onPointerUp}
        onPointerCancel={onPointerUp}
        onKeyDown={onCanvasKeyDown}
      >
        <div className="canvas-boundary-pill">
          <Icon name="shield" size={13} />
          <span>TRUSTED GATEWAY AUTHORIZATION BOUNDARY</span>
        </div>

        <svg
          className="workflow-svg"
          viewBox={viewBox}
          role="group"
          aria-label="Observed workflow graph showing proposals, authorization, recovery, and receipts"
        >
          <defs>
            <marker
              id="wf-arrow-neutral"
              markerWidth="8"
              markerHeight="8"
              refX="7"
              refY="4"
              orient="auto"
            >
              <path d="M 1 1 L 7 4 L 1 7 z" fill="currentColor" className="wf-node-sub" />
            </marker>
            <marker
              id="wf-arrow-green"
              markerWidth="8"
              markerHeight="8"
              refX="7"
              refY="4"
              orient="auto"
            >
              <path d="M 1 1 L 7 4 L 1 7 z" className="wf-status-text tone-green" />
            </marker>
            <marker
              id="wf-arrow-violet"
              markerWidth="8"
              markerHeight="8"
              refX="7"
              refY="4"
              orient="auto"
            >
              <path d="M 1 1 L 7 4 L 1 7 z" className="wf-status-text tone-violet" />
            </marker>
            <marker
              id="wf-arrow-red"
              markerWidth="8"
              markerHeight="8"
              refX="7"
              refY="4"
              orient="auto"
            >
              <path d="M 1 1 L 7 4 L 1 7 z" className="wf-status-text tone-red" />
            </marker>
          </defs>

          {graph.edges.map((edge) => {
            const marker =
              edge.edgeTone === "energized"
                ? "url(#wf-arrow-green)"
                : edge.edgeTone === "recovery"
                  ? "url(#wf-arrow-violet)"
                  : edge.edgeTone === "denied"
                    ? "url(#wf-arrow-red)"
                    : "url(#wf-arrow-neutral)";
            return (
              <g key={edge.id}>
                <path
                  d={edge.path}
                  className={`wf-edge ${edge.edgeTone}`}
                  markerEnd={marker}
                />
                {edge.label && edge.labelX !== undefined && edge.labelY !== undefined && (() => {
                  const boxW = Math.max(120, edge.label.length * 6.5 + 14);
                  const anchor = edge.labelAnchor ?? "middle";
                  const rectX =
                    anchor === "end"
                      ? edge.labelX - boxW + 6
                      : anchor === "start"
                        ? edge.labelX - 6
                        : edge.labelX - boxW / 2;
                  return (
                    <g>
                      <rect
                        className="wf-recovery-pill"
                        x={rectX}
                        y={edge.labelY - 13}
                        width={boxW}
                        height={20}
                        rx={6}
                      />
                      <text
                        className="wf-recovery-note"
                        x={edge.labelX}
                        y={edge.labelY}
                        textAnchor={anchor}
                      >
                        {edge.label}
                      </text>
                    </g>
                  );
                })()}
              </g>
            );
          })}

          {graph.nodes.map(renderSvgNode)}
        </svg>
      </div>

      {/* Toolbar neatly separated below canvas — NEVER overlaps zoom/legend controls */}
      <div className="canvas-toolbar">
        <div className="canvas-controls" role="group" aria-label="Canvas zoom and fit controls">
          <button
            type="button"
            aria-label="Zoom out"
            onClick={() => adjustZoom(-15)}
          >
            <Icon name="zoomOut" size={15} />
          </button>
          <span className="canvas-zoom-readout" aria-live="polite">
            {zoomPct}%
          </span>
          <button
            type="button"
            aria-label="Zoom in"
            onClick={() => adjustZoom(15)}
          >
            <Icon name="zoomIn" size={15} />
          </button>
          <button
            type="button"
            aria-label="Fit to view"
            onClick={handleFit}
          >
            <Icon name="fit" size={14} />
            <span>Fit</span>
          </button>
          <button
            type="button"
            aria-label="Reset view"
            onClick={handleReset}
          >
            <Icon name="reset" size={14} />
            <span>Reset</span>
          </button>
        </div>

        <div className="canvas-legend" aria-label="Workflow legend">
          <span className="canvas-legend-item">
            <span className="canvas-legend-dot green" /> Committed
          </span>
          <span className="canvas-legend-item">
            <span className="canvas-legend-dot amber" /> Approval required
          </span>
          <span className="canvas-legend-item">
            <span className="canvas-legend-dot red" /> Denied / Failed
          </span>
          <span className="canvas-legend-item">
            <span className="canvas-legend-dot violet" /> Bounded recovery
          </span>
        </div>
      </div>

      {/* Mobile Dedicated Vertical Workflow Flow */}
      <div className="workflow-mobile-list" aria-label="Execution workflow steps">
        {graph.nodes.map((node) => (
          <button
            key={node.id}
            type="button"
            className={`workflow-mobile-card ${selectedNodeId === node.id ? "selected" : ""} ${
              node.isRecovery ? "is-recovery" : ""
            }`}
            aria-pressed={selectedNodeId === node.id}
            onClick={() => onSelectNode(node.id)}
          >
            <div>
              <span className="eyebrow">
                {node.kind === "phase"
                  ? "Conceptual phase"
                  : node.isRecovery
                    ? "Recovery alternative"
                    : `Action #${node.action?.ordinal}`}
              </span>
              <strong>{node.title}</strong>
              <span className="table-row-meta mono">{node.subtitle}</span>
            </div>
            <StatusBadge value={node.statusLabel} />
          </button>
        ))}
      </div>
    </div>
  );
}
