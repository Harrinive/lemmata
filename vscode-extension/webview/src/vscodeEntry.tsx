import '@xyflow/react/dist/style.css';
import 'katex/dist/katex.min.css';
import './styles/workbench.css';

import { useMemo } from 'react';
import { createRoot } from 'react-dom/client';

import { WorkbenchApp } from './App';
import { createVscodeTransport } from './transport';
import type { ThemeMode, WorkbenchTab } from './types';

function resolveInitialVscodeTheme(rawTheme: string | null | undefined): ThemeMode {
  if (rawTheme === 'light' || rawTheme === 'dark') {
    return rawTheme;
  }
  if (
    document.body.classList.contains('vscode-light') ||
    document.body.classList.contains('vscode-high-contrast-light')
  ) {
    return 'light';
  }
  return 'dark';
}

function VscodeWorkbenchRoot() {
  const hostEl = document.getElementById('root');
  const rawTab = hostEl?.getAttribute('data-initial-tab');
  const rawTheme = hostEl?.getAttribute('data-initial-theme');
  const rawFocus = hostEl?.getAttribute('data-initial-focus')?.trim() || null;
  const rawStudy = hostEl?.getAttribute('data-initial-study')?.trim() || null;

  const initialTab: WorkbenchTab = rawTab === 'compute' || rawTab === 'studies' ? 'compute' : 'knowledge';
  const initialTheme: ThemeMode = resolveInitialVscodeTheme(rawTheme);
  const transport = useMemo(() => createVscodeTransport(), []);

  document.documentElement.setAttribute('data-host', 'vscode');

  return (
    <WorkbenchApp
      transport={transport}
      initialTab={initialTab}
      initialTheme={initialTheme}
      initialFocusId={rawFocus}
      initialStudyId={rawStudy}
      standalone={false}
    />
  );
}

const mount = document.getElementById('root') ?? document.body.appendChild(document.createElement('div'));
createRoot(mount).render(<VscodeWorkbenchRoot />);
