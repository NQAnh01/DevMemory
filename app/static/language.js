const ui = JSON.parse(document.body.dataset.messages || '{}')

function displayDate(value) {
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? value.slice(0, 10)
    : date.toLocaleDateString(document.documentElement.lang, {day:'numeric', month:'short', year:'numeric'})
}

for (const button of document.querySelectorAll('button[data-lang]')) {
  button.addEventListener('click', () => {
    const lang = button.dataset.lang
    if (lang === document.documentElement.lang) return
    const flag = location.protocol === 'https:' ? '; Secure' : ''
    document.cookie = 'dm_language=' + lang + '; Path=/; Max-Age=31536000; SameSite=Lax' + flag
    // Start a GET even after a failed login POST. Keep the current settings tab.
    if (location.pathname === '/login') location.replace('/login')
    else location.reload()
  })
}
