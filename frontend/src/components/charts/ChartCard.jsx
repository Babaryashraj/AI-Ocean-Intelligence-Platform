import { Card, CardHeader } from '../ui/Card.jsx';

export function ChartCard({
  title,
  subtitle,
  icon,
  action,
  footer,
  heightClass = 'h-[260px]',
  children,
}) {
  return (
    <Card className="flex h-full flex-col gap-4">
      <CardHeader title={title} subtitle={subtitle} icon={icon} action={action} />
      <div className={`relative w-full min-w-0 ${heightClass}`}>{children}</div>
      {footer ? (
        <div className="border-t border-ocean-700/70 pt-3 text-[11px] text-ice-400">
          {footer}
        </div>
      ) : null}
    </Card>
  );
}
