import { NavLink } from 'react-router-dom';
import { ChevronLeft, ChevronRight, Radio, X } from 'lucide-react';
import { NAVIGATION_GROUPS } from '../../config/navigation.js';
import { env } from '../../config/env.js';
import { useIdentity } from '../../identity/IdentityContext.jsx';

function BrandMark({ collapsed }) {
  return (
    <div className="flex items-center gap-2.5 px-3 py-3.5">
      <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-md border border-cyan-500/35 bg-ocean-900">
        <svg viewBox="0 0 24 24" className="h-4.5 w-4.5" fill="none" aria-hidden="true">
          <circle cx="12" cy="12" r="7.5" stroke="#22d3ee" strokeWidth="1.6" />
          <path
            d="M6.5 13.2c1.5-1.3 3-1.3 4.5 0s3 1.3 4.5 0c.8-.7 1.6-1 2.4-.8"
            stroke="#2dd4bf"
            strokeWidth="1.6"
            strokeLinecap="round"
          />
          <circle cx="12" cy="8.5" r="1.4" fill="#22d3ee" />
        </svg>
      </div>
      {!collapsed ? (
        <div className="min-w-0 leading-tight">
          <div className="truncate text-sm font-semibold tracking-tight text-ice-100">
            Ocean Intel
          </div>
          <div className="truncate font-mono text-[10px] tracking-wider text-cyan-400 uppercase">
            Marine Monitor
          </div>
        </div>
      ) : null}
    </div>
  );
}

export function Sidebar({
  mobileOpen,
  onCloseMobile,
  collapsed,
  onToggleCollapse,
}) {
  const { isAuthenticated, user } = useIdentity();

  const isVisible = (item) => {
    if (item.roles && item.roles.length > 0) {
      return isAuthenticated && item.roles.includes(user?.role);
    }
    if (item.auth === 'guest') return !isAuthenticated;
    if (item.auth === 'authenticated') return isAuthenticated;
    return true;
  };

  const navContent = (isMobile = false) => {
    const isCollapsed = isMobile ? false : collapsed;

    return (
      <div className="flex h-full flex-col bg-ocean-900">
        <div className="flex items-center justify-between border-b border-ocean-700/80">
          <BrandMark collapsed={isCollapsed} />
          {isMobile ? (
            <button
              type="button"
              onClick={onCloseMobile}
              aria-label="Close navigation menu"
              className="mr-2 rounded-md p-1.5 text-ice-300 hover:bg-ocean-800 hover:text-ice-100"
            >
              <X className="h-4 w-4" />
            </button>
          ) : null}
        </div>

        <nav
          aria-label="Platform navigation"
          className="flex-1 overflow-y-auto px-2 py-3"
        >
          <div className="space-y-4">
            {NAVIGATION_GROUPS.map((group) => (
              <div key={group.label}>
                {!isCollapsed ? (
                  <div className="mb-1.5 px-2.5 font-mono text-[10px] font-medium tracking-wider text-ice-400 uppercase">
                    {group.label}
                  </div>
                ) : (
                  <div className="mx-2 mb-1.5 border-t border-ocean-700/60" />
                )}
                <ul className="space-y-0.5">
                  {group.items.filter(isVisible).map((item) => {
                    const Icon = item.icon;
                    return (
                      <li key={item.to}>
                        <NavLink
                          to={item.to}
                          end={item.end}
                          onClick={isMobile ? onCloseMobile : undefined}
                          title={isCollapsed ? item.label : undefined}
                          className={({ isActive }) =>
                            `group flex items-center gap-2.5 rounded-md border px-2.5 py-2 text-xs font-medium transition-colors ${
                              isActive
                                ? 'border-cyan-500/35 bg-cyan-500/12 text-cyan-300'
                                : 'border-transparent text-ice-300 hover:bg-ocean-800 hover:text-ice-100'
                            } ${isCollapsed ? 'justify-center px-2' : ''}`
                          }
                        >
                          <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
                          {!isCollapsed ? (
                            <span className="truncate">{item.label}</span>
                          ) : null}
                        </NavLink>
                      </li>
                    );
                  })}
                </ul>
              </div>
            ))}
          </div>
        </nav>

        <div className="border-t border-ocean-700/80 p-2.5">
          {!isCollapsed ? (
            <div className="mb-2 rounded-md border border-ocean-700 bg-ocean-950/70 px-2.5 py-2">
              <div className="flex items-center gap-2 text-[11px] font-medium text-ice-200">
                <Radio
                  className={`h-3.5 w-3.5 shrink-0 ${
                    env.isApiBaseConfigured ? 'text-teal-400' : 'text-amber-300'
                  }`}
                  aria-hidden="true"
                />
                <span className="truncate">
                  {env.isApiBaseConfigured ? 'Base URL Set' : 'Backend Unlinked'}
                </span>
              </div>
              <p className="mt-1 truncate font-mono text-[10px] text-ice-400">
                {env.isApiBaseConfigured ? env.apiBaseUrl : 'Endpoints pending config'}
              </p>
            </div>
          ) : null}

          {!isMobile ? (
            <button
              type="button"
              onClick={onToggleCollapse}
              className={`flex w-full items-center gap-2 rounded-md border border-ocean-700 bg-ocean-850 px-2.5 py-1.5 text-xs text-ice-300 transition-colors hover:border-ocean-600 hover:text-ice-100 ${
                isCollapsed ? 'justify-center px-0' : 'justify-between'
              }`}
              aria-label={isCollapsed ? 'Expand sidebar' : 'Collapse sidebar'}
            >
              {!isCollapsed ? <span>Collapse</span> : null}
              {isCollapsed ? (
                <ChevronRight className="h-3.5 w-3.5" />
              ) : (
                <ChevronLeft className="h-3.5 w-3.5" />
              )}
            </button>
          ) : null}
        </div>
      </div>
    );
  };

  return (
    <>
      {/* Desktop persistent sidebar */}
      <aside
        className={`hidden shrink-0 border-r border-ocean-700 lg:block ${
          collapsed ? 'w-[64px]' : 'w-[248px]'
        } transition-[width] duration-150`}
      >
        <div className="sticky top-0 h-screen">{navContent(false)}</div>
      </aside>

      {/* Mobile & tablet slide-over drawer */}
      {mobileOpen ? (
        <div className="fixed inset-0 z-50 lg:hidden" role="dialog" aria-modal="true">
          <div
            className="absolute inset-0 bg-black/65 backdrop-blur-[1px]"
            onClick={onCloseMobile}
            aria-hidden="true"
          />
          <aside className="relative z-10 h-full w-[264px] max-w-[85vw] border-r border-ocean-700 shadow-2xl">
            {navContent(true)}
          </aside>
        </div>
      ) : null}
    </>
  );
}
