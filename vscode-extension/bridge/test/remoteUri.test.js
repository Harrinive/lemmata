'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');

const {
  normalizeRemotePosixPath,
  parseVscodeSshRemoteAuthority,
  formatAcpiraSshUri,
  vscodeUriToAcpiraCwd,
  isUriWithinFolder,
  findConfinedWorkspaceFolder,
} = require('../dist/remoteUri.js');

function hexJson(obj) {
  return Buffer.from(JSON.stringify(obj), 'utf8').toString('hex');
}

test('parseVscodeSshRemoteAuthority handles plain aliases, hex JSON, user/port, and IPv6', () => {
  assert.deepEqual(parseVscodeSshRemoteAuthority('ssh-remote+lab-box'), {
    host: 'lab-box',
  });

  // Plain lowercase alias that happens to be valid even-length hex stays a plain host.
  assert.deepEqual(parseVscodeSshRemoteAuthority('ssh-remote+cafe'), {
    host: 'cafe',
  });

  // Hex-encoded uppercase alias matching format_vscode_ssh_remote_authority("Mononoke").
  const mononokeHex = hexJson({ hostName: 'Mononoke' });
  assert.equal(mononokeHex, '7b22686f73744e616d65223a224d6f6e6f6e6f6b65227d');
  assert.deepEqual(parseVscodeSshRemoteAuthority(`ssh-remote+${mononokeHex}`), {
    host: 'Mononoke',
  });

  // Hex-encoded host + user + port.
  const fullHex = hexJson({ hostName: 'Mononoke', user: 'researcher', port: 2222 });
  assert.deepEqual(parseVscodeSshRemoteAuthority(`ssh-remote+${fullHex}`), {
    host: 'Mononoke',
    user: 'researcher',
    port: 2222,
  });

  // Hex-encoded numeric string port and IPv6 host.
  const ipv6Hex = hexJson({ hostName: '::1', port: '2200' });
  assert.deepEqual(parseVscodeSshRemoteAuthority(`ssh-remote+${ipv6Hex}`), {
    host: '::1',
    port: 2200,
  });

  // Plain user@host:port and IPv6 bracket forms.
  assert.deepEqual(parseVscodeSshRemoteAuthority('ssh-remote+researcher@lab-box:2222'), {
    host: 'lab-box',
    user: 'researcher',
    port: 2222,
  });
  assert.deepEqual(parseVscodeSshRemoteAuthority('ssh-remote+[::1]:2222'), {
    host: '::1',
    port: 2222,
  });
  assert.deepEqual(parseVscodeSshRemoteAuthority('ssh-remote+[2001:db8::1]'), {
    host: '2001:db8::1',
  });
  assert.deepEqual(parseVscodeSshRemoteAuthority('ssh-remote+::1'), {
    host: '::1',
  });
});

test('parseVscodeSshRemoteAuthority rejects malformed or unsafe authorities', () => {
  for (const bad of [
    '',
    'wsl+Ubuntu',
    'ssh-remote+',
    'ssh-remote+-oProxyCommand=id',
    'ssh-remote+lab-box:0',
    'ssh-remote+lab-box:99999',
    'ssh-remote+lab-box:abc',
    'ssh-remote+[::1',
    'ssh-remote+bad host',
    `ssh-remote+${hexJson({ hostName: '-bad' })}`,
    `ssh-remote+${hexJson({ hostName: 'Mononoke', port: 70000 })}`,
    `ssh-remote+${hexJson({ hostName: 'Mononoke', user: 'bad user' })}`,
  ]) {
    assert.equal(parseVscodeSshRemoteAuthority(bad), null, `expected null for ${bad}`);
  }
});

test('normalizeRemotePosixPath strips trailing slashes except root and preserves literal spaces', () => {
  assert.equal(normalizeRemotePosixPath(''), '/');
  assert.equal(normalizeRemotePosixPath('/'), '/');
  assert.equal(normalizeRemotePosixPath('///'), '/');
  assert.equal(normalizeRemotePosixPath('/srv/work/'), '/srv/work');
  assert.equal(normalizeRemotePosixPath('/srv//a/./b/../My Project///'), '/srv/a/My Project');
  assert.equal(normalizeRemotePosixPath('srv/relative/path/'), '/srv/relative/path');
});

test('vscodeUriToAcpiraCwd converts SSH remote, non-SSH remote, and local file URIs', () => {
  // Plain lowercase alias with trailing slash.
  const lower = vscodeUriToAcpiraCwd({
    scheme: 'vscode-remote',
    authority: 'ssh-remote+lab-box',
    path: '/srv/projects/oscillator-study/',
  });
  assert.equal(lower?.cwd, 'ssh://lab-box/srv/projects/oscillator-study');
  assert.equal(lower?.isRemote, true);
  assert.equal(lower?.remoteName, 'ssh-remote');

  // Hex-encoded uppercase Mononoke with literal spaces in path.
  const mononoke = vscodeUriToAcpiraCwd({
    scheme: 'vscode-remote',
    authority: `ssh-remote+${hexJson({ hostName: 'Mononoke' })}`,
    path: '/srv/workspaces/Fluxonium Tree/',
  });
  assert.equal(mononoke?.cwd, 'ssh://Mononoke/srv/workspaces/Fluxonium Tree');
  assert.equal(mononoke?.ssh?.host, 'Mononoke');

  // Literal %20 in path is preserved verbatim (never double-unquoted).
  const literalPercent = vscodeUriToAcpiraCwd({
    scheme: 'vscode-remote',
    authority: 'ssh-remote+lab-box',
    path: '/srv/data/100%20literal',
  });
  assert.equal(literalPercent?.cwd, 'ssh://lab-box/srv/data/100%20literal');

  // User + port + IPv6.
  const ipv6 = vscodeUriToAcpiraCwd({
    scheme: 'vscode-remote',
    authority: `ssh-remote+${hexJson({ hostName: '::1', user: 'ops', port: 2222 })}`,
    path: '/',
  });
  assert.equal(ipv6?.cwd, 'ssh://ops@[::1]:2222/');

  // Non-SSH remote (WSL / Dev Container) keeps normalized POSIX path + metadata.
  const wsl = vscodeUriToAcpiraCwd({
    scheme: 'vscode-remote',
    authority: 'wsl+Ubuntu',
    path: '/srv/projects/demo/',
  });
  assert.equal(wsl?.cwd, '/srv/projects/demo');
  assert.equal(wsl?.isRemote, true);
  assert.equal(wsl?.remoteName, 'wsl');
  assert.equal(wsl?.remoteAuthority, 'wsl+Ubuntu');

  // Local file URI.
  const local = vscodeUriToAcpiraCwd({
    scheme: 'file',
    authority: '',
    path: '/opt/research/demo/',
    fsPath: '/opt/research/demo/',
  });
  assert.equal(local?.cwd, '/opt/research/demo');
  assert.equal(local?.isRemote, false);

  // Windows file URI.
  const winLocal = vscodeUriToAcpiraCwd({
    scheme: 'file',
    authority: '',
    path: '/c:/Work/Fluxonium/',
    fsPath: 'c:\\Work\\Fluxonium\\',
  });
  assert.equal(winLocal?.cwd, 'C:/Work/Fluxonium');
  assert.equal(winLocal?.isRemote, false);

  // Unsupported schemes and control characters fail closed.
  assert.equal(
    vscodeUriToAcpiraCwd({ scheme: 'https', authority: 'example.com', path: '/foo' }),
    null,
  );
  assert.equal(
    vscodeUriToAcpiraCwd({ scheme: 'vscode-remote', authority: 'ssh-remote+lab', path: '/srv/a\nb' }),
    null,
  );
  assert.equal(formatAcpiraSshUri({ host: 'Mononoke' }, '/srv/a\0b'), null);
});

test('isUriWithinFolder and findConfinedWorkspaceFolder enforce strict confinement', () => {
  const folderHex = {
    scheme: 'vscode-remote',
    authority: `ssh-remote+${hexJson({ hostName: 'Mononoke' })}`,
    path: '/srv/projects/Fluxonium-Tree',
  };
  const targetExactUpperHex = {
    scheme: 'vscode-remote',
    authority: `ssh-remote+${hexJson({ hostName: 'Mononoke' }).toUpperCase()}`,
    path: '/srv/projects/Fluxonium-Tree/',
  };
  const targetNested = {
    scheme: 'vscode-remote',
    authority: folderHex.authority,
    path: '/srv/projects/Fluxonium-Tree/sub/dir',
  };
  const targetPrefixEscape = {
    scheme: 'vscode-remote',
    authority: folderHex.authority,
    path: '/srv/projects/Fluxonium-Tree-other',
  };
  const targetDotDotEscape = {
    scheme: 'vscode-remote',
    authority: folderHex.authority,
    path: '/srv/projects/Fluxonium-Tree/../secret',
  };
  const targetDifferentHost = {
    scheme: 'vscode-remote',
    authority: 'ssh-remote+other-host',
    path: '/srv/projects/Fluxonium-Tree',
  };

  assert.equal(isUriWithinFolder(targetExactUpperHex, folderHex), true);
  assert.equal(isUriWithinFolder(targetNested, folderHex), true);
  assert.equal(isUriWithinFolder(targetPrefixEscape, folderHex), false);
  assert.equal(isUriWithinFolder(targetDotDotEscape, folderHex), false);
  assert.equal(isUriWithinFolder(targetDifferentHost, folderHex), false);

  // Fallback by workspacePath when workspaceUri is undefined.
  const matched = findConfinedWorkspaceFolder(
    undefined,
    '/srv/projects/Fluxonium-Tree/notebooks/',
    [folderHex],
  );
  assert.ok(matched);
  assert.equal(matched.targetUri.authority, folderHex.authority);
  assert.equal(matched.targetUri.path, '/srv/projects/Fluxonium-Tree/notebooks');

  // Outside workspacePath is rejected.
  assert.equal(
    findConfinedWorkspaceFolder(undefined, '/etc/passwd', [folderHex]),
    null,
  );

  // Untransformed file:// URI fallback in a remote-only window is confined to open folder.
  const untransformed = findConfinedWorkspaceFolder(
    { scheme: 'file', authority: '', path: '/srv/projects/Fluxonium-Tree' },
    '/srv/projects/Fluxonium-Tree',
    [folderHex],
  );
  assert.ok(untransformed);
  assert.equal(untransformed.targetUri.scheme, 'vscode-remote');
  assert.equal(untransformed.targetUri.authority, folderHex.authority);

  assert.equal(
    findConfinedWorkspaceFolder(
      { scheme: 'file', authority: '', path: '/etc' },
      '/etc',
      [folderHex],
    ),
    null,
  );
});
