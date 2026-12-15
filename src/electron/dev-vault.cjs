// The vault a dev run uses: its own (~/.zen-agents/dev-vault) unless the shell or the repo's .env sets ZEN_VAULT, so
// a harness started from the repo never shares <vault>-bots/ with the installed app (a branch would read as a release).
// Run by scripts/dev.ps1 and scripts/dev.sh as `node src/electron/dev-vault.cjs <envFile> [--encoded]`: it prints the
// vault to export, or nothing when the shell sets one; --encoded percent-encodes it for PowerShell's console.
const os = require('node:os');
const path = require('node:path');
const { loadEnvFile } = require('./env-file.cjs');

/** The vault to export, or '' when the shell names one, or the .env does and the shell has no ZEN_VAULT at all. A blank
 * ZEN_VAULT in the shell would win over the .env's in the harness, so then the .env's is the one to export. The .env is
 * ZEN_ENV_FILE when that is set, as the harness reads it (src/harness/main.py env_file). */
function devVault(env, envFile, home = os.homedir()) {
  if (String(env.ZEN_VAULT ?? '').trim()) return '';
  const copy = { ...env };
  delete copy.ZEN_VAULT;
  loadEnvFile(env.ZEN_ENV_FILE || envFile, copy);
  const fromFile = String(copy.ZEN_VAULT ?? '').trim();
  if (fromFile) return env.ZEN_VAULT === undefined ? '' : fromFile;
  return path.join(home, '.zen-agents', 'dev-vault');
}

if (require.main === module) {
  const [envFile = '.env', flag] = process.argv.slice(2);
  const v = devVault(process.env, envFile);
  process.stdout.write(flag === '--encoded' ? encodeURIComponent(v) : v);
}

module.exports = { devVault };
