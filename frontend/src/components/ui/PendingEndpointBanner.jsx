import { Link } from 'react-router-dom';
import { Link2Off, Settings } from 'lucide-react';
import { env } from '../../config/env.js';
import { Badge } from './Badge.jsx';

export function PendingEndpointBanner({
  moduleName,
  serviceKey,
  note,
  compact = false,
}) {
  return (
    <div
      className={`flex flex-col gap-3 rounded-lg border border-amber-500/30 bg-amber-500/6 sm:flex-row sm:items-center sm:justify-between ${
        compact ? 'px-3.5 py-2.5' : 'px-4 py-3.5'
      }`}
    >
      <div className="flex min-w-0 items-start gap-2.5">
        <Link2Off className="mt-0.5 h-4 w-4 shrink-0 text-amber-300" aria-hidden="true" />
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-xs font-semibold text-amber-200">
              API Integration Pending Configuration
            </span>
            <Badge variant="amber" size="sm">
              {env.isApiBaseConfigured ? 'Endpoint Path Unset' : 'VITE_API_BASE_URL Unset'}
            </Badge>
          </div>
          <p className="mt-1 text-xs leading-relaxed text-ice-300">
            {note ||
              `${moduleName || 'This module'} is ready on the frontend. No simulated predictions or fake records are displayed.`}
            {serviceKey ? (
              <>
                {' '}
                Configure verified FastAPI paths in{' '}
                <code className="rounded bg-ocean-900 px-1 py-0.5 font-mono text-[11px] text-cyan-300">
                  src/services/{serviceKey}.js
                </code>
                .
              </>
            ) : null}
          </p>
        </div>
      </div>
      <Link
        to="/settings"
        className="inline-flex shrink-0 items-center gap-1.5 self-start rounded-md border border-ocean-600 bg-ocean-900 px-2.5 py-1.5 text-xs font-medium text-ice-200 transition-colors hover:border-cyan-500/40 hover:text-cyan-300 sm:self-center"
      >
        <Settings className="h-3.5 w-3.5" aria-hidden="true" />
        API Settings
      </Link>
    </div>
  );
}
