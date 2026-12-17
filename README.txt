REMOTE COMMAND MANAGER v1.2.11 — Windows / Linux
Your theme choice is saved immediately in rcm-theme.txt beside the app.
Portable local SSH management; no cloud account.

UPGRADE: Exit v1.0.0. Extract to a new writable folder. Copy devices.json
from your old RemoteCommandManager folder into the new folder beside
remote_manager.py (or export/import configuration using File). Keep the old
folder as a backup. Existing private keys and known_hosts stay where they are.

LINUX: sudo apt install python3-tk openssh-client python3-cryptography
       bash Launch-Linux.sh
Python 3 and a desktop web browser are required. Install python3-cryptography for signature verification; no pip packages are needed on Ubuntu.
WINDOWS: Python 3 with Tcl/Tk is required to start the source launcher.
Double-click Launch-Windows.cmd, then Tools > Install requirements. This
installs missing pywinpty, cryptography and Windows OpenSSH Client, with a graphical log
and UAC only for OpenSSH. Internet access may be needed. Tailscale is optional.
A frozen EXE must already include pywinpty; rebuild if it is missing.
Build-Windows-EXE.cmd builds into output using Python 3.14 x64.
The standalone EXE includes its own Python, cryptography and Visual C++ DLLs.
Tools > Check requirements tests Ed25519 verification. Install requirements
can install the Microsoft-signed Visual C++ runtime and OpenSSH.
If an older EXE cannot verify updates, verify the replacement on a trusted
computer and replace just the EXE while closed. Keep publisher.pub and
devices.json alongside it. Never bypass signature verification. 

INTERACTIVE SHELLS: Check devices; click Connect interactive shells.
A browser window on localhost opens. Click Connect checked in that window.
Select a terminal tab, click inside it and type commands normally. SSH keys,
agent, host verification and password prompts use native OpenSSH. Verify new
host fingerprints independently. New hosts require explicit fingerprint confirmation in interactive mode.
Batch mode refuses unknown hosts; changed keys are rejected. Previously
accepted known_hosts entries are retained; audit them separately. For key installation,
use SSH Keys > Install public key after highlighting a device.
Each terminal keeps its own directory, shell variables and process state.
For multiple devices, check the desired names in the terminal window and
enter a command in the broadcast field, then Send command. Confirm targets.
Only send broadcast commands when all selected devices are at a shell prompt.
Password prompts and interactive editors should be handled in individual tabs.
Ctrl+C checked sends an interrupt character, not a guaranteed remote kill.
Disconnect checked ends local sessions. Reconnect manually; shell state is
not restored after a disconnect. Closing the browser alone does not end SSH;
exit the main app or disconnect explicitly. A newly opened terminal window
supersedes an older one. Previously displayed scrollback is not restored.
The local terminal web service binds only to 127.0.0.1, uses a random URL token,
and rejects requests from other origins. Do not share the URL. No remote web
access is needed, including when using Tailscale. Keep the app open.

BATCH MODE: Run once (batch) retains v1.0.0 behavior, opening a fresh SSH
session for each command and showing combined and separate device output.
It does not retain cd or support interactive prompts. Stop local SSH cannot
guarantee remote processes terminate.

DISCOVERY: Devices > Discover devices. Scan an IPv4 /24 or smaller network
for open TCP port 22 and list Tailscale peers if the CLI is available. Open
ports do not prove SSH authentication; Tailscale peers may be offline.
Select discoveries, enter a username and import. Edit names, group, ports,
key paths and LAN/Tailscale addresses as needed. Existing matching addresses
are excluded; the same host may appear once per network address.
Automatic interactive mode chooses the first reachable TCP address, LAN first;
it does not retry a different address after authentication fails. Use the
connection selector to force LAN or Tailscale. A routed LAN IP may be entered
in the Tailscale field when using a subnet router.

CONFIGURATION: devices.json contains profiles, commands and history; not
private keys. Do not include secrets in saved commands or logs. Keys remain
under your control. For encrypted private keys, use ssh-agent or enter the
passphrase in the individual terminal. sudo follows remote permissions.

LIMITATIONS: Linux PTY and API smoke-tested with local Bash, not your remote
hosts. Browser UI and native Windows must be tested on target devices. The
bundled xterm.js terminal supports ordinary terminal control sequences, but
not every modern terminal extension, desktop GUI app or SSH forwarding task.

v1.2.1 — signed GitHub updates
Repository is fixed to w5psx/RemoteCommandManager. Updates fail closed until
an independently verified Ed25519 public release signing key is enrolled via
Tools > Trusted publisher. The key is stored in publisher.pub alongside the
app and is not replaced by updates. Do not edit it or accept a key downloaded
from an unverified release. It is a local trust anchor, not an embedded key.
Use a user-owned, non-shared, writable application folder. Do not run elevated.
The cryptography library verifies raw Ed25519 signatures.
The signed message covers repository, version, filename, size and SHA-256.
Each release must include the package and a matching .sig file. The updater
verifies the signature twice, including in the installer. GitHub digests are
also checked; no unsigned or same/older version is accepted.
Tools > Security status displays the signing key fingerprint and SSH policy.
Startup checks GitHub for a newer stable release in the background; installation requires approval. Close other app instances.
Backups are retained in .rcm-backup-* and update-result.txt reports the result.
File replacement failures attempt rollback. If a new build fails to start,
close the app and manually restore backed-up files to the application folder.
Automatic post-launch health checks/rollback are not implemented.
The public signing key, once enrolled, and devices.json are preserved.
Never publish devices.json, SSH keys, signing private keys, or logs.

RELEASES
GitHub Actions builds Windows x64, Linux x64 (Ubuntu 22.04 or compatible)
and the portable source ZIP. Linux desktop users need OpenSSH, a browser
and /usr/bin/python3 for interactive terminals. Make the Linux download
executable before the first launch. Keep it in a writable folder.

Ask Codex to release a reviewed version. Codex updates updater.VERSION,
uploads only reviewed source files, checks the main build, then runs
publish_release.py on the Windows signing computer with GitHub CLI signed in.
Confirm the reviewed commit and fingerprint in the local passphrase dialog.
The publisher uses the existing dist/publisher.pub and encrypted owner key.
Only the three packages and detached Ed25519 signatures go to Releases.
These signatures are for the application updater, not Windows Authenticode.
Never enter a signing passphrase in chat or GitHub.

Clients require an independently verified publisher.pub beside the program.
Use Tools > Trusted publisher to import it once. Check for updates asks
before downloading and again before closing sessions and restarting.
Keep your signing key backed up securely outside the project.

Run once checks each leading sudo command with sudo -n true first.
Devices that cannot run that probe open a separate browser terminal for
the requested command. Choose each device tab and type at its sudo prompt.
Never put a password in the command box or history. Explicit sudo -n and
ordinary commands stay in batch. Compound commands starting with another
program may need Interactive terminals. Close terminals before updating.
