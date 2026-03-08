'use client';

import { useRef, useEffect, useCallback } from 'react';
import type { SimulationState, Agent } from '@/lib/types';

function lerp(a: number, b: number, t: number): number {
  return a + (b - a) * t;
}

interface UseCanvasOptions {
  stateRef: React.RefObject<SimulationState | null>;
  prevStateRef: React.RefObject<SimulationState | null>;
  onCanvasClick?: (gridX: number, gridY: number, obstacleType: string) => void;
  onRemoveObstacle?: (gridX: number, gridY: number) => void;
}

// Stadium grid dimensions
const GRID_W = 100;
const GRID_H = 80;

export function useCanvas({ stateRef, prevStateRef, onCanvasClick, onRemoveObstacle }: UseCanvasOptions) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const rafRef = useRef<number>(0);
  const lastTickRef = useRef<number>(-1);
  const lastTickTimeRef = useRef<number>(performance.now());
  const tickIntervalRef = useRef<number>(50);
  const frameRef = useRef<number>(0);

  const prevAgentPosRef = useRef<Map<number, { x: number; y: number }>>(new Map());
  const prevResponderPosRef = useRef<Map<string, { x: number; y: number }>>(new Map());

  // Trail storage: agentId → array of {x, y, age}
  const trailsRef = useRef<Map<number, { x: number; y: number; age: number }[]>>(new Map());

  const pixelToGrid = useCallback((pixelX: number, pixelY: number, canvas: HTMLCanvasElement) => {
    const rect = canvas.getBoundingClientRect();
    const scaleX = canvas.width / rect.width;
    const scaleY = canvas.height / rect.height;
    const x = (pixelX - rect.left) * scaleX;
    const y = (pixelY - rect.top) * scaleY;
    const cellW = canvas.width / GRID_W;
    const cellH = canvas.height / GRID_H;
    return { gridX: Math.floor(x / cellW), gridY: Math.floor(y / cellH) };
  }, []);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    const handleClick = (e: MouseEvent) => {
      const { gridX, gridY } = pixelToGrid(e.clientX, e.clientY, canvas);
      if (e.shiftKey) {
        onRemoveObstacle?.(gridX, gridY);
      } else {
        onCanvasClick?.(gridX, gridY, "fire");
      }
    };
    const handleContextMenu = (e: MouseEvent) => {
      e.preventDefault();
      const { gridX, gridY } = pixelToGrid(e.clientX, e.clientY, canvas);
      onCanvasClick?.(gridX, gridY, "blockage");
    };
    canvas.addEventListener('click', handleClick);
    canvas.addEventListener('contextmenu', handleContextMenu);

    const handleResize = () => {
      const parent = canvas.parentElement;
      if (!parent) return;
      const dpr = window.devicePixelRatio || 1;
      canvas.width = parent.clientWidth * dpr;
      canvas.height = parent.clientHeight * dpr;
      canvas.style.width = `${parent.clientWidth}px`;
      canvas.style.height = `${parent.clientHeight}px`;
    };
    handleResize();
    window.addEventListener('resize', handleResize);

    const drawFrame = () => {
      const dpr = window.devicePixelRatio || 1;
      const w = canvas.width / dpr;
      const h = canvas.height / dpr;
      const cellW = w / GRID_W;
      const cellH = h / GRID_H;
      const frame = frameRef.current++;

      const now = performance.now();
      const timeSinceTick = now - lastTickTimeRef.current;
      const t = Math.min(timeSinceTick / tickIntervalRef.current, 1);

      const state = stateRef.current;

      // Reset transform and clear with radial gradient for depth
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      const bgGrad = ctx.createRadialGradient(w / 2, h / 2, 0, w / 2, h / 2, Math.max(w, h) * 0.7);
      bgGrad.addColorStop(0, '#0a1628');
      bgGrad.addColorStop(1, '#020617');
      ctx.fillStyle = bgGrad;
      ctx.fillRect(0, 0, w, h);

      // === Stadium layout (data-driven) ===
      const layout = state?.layout;
      if (layout) {
        // Concourse ring
        ctx.fillStyle = 'rgba(30, 41, 59, 0.6)';
        for (const c of layout.concourse) {
          ctx.fillRect(c.x * cellW, c.y * cellH, c.w * cellW, c.h * cellH);
        }

        // Seat sections
        ctx.fillStyle = 'rgba(30, 64, 110, 0.4)';
        for (const s of layout.seats) {
          ctx.fillRect(s.x * cellW, s.y * cellH, s.w * cellW, s.h * cellH);
          ctx.strokeStyle = 'rgba(51, 88, 140, 0.25)';
          ctx.lineWidth = 0.5;
          ctx.strokeRect(s.x * cellW, s.y * cellH, s.w * cellW, s.h * cellH);
        }

        // Aisles (dark corridors punched through seats)
        ctx.fillStyle = 'rgba(2, 6, 23, 0.9)';
        for (const a of layout.aisles) {
          ctx.fillRect(a.x * cellW, a.y * cellH, a.w * cellW, a.h * cellH);
        }

        // Pitch (dark green field)
        const p = layout.pitch;
        ctx.fillStyle = 'rgba(15, 70, 35, 0.55)';
        ctx.fillRect(p.x * cellW, p.y * cellH, p.w * cellW, p.h * cellH);
        ctx.strokeStyle = 'rgba(34, 197, 94, 0.3)';
        ctx.lineWidth = 1.5;
        ctx.strokeRect(p.x * cellW + 1, p.y * cellH + 1, p.w * cellW - 2, p.h * cellH - 2);
        const pcx = (p.x + p.w / 2) * cellW;
        const pcy = (p.y + p.h / 2) * cellH;
        const cr = Math.min(p.w * cellW, p.h * cellH) * 0.18;
        ctx.beginPath(); ctx.arc(pcx, pcy, cr, 0, Math.PI * 2); ctx.stroke();
        ctx.beginPath(); ctx.moveTo(pcx, p.y * cellH + 1); ctx.lineTo(pcx, (p.y + p.h) * cellH - 1); ctx.stroke();

        // Inner structural walls + section dividers (with vomitory gaps)
        ctx.fillStyle = 'rgba(120, 130, 150, 0.75)';
        for (const wl of layout.walls) {
          ctx.fillRect(wl.x * cellW, wl.y * cellH, wl.w * cellW, wl.h * cellH);
        }
      }

      // Outer wall border
      ctx.strokeStyle = 'rgba(100, 116, 139, 0.3)';
      ctx.lineWidth = 2;
      ctx.strokeRect(cellW * 0.5, cellH * 0.5, (GRID_W - 1) * cellW, (GRID_H - 1) * cellH);

      // Subtle grid
      ctx.strokeStyle = 'rgba(100, 116, 139, 0.04)';
      ctx.lineWidth = 0.5;
      for (let gx = 0; gx <= GRID_W; gx += 10) {
        ctx.beginPath(); ctx.moveTo(gx * cellW, 0); ctx.lineTo(gx * cellW, h); ctx.stroke();
      }
      for (let gy = 0; gy <= GRID_H; gy += 10) {
        ctx.beginPath(); ctx.moveTo(0, gy * cellH); ctx.lineTo(w, gy * cellH); ctx.stroke();
      }

      // === Draw exits from server data or defaults ===
      const exits = state?.exits ?? [
        { id: 'A', x: 50, y: 0, width: 5, type: 'main', status: 'open' },
        { id: 'B', x: 50, y: 79, width: 5, type: 'main', status: 'open' },
        { id: 'C', x: 0, y: 40, width: 5, type: 'main', status: 'open' },
        { id: 'D', x: 99, y: 40, width: 5, type: 'main', status: 'open' },
      ];

      const pulsePhase = Math.sin(frame * 0.04) * 0.3 + 0.7;
      for (const exit of exits) {
        const isOpen = exit.status === 'open';
        const isEmergency = exit.type === 'emergency';
        const baseColor = isOpen ? [34, 197, 94] : exit.status === 'closed' ? [239, 68, 68] : [234, 179, 8]; // green / red / yellow

        // Determine exit cell span
        const half = Math.floor(exit.width / 2);
        let x0: number, y0: number, x1: number, y1: number;
        if (exit.y === 0 || exit.y === GRID_H - 1) {
          // Horizontal exit (top/bottom)
          x0 = (exit.x - half) * cellW;
          y0 = exit.y * cellH;
          x1 = exit.width * cellW;
          y1 = cellH;
        } else {
          // Vertical exit (left/right)
          x0 = exit.x * cellW;
          y0 = (exit.y - half) * cellH;
          x1 = cellW;
          y1 = exit.width * cellH;
        }

        const cx = x0 + x1 / 2;
        const cy = y0 + y1 / 2;

        // Pulsing glow
        if (isOpen || exit.status === 'closed') {
          const glowR = Math.max(x1, y1) * (1.5 + Math.sin(frame * 0.03) * 0.5);
          const grad = ctx.createRadialGradient(cx, cy, 0, cx, cy, glowR);
          const alpha = isOpen ? 0.3 * pulsePhase : 0.25;
          grad.addColorStop(0, `rgba(${baseColor.join(',')}, ${alpha})`);
          grad.addColorStop(0.5, `rgba(${baseColor.join(',')}, ${alpha * 0.4})`);
          grad.addColorStop(1, `rgba(${baseColor.join(',')}, 0)`);
          ctx.fillStyle = grad;
          ctx.beginPath(); ctx.arc(cx, cy, glowR, 0, Math.PI * 2); ctx.fill();
        }

        // Exit rectangle
        ctx.fillStyle = `rgba(${baseColor.join(',')}, ${0.6 + pulsePhase * 0.25})`;
        ctx.fillRect(x0, y0, x1, y1);

        // Label — inward-facing with dark pill background
        ctx.font = `bold ${Math.max(11, cellW * 1.2)}px Inter, system-ui, sans-serif`;
        const exitText = `Exit ${exit.id}${isEmergency ? ' ⚠' : ''}`;
        const etw = ctx.measureText(exitText).width;
        let lx = cx, ly = cy;
        if (exit.y === 0) ly = cy + cellH + 6;
        else if (exit.y === GRID_H - 1) ly = cy - cellH - 6;
        if (exit.x === 0) lx = cx + cellW + 8;
        else if (exit.x === GRID_W - 1) lx = cx - cellW - 8;
        const eph = 16, epad = 5;
        ctx.fillStyle = 'rgba(2, 6, 23, 0.80)';
        ctx.fillRect(lx - etw / 2 - epad, ly - eph / 2, etw + epad * 2, eph);
        ctx.fillStyle = `rgba(${baseColor.join(',')}, 0.9)`;
        ctx.fillRect(lx - etw / 2 - epad, ly - eph / 2, 3, eph);
        ctx.fillStyle = '#ffffff';
        ctx.textAlign = 'center';
        ctx.textBaseline = 'middle';
        ctx.fillText(exitText, lx, ly);
      }

      // === Draw hazards (fire/blockage) from server data ===
      const hazards = state?.hazards ?? [];
      for (const h of hazards) {
        const hx = h.x * cellW;
        const hy = h.y * cellH;

        if (h.type === 'fire') {
          // Fire: animated orange-red glow
          const flicker = Math.sin(frame * 0.15 + h.x * 3 + h.y * 7) * 0.15 + 0.85;
          const fireR = cellW * 2.5 * flicker;

          const grad = ctx.createRadialGradient(hx + cellW / 2, hy + cellH / 2, 0, hx + cellW / 2, hy + cellH / 2, fireR);
          grad.addColorStop(0, `rgba(255, 100, 0, ${0.6 * flicker})`);
          grad.addColorStop(0.3, `rgba(255, 50, 0, ${0.4 * flicker})`);
          grad.addColorStop(0.7, `rgba(200, 0, 0, ${0.15 * flicker})`);
          grad.addColorStop(1, 'rgba(200, 0, 0, 0)');
          ctx.fillStyle = grad;
          ctx.beginPath(); ctx.arc(hx + cellW / 2, hy + cellH / 2, fireR, 0, Math.PI * 2); ctx.fill();

          // Inner flame
          ctx.fillStyle = `rgba(255, 200, 50, ${0.8 * flicker})`;
          ctx.fillRect(hx + cellW * 0.15, hy + cellH * 0.15, cellW * 0.7, cellH * 0.7);
        } else if (h.type === 'barricade') {
          const bcx = hx + cellW / 2;
          const bcy = hy + cellH / 2;
          const bPulse = Math.sin(frame * 0.04) * 0.1 + 0.9;

          const bGrad = ctx.createRadialGradient(bcx, bcy, 0, bcx, bcy, cellW * 2);
          bGrad.addColorStop(0, `rgba(234, 179, 8, ${0.2 * bPulse})`);
          bGrad.addColorStop(1, 'rgba(234, 179, 8, 0)');
          ctx.fillStyle = bGrad;
          ctx.beginPath(); ctx.arc(bcx, bcy, cellW * 2, 0, Math.PI * 2); ctx.fill();

          ctx.fillStyle = `rgba(234, 179, 8, ${0.7 * bPulse})`;
          ctx.fillRect(hx + cellW * 0.1, hy + cellH * 0.1, cellW * 0.8, cellH * 0.8);
          ctx.strokeStyle = `rgba(202, 138, 4, ${0.9 * bPulse})`;
          ctx.lineWidth = 1.5;
          ctx.strokeRect(hx + cellW * 0.1, hy + cellH * 0.1, cellW * 0.8, cellH * 0.8);

          ctx.strokeStyle = `rgba(161, 98, 7, ${0.5 * bPulse})`;
          ctx.lineWidth = 1;
          ctx.beginPath();
          ctx.moveTo(hx + cellW * 0.2, hy + cellH * 0.2);
          ctx.lineTo(hx + cellW * 0.8, hy + cellH * 0.8);
          ctx.moveTo(hx + cellW * 0.8, hy + cellH * 0.2);
          ctx.lineTo(hx + cellW * 0.2, hy + cellH * 0.8);
          ctx.stroke();
        } else {
          ctx.fillStyle = 'rgba(75, 85, 99, 0.8)';
          ctx.fillRect(hx, hy, cellW, cellH);
          ctx.strokeStyle = 'rgba(107, 114, 128, 0.6)';
          ctx.lineWidth = 1;
          ctx.strokeRect(hx, hy, cellW, cellH);
        }
      }

      if (!state) {
        // Loading state
        drawLoading(ctx, w, h, frame);
        rafRef.current = requestAnimationFrame(drawFrame);
        return;
      }

      if (state.tick !== lastTickRef.current) {
        const elapsed = now - lastTickTimeRef.current;
        if (lastTickRef.current >= 0 && elapsed > 10 && elapsed < 500) {
          tickIntervalRef.current = tickIntervalRef.current * 0.7 + elapsed * 0.3;
        }

        const prevState = prevStateRef.current;
        const newPrev = new Map<number, { x: number; y: number }>();
        if (prevState?.agents) {
          for (const a of prevState.agents) {
            newPrev.set(a.id, { x: a.x, y: a.y });
          }
        }
        prevAgentPosRef.current = newPrev;

        const newRespPrev = new Map<string, { x: number; y: number }>();
        if (prevState?.responders) {
          for (const r of prevState.responders) {
            newRespPrev.set(r.id, { x: r.x, y: r.y });
          }
        }
        prevResponderPosRef.current = newRespPrev;

        lastTickRef.current = state.tick;
        lastTickTimeRef.current = now;
      }

      // === Build agent position lookup from PREVIOUS tick (for lerp) ===
      const prevPos = prevAgentPosRef.current;

      // === Heat map overlay ===
      const heatCellSize = 4;
      const heatW = Math.ceil(GRID_W / heatCellSize);
      const heatH2 = Math.ceil(GRID_H / heatCellSize);
      const heatMap = new Float32Array(heatW * heatH2);
      const agents = state.agents ?? [];
      for (const agent of agents) {
        if (agent.state === 'evacuated') continue;
        const hhx = Math.floor(agent.x / heatCellSize);
        const hhy = Math.floor(agent.y / heatCellSize);
        if (hhx >= 0 && hhx < heatW && hhy >= 0 && hhy < heatH2) {
          heatMap[hhy * heatW + hhx] += 1;
        }
      }
      for (let hy2 = 0; hy2 < heatH2; hy2++) {
        for (let hx2 = 0; hx2 < heatW; hx2++) {
          const density = heatMap[hy2 * heatW + hx2];
          if (density > 2) {
            const intensity = Math.min(density / 15, 1);
            ctx.fillStyle = `rgba(255, ${Math.round(200 * (1 - intensity))}, 0, ${intensity * 0.12})`;
            ctx.fillRect(hx2 * heatCellSize * cellW, hy2 * heatCellSize * cellH, heatCellSize * cellW, heatCellSize * cellH);
          }
        }
      }

      // === Draw agent trails + agents ===
      const trails = trailsRef.current;

      // Age all trail points
      for (const trail of trails.values()) {
        for (const pt of trail) pt.age++;
      }
      // Prune old trail points
      for (const [id, trail] of trails) {
        while (trail.length > 0 && trail[0].age > 14) trail.shift();
        if (trail.length === 0) trails.delete(id);
      }

      for (const agent of agents) {
        if (agent.state === 'evacuated') continue;

        // Lerp position using ID-matched previous position
        const prev = prevPos.get(agent.id);
        let drawX: number, drawY: number;
        if (prev) {
          drawX = lerp(prev.x, agent.x, t) * cellW;
          drawY = lerp(prev.y, agent.y, t) * cellH;
        } else {
          drawX = agent.x * cellW;
          drawY = agent.y * cellH;
        }

        // Add to trail
        if (!trails.has(agent.id)) trails.set(agent.id, []);
        const trail = trails.get(agent.id)!;
        if (trail.length < 8) {
          trail.push({ x: drawX, y: drawY, age: 0 });
        } else {
          trail.shift();
          trail.push({ x: drawX, y: drawY, age: 0 });
        }

        const mt = agent.mobilityType ?? 'normal';
        const trailRgb = mt === 'elderly' ? '245,158,11' : mt === 'child' ? '6,182,212' : '59,130,246';

        // Draw trail (fading dots, color-matched to mobility type)
        if (agent.state === 'evacuating' && trail.length > 1) {
          for (let ti = 0; ti < trail.length - 1; ti++) {
            const pt = trail[ti];
            const opacity = (1 - pt.age / 14) * 0.5;
            if (opacity <= 0) continue;
            ctx.beginPath();
            ctx.arc(pt.x, pt.y, Math.max(1, cellW * 0.15), 0, Math.PI * 2);
            ctx.fillStyle = `rgba(${trailRgb}, ${opacity})`;
            ctx.fill();
          }
        }

        const radiusMul = mt === 'elderly' ? 0.30 : mt === 'child' ? 0.25 : 0.35;
        const radius = Math.max(2, cellW * radiusMul);
        let color: string;
        let glowAlpha: number;
        let glowRgb: string;

        switch (agent.state) {
          case 'trapped':
            color = '#ef4444';
            glowRgb = '239,68,68';
            glowAlpha = 0.4 + Math.sin(frame * 0.12 + agent.id) * 0.2;
            ctx.beginPath();
            ctx.arc(drawX, drawY, radius * 3, 0, Math.PI * 2);
            ctx.fillStyle = `rgba(239, 68, 68, ${glowAlpha * 0.3})`;
            ctx.fill();
            break;
          case 'idle':
            color = '#94a3b8';
            glowRgb = '148,163,184';
            glowAlpha = 0.15;
            break;
          default: {
            if (mt === 'elderly') {
              color = '#f59e0b';
              glowRgb = '245,158,11';
              glowAlpha = 0.15;
            } else if (mt === 'child') {
              color = '#06b6d4';
              glowRgb = '6,182,212';
              glowAlpha = 0.25;
            } else {
              color = '#3b82f6';
              glowRgb = '59,130,246';
              glowAlpha = 0.2;
            }
          }
        }

        ctx.beginPath();
        ctx.arc(drawX, drawY, radius * 1.8, 0, Math.PI * 2);
        ctx.fillStyle = `rgba(${glowRgb}, ${glowAlpha})`;
        ctx.fill();

        ctx.beginPath();
        ctx.arc(drawX, drawY, radius, 0, Math.PI * 2);
        ctx.fillStyle = color;
        ctx.fill();
      }

      if (state.responders) {
        const respPrev = prevResponderPosRef.current;
        for (const resp of state.responders) {
          const rp = respPrev.get(resp.id);
          const rx = (rp ? lerp(rp.x, resp.x, t) : resp.x) * cellW;
          const ry = (rp ? lerp(rp.y, resp.y, t) : resp.y) * cellH;
          const rSize = Math.max(5, cellW * 0.7);
          const pulse = Math.sin(frame * 0.06) * 0.3 + 1;

          // Responder pulse ring
          ctx.beginPath();
          ctx.arc(rx, ry, rSize * 3 * pulse, 0, Math.PI * 2);
          ctx.strokeStyle = `rgba(34, 211, 238, ${0.2 / pulse})`;
          ctx.lineWidth = 1.5;
          ctx.stroke();

          // Glow
          const rGrad = ctx.createRadialGradient(rx, ry, 0, rx, ry, rSize * 3.5);
          rGrad.addColorStop(0, 'rgba(34, 211, 238, 0.35)');
          rGrad.addColorStop(1, 'rgba(34, 211, 238, 0)');
          ctx.fillStyle = rGrad;
          ctx.beginPath(); ctx.arc(rx, ry, rSize * 3.5, 0, Math.PI * 2); ctx.fill();

          // Diamond shape
          ctx.beginPath();
          ctx.moveTo(rx, ry - rSize);
          ctx.lineTo(rx + rSize * 0.7, ry);
          ctx.lineTo(rx, ry + rSize);
          ctx.lineTo(rx - rSize * 0.7, ry);
          ctx.closePath();
          ctx.fillStyle = '#22d3ee';
          ctx.fill();
          ctx.strokeStyle = '#a5f3fc';
          ctx.lineWidth = 1;
          ctx.stroke();

          // Label — float above diamond with dark pill background
          ctx.font = `bold ${Math.max(11, cellW * 0.7)}px Inter, system-ui, sans-serif`;
          const rlabelText = resp.id;
          const rtw = ctx.measureText(rlabelText).width;
          const rlabelY = ry - rSize - 14;
          const rpad = 4;
          const rph = 14;
          ctx.fillStyle = 'rgba(2, 6, 23, 0.75)';
          ctx.fillRect(rx - rtw / 2 - rpad, rlabelY - rph / 2, rtw + rpad * 2, rph);
          ctx.fillStyle = '#ffffff';
          ctx.textAlign = 'center';
          ctx.textBaseline = 'middle';
          ctx.fillText(rlabelText, rx, rlabelY);
        }
      }

      // === Section labels ===
      if (layout) {
        ctx.save();
        ctx.font = `${Math.max(9, cellW * 0.9)}px Inter, system-ui, sans-serif`;
        ctx.textAlign = 'center';
        ctx.textBaseline = 'middle';
        ctx.fillStyle = 'rgba(148, 163, 184, 0.18)';
        ctx.fillText('NORTH STAND', 50 * cellW, 15 * cellH);
        ctx.fillText('SOUTH STAND', 50 * cellW, 65 * cellH);
        ctx.fillText('WEST', 20 * cellW, 40 * cellH);
        ctx.fillText('EAST', 80 * cellW, 40 * cellH);
        ctx.restore();
      }

      // === Vignette overlay ===
      const vigGradT = ctx.createLinearGradient(0, 0, 0, h * 0.12);
      vigGradT.addColorStop(0, 'rgba(2,6,23,0.5)');
      vigGradT.addColorStop(1, 'rgba(2,6,23,0)');
      ctx.fillStyle = vigGradT;
      ctx.fillRect(0, 0, w, h * 0.12);

      const vigGradB = ctx.createLinearGradient(0, h * 0.88, 0, h);
      vigGradB.addColorStop(0, 'rgba(2,6,23,0)');
      vigGradB.addColorStop(1, 'rgba(2,6,23,0.5)');
      ctx.fillStyle = vigGradB;
      ctx.fillRect(0, h * 0.88, w, h * 0.12);

      const vigGradL = ctx.createLinearGradient(0, 0, w * 0.06, 0);
      vigGradL.addColorStop(0, 'rgba(2,6,23,0.4)');
      vigGradL.addColorStop(1, 'rgba(2,6,23,0)');
      ctx.fillStyle = vigGradL;
      ctx.fillRect(0, 0, w * 0.06, h);

      const vigGradR = ctx.createLinearGradient(w * 0.94, 0, w, 0);
      vigGradR.addColorStop(0, 'rgba(2,6,23,0)');
      vigGradR.addColorStop(1, 'rgba(2,6,23,0.4)');
      ctx.fillStyle = vigGradR;
      ctx.fillRect(w * 0.94, 0, w * 0.06, h);

      // === Legend ===
      drawLegend(ctx, w, h);

      rafRef.current = requestAnimationFrame(drawFrame);
    };

    rafRef.current = requestAnimationFrame(drawFrame);

    return () => {
      cancelAnimationFrame(rafRef.current);
      canvas.removeEventListener('click', handleClick);
      canvas.removeEventListener('contextmenu', handleContextMenu);
      window.removeEventListener('resize', handleResize);
    };
  }, [stateRef, prevStateRef, pixelToGrid, onCanvasClick, onRemoveObstacle]);

  return { canvasRef };
}

function drawLegend(ctx: CanvasRenderingContext2D, w: number, h: number) {
  const items: { color: string; label: string; shape?: 'diamond' | 'square' }[] = [
    { color: '#3b82f6', label: 'Normal' },
    { color: '#f59e0b', label: 'Elderly' },
    { color: '#06b6d4', label: 'Child' },
    { color: '#ef4444', label: 'Trapped' },
    { color: '#22d3ee', label: 'Responder', shape: 'diamond' },
    { color: '#ff6400', label: 'Fire', shape: 'square' },
    { color: '#4b5563', label: 'Blockage', shape: 'square' },
  ];
  const lx = 12;
  const ly = h - 12 - items.length * 16;
  const pw = 100;
  const ph = items.length * 16 + 10;

  ctx.save();
  ctx.fillStyle = 'rgba(2, 6, 23, 0.7)';
  ctx.beginPath();
  ctx.roundRect(lx - 4, ly - 6, pw, ph, 4);
  ctx.fill();

  ctx.font = '10px Inter, system-ui, sans-serif';
  ctx.textAlign = 'left';
  ctx.textBaseline = 'middle';

  items.forEach((item, i) => {
    const iy = ly + i * 16 + 6;
    if (item.shape === 'diamond') {
      ctx.beginPath();
      ctx.moveTo(lx + 5, iy - 4);
      ctx.lineTo(lx + 9, iy);
      ctx.lineTo(lx + 5, iy + 4);
      ctx.lineTo(lx + 1, iy);
      ctx.closePath();
      ctx.fillStyle = item.color;
      ctx.fill();
    } else if (item.shape === 'square') {
      ctx.fillStyle = item.color;
      ctx.fillRect(lx + 1, iy - 3.5, 7, 7);
    } else {
      ctx.beginPath();
      ctx.arc(lx + 5, iy, 3.5, 0, Math.PI * 2);
      ctx.fillStyle = item.color;
      ctx.fill();
    }
    ctx.fillStyle = 'rgba(203, 213, 225, 0.7)';
    ctx.fillText(item.label, lx + 16, iy);
  });
  ctx.restore();
}

function drawLoading(ctx: CanvasRenderingContext2D, w: number, h: number, frame: number) {
  ctx.save();
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';

  const alpha = Math.sin(frame * 0.03) * 0.3 + 0.7;
  ctx.fillStyle = `rgba(148, 163, 184, ${alpha})`;
  ctx.font = 'bold 18px Inter, system-ui, sans-serif';
  ctx.fillText('Waiting for simulation...', w / 2, h / 2 - 16);

  // Bouncing dots
  for (let i = 0; i < 4; i++) {
    const bounce = Math.sin(frame * 0.06 + i * 0.5) * 4;
    const dotA = Math.sin(frame * 0.04 + i * 0.8) * 0.3 + 0.5;
    ctx.beginPath();
    ctx.arc(w / 2 - 18 + i * 12, h / 2 + 14 + bounce, 2.5, 0, Math.PI * 2);
    ctx.fillStyle = `rgba(59, 130, 246, ${dotA})`;
    ctx.fill();
  }

  ctx.fillStyle = 'rgba(100, 116, 139, 0.5)';
  ctx.font = '12px Inter, system-ui, sans-serif';
  ctx.fillText('Click "Start" to begin evacuation', w / 2, h / 2 + 45);
  ctx.restore();
}
