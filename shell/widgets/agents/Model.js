.pragma library
// The agents widget's data (ADR 0047): the JSON of `subcult agent usage
// --json`, which reads Claude Code's and Codex's local files. Tokens today
// and this week, the pace over the last hour, and the rate limits a provider
// last wrote to disk (Codex); Claude Code keeps none locally.

const INITIALS = { claude: "C", codex: "X" }

// The report, or null when the text is not one.
function parse(text) {
  try {
    const r = JSON.parse(text)
    if (!r || !Array.isArray(r.agents))
      return null
    return r
  } catch (e) {
    return null
  }
}

// The agents to show: the configured ids, in that order, that have files.
function shown(report, ids) {
  if (!report)
    return []
  const want = Array.isArray(ids) ? ids.map(String) : []
  return want.map(id => report.agents.find(a => a.id === id && a.found)).filter(a => a !== undefined)
}

// Whether a configured agent is on this machine: it has files, or it is
// installed and can be started from the panel.
function present(report, ids) {
  return report !== null && Array.isArray(ids) && report.agents.some(a => ids.includes(a.id) && (a.found || a.installed))
}

// What the panel says about an agent it cannot start or resume.
function note(agent) {
  if (!agent.installed)
    return agent.found ? "Its command is not on PATH, so it cannot be started here" : "Not installed"
  if (!agent.found)
    return "No sessions yet"
  return agent.resume ? "" : "Has no way to resume a session"
}

// The argv that runs `subcult agent launch` with these arguments in the
// default terminal, which stays open only when that fails.
function launchArgv(args) {
  return ["uwsm-app", "--", "xdg-terminal-exec", "sh", "-c",
    'subcult agent launch "$@" || { printf "\\n[exit %d] Press Enter to close." "$?"; read -r _; }', "sh"].concat(args)
}

// The user's local models an agent can be started against.
function models(report, agent) {
  return agent.local === true && report && Array.isArray(report.models) ? report.models : []
}

function initial(agent) {
  return INITIALS[agent.id] || String(agent.name || agent.id || "?").charAt(0).toUpperCase()
}

// 1234 -> "1.2k", 2345678 -> "2.3M", 3456789012 -> "3.5G".
function tokens(n) {
  n = Number(n) || 0
  if (n >= 1e9)
    return (n / 1e9).toFixed(1) + "G"
  if (n >= 1e6)
    return (n / 1e6).toFixed(1) + "M"
  if (n >= 1e3)
    return (n / 1e3).toFixed(1) + "k"
  return String(n)
}

// The tightest limit that still holds, when the provider reports any.
function limit(agent) {
  const ls = Array.isArray(agent.limits) ? agent.limits : []
  let best = null
  for (const l of ls)
    if (!l.expired && (!best || Number(l.usedPercent) > Number(best.usedPercent)))
      best = l
  return best
}

// One agent in the bar: its initial and the tightest limit's percentage, or
// the tokens used today when it reports no limits.
function label(agent) {
  const l = limit(agent)
  return initial(agent) + " " + (l ? Math.round(Number(l.usedPercent)) + "%" : tokens(agent.today ? agent.today.total : 0))
}

function barLabel(agents) {
  return agents.map(label).join(" · ")
}

// "resets in 2h 10m", "resets Wed 02:00" when more than a day away, "" when unknown.
function resets(l, now) {
  const at = new Date(l.resetsAt)
  if (isNaN(at.getTime()) || at.getTime() <= 0)
    return ""
  const ms = at.getTime() - now.getTime()
  if (ms <= 0)
    return "resets now"
  if (ms > 24 * 3600000)
    return "resets " + Qt.formatDateTime(at, "ddd hh:mm")
  const h = Math.floor(ms / 3600000)
  const m = Math.floor((ms % 3600000) / 60000)
  return "resets in " + (h > 0 ? h + "h " : "") + m + "m"
}

// One limit: its share and reset, or that it has reset since it was written.
function limitText(l, now) {
  const name = window(l) + " window: "
  return l.expired ? name + "reset since the last reading" : name + Math.round(Number(l.usedPercent) || 0) + "%  " + resets(l, now)
}

// When the provider wrote its limits, "" when unknown.
function limitsAt(agent) {
  const at = new Date(agent.limitsAt)
  return isNaN(at.getTime()) || at.getTime() <= 0 ? "" : "Limits as of " + Qt.formatDateTime(at, "ddd hh:mm")
}

// A limit's window: "5 h", "7 d".
function window(l) {
  const min = Number(l.windowMinutes) || 0
  if (min >= 1440)
    return Math.round(min / 1440) + " d"
  if (min >= 60)
    return Math.round(min / 60) + " h"
  return min + " min"
}

function tooltip(agents) {
  return agents.map(a => a.name + ": " + tokens(a.today ? a.today.total : 0) + " today, " + tokens(a.paceHour) + "/h").join("\n")
}
