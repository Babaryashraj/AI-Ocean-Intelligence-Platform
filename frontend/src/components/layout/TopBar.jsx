import { Link, useLocation } from 'react-router-dom';
import { LogIn, Map, Menu, Settings, UserCheck } from 'lucide-react';
import { PLATFORM_MODULES } from '../../config/modules.js';
import { env } from '../../config/env.js';
import { Badge } from '../ui/Badge.jsx';
import { useIdentity } from '../../identity/IdentityContext.jsx';

export function TopBar({ onOpenMobileMenu }) {
  const location = useLocation();
  const { isAuthenticated, user } = useIdentity();
  const routeTitles = {
    '/login': 'Sign in',
    '/register/public': 'Public Registration',
    '/register/researcher': 'Researcher Registration',
    '/government/apply': 'Government Application',
    '/government/activate': 'Officer Activation',
    '/verify-email': 'Verify Email',
    '/password-reset': 'Password Reset',
    '/password-reset/complete': 'Set New Password',
    '/portal': 'My Portal',
    '/admin/organizations': 'Organization Review',
  };
  const activeModule =
    PLATFORM_MODULES.find((m) => m.route === location.pathname) || null;
  const pageTitle = activeModule ? activeModule.shortName : routeTitles[location.pathname] || 'Not Found';

  return (
    <header className="sticky top-0 z-30 flex h-14 items-center justify-between gap-3 border-b border-ocean-700 bg-ocean-900/95 px-4 backdrop-blur-sm sm:px-6">
      <div className="flex min-w-0 items-center gap-3">
        <button
          type="button"
          onClick={onOpenMobileMenu}
          aria-label="Open navigation menu"
          className="inline-flex h-8 w-8 items-center justify-center rounded-md border border-ocean-700 bg-ocean-850 text-ice-200 hover:border-cyan-500/40 hover:text-cyan-300 lg:hidden"
        >
          <Menu className="h-4 w-4" />
        </button>

        <div className="min-w-0">
          <div className="flex items-center gap-2 text-xs text-ice-400">
            <Link to="/" className="hidden hover:text-cyan-400 sm:inline">
              AI Ocean Intelligence
            </Link>
            <span className="hidden sm:inline text-ocean-600">/</span>
            <span className="truncate font-medium text-ice-100">
              {pageTitle}
            </span>
          </div>
        </div>
      </div>

      <div className="flex shrink-0 items-center gap-2 sm:gap-2.5">
        <Badge
          variant={env.isApiBaseConfigured ? 'teal' : 'amber'}
          size="md"
          className="hidden sm:inline-flex"
        >
          <span
            className={`h-1.5 w-1.5 rounded-full ${
              env.isApiBaseConfigured ? 'bg-teal-400' : 'bg-amber-400'
            }`}
            aria-hidden="true"
          />
          {env.isApiBaseConfigured ? 'API Base Configured' : 'API Pending Config'}
        </Badge>

        <Badge variant="neutral" size="md" className="hidden md:inline-flex font-mono uppercase">
          {env.appEnv}
        </Badge>

        <Link
          to={isAuthenticated ? '/portal' : '/login'}
          title={isAuthenticated ? `Signed in as ${user?.email}` : 'Sign in to account portal'}
          className="inline-flex h-8 items-center gap-1.5 rounded-md border border-ocean-700 bg-ocean-850 px-2.5 text-xs font-medium text-ice-200 transition-colors hover:border-cyan-500/40 hover:text-cyan-300"
        >
          {isAuthenticated ? (
            <>
              <UserCheck className="h-3.5 w-3.5 text-teal-400" aria-hidden="true" />
              <span className="hidden max-w-[120px] truncate sm:inline">{user?.full_name || 'Portal'}</span>
            </>
          ) : (
            <>
              <LogIn className="h-3.5 w-3.5" aria-hidden="true" />
              <span className="hidden sm:inline">Sign in</span>
            </>
          )}
        </Link>

        <Link
          to="/marine-map"
          title="Open Marine Intelligence Map"
          className="inline-flex h-8 items-center gap-1.5 rounded-md border border-ocean-700 bg-ocean-850 px-2.5 text-xs font-medium text-ice-200 transition-colors hover:border-cyan-500/40 hover:text-cyan-300"
        >
          <Map className="h-3.5 w-3.5" aria-hidden="true" />
          <span className="hidden sm:inline">Map</span>
        </Link>

        <Link
          to="/settings"
          title="API & Display Settings"
          aria-label="Open Settings"
          className="inline-flex h-8 w-8 items-center justify-center rounded-md border border-ocean-700 bg-ocean-850 text-ice-200 transition-colors hover:border-cyan-500/40 hover:text-cyan-300"
        >
          <Settings className="h-3.5 w-3.5" />
        </Link>
      </div>
    </header>
  );
}
