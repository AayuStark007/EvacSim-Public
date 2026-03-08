'use client';

import { useCallback } from 'react';
import { useCanvas } from '@/hooks/useCanvas';
import { SimulationState } from '@/lib/types';

interface SimulationCanvasProps {
  stateRef: React.RefObject<SimulationState | null>;
  prevStateRef: React.RefObject<SimulationState | null>;
  onInjectObstacle?: (gridX: number, gridY: number, obstacleType: string) => void;
  onRemoveObstacle?: (gridX: number, gridY: number) => void;
}

export default function SimulationCanvas({ stateRef, prevStateRef, onInjectObstacle, onRemoveObstacle }: SimulationCanvasProps) {
  const handleClick = useCallback((gridX: number, gridY: number, obstacleType: string) => {
    onInjectObstacle?.(gridX, gridY, obstacleType);
  }, [onInjectObstacle]);

  const { canvasRef } = useCanvas({
    stateRef,
    prevStateRef,
    onCanvasClick: handleClick,
    onRemoveObstacle,
  });

  return (
    <div className="relative w-full h-full overflow-hidden rounded-xl border border-slate-800/50 bg-slate-950">
      <canvas
        ref={canvasRef}
        className="absolute inset-0 w-full h-full cursor-crosshair"
      />
      {/* Canvas overlay gradient at edges */}
      <div className="absolute inset-0 pointer-events-none rounded-xl"
        style={{
          boxShadow: 'inset 0 0 60px rgba(2, 6, 23, 0.6)',
        }}
      />
    </div>
  );
}
