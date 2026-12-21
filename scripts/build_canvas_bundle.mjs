#!/usr/bin/env node
/**
 * Builds ALL Visual Workbench artifacts from the shared MIT React/xyflow/elkjs/KaTeX source:
 *   1. VS Code Extension Host:    vscode-extension/dist/extension.js
 *   2. VS Code Webview Bundle:    vscode-extension/media/{workbench.js, workbench.css, fonts/*.woff2}
 *   3. `lemmata view` CLI Fallback:  packages/lemmata-cli/src/lemmata_cli/assets/{research_canvas.js, research_canvas.css, fonts/*.woff2}
 *
 * Uses strictly MIT/EPL-2.0 dependencies inside `vscode-extension/node_modules` (never touches `plugins/`).
 */

import { execFileSync } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const repoRoot = path.resolve(__dirname, '..');
const extDir = path.join(repoRoot, 'vscode-extension');
const extNodeModules = path.join(extDir, 'node_modules');
const esbuildBin = path.join(extNodeModules, '.bin', 'esbuild');

const distDir = path.join(extDir, 'dist');
const mediaDir = path.join(extDir, 'media');
const mediaFontsDir = path.join(mediaDir, 'fonts');

const cliAssetsDir = path.join(repoRoot, 'packages', 'lemmata-cli', 'src', 'lemmata_cli', 'assets');
const cliFontsDir = path.join(cliAssetsDir, 'fonts');

if (!fs.existsSync(esbuildBin)) {
  console.log('Installing vscode-extension dependencies...');
  execFileSync('npm', ['install', '--no-audit', '--no-fund', '--silent'], {
    cwd: extDir,
    stdio: 'inherit',
  });
}

fs.mkdirSync(distDir, { recursive: true });
fs.mkdirSync(mediaFontsDir, { recursive: true });
fs.mkdirSync(cliFontsDir, { recursive: true });

function copyKatexWoff2Fonts(targetFontsDir) {
  const srcFontsDir = path.join(extNodeModules, 'katex', 'dist', 'fonts');
  if (!fs.existsSync(srcFontsDir)) {
    throw new Error(`KaTeX fonts directory not found: ${srcFontsDir}`);
  }
  const files = fs.readdirSync(srcFontsDir).filter((f) => f.endsWith('.woff2')).sort();
  let totalBytes = 0;
  for (const file of files) {
    const src = path.join(srcFontsDir, file);
    const dst = path.join(targetFontsDir, file);
    fs.copyFileSync(src, dst);
    totalBytes += fs.statSync(dst).size;
  }
  return { count: files.length, totalBytes };
}

/**
 * Normalize KaTeX `@font-face` rules so CSS strictly loads local `./fonts/KaTeX_*.woff2`
 * (zero `.woff`/`.ttf` 404s, zero external URLs, works identically in VS Code Webview and `lemmata view`).
 */
function normalizeBundledCss(cssPath) {
  let css = fs.readFileSync(cssPath, 'utf8');
  // Replace multi-format KaTeX src lists with clean woff2-only local relative URL
  css = css.replace(
    /src:url\((["']?)(?:\.?\/)?fonts\/(KaTeX_[^"')]+\.woff2)\1\) format\(["']woff2["']\)(?:,url\([^)]+\) format\(["'](?:woff|truetype)["']\))*/g,
    'src:url(./fonts/$2) format("woff2")',
  );
  // Also rewrite any standalone fonts/KaTeX_*.woff2 references
  css = css.replace(
    /url\((["']?)fonts\/(KaTeX_[^"')]+\.woff2)\1\)/g,
    'url(./fonts/$2)',
  );
  fs.writeFileSync(cssPath, css, 'utf8');
}

function runEsbuild(args) {
  execFileSync(esbuildBin, args, {
    cwd: extDir,
    stdio: 'inherit',
  });
}

// 1. Build VS Code Extension Host (`dist/extension.js`)
const extOut = path.join(distDir, 'extension.js');
runEsbuild([
  path.join(extDir, 'src', 'extension.ts'),
  '--bundle',
  '--platform=node',
  '--format=cjs',
  '--target=node18',
  '--external:vscode',
  '--sourcemap',
  `--outfile=${extOut}`,
]);

// 2. Build VS Code Webview (`media/workbench.js` + `media/workbench.css`)
const webviewJsOut = path.join(mediaDir, 'workbench.js');
const webviewCssOut = path.join(mediaDir, 'workbench.css');
runEsbuild([
  path.join(extDir, 'webview', 'src', 'vscodeEntry.tsx'),
  '--bundle',
  '--format=iife',
  '--jsx=automatic',
  '--minify',
  '--legal-comments=linked',
  '--target=es2020',
  '--external:*.woff2',
  '--external:*.woff',
  '--external:*.ttf',
  `--outfile=${webviewJsOut}`,
]);
normalizeBundledCss(webviewCssOut);
const mediaFonts = copyKatexWoff2Fonts(mediaFontsDir);

// 3. Build `lemmata view` Standalone Bundle (`assets/research_canvas.js` + `assets/research_canvas.css`)
const cliJsOut = path.join(cliAssetsDir, 'research_canvas.js');
const cliCssOut = path.join(cliAssetsDir, 'research_canvas.css');
runEsbuild([
  path.join(extDir, 'webview', 'src', 'standaloneEntry.tsx'),
  '--bundle',
  '--format=iife',
  '--jsx=automatic',
  '--minify',
  '--legal-comments=linked',
  '--target=es2020',
  '--external:*.woff2',
  '--external:*.woff',
  '--external:*.ttf',
  `--outfile=${cliJsOut}`,
]);
normalizeBundledCss(cliCssOut);
const cliFonts = copyKatexWoff2Fonts(cliFontsDir);

// Sanity check: ensure zero external CDN URLs in emitted CSS
for (const cssFile of [webviewCssOut, cliCssOut]) {
  const txt = fs.readFileSync(cssFile, 'utf8');
  if (/https?:\/\/(?:cdn|unpkg|fonts\.googleapis)/i.test(txt)) {
    throw new Error(`External CDN URL detected in ${cssFile}`);
  }
}

const kb = (p) => `${(fs.statSync(p).size / 1024).toFixed(1)} KB`;
console.log('Built Visual Workbench bundles successfully:');
console.log(`  - ${path.relative(repoRoot, extOut)} (${kb(extOut)})`);
console.log(`  - ${path.relative(repoRoot, webviewJsOut)} (${kb(webviewJsOut)})`);
console.log(`  - ${path.relative(repoRoot, webviewCssOut)} (${kb(webviewCssOut)})`);
console.log(`  - ${path.relative(repoRoot, mediaFontsDir)}/ (${mediaFonts.count} .woff2 fonts, ${(mediaFonts.totalBytes / 1024).toFixed(1)} KB)`);
console.log(`  - ${path.relative(repoRoot, cliJsOut)} (${kb(cliJsOut)})`);
console.log(`  - ${path.relative(repoRoot, cliCssOut)} (${kb(cliCssOut)})`);
console.log(`  - ${path.relative(repoRoot, cliFontsDir)}/ (${cliFonts.count} .woff2 fonts, ${(cliFonts.totalBytes / 1024).toFixed(1)} KB)`);
