import { useEffect } from 'react';

export function usePageMeta(title) {
  useEffect(() => {
    document.title = title
      ? `${title} | AI Ocean Intelligence Platform`
      : 'AI Ocean Intelligence Platform';
  }, [title]);
}
