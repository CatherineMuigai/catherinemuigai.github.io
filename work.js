const filters = document.querySelector('.filters')
const options = [...filters.querySelectorAll('button')]
const studies = [...document.querySelectorAll('[data-kind]')]
const more = document.getElementById('more')
const results = document.getElementById('result')
const count = document.getElementById('count')
count.textContent = studies.length
function change(view) {
  const chosen = options.find(button => button.dataset.show === view) || options[0]
  const key = chosen.dataset.show
  for (const option of options) option.setAttribute('aria-pressed',option === chosen)
  for (const article of studies) {
    article.hidden = !(key === 'all' || key === article.dataset.kind ||
      (key === 'pick' && article.hasAttribute('data-pick')))
  }
  more.hidden = key !== 'pick'
  results.textContent = studies.filter(item => !item.hidden).length + ' projects displayed'
}
function select(button) {
  const next = button.dataset.show
  change(next)
  const url = new URL(location.href)
  if(next === 'pick') url.searchParams.delete('view')
  else url.searchParams.set('view',next)
  url.hash = 'work'
  try { history.replaceState(null,'',url) } catch {}
}
filters.hidden = false
for(const button of options) button.onclick = () => select(button)
more.querySelector('button').onclick = () => {
  const all = options.find(option => option.dataset.show === 'all')
  select(all)
  const first = studies.find(article => !article.hasAttribute('data-pick'))
  first.querySelector('a').focus({preventScroll:true})
  first.scrollIntoView({block:'center'})
}
change(new URLSearchParams(location.search).get('view'))
