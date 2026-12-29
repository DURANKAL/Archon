// Sample data and small helpers for the Automations screen.
// Until n8n is connected, SAMPLE_AUTOMATIONS stands in for the person's real workflows. When the connection
// exists, replace the list with the server's data and keep the same fields.

export const CATEGORIES = [
  { id: 'all', label: 'All', icon: 'grid' },
  { id: 'mine', label: 'My Workflows', icon: 'workflow' },
  { id: 'productivity', label: 'Productivity', icon: 'briefcase' },
  { id: 'communication', label: 'Communication', icon: 'chat' },
  { id: 'files', label: 'Files & Storage', icon: 'cloud' },
  { id: 'development', label: 'Development', icon: 'code' },
  { id: 'scheduling', label: 'Scheduling', icon: 'calendar' },
]

// Shown under the "More" pill.
export const MORE_CATEGORIES = [
  { id: 'notifications', label: 'Notifications' },
  { id: 'data', label: 'Data & Reports' },
  { id: 'ai', label: 'AI Agents' },
]

// mode: how it starts. weekly | daily | trigger | manual. status: active | paused. lastRunMin: minutes since it last ran.
export const SAMPLE_AUTOMATIONS = [
  {
    id: 'weekly-summary', title: 'Summarize weekly progress', description: 'Get a concise summary of your progress every week.',
    icon: 'summary', art: true, categories: ['productivity', 'ai'], mine: true, mode: 'weekly', status: 'active', lastRunMin: 120, lit: true,
  },
  {
    id: 'project-update', title: 'Draft a project update', description: 'Compile key updates and create a draft report.',
    icon: 'blossom', categories: ['productivity', 'ai'], mine: true, mode: 'manual', status: 'active', lastRunMin: 1440, lit: true,
  },
  {
    id: 'forward-emails', title: 'Forward important emails', description: 'Automatically forward flagged emails to your team.',
    icon: 'gmail', categories: ['communication'], mine: false, mode: 'trigger', status: 'active', lastRunMin: 60,
  },
  {
    id: 'meeting-notes', title: 'Organize meeting notes', description: 'Save meeting notes to Notion with key highlights.',
    icon: 'notion', categories: ['productivity', 'scheduling'], mine: true, mode: 'trigger', status: 'paused', lastRunMin: 4320,
  },
  {
    id: 'backup-files', title: 'Backup project files', description: 'Backup important project files to Google Drive.',
    icon: 'drive', categories: ['files', 'development'], mine: true, mode: 'daily', status: 'active', lastRunMin: 720,
  },
  {
    id: 'mention-alerts', title: 'Alert on mentions', description: "Notify you when you’re mentioned in Discord.",
    icon: 'discord', categories: ['communication', 'notifications'], mine: false, mode: 'trigger', status: 'active', lastRunMin: 45,
  },
]

export const TEMPLATES = [
  { id: 'daily-briefing', title: 'Daily Briefing', description: 'Get a daily summary of emails, tasks & more.', icon: 'mail' },
]

export const SORTS = [
  { id: 'recent', label: 'Most Recent', compare: (a, b) => a.lastRunMin - b.lastRunMin },
  { id: 'name', label: 'Name', compare: (a, b) => a.title.localeCompare(b.title) },
  { id: 'status', label: 'Status', compare: (a, b) => (a.status === b.status ? a.lastRunMin - b.lastRunMin : a.status === 'active' ? -1 : 1) },
]

export function agoLabel(minutes) {
  if (minutes < 1) return 'just now'
  if (minutes < 60) return `${Math.round(minutes)}m ago`
  if (minutes < 1440) return `${Math.round(minutes / 60)}h ago`
  return `${Math.round(minutes / 1440)}d ago`
}

const MODES = { weekly: 'Runs weekly', daily: 'Runs daily', trigger: 'Runs on trigger', manual: 'Runs manually' }
export const modeLabel = (mode) => MODES[mode] ?? 'Runs manually'
