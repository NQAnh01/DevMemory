(() => {
  const body = document.body
  const narrow = matchMedia('(max-width: 880px)')
  const rail = document.getElementById('sidebar')
  const theme = document.querySelector('.theme')
  const toggle = document.querySelector('header [data-collapse]')
  const panels = [...document.querySelectorAll('main > [data-pane]')]
  const links = [...document.querySelectorAll('nav [data-page]')]
  function menu(open) {
    body.classList.toggle('expanded', narrow.matches && open)
    body.classList.toggle('compact', !narrow.matches && !open)
    rail.inert = !open
    document.querySelector('.workspace').inert = open && narrow.matches
    toggle.setAttribute('aria-expanded', open)
  }
  function navigate() {
    const pane = panels.find(p => '#'+p.dataset.pane === location.hash) || panels[0]
    panels.forEach(p => {p.hidden = p !== pane})
    for (const link of links) {
      const active = link.dataset.page === (pane?.dataset.pane || 'home')
      if (active) {
        link.setAttribute('aria-current','page')
        document.getElementById('location').textContent = link.textContent
        document.title = link.textContent + ' · DevMemory'
        document.querySelector('.context').textContent =
          ['home','projects','members'].includes(link.dataset.page) ? 'Không gian làm việc' : 'Cấu hình'
      } else link.removeAttribute('aria-current')
    }
    if (narrow.matches) menu(false)
    window.scrollTo(0,0)
  }
  try {body.classList.toggle('dark',localStorage.getItem('dm-theme')==='dark')} catch {}
  theme.onclick=()=>{
    const dark=body.classList.toggle('dark')
    try {localStorage.setItem('dm-theme',dark?'dark':'light')} catch {}
  }
  document.querySelectorAll('[data-collapse]').forEach(b=>b.onclick=()=>{
    menu(rail.inert)
    if(narrow.matches) (rail.inert ? toggle : rail.querySelector('button')).focus()
  })
  document.addEventListener('keydown',e=>{
    if(e.key==='Escape' && body.classList.contains('expanded')) {menu(false);toggle.focus()}
  })
  links.forEach(link=>link.addEventListener('click',()=>{if(narrow.matches)menu(false)}))
  narrow.addEventListener('change',()=>menu(!narrow.matches))
  menu(!narrow.matches)
  window.addEventListener('hashchange',navigate)
  navigate()
})()
