# Lemmata Acpira Bridge

Local UI companion extension (`lemmata.lemmata-bridge`) for [Lemmata Workbench](../README.md).

When VS Code is connected to a remote machine over Remote-SSH, **Lemmata Workbench** (`lemmata.lemmata`) runs on the remote host to read research workspaces, while **Acpira Desktop** runs locally on your laptop. This lightweight `extensionKind: ["ui"]` companion stays on your local machine and relays authenticated quote, cross-check, and session-focus actions from trusted Remote-SSH workspaces directly to your local Acpira Desktop loopback bridge.

## Install

Install both Lemmata Workbench and this local UI companion on your laptop:

```bash
lemmata install-vscode-extension
```

When installing from the VS Code Marketplace or Open VSX, `lemmata.lemmata` declares `lemmata.lemmata-bridge` in its `extensionPack` so both install together.

## Security

- Runs locally only (`extensionKind: ["ui"]`) with zero runtime dependencies.
- Refuses requests from untrusted workspaces (`capabilities.untrustedWorkspaces.supported = false`).
- Confines target workspace URIs to currently open trusted workspace folders.
- Allows only `/quote`, `/crosscheck`, `/verify`, and `/focus` POST requests to `127.0.0.1` without proxies or redirects.
- Reads the local bridge token fresh from `~/.acpira/plugins/.data/lemmata/bridge.json` (honoring `ACPIRA_HOME` and `ACPIRA_PLUGIN_DATA`) and never returns tokens or bridge state to the remote host.

## Build and test

From `vscode-extension/bridge/` (after `npm ci` in `vscode-extension/` or `npm install` here):

```bash
npm run typecheck
npm run build
npm test
npm run package
```
