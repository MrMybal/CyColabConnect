/** Routes into the separately exported CyDoc reader. */
export function helpUrl(page = 'overview', anchor?: string, locale = 'fr') {
  const url = new URL('/Documentation/Documentation.html', window.location.href)
  url.hash = `/${encodeURIComponent(locale)}/${encodeURIComponent(page)}${anchor ? `/${encodeURIComponent(anchor)}` : ''}`
  return url.href
}

export function contextualHelp(authenticated: boolean, settings: boolean, logs: boolean, panel: string | null, notebook: boolean) {
  if (logs) return helpUrl('troubleshooting', 'logs')
  if (!authenticated) return helpUrl('quickstart', 'first-run')
  if (settings) return helpUrl('configuration', 'settings')
  if (panel === 'files' || panel === 'transfers') return helpUrl('files', 'paths')
  if (panel === 'resources') return helpUrl('runtimes', 'resources')
  if (panel === 'mcp') return helpUrl('mcp')
  if (panel === 'logs') return helpUrl('troubleshooting', 'logs')
  return notebook ? helpUrl('notebooks', 'cells') : helpUrl()
}
