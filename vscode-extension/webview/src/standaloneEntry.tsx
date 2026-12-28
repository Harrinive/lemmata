import '@xyflow/react/dist/style.css';
import 'katex/dist/katex.min.css';
import './styles/workbench.css';

import { useCallback, useMemo, useState } from 'react';
import { createRoot } from 'react-dom/client';

import { WorkbenchApp } from './App';
import { createHttpTransport } from './transport';
import type { ThemeMode, WorkbenchTab } from './types';

function readStoredTheme(): ThemeMode | null {
  try {
    const raw = localStorage.getItem('lemmata-view-theme');
    return raw === 'light' || raw === 'dark' ? raw : null;
  } catch {
    return null;
  }
}

function resolveInitialConfig(): { tab: WorkbenchTab; theme: ThemeMode } {
  const params = new URLSearchParams(window.location.search);
  const rawTab = (params.get('tab') ?? params.get('view') ?? '').trim().toLowerCase();
  const tab: WorkbenchTab =
    rawTab === 'compute' || rawTab === 'studies' || rawTab === 'matrix' ? 'compute' : 'knowledge';

  const urlTheme = (params.get('theme') ?? '').trim().toLowerCase();
  let theme: ThemeMode;
  if (urlTheme === 'light' || urlTheme === 'dark') {
    theme = urlTheme;
  } else if (document.documentElement.getAttribute('data-theme') === 'light') {
    theme = 'light';
  } else {
    theme = readStoredTheme() ?? 'dark';
  }
  return { tab, theme };
}

function StandaloneWorkbenchRoot() {
  const initial = useMemo(() => resolveInitialConfig(), []);
  const [fileNotice, setFileNotice] = useState<string | null>(null);
  const transport = useMemo(
    () => createHttpTransport((relPath) => setFileNotice(relPath)),
    [],
  );

  document.documentElement.setAttribute('data-host', 'standalone');

  const handleChangeTheme = useCallback((next: ThemeMode) => {
    try {
      localStorage.setItem('lemmata-view-theme', next);
    } catch {
      return;
    }
  }, []);

  return (
    <WorkbenchApp
      transport={transport}
      initialTab={initial.tab}
      initialTheme={initial.theme}
      standalone
      onChangeTheme={handleChangeTheme}
      fileNotice={fileNotice}
      onDismissFileNotice={() => setFileNotice(null)}
    />
  );
}

const mount = document.getElementById('root') ?? document.body.appendChild(document.createElement('div'));
createRoot(mount).render(<StandaloneWorkbenchRoot />);
