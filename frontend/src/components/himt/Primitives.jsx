export const Logo = ({ className = "" }) => (
  <div className={`flex items-center gap-3 ${className}`} data-testid="himt-logo">
    <div className="h-10 w-10 bg-[#0A2540] rounded-sm flex items-center justify-center">
      <svg viewBox="0 0 24 24" className="h-6 w-6 text-white" fill="none" stroke="currentColor" strokeWidth="2.5">
        <path d="M3 18h18M4 14l8-10 8 10M12 14v4" strokeLinecap="square" strokeLinejoin="miter" />
      </svg>
    </div>
    <div className="font-display font-black text-[#0A2540] leading-none">
      <div className="text-xl tracking-tighter">HIMT</div>
      <div className="text-[9px] tracking-[0.3em] uppercase text-slate-500 mt-0.5">Oral Assessment</div>
    </div>
  </div>
);

export const RecordingDot = () => (
  <div className="flex items-center gap-2" data-testid="recording-indicator">
    <span className="h-2.5 w-2.5 rounded-full bg-[#EF4444] recording-pulse" />
    <span className="text-[10px] tracking-[0.25em] uppercase font-bold text-[#EF4444] font-mono">REC</span>
  </div>
);

export const VoiceWave = ({ active = false, level = 0 }) => (
  <div className="flex items-end gap-1 h-12" aria-hidden="true" data-testid="voice-wave">
    {[0, 1, 2, 3, 4, 5, 6].map((i) => {
      const h = active ? Math.max(14, Math.min(48, 14 + level * 300 + Math.random() * 14)) : 6;
      return (
        <span
          key={i}
          className={`voice-bar w-1.5 ${active ? "bg-[#0A2540]" : "bg-slate-300"} rounded-sm`}
          style={{ height: `${h}px` }}
        />
      );
    })}
  </div>
);

export const Overline = ({ children, className = "" }) => (
  <div className={`text-[11px] tracking-[0.25em] uppercase font-bold text-slate-500 ${className}`}>
    {children}
  </div>
);
