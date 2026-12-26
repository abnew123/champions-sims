// Showdown bot client (2026-10-10, the user: "let's make the bot and just make sure the play nice"): logs in as the bot account,
// searches the Reg M-C Bo3 ladder (and accepts challenges in that format), keeps each room's log, and on every |request| asks the
// brain (bot/brain.py, one long-lived process) what to click. Plays at a human pace, never starts the timer, answers PMs with one
// canned line, and stops searching when bot/limits.json says so: paused, the hourly / daily game caps, our rating at or above the stop,
// or (off since 2026-11-03) wins over players in the top band of the public ladder (the user: do not warp the top of the standings).
// usage (from the repo root): node --experimental-websocket --no-warnings bot/client.js [--dry]     (--dry: log in, no searching)
// bot/account.json {"name": ..., "password": ...} is git-ignored; so are the logs in bot/out/.
const fs = require('fs'), path = require('path'), {spawn} = require('child_process');
const HERE = __dirname, ROOT = path.join(HERE, '..'), OUT = path.join(HERE, 'out'); fs.mkdirSync(OUT, {recursive: true});
// --server <ws url> --name <guest name> --format <id> --challenge <user> --tag <label>: a local test server (pokemon-showdown start
// --no-security), a guest login, another format, challenge that user once instead of searching, and a label for this client's log
const ARG = k => { const i = process.argv.indexOf(k); return i >= 0 ? process.argv[i + 1] : null; };
const DRY = process.argv.includes('--dry'), LOCAL = !!ARG('--server');
const acct = ARG('--name') ? {name: ARG('--name'), password: null} : JSON.parse(fs.readFileSync(path.join(HERE, 'account.json')));
const limits = () => JSON.parse(fs.readFileSync(path.join(HERE, 'limits.json')));
const L0 = limits(); const FORMAT = ARG('--format') || L0.format; const CHALLENGE = ARG('--challenge'); const TAG = ARG('--tag') || acct.name;
// --secondary (2026-10-12, the user: a Bo1 bot beside the Bo3 one, same account): a second client for another format. Showdown sends an
// account's battles to all its connections, so every client handles only its own format's rooms, searches and games; only the primary
// one answers private messages and challenges (and records PMs), so nobody gets the canned reply twice.
const SECONDARY = process.argv.includes('--secondary');
const MINE = room => room.startsWith(`battle-${FORMAT}-`) || room.startsWith(`game-bestof3-${FORMAT}-`);
const WS = ARG('--server') || 'wss://sim3.psim.us/showdown/websocket';
const ACTION = LOCAL ? null : 'https://play.pokemonshowdown.com/action.php';
const log = (...a) => console.log(new Date().toISOString().slice(11, 19), TAG + ':', ...a);
const sleep = ms => new Promise(r => setTimeout(r, ms));
const rnd = (a, b) => a + Math.random() * (b - a);

// ---- the brain: one python process, JSON lines both ways, one request at a time
const brain = spawn(path.join(ROOT, '.venv', 'bin', 'python3'), [path.join(HERE, 'brain.py')], {cwd: ROOT, stdio: ['pipe', 'pipe', 'inherit']});
let brainBuf = '', brainQueue = [];
brain.stdout.on('data', d => { brainBuf += d; let i; while ((i = brainBuf.indexOf('\n')) >= 0) { const line = brainBuf.slice(0, i); brainBuf = brainBuf.slice(i + 1); if (!line.trim()) continue;
  const w = brainQueue.shift(); if (w) { try { w(JSON.parse(line)); } catch (e) { w({error: String(e)}); } } } });
brain.on('exit', c => { log('brain exited', c); process.exit(1); });
let brainChain = Promise.resolve();
function ask(msg) { return brainChain = brainChain.then(() => new Promise(res => { brainQueue.push(res); brain.stdin.write(JSON.stringify(msg) + '\n'); })); }

// ---- the public ladder: the rating of the N-th ranked player, refreshed hourly (the stop band)
let topBand = {elo: Infinity, at: 0};
async function refreshTop() {
  const L = limits(); if (LOCAL || Date.now() - topBand.at < 3600e3) return;
  if (L.stop_if_opponent_in_top == null) { topBand = {elo: Infinity, at: Date.now()}; return; }   // the stop is off (see topBandStop)
  try { const r = await fetch(`https://pokemonshowdown.com/ladder/${FORMAT}.json`); const j = await r.json(); const t = j.toplist || [];
    const n = Math.min(L.stop_if_opponent_in_top, t.length); topBand = {elo: n ? t[n - 1].elo : Infinity, at: Date.now()}; log(`ladder top ${n}: ${topBand.elo.toFixed(0)}+`); }
  catch (e) { log('ladder fetch failed', String(e)); topBand.at = Date.now(); }
}

// ---- our own rating: the public user JSON (the room's rating lines do not name a Bo3 rating reliably), refreshed after each match
async function refreshMyRating() {
  if (LOCAL || !me) return;
  try { const r = await fetch(`https://pokemonshowdown.com/users/${me.toLowerCase().replace(/[^a-z0-9]/g, '')}.json`); const j = await r.json();
    const x = (j.ratings || {})[FORMAT]; if (x && x.elo != null) { myRating = +x.elo; log(`rating ${myRating.toFixed(0)} (${x.w}-${x.l})`); } }
  catch (e) { log('rating fetch failed', String(e)); }
}
// ---- the record: bot/out/games.jsonl (no usernames: ratings and results only)
const GAMES = path.join(OUT, LOCAL ? `games_${TAG}.jsonl` : 'games.jsonl');
const allGames = () => fs.existsSync(GAMES) ? fs.readFileSync(GAMES, 'utf8').split('\n').filter(Boolean).map(l => JSON.parse(l)) : [];
const MATCHES = path.join(OUT, LOCAL ? `matches_${TAG}.jsonl` : 'matches.jsonl');
// games against the owner's account (2026-12-18, the user: "I'd like to be able to play both the bo1 and bo3 bot"): its challenges are
// accepted (onChallengePM); those unrated games and matches, and their room logs, go to bot/out/challenge/, apart from the ladder record
// above and from the room logs in bot/out/ that bot/*.py and evalbar/*.py read (set priors, rotation, reports). The owner's name is in the
// git-ignored bot/account.json ("owner"); --owner <name> on a local server
const OWNER = String(ARG('--owner') || acct.owner || '').toLowerCase().replace(/[^a-z0-9]/g, '');
const CHDIR = path.join(OUT, 'challenge'); fs.mkdirSync(CHDIR, {recursive: true});
const CH_GAMES = path.join(CHDIR, LOCAL ? `games_${TAG}.jsonl` : 'games.jsonl'), CH_MATCHES = path.join(CHDIR, LOCAL ? `matches_${TAG}.jsonl` : 'matches.jsonl');
const MATCH_ID = /game-bestof\d-[a-z0-9]+-(\d+)/;
const ownerMatches = new Set((() => { try { return fs.readFileSync(CH_GAMES, 'utf8').split('\n').filter(Boolean).map(l => JSON.parse(l).match); } catch (e) { return []; } })());
const matchFile = room => { const m = MATCH_ID.exec(room); return m && ownerMatches.has(m[1]) ? CH_MATCHES : MATCHES; };
// every game and match room already recorded (games.jsonl, matches.jsonl, and each one finished since start): such a room never holds
// the bot, is never rejoined and is never recorded or written again (2026-12-09: Showdown listed four finished Bo1 games, 9:33 pm to
// 12:35 am, again from about 3:49 am; the client drops a room 5 s after its end, so they read as unfinished and held the Bo1 client
// three hours; its restart then rejoined them, saw |win| again, added each to games.jsonl a second time and overwrote its log with the
// server's copy, which has no |request| or |bot-choice| lines)
const readRooms = f => { try { return fs.readFileSync(f, 'utf8').split('\n').filter(Boolean).map(l => { try { return JSON.parse(l).room; } catch (e) { return null; } }); } catch (e) { return []; } };
const finished = new Set([...readRooms(GAMES), ...readRooms(MATCHES), ...readRooms(CH_GAMES), ...readRooms(CH_MATCHES)].filter(Boolean));
// a battle hidden after it ended is renamed <id>-<password>pw (see renamedTo): it is the game recorded under <id>. A client that did not
// see the rename (started later, while another connection of the account was still in the room) would otherwise rejoin it after login,
// replay it to the end and record the game a second time
{ const has = finished.has.bind(finished), PW = /-[a-z0-9]+pw$/;
  finished.has = r => has(r) || (typeof r === 'string' && PW.test(r) && has(r.replace(PW, ''))); }
const games = () => allGames().filter(x => (x.format || 'gen9championsvgc2026regmcbo3') === FORMAT);   // this client's format (caps, stops, experiment)
let myRating = null;
// no search for 5 min after the Mac sleeps (2026-12-25: with the lid closed from 7:06 to 10:17 pm the Mac woke in the background for
// about 6 s at a time, and at 7:49 pm both bots were matched in one of those wakes and then froze mid-game). A wall-clock tick every 5 s;
// a gap over 30 s means the process was asleep, and a search still out then is cancelled
const WAKE_HOLD = 300e3; let lastTick = Date.now(), wokeAt = 0;
function sleptCheck() { const now = Date.now(); if (now - lastTick > 30e3) { wokeAt = now; log(`the Mac was asleep ${((now - lastTick) / 60e3).toFixed(0)} min: no search for 5 min`); if (searching) { send(`|/cancelsearch ${FORMAT}`); searching = false; } } lastTick = now; }
setInterval(sleptCheck, 5e3);
// and none while the lid is closed (the user, 2026-12-25), read every 5 s from ioreg's AppleClamshellState: on battery the Mac sleeps
// seconds after the lid shuts, and a game matched then freezes. A search still out when the lid closes is cancelled
let lidClosed = false;
setInterval(() => require('child_process').execFile('ioreg', ['-r', '-k', 'AppleClamshellState', '-d', '4'], {timeout: 3000}, (e, out) => {
  if (e) return; const c = /"AppleClamshellState" = Yes/.test(out);
  if (c !== lidClosed) { lidClosed = c; log(c ? 'the lid is closed: no search' : 'the lid is open again'); if (c && searching) { send(`|/cancelsearch ${FORMAT}`); searching = false; } }
}), 5e3);
function mayPlay(reason) {
  const L = limits(); const g = games(); const now = Date.now();
  if (LOCAL) return null;
  if (now - lastTick > 30e3) sleptCheck();
  if (now - wokeAt < WAKE_HOLD) return 'the Mac woke from sleep under 5 min ago';
  if (lidClosed) return 'the lid is closed';
  // logged in first (2026-10-20, 6:53 pm: after Showdown's server restart the socket reconnected as a guest and searched while the slow
  // login was still out; it was matched as "Guest 2552", and the login going through mid-game forfeited that game)
  if (!me) return 'not logged in yet';
  if (L.paused) return 'paused';
  if (g.filter(x => now - Date.parse(x.when) < 3600e3).length >= L.max_games_per_hour) return 'hourly cap';
  if (L.max_games_per_day != null && g.filter(x => now - Date.parse(x.when) < 86400e3).length >= L.max_games_per_day) return 'daily cap';
  if (myRating != null && L.stop_if_rating_at_least != null && myRating >= L.stop_if_rating_at_least) return `our rating ${myRating.toFixed(0)} is at the stop`;
  const tb = topBandStop(); if (tb) return `${tb.n} of ${L.top_band_window || 20} games were wins against the top ${L.stop_if_opponent_in_top}: paused until ${new Date(tb.until).toLocaleTimeString('en-US', {hour: 'numeric', minute: '2-digit'})}`;
  return null;
}
let stoppedForTop = false;
// the stop near the top (the user, 2026-10-12: no single match is safe to stop on, since a top player who has waited long enough is
// matched with anyone): stop once top_band_max (3) of the last top_band_window (20) games were wins against a player rated at or above
// the ladder's stop_if_opponent_in_top-th (50th). Losses to them don't count (the user, 2026-10-20: "I'm not that concerned if we lose
// to them"; the Bo1 bot had stopped on three losses to top-50 players that morning). Games, not matches, as the user put it: in
// best-of-3 a 2-0 over a top player is two. A forfeit counts too, even one at team preview (the user, 2026-10-20: "it still affects the
// top 50 negatively, and if a lot of people are dodging our bot that's a sign we shouldn't have it up"; a 1770 player had forfeited
// at preview twice that day).
// A stop lasts top_band_pause_hours (6) from the game that made it, then the bot plays again; the wins that made a stop are spent and do
// not count toward the next (the user, 2026-10-20: "rather than a full stop (since right now the condition will never clear, unlike the
// hourly cap), let's stop for 6 hours, then resume ... if we hit it often, we'll pause often"). Worked out from the record each time
// (games.jsonl, this format), so a restart keeps it; the ladder's current top-50 line is used for the older games too.
// Off since 2026-11-03 (the user: "let's remove the top 50 rule"; most opponents are other bots since Showdown's bot opt-in, and Bo3 had
// been stopped 6 hours on 3 wins over the top 50): limits.json stop_if_opponent_in_top null turns it off, at once, with no restart.
function topBandStop() {
  const L = limits(); if (L.stop_if_opponent_in_top == null || !isFinite(topBand.elo)) return null;
  const W = L.top_band_window || 20, K = L.top_band_max || 3, H = (L.top_band_pause_hours ?? 6) * 3600e3;
  const g = games().slice(-(W + 300)); const spent = new Set(); let last = null;
  for (let i = 0; i < g.length; i++) {
    const hits = []; for (let j = Math.max(0, i - W + 1); j <= i; j++) if (!spent.has(j) && g[j].won && (g[j].oppRating || 0) >= topBand.elo) hits.push(j);
    if (hits.length >= K) { hits.forEach(j => spent.add(j)); last = {at: Date.parse(g[i].when), n: hits.length}; }
  }
  return last && Date.now() - last.at < H ? {until: last.at + H, n: last.n} : null;
}

// ---- the connection
let searchStart = 0;   // when our current ladder search began (limits.json max_search_seconds cancels a longer one)
// bot/out/status_<tag>.json: what this client is doing, for checks that must not read its log (chat could be in that). Counters, our own
// reasons, and Showdown's popups by kind only: never a popup's text (2026-12-09: no game from 2:57 to 9:47 pm, two guesses at why)
const ST = {tag: TAG, pid: process.pid, started: new Date().toISOString(), logins: 0, closes: 0, searchesSent: 0, searchesListed: 0, cancels: 0, roomsStarted: 0, popups: {}};
const POPUPS = {rejected: /Your team was rejected/, ownTeam: /use your own team/, noTeam: /Teambuilder and build a team|need to (go|have)/i, gamesLimit: /limited to 5 games/, prepLimit: /limited to 12 battles/,
  battleBan: /barred from starting/, badFormat: /selected format is invalid|is not ladderable/, ladderOff: /ladder is temporarily disabled/i, restarting: /server is restarting/i, attack: /under attack/i,
  alreadySearching: /already searching/i, nameChange: /changed your (user)?name/i, sanction: /\b(locked|banned|muted|namelocked)\b/i, bot: /\bbots?\b/i};
const POPUP_WORDS = ['bot', 'register', 'registered', 'search', 'ladder', 'team', 'format', 'rated', 'battle', 'limit', 'limited', 'wait', 'minutes', 'proxy', 'vpn', 'login', 'server', 'autoconfirmed', 'disabled', 'error', 'crashed', 'invalid', 'move', 'games'];
function notePopup(t) {
  const k = Object.keys(POPUPS).filter(x => POPUPS[x].test(t)).join('+') || 'other'; const q = ST.popups[k] = ST.popups[k] || {n: 0};
  q.n++; q.last = new Date().toISOString(); if (k === 'other') { q.length = t.length; q.words = POPUP_WORDS.filter(w => new RegExp(`\\b${w}\\b`, 'i').test(t)); }
}
let stAt = 0;
function writeStatus(x) {
  if (Date.now() - stAt < 10000) return; stAt = Date.now();
  try { fs.writeFileSync(path.join(OUT, `status_${TAG}.json`), JSON.stringify({...ST, at: new Date().toISOString(), loggedIn: !!me, searching, inGames, ...x}, null, 1) + '\n'); } catch (e) {}
}
let ws, me = null, searching = false, inGames = 0, pmReplied = new Set(), loginAt = 0, joinSent = new Set(), lastIdleLog = 0;
const rooms = {};   // room id -> {lines, side, req, done, oppRating, turn}
// a room the server renamed: a player hid the battle (/hideroom gives it a password suffix) and every connection moved to the new name
// (|noinit|rename|<new id>|). The client knew only the old name: a finished game's renamed room came back as a new unfinished game, so
// the client waited the 15 minutes below before searching again, and it never left the room (2026-12-16: every Bo1 game against one
// opponent from 10:41 am was followed by a 16-18 minute gap). Sends to the old name go to the new one
const renamedTo = {};   // old room id -> new room id
const cur = room => { for (let i = 0; i < 9 && renamedTo[room]; i++) room = renamedTo[room]; return room; };
const endedOther = new Set(), leavePending = new Set();   // the other client's rooms whose game is over; those whose 8-s leave (below) is not sent yet
function send(s) {   // a send while the socket is down (a reconnect after the Mac slept, 2026-10-13) is dropped, not thrown: it crashed the Bo3 client
  if (!ws || ws.readyState !== WebSocket.OPEN) { log('not connected, dropped:', s.split('|').slice(-1)[0].slice(0, 40)); return; }
  { const r0 = s.split('|')[0]; if (r0 && renamedTo[r0]) s = cur(r0) + s.slice(r0.length); }
  // a choice sent in a battle: from now on we wait on the opponent (the idle timer below; cleared when a request gives us the turn)
  const sp = s.split('|'); if (rooms[sp[0]] && /^\/(choose|team) /.test(sp[1] || '')) rooms[sp[0]].waitingSince = Date.now();
  ws.send(s); }
function connect() {
  const w = ws = new WebSocket(WS);
  ws.onmessage = e => { for (const m of String(e.data).split('\n>').map((x, i) => i ? '>' + x : x)) onMessage(m); };
  // me = null: a new connection starts as a guest, which is not a logout (relogin would count it toward its three-an-hour stop)
  ws.onclose = () => { ST.closes++; log('socket closed; reconnecting in 10 s'); searching = false; me = null; setTimeout(connect, 10000); };
  ws.onerror = () => {};
  // still not logged in 60 s after connecting: drop this socket and connect again (2026-11-07: after the Mac slept from 1:21 pm and woke
  // at 3:11 pm, both clients' reconnects hung, never opening or closing, and they sat "not logged in yet" until restarted at 4:27 pm)
  setTimeout(() => {
    if (ws !== w || me) return;
    log('not logged in 60 s after connecting; connecting again');
    w.onclose = w.onmessage = null; try { w.close(); } catch (_) {}
    searching = false; connect();
  }, 60000);
}
async function login(challstr) {
  if (!acct.password) { send(`|/trn ${acct.name},0,`); return; }   // a guest name on a local --no-security server
  const body = new URLSearchParams({act: 'login', name: acct.name, pass: acct.password, challstr});
  // a failed login request (2026-10-20: a connect timeout to the login server at start-up threw out of here and ended the Bo3 client)
  // closes the socket instead, so the reconnect 10 s later brings a new challstr and tries again
  let j;
  try { const r = await fetch(ACTION, {method: 'POST', body}); const t = await r.text(); j = JSON.parse(t.slice(1)); }
  catch (e) { log('login request failed; reconnecting:', String((e.cause && e.cause.code) || e).slice(0, 120)); try { ws.close(); } catch (_) {} return; }
  if (!j.assertion) { log('login failed', JSON.stringify(j).slice(0, 200)); process.exit(1); }
  send(`|/trn ${acct.name},0,${j.assertion}`);
}
// logged out from elsewhere (2026-10-14: a logout of the account anywhere, a browser tab included, logs out every connection of it; both
// clients then played two games as a guest name, unable to find their side, slow to the timer each turn): log back in on this
// connection, so the next search is ours again. A game in progress cannot be saved: a rated battle forfeits a player whose name changes
// ("forfeited by changing their name", room-battle onRename), logging out included. More than three logouts within an hour stop the
// client instead (the watcher reports it).
let lastChallstr = null; const logouts = [];
function relogin(name) {
  me = null; searching = false; const now = Date.now(); logouts.push(now);
  const recent = logouts.filter(t => now - t < 3600e3).length;
  log(`logged out (now ${name}); ${recent > 3 ? 'more than three logouts this hour: stopping' : 'logging back in'}`);
  if (recent > 3) process.exit(1);
  setTimeout(() => login(lastChallstr).catch(e => log('login again failed', String(e).slice(0, 120))), 5000);
}
async function onMessage(m) {
  const lines = m.split('\n'); let room = '';
  if (lines[0].startsWith('>')) { room = lines[0].slice(1); lines.shift(); }
  for (const line of lines) {
    const p = line.split('|');
    if (process.env.BOT_DEBUG && !['challstr', 'formats', 'customgroups', 'queryresponse', 'updateuser', 'c', 'c:', 'chat', 'pm'].includes(p[1])) log(room ? '[' + room.slice(-14) + ']' : '[global]', line.slice(0, 160));
    if (!room) {   // global
      if (p[1] === 'challstr') { lastChallstr = p.slice(2).join('|'); await login(lastChallstr); }
      else if (p[1] === 'updateuser') { const name = p[2].replace(/^[^A-Za-z0-9]/, '').trim(); if (p[3] === '1' && name.toLowerCase() === acct.name.toLowerCase()) { me = name; loginAt = Date.now(); joinSent = new Set(); ST.logins++; log('logged in as', me); send('|/cmd rooms'); onReady(); }
        else if (me && name.toLowerCase() !== acct.name.toLowerCase()) relogin(name); }
      else if (p[1] === 'pm') { onPM(p[2], p[3], p.slice(4).join('|')); }
      else if (p[1] === 'updatesearch') { try { const s = JSON.parse(p[2]); searching = (s.searching || []).includes(FORMAT); if (searching) ST.searchesListed++; ST.listed = Object.keys(s.games || {}); inGames = Object.keys(s.games || {}).filter(MINE).filter(g => !finished.has(g) && !(rooms[g] && rooms[g].done)).length;   // a finished game the server still lists does not hold the bot (2026-10-20: the forfeited guest game stayed listed 20 min and the Bo1 client never searched)
        // after a (re)connect only: games already in progress at login are joined once (a new match's rooms also show up here a
        // moment before the server joins us to them, which is not a rejoin)
        // A room we already track counts as joined only if it has had a line since this login: a socket reconnect keeps `rooms`, and
        // the old test (any lines at all) sent no /join, so the bot could wait on it forever (the outside review, 2026-10-14)
        if (Date.now() - loginAt < 15000) for (const g of Object.keys(s.games || {}).filter(MINE)) if (!finished.has(g) && !joinSent.has(g) && !(rooms[g] && (rooms[g].last || 0) > loginAt)) {
          joinSent.add(g); rooms[g] = rooms[g] || {lines: [], side: null, req: null, done: false, oppRating: null, turn: 0}; send(`|/join ${g}`); log('rejoining', g.slice(-16)); }
      } catch (e) {} }
      else if (p[1] === 'updatechallenges') { if (!SECONDARY) onChallenges(p[2]); }
      else if (p[1] === 'popup') { const t = p.slice(2).join('|'); notePopup(t); log('popup:', t.slice(0, 200));
        // a team Showdown will not accept: never use it again. Not "requires you to use your own team": that is the search sent in a
        // reconnect's gap (2026-10-13), not the team; the search just goes again
        if (t.includes('Your team was rejected') && t.includes('use your own team')) { searching = false; }
        else if (t.includes('Your team was rejected') && currentTeam) {
          const rf = path.join(OUT, 'rejected_teams.json'); const r = fs.existsSync(rf) ? JSON.parse(fs.readFileSync(rf)) : [];
          if (!r.includes(currentTeam.name)) { r.push(currentTeam.name); fs.writeFileSync(rf, JSON.stringify(r)); }
          log('team rejected, will not use it again:', currentTeam.name); currentTeam = null; searching = false; } }
    } else {
      if (p[1] === 'noinit' && p[2] === 'rename' && p[3]) {   // the room has a new name (see renamedTo): carry its state over
        const nu = p[3]; renamedTo[room] = nu; delete renamedTo[nu];   // the new name is current (a hide, then an unhide, renames it back)
        const had = rooms[room]; if (had) rooms[nu] = had; delete rooms[room];
        if (finished.has(room)) finished.add(nu);
        if (endedOther.has(room)) endedOther.add(nu);
        log('room renamed', room.slice(-12), '->', nu.slice(-12));
        // the game is over and its leave was already sent (to the old name, which the server no longer knows): leave the new one
        // (a leave still pending goes to the new name by itself; a second one drew a popup for each such room, 2026-12-16)
        if (!had && !leavePending.has(room) && (finished.has(room) || endedOther.has(room))) setTimeout(() => { send(`${nu}|/leave`); delete rooms[nu]; }, 3000);
        continue;
      }
      if (p[1] === 'deinit' || p[1] === 'noinit') { delete rooms[room]; continue; }   // we left the room (or it is gone): forget it
      if (!rooms[room] && !((room.startsWith('battle-') || room.startsWith('game-')) && (MINE(room) || LOCAL))) {   // only this format's battle and match rooms
        // the other client's game: the server joins every connection of the account to it, and /leave takes out only the connection that
        // sends it, so this one stayed in each finished room. A login puts every game room the account is still in back on its game list,
        // and Showdown refuses any search, in either format, above 5 listed games (2026-12-09: 11 finished Bo3 games were left so, and
        // neither bot played from 2:57 to 8:09 pm). Leave once it is over, never before
        if ((p[1] === 'win' || p[1] === 'tie') && /^(battle|game)-/.test(room)) { endedOther.add(room); leavePending.add(room); setTimeout(() => { leavePending.delete(room); send(`${room}|/leave`); }, 8000); }
        continue;
      }
      const R = rooms[room] || (rooms[room] = {lines: [], side: null, req: null, done: finished.has(room), oppRating: null, turn: 0});
      R.last = Date.now();
      if (p[1] === 'init') { R.lines = []; if (!R.done) { ST.roomsStarted++; ST.lastRoom = new Date().toISOString(); } }
      // chat lines go to bot/out/chat.jsonl only, not into the room log (see noteChat)
      if (p[1] === 'c' || p[1] === 'c:' || p[1] === 'chat') {
        if (p[1] === 'c' && p.length > 3) noteChat(room, p[2].replace(/^[^A-Za-z0-9]/, '').trim(), p.slice(3).join('|'));
        if (p[1] === 'c:' && p.length > 4) noteChat(room, p[3].replace(/^[^A-Za-z0-9]/, '').trim(), p.slice(4).join('|'));
        continue;
      }
      R.lines.push(line);
      if (p[1] === 'player' && p[3] && me && p[3].toLowerCase() === me.toLowerCase()) R.side = p[2];
      if (p[1] === 'player' && p[3] && me && p[3].toLowerCase() !== me.toLowerCase() && p[5]) R.oppRating = +p[5];
      if (p[1] === 'player' && p[3] && OWNER && p[3].toLowerCase().replace(/[^a-z0-9]/g, '') === OWNER) R.vsOwner = true;
      if (p[1] === 'rated') R.rated = true;
      if (p[1] === 'turn') R.turn = +p[2];
      if (p[1] === 'turn' && LOCAL && process.env.BOT_TEST_DROP && +p[2] === +process.env.BOT_TEST_DROP && !R.dropped) { R.dropped = true; log('test: closing the socket at turn', p[2]); setTimeout(() => ws.close(), 500); }   // reconnect test, local server only
      if (room.startsWith('game-bestof')) {   // the match room: confirm each game's start when asked, note the match result
        if (line.includes('/confirmready') || (p[1] === 'inactive' && me && line.includes(me) && line.includes('confirm'))) { if (!R.confirmed) { R.confirmed = true; setTimeout(() => { send(`${room}|/confirmready`); R.confirmed = false; }, 2000); } }
        if (p[1] === 'win' && !R.done) { R.done = true; finished.add(room); const won = me && p[2].toLowerCase() === me.toLowerCase(); log('match over', room.slice(-16), won ? 'won' : 'lost'); fs.appendFileSync(matchFile(room), JSON.stringify({when: new Date().toISOString(), room, won: !!won, games: R.lines.filter(l => l.startsWith('|uhtml|game')).length, team: currentTeam && currentTeam.name, arm: currentTeam && currentTeam.arm}) + '\n'); setTimeout(() => { send(`${room}|/leave`); delete rooms[room]; refreshMyRating(); }, 8000); }
        continue;
      }
      // Bo1's optional open team sheets (2026-10-12, the user: accept them): when both players accept, the server shows both sheets and the
      // bot plays on the real ones instead of guesses
      if (p[1] === 'uhtml' && p[2] === 'otsrequest' && line.includes('/acceptopenteamsheets') && !R.otsSent) {
        R.otsSent = true; setTimeout(() => { send(`${room}|/acceptopenteamsheets`); log(room.slice(-12), 'accepted open team sheets'); }, rnd(1500, 4000)); }
      if (p[1] === 'request' && p[2]) { try { R.req = JSON.parse(p[2]); } catch (e) { R.req = null; } if (R.req && R.req.side && R.req.side.id) R.side = R.req.side.id; if (R.req && !R.req.wait) R.waitingSince = null; if (R.req && !R.req.wait) handleRequest(room, R).catch(e => log('request error', room, String(e))); }
      // a rejected choice: Showdown re-sends a request when the rejection taught it something (a trap revealed: [Unavailable choice]),
      // and the bot answers that; otherwise it falls back to Showdown's default choice at once instead of letting the turn timer run
      if (p[1] === 'error' && /\[(Invalid|Unavailable) choice\]/.test(line) && R.req && !R.req.wait) {
        const rq = R.req; setTimeout(() => { if (R.req === rq && !R.done) { send(`${room}|/choose default|${rq.rqid}`); R.lines.push(`|bot-choice|${rq.rqid}|default`); log(room.slice(-12), `T${R.turn}`, 'choice rejected, sent default'); } }, 1500); }
      if ((p[1] === 'request' || p[1] === 'turn') && room.startsWith('battle-') && !finished.has(room)) {   // the room log as the game goes (the Eval bar follows it live)
        try { fs.writeFileSync(path.join(OUT, room + '.log'), R.lines.join('\n') + '\n'); } catch (e) {} }
      if (p[1] === 'raw' && me && line.includes(me) && line.includes('rating:')) { const mm = /rating: (\d+)[^0-9]+(\d+)/.exec(line); if (mm) myRating = +mm[2]; }
      if (p[1] === 'win' || p[1] === 'tie') { onEnd(room, R, p[1] === 'win' ? p[2] : null); }
    }
  }
}
// every chat line addressed to the bot (battle-room chat and PMs) goes to bot/out/chat.jsonl and the console, so the user can see
// how opponents take it and stop the bot if people are unhappy
const CHAT = path.join(OUT, LOCAL ? `chat_${TAG}.jsonl` : 'chat.jsonl');
// chat text is written to the file only, never to the console or the room logs: an assistant reads the console and the room logs, and
// people's messages must not reach it (the user, 2026-10-11: a perfect prompt-injection avenue); the user reads bot/out/chat.jsonl
function noteChat(room, who, text) {
  if (!me || who.toLowerCase() === me.toLowerCase() || who === '~' || who === '&' || !text.trim() || text.startsWith('/')) return;
  fs.appendFileSync(CHAT, JSON.stringify({when: new Date().toISOString(), room, from: who, text}) + '\n');
  log(`chat message recorded (${room ? 'battle room' : 'private message'}); text in bot/out/chat.jsonl, for the user`);
  // anyone can stop the bot by writing "pause" in any case (the user, 2026-10-14): the text is matched here, never shown or logged
  if (/pause/i.test(text)) autoPause(room);
}
// set limits.json "paused" (both bots read it: no new searches; games in progress finish), and note when and where, without the text
function autoPause(room) {
  if (LOCAL) return;
  const f = path.join(HERE, 'limits.json'); const L = JSON.parse(fs.readFileSync(f));
  if (!L.paused) { L.paused = true; fs.writeFileSync(f, JSON.stringify(L, null, 2) + '\n'); }
  fs.appendFileSync(path.join(OUT, 'auto_pause.jsonl'), JSON.stringify({when: new Date().toISOString(), room: room || 'private message'}) + '\n');
  log(`auto-paused: a chat message asked for a pause (${room ? 'battle room' : 'private message'}); no new searches until the user unpauses`);
}
function onPM(from, to, text) {
  const who = from.replace(/^[^A-Za-z0-9]/, '').trim(); if (!me || who.toLowerCase() === me.toLowerCase()) return;
  if (text.startsWith('/challenge')) { onChallengePM(who, text); return; }   // each client: those in its own format
  if (SECONDARY) return;
  noteChat('', who, text);
  if ('~&@%#'.includes(from.trim()[0])) return;   // no canned "I'm a bot" reply to staff (the registration ticket's ~Staff, moderators)
  if (pmReplied.has(who.toLowerCase())) return; pmReplied.add(who.toLowerCase());
  send(`|/pm ${who}, ${limits().pm_reply}`);
}
// a challenge (2026-12-18): Showdown now sends it as a private message to both players, |pm|<challenger>|<challenged>|/challenge
// <format>|<team format>|<message>|..., again as it changes, and a bare "/challenge" once it is withdrawn or answered (the
// |updatechallenges| line onChallenges reads is gone). The client whose format it is accepts the owner's (above) with the team it would
// ladder with, unless the bots are paused, whatever the hourly cap; anyone else's in its format is turned down
const chAnswered = new Map();   // challenger -> when this client last answered one (the repeats of one challenge get no second answer)
function onChallengePM(who, text) {
  const fmt = text.slice('/challenge'.length).trim().split('|')[0].split('@@@')[0];
  if (!fmt || fmt !== FORMAT) return;
  const id = who.toLowerCase().replace(/[^a-z0-9]/g, ''), now = Date.now();
  if (now - (chAnswered.get(id) || 0) < 20000) return; chAnswered.set(id, now);
  if (!OWNER || id !== OWNER || (DRY && !LOCAL)) { send(`|/reject ${who}`); log('turned down a challenge (not from the owner)'); return; }
  if (limits().paused) { send(`|/reject ${who}`); log("turned down the owner's challenge: the bots are paused"); return; }
  pickTeam(true).then(t => { if (!t) { send(`|/reject ${who}`); return; }
    return searchWithTeam(`|/accept ${who}`).then(ok => { if (ok) log("accepted the owner's challenge"); else send(`|/reject ${who}`); }); });
}
function onChallenges(json) {
  let c; try { c = JSON.parse(json); } catch (e) { return; }
  for (const [user, fmt] of Object.entries(c.challengesFrom || {})) {
    const L = limits(); const why = mayPlay();
    if (!L.accept_challenges || fmt !== FORMAT || why || (DRY && !LOCAL)) { send(`|/reject ${user}`); log('rejected challenge', fmt, why || ''); continue; }
    pickTeam().then(t => { if (!t) { send(`|/reject ${user}`); return; } searchWithTeam(`|/accept ${user}`).then(ok => { if (ok) log('accepted a challenge'); else send(`|/reject ${user}`); }); });
  }
}
let teams = null, teamIdx = 0;
// bot/experiment.json (2026-10-11): the sheet arm (each sheet team up to games_per_team) and the regional arm (random pool teams, no
// sheet, up to games) alternate match by match, the arm with fewer games first; when both are done the bot pauses itself
function experimentTeam() {
  const ef = path.join(HERE, 'experiment.json'); if (!fs.existsSync(ef) || LOCAL) return undefined;
  const E = JSON.parse(fs.readFileSync(ef)); const since = Date.parse(E.start);
  const g = games().filter(x => Date.parse(x.when) >= since && (x.format || 'gen9championsvgc2026regmcbo3') === FORMAT);   // this format's games only
  const rejected = fs.existsSync(path.join(OUT, 'rejected_teams.json')) ? JSON.parse(fs.readFileSync(path.join(OUT, 'rejected_teams.json'))) : [];
  // by_format (2026-10-12 evening, the user): a fixed role per format, no counts and no pause: Bo3 the exploiter (the Trick Room six with
  // its sheet), Bo1 the generalist (random regional teams, no sheet)
  const F = (E.by_format || {})[FORMAT];
  if (F) {
    if (F.arm === 'sheet') {
      const all = JSON.parse(fs.readFileSync(ARG('--teams') || path.join(HERE, 'teams.json'))); const open = F.teams.filter(t => !rejected.includes(t));
      if (!open.length) return null; const name = open[Math.floor(Math.random() * open.length)]; return {...all.find(t => t.name === name), arm: 'sheet'};
    }
    // "pools" (2026-12-02, the user: "I'd like to also try some random m-d teams based on what team search's findings are"): several
    // pools, one drawn by weight each match, then a team from it by the teams' own "weight" (default 1; bot/md_rotate.py sets the M-D
    // pool's from results, 2026-12-13, the user: "play the worst teams less"); the arm is the pool's (a pool missing or empty is skipped)
    if (F.pools) {
      let ps = F.pools.map(q => { let t = []; try { t = JSON.parse(fs.readFileSync(path.join(ROOT, q.pool))).filter(x => !rejected.includes(x.name)); } catch (e) {} return {...q, teams: t}; })
        .filter(q => q.teams.length && (q.weight == null ? 1 : q.weight) > 0);
      // the meme hour (2026-12-23, the user: "let's do 1 meme hour a day and not play the meme teams during normal play"): E.meme_hour
      // {start: "HH:MM" in the Mac's local time, minutes, arm}: inside the window only that arm's pools are drawn (the others when those
      // are empty or all rejected), outside it never
      const MH = E.meme_hour;
      if (MH && MH.arm && MH.start) {
        const [h, m] = MH.start.split(':').map(Number), d = new Date(), now = d.getHours() * 60 + d.getMinutes();
        const on = (now - (h * 60 + m) + 1440) % 1440 < (MH.minutes || 60), mine = ps.filter(q => q.arm === MH.arm);
        ps = on ? (mine.length ? mine : ps) : ps.filter(q => q.arm !== MH.arm);
      }
      if (!ps.length) return null;
      const draw = w => { let r = Math.random() * w.reduce((a, b) => a + b, 0), k = 0; while (k < w.length - 1 && r >= w[k]) { r -= w[k]; k++; } return k; };
      const k = draw(ps.map(q => q.weight == null ? 1 : q.weight)), T = ps[k].teams;
      const j = draw(T.map(x => x.weight == null || !(x.weight >= 0) ? 1 : x.weight));
      return {...T[j], arm: ps[k].arm || 'regional'};
    }
    const pool = JSON.parse(fs.readFileSync(path.join(ROOT, F.pool))).filter(t => !rejected.includes(t.name));
    return {...pool[Math.floor(Math.random() * pool.length)], arm: 'regional'};
  }
  const per = t => g.filter(x => x.team === t).length; const reg = g.filter(x => x.arm === 'regional').length;
  const sheetOpen = E.sheet.teams.filter(t => per(t) < E.sheet.games_per_team && !rejected.includes(t));
  const sheetN = g.filter(x => x.arm === 'sheet').length;
  const regOpen = reg < E.regional.games;
  if (!sheetOpen.length && !regOpen) return null;
  const arm = !regOpen ? 'sheet' : !sheetOpen.length ? 'regional' : sheetN < reg ? 'sheet' : reg < sheetN ? 'regional' : (Math.random() < 0.5 ? 'sheet' : 'regional');
  const all = JSON.parse(fs.readFileSync(ARG('--teams') || path.join(HERE, 'teams.json')));
  if (arm === 'sheet') {
    const lo = Math.min(...sheetOpen.map(per)); const pick = sheetOpen.filter(t => per(t) === lo);
    const name = pick[Math.floor(Math.random() * pick.length)]; return {...all.find(t => t.name === name), arm};
  }
  const pool = JSON.parse(fs.readFileSync(path.join(ROOT, E.regional.pool))).filter(t => !rejected.includes(t.name));
  return {...pool[Math.floor(Math.random() * pool.length)], arm};
}
// the owner's challenges (2026-12-18, the user: "can the bot play meme teams on ladder but real ladder teams vs me"): experiment.json
// "owner_pools" (a list for every format, or an object by format) is drawn instead of the ladder's pools: a pool by its weight, then a
// team evenly (not by md_rotate's weights, so weaker real sixes come up too); without the key, or with every pool empty, the owner gets
// the ladder draw. Re-read each challenge, so it changes without a restart
function ownerTeam() {
  let E; try { E = JSON.parse(fs.readFileSync(path.join(HERE, 'experiment.json'))); } catch (e) { return undefined; }
  let P = E.owner_pools; if (P && !Array.isArray(P)) P = P[FORMAT]; if (!Array.isArray(P)) return undefined;
  const rejected = fs.existsSync(path.join(OUT, 'rejected_teams.json')) ? JSON.parse(fs.readFileSync(path.join(OUT, 'rejected_teams.json'))) : [];
  const ps = P.map(q => { let t = []; try { t = JSON.parse(fs.readFileSync(path.join(ROOT, q.pool))).filter(x => !rejected.includes(x.name)); } catch (e) {} return {...q, teams: t}; })
    .filter(q => q.teams.length && (q.weight == null ? 1 : q.weight) > 0);
  if (!ps.length) return undefined;
  const w = ps.map(q => q.weight == null ? 1 : q.weight); let r = Math.random() * w.reduce((a, b) => a + b, 0), k = 0;
  while (k < w.length - 1 && r >= w[k]) { r -= w[k]; k++; }
  const T = ps[k].teams; return {...T[Math.floor(Math.random() * T.length)], arm: ps[k].arm || 'owner'};
}
async function pickTeam(owner) {
  const ex = (owner && ownerTeam()) || experimentTeam();
  if (ex === null) {   // both arms done
    const L = limits(); if (!L.paused) { L.paused = true; fs.writeFileSync(path.join(HERE, 'limits.json'), JSON.stringify(L, null, 2)); log('experiment complete: paused'); }
    return null;
  }
  if (ex) { pendingPacked = (await ask({type: 'pack', sets: ex.sets})).packed; currentTeam = ex; log(`team for this match: ${ex.name} (${ex.arm})`); return ex; }
  if (!teams) teams = JSON.parse(fs.readFileSync(ARG('--teams') || path.join(HERE, 'teams.json')));   // --teams <file>: another team list (local tests)
  // which six this match: drawn by the teams' weights (bot/teams.json "weight"), re-read each time so weights can change live
  teams = JSON.parse(fs.readFileSync(ARG('--teams') || path.join(HERE, 'teams.json')));
  const tw = teams.map(x => x.weight == null ? 1 : x.weight); let r = Math.random() * tw.reduce((a, b) => a + b, 0), k = 0;
  while (k < teams.length - 1 && (r -= tw[k]) > 0) k++;
  const t = teams[k]; teamIdx++;
  pendingPacked = (await ask({type: 'pack', sets: t.sets})).packed; currentTeam = t; return t;
}
let currentTeam = null, pendingPacked = null;
// the team belongs to the account, not to the connection (2026-10-12: the Bo3 client's /utm became the Bo1 client's team), and Showdown
// takes it when the search starts: so the team is sent right before the search, under a lock file the other client respects
// the team is the account's, shared by every connection, so only one client at a time may go from /utm to /search: the lock is taken
// with an exclusive create and released only by its owner once its search is out. One older than 8 s is stale (a client that died
// holding it) and is broken by renaming it to a name of our own, which only one client's rename can do; the rest retry the create.
// Without the lock nothing is uploaded or sent: the caller skips this round (returns false). Before 2026-10-14 (the outside review,
// two passes) both clients could break the same stale lock, or go on without it, and both search with the second team.
const LOCK_ID = `${process.pid}-${TAG}`;
async function takeLock(lf) {
  for (let i = 0; i < 30; i++) {
    try { fs.writeFileSync(lf, `${Date.now()} ${LOCK_ID}`, {flag: 'wx'}); return true; }
    catch (e) {
      if (e.code !== 'EEXIST') { log('search lock:', e.code); return false; }
      let held = ''; try { held = fs.readFileSync(lf, 'utf8'); } catch (e2) { continue; }   // gone meanwhile: try again
      if (Date.now() - +held.split(' ')[0] > 8000) {
        const mine = `${lf}.stale-${LOCK_ID}-${i}`;
        try { fs.renameSync(lf, mine); } catch (e3) { continue; }                          // another client broke it first
        try { const got = fs.readFileSync(mine, 'utf8'); fs.unlinkSync(mine); if (got !== held) log('search lock: broke a fresh lock by a race'); } catch (e4) {}
        continue;
      }
      await sleep(1000);
    }
  }
  return false;
}
async function searchWithTeam(cmd) {
  const lf = path.join(OUT, 'search.lock');
  if (!await takeLock(lf)) { log('search lock not taken: skipping this round'); return false; }
  if (pendingPacked) send(`|/utm ${pendingPacked}`);
  await sleep(1500); send(cmd);
  await sleep(1500);
  try { if (fs.readFileSync(lf, 'utf8').split(' ')[1] === LOCK_ID) fs.unlinkSync(lf); } catch (e) {}
  return true;
}
let loopOn = false;
async function onReady() {
  await refreshTop(); await refreshMyRating();
  if (loopOn) return; loopOn = true;   // a later login (reconnect, logged back in) keeps the one loop
  if (CHALLENGE) { await pickTeam(); await sleep(3000); if (await searchWithTeam(`|/challenge ${CHALLENGE}, ${FORMAT}`)) log('challenged', CHALLENGE); }
  for (;;) {
    await sleep(5000);
    if (DRY || CHALLENGE) continue;
    // busy: Showdown lists a game of ours, or a tracked room is unfinished and was active in the last 15 minutes (a room whose last
    // line is older is stale: the bot would otherwise wait on it forever)
    const open = Object.entries(rooms).filter(([k, r]) => !r.done && Date.now() - (r.last || 0) < 15 * 60e3);
    const busy = inGames > 0 || open.length > 0;
    const why = mayPlay(); writeStatus({busy, openRooms: open.length, openIds: open.map(([k]) => k.slice(-24)), notPlaying: why});
    // an opponent idle for limits.json idle_timer_minutes (the user, 2026-10-15: 5, maybe 3 later) since our choice gets the battle
    // timer turned on, once a game: the bot never starts it on a player who is moving, but a game held open for an hour (a Bo1 opponent
    // stopped at turn 3 at 1:08 am, 2026-10-15) blocked the bot, which does not search while a game is open
    const idleMin = LOCAL && process.env.BOT_TEST_IDLE_MIN ? +process.env.BOT_TEST_IDLE_MIN : limits().idle_timer_minutes;   // the env: local tests only
    if (idleMin) for (const [room, R] of Object.entries(rooms)) {
      if (!room.startsWith('battle-') || R.done || R.timerOn || !R.waitingSince || Date.now() - R.waitingSince < idleMin * 60e3) continue;
      R.timerOn = true; send(`${room}|/timer on`); log(room.slice(-12), `the opponent has been idle ${idleMin} min: battle timer on`);
    }
    if (Date.now() - (lastIdleLog || 0) > 5 * 60e3 && !open.some(([k, r]) => r.req)) { lastIdleLog = Date.now();
      if (busy || searching) log(`idle: ${searching ? 'searching' : ''}${inGames ? ` ${inGames} game(s) listed by the server` : ''}${open.length ? ` waiting on ${open.map(([k]) => k.slice(-16)).join(', ')}` : ''}`); }
    // a search that runs longer than limits.json max_search_seconds is cancelled (the user, 2026-10-12: Showdown's rating window starts at
    // 100 and widens by 1 every 0.3 s of waiting, so 30 s keeps our side of it near 200; an opponent who has waited longer can still be
    // matched at their wider window). The loop searches again after its usual pause.
    const maxs = limits().max_search_seconds;
    if (searching && !busy && maxs && searchStart && Date.now() - searchStart > maxs * 1e3) { send(`|/cancelsearch ${FORMAT}`); searchStart = 0; searching = false; ST.cancels++; log(`search cancelled after ${maxs} s`); await sleep(3000); continue; }
    // the pause before each search: limits.json search_delay_seconds [min, max], read each time (2026-12-13; it was a fixed 30-120 s)
    if (!busy && !searching && limits().search_ladder && !why) { const t = await pickTeam(); if (!t) continue; const sd = limits().search_delay_seconds || [30, 120]; await sleep(LOCAL ? 1000 : rnd(sd[0] * 1e3, sd[1] * 1e3)); if (!searching && !mayPlay() && await searchWithTeam(`|/search ${FORMAT}`)) { searching = true; searchStart = Date.now(); ST.searchesSent++; ST.lastSearch = new Date().toISOString(); log('searching'); } }
    else if (why && !busy && !searching) { log('not searching:', why); await sleep(60e3); }
    await refreshTop();
  }
}
async function handleRequest(room, R) {
  if (LOCAL && process.env.BOT_TEST_IDLE && R.turn >= 2) { log(room.slice(-12), 'test: idle, not answering'); return; }   // the idle-opponent test, local only
  const req = R.req; const L = limits();
  // the request's species, a Mega under its base forme's name: Floette-Eternal Mega Evolves into "Floette-Mega" (2026-10-13: read as
  // another team, recovered the wrong six and the brain had no set for it), so a Mega also matches a set whose species shares its base
  const reqSp = req.side ? [...new Set(req.side.pokemon.map(x => x.details.split(',')[0]))] : [];
  const fits = (x, s) => x.species === s || x.species.replace(/-Mega.*$/, '') === s.replace(/-Mega.*$/, '') ||
    (/-Mega/.test(s) && !/-Mega/.test(x.species) && x.species.split('-')[0] === s.split('-')[0]);
  const holds = t => t && reqSp.every(s => t.sets.some(x => fits(x, s)));
  if (req.side && !holds(currentTeam)) {   // after a restart mid-game, or a request showing another six: the team whose species it lists
    if (!teams) teams = JSON.parse(fs.readFileSync(ARG('--teams') || path.join(HERE, 'teams.json')));
    const sp = reqSp;
    const covers = t => sp.filter(s => t.sets.some(x => fits(x, s))).length;
    const rejected = fs.existsSync(path.join(OUT, 'rejected_teams.json')) ? JSON.parse(fs.readFileSync(path.join(OUT, 'rejected_teams.json'))) : [];
    let cands = teams.map(t => ({...t, arm: 'sheet'}));
    try { const E = JSON.parse(fs.readFileSync(path.join(HERE, 'experiment.json'))); cands = cands.concat(JSON.parse(fs.readFileSync(path.join(ROOT, E.regional.pool))).map(t => ({...t, arm: 'regional'}))); } catch (e) {}
    try {   // and every by_format pool (the M-D pool among them), each file once
      const E = JSON.parse(fs.readFileSync(path.join(HERE, 'experiment.json'))); const seen = new Set([E.regional && E.regional.pool]);
      for (const F of Object.values(E.by_format || {})) for (const q of (F.pools || [])) if (!seen.has(q.pool)) { seen.add(q.pool);
        try { cands = cands.concat(JSON.parse(fs.readFileSync(path.join(ROOT, q.pool))).map(t => ({...t, arm: q.arm || 'regional'}))); } catch (e) {} }
    } catch (e) {}
    cands = cands.filter(t => !rejected.includes(t.name));   // a team Showdown refused is never the one in play
    const sz = t => t.sets.length;   // the team holding every Pokemon the request lists (fewest extras first)
    // regional teams often share their six species: the request's items and moves pick the one in play (2026-10-13: f194 #4 was read as f192 #51)
    const tid = x => String(x || '').toLowerCase().replace(/[^a-z0-9]/g, '');
    const same = t => req.side.pokemon.reduce((n, p) => { const x = t.sets.find(x => fits(x, p.details.split(',')[0])); if (!x) return n;
      return n + (tid(x.item) === tid(p.item) ? 1 : 0) + (p.moves || []).filter(m => (x.moves || []).some(y => tid(y) === tid(m))).length; }, 0);
    currentTeam = cands.filter(t => covers(t) === sp.length).sort((a, b) => same(b) - same(a) || sz(a) - sz(b))[0] || cands.sort((a, b) => covers(b) - covers(a) || same(b) - same(a))[0];
    log('team recovered after a restart:', currentTeam.name);
  }
  if (R.oppRating != null && R.oppRating >= topBand.elo && !R.topNoted) { R.topNoted = true; log(`opponent rated ${R.oppRating} is in the ladder's top ${limits().stop_if_opponent_in_top} (a win counts toward the stop)`); }
  const think = LOCAL ? 300 : req.teamPreview ? rnd(8e3, 20e3) : rnd(L.think_seconds[0] * 1e3, L.think_seconds[1] * 1e3);
  const t0 = Date.now();
  if (req.teamPreview) {   // the open sheets (|showteam|) follow the preview request by a moment: wait for the opponent's, up to 8 s
    const opp = R.side === 'p1' ? 'p2' : 'p1';
    if (/bo\d$/.test(FORMAT)) for (let i = 0; i < 40 && !R.lines.some(l => l.startsWith('|showteam|' + opp + '|')); i++) await sleep(200);   // Bo1 has no open sheets: nothing to wait for
  }
  const ans = await ask({type: req.teamPreview ? 'preview' : 'turn', room, side: R.side, log: R.lines, request: req, team: currentTeam});
  // the bot's own win chance each turn, [turn, win chance, planner value], kept in games.jsonl as "wc" (the user, 2026-11-08: does the
  // bot misjudge rain, or is rain a bad matchup?). Replacements carry none.
  if (typeof ans.real === 'number') (R.wc = R.wc || []).push([R.turn, +ans.real.toFixed(4), +ans.value.toFixed(4)]);
  // a brain error answers Showdown's default at once (team preview: the first four in order) rather than nothing: an unanswered request
  // runs to the timer every turn, as it did for two games on 2026-10-14 and drew a complaint about slow play
  if (ans.error) {
    log('brain error', room, ans.error, '-> default');
    if (R.req !== req) return;
    const cmd = req.teamPreview ? '/team 1234' : '/choose default';
    send(`${room}|${cmd}|${req.rqid}`); R.lines.push(`|bot-choice|${req.rqid}|${cmd.replace(/^\//, '').replace(/^choose /, '')}`); return;
  }
  if (ans.forfeit) {   // a lost game: say gg and forfeit this game (in a best-of-3 only this game; the match goes on)
    await sleep(LOCAL ? 300 : rnd(3e3, 6e3)); if (R.req !== req || R.done) return;
    send(`${room}|gg`); await sleep(1500); send(`${room}|/forfeit`); R.lines.push(`|bot-choice|${req.rqid}|forfeit`); log(room.slice(-12), `T${R.turn}`, ans.note); return;
  }
  const wait = Math.max(0, think - (Date.now() - t0)); await sleep(wait);
  if (R.req !== req) return;   // superseded
  const cmd = req.teamPreview ? `/team ${ans.order.join('')}` : `/choose ${ans.choice}`;
  send(`${room}|${cmd}|${req.rqid}`); log(room.slice(-12), `T${R.turn}`, cmd, ans.note || '');
  // the bot's own choice in its room log (the Eval bar, 2026-10-12: a choice the battle never shows, e.g. a Pokemon that fainted before
  // acting, still tells the Speed order): |bot-choice|<rqid>|<choose string, or team 1234, or forfeit>
  R.lines.push(`|bot-choice|${req.rqid}|${cmd.replace(/^\//, '').replace(/^choose /, '')}`);
}
function onEnd(room, R, winner) {
  if (R.done) return; R.done = true;
  if (finished.has(room)) { setTimeout(() => { send(`${room}|/leave`); delete rooms[cur(room)]; }, 5000); return; }   // recorded before (see finished)
  finished.add(room);
  const won = winner && me && winner.toLowerCase() === me.toLowerCase();
  const mm = R.lines.map(l => /game-bestof\d-[a-z0-9]+-(\d+)/.exec(l)).find(Boolean);   // the best-of-3 this game belongs to (Bo1: the game itself)
  const g = {when: new Date().toISOString(), room, side: R.side, won: winner ? !!won : null, turns: R.turn, oppRating: R.oppRating, myRating, team: currentTeam && currentTeam.name, arm: currentTeam && currentTeam.arm, match: mm ? mm[1] : room, format: FORMAT,
    ots: R.lines.some(l => l.startsWith('|showteam|')),   // open team sheets shown (Bo3 always; Bo1 when both accepted: the user compares at 100 Bo1 games)
    wc: R.wc || []};   // the bot's win chance per turn (above)
  const ch = R.vsOwner && !R.rated;   // a challenge game against the owner (above): kept apart
  if (ch && mm) ownerMatches.add(mm[1]);
  fs.appendFileSync(ch ? CH_GAMES : GAMES, JSON.stringify(g) + '\n'); fs.writeFileSync(path.join(ch ? CHDIR : OUT, room + '.log'), R.lines.join('\n') + '\n');
  log(ch ? 'challenge game over' : 'game over', room.slice(-12), won ? 'won' : winner ? 'lost' : 'tie', 'turns', R.turn, 'opp', R.oppRating, 'me', myRating);
  setTimeout(() => { send(`${room}|/leave`); delete rooms[cur(room)]; }, 5000);
}
connect();
