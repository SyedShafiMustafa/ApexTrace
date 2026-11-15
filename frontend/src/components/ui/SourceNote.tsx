import { Info } from 'lucide-react';
import { DATA_LIMITATIONS, DATA_SOURCE_LABEL, SOURCE_DETAILS, SOURCE_EXPLANATION } from '@/data/provenance';

interface SourceNoteProps {
  compact?: boolean;
  showLimitations?: boolean;
}

/**
 * Provenance note for API-backed screens.
 */
export function SourceNote({ compact = false, showLimitations = false }: SourceNoteProps) {
  return (
    <div className="rounded-md border border-emerald-500/20 bg-emerald-500/[0.04] px-4 py-3">
      <div className="flex items-start gap-2.5">
        <Info className="mt-0.5 h-4 w-4 shrink-0 text-emerald-400" aria-hidden="true" />
        <div className="min-w-0">
          <p className="text-[10px] font-semibold uppercase tracking-[0.14em] text-emerald-300">
            {DATA_SOURCE_LABEL}
          </p>
          <p className="mt-1 text-xs leading-relaxed text-slate-300">{SOURCE_EXPLANATION}</p>
          {!compact && (
            <ul className="mt-2 space-y-1">
              {SOURCE_DETAILS.map((detail) => (
                <li key={detail} className="flex gap-2 text-[11px] leading-relaxed text-muted">
                  <span className="mt-1.5 h-1 w-1 shrink-0 rounded-full bg-slate-600" />
                  {detail}
                </li>
              ))}
            </ul>
          )}
          {showLimitations && (
            <div className="mt-3 border-t border-emerald-500/15 pt-2">
              <p className="text-[10px] font-semibold uppercase tracking-[0.14em] text-muted">
                Data limitations
              </p>
              <ul className="mt-1.5 grid gap-1 sm:grid-cols-2">
                {DATA_LIMITATIONS.map((item) => (
                  <li key={item} className="text-[11px] leading-relaxed text-muted">
                    · {item}
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
