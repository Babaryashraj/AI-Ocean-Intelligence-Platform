import { Link } from 'react-router-dom';
import { Compass } from 'lucide-react';
import { usePageMeta } from '../hooks/index.js';
import { Card } from '../components/ui/Card.jsx';

export default function NotFoundPage() {
  usePageMeta('Page Not Found');

  return (
    <div className="flex min-h-[60vh] items-center justify-center">
      <Card className="max-w-md text-center">
        <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-lg border border-cyan-500/30 bg-cyan-500/10 text-cyan-400">
          <Compass className="h-6 w-6" aria-hidden="true" />
        </div>
        <h1 className="mt-4 text-lg font-semibold text-ice-100">Route Not Found</h1>
        <p className="mt-1.5 text-xs leading-relaxed text-ice-300">
          The requested path does not match any monitoring module in the AI Ocean Intelligence Platform.
        </p>
        <div className="mt-5">
          <Link
            to="/"
            className="inline-flex items-center justify-center rounded-md border border-cyan-400/50 bg-cyan-500 px-4 py-2 text-xs font-semibold text-ocean-950 transition-colors hover:bg-cyan-400"
          >
            Return to Dashboard
          </Link>
        </div>
      </Card>
    </div>
  );
}
