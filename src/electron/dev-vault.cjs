// The vault a dev run uses: its own (~/.zen-agents/dev-vault) unless the shell or the repo's .env sets ZEN_VAULT, so
// a harness started from the repo never shares <vault>-bots/ with the installed app (a branch would read as a release).
// Run by scripts/dev.ps1 and scripts/dev.sh as `node src/electron/dev-vault.cjs <envFile> [--encoded]`: it prints the
// vault to export, or nothing when one is set already; --encoded percent-encodes it for PowerShell's console.
const os = require('node:os');
const path = require('node:path');
const { loadEnvFile } = require('./env-file.cjs');

/** The vault to export, or '' when the environment or the .env already names one. */
function devVault(env, envFile, home = os.homedir()) {
  const copy = { ...env };
  if (!String(copy.ZEN_VAULT ?? '').trim()) delete copy.ZEN_VAULT;
  loadEnvFile(envFile, copy);
  if (String(copy.ZEN_VAULT ?? '').trim()) return '';
  return path.join(home, '.zen-agents', 'dev-vault');
}

if (require.main === module) {
  const [envFile = '.env', flag] = process.argv.slice(2);
  const v = devVault(process.env, envFile);
  process.stdout.write(flag === '--encoded' ? encodeURIComponent(v) : v);
}

module.exports = { devVault };
