// Miniature of the Relay simulation. Each row holds offline lines, reports, open faults and the eight site counts.
const readings = [[0,0,0,0,0,0,0,0,0,0,0],[0,0,0,0,0,0,0,0,0,0,0],[0,0,0,0,0,0,0,0,0,0,0],[56,0,1,56,0,0,0,0,0,0,0],[56,1,1,56,0,0,0,0,0,0,0],[56,3,1,56,0,0,0,0,0,0,0],[56,5,1,56,0,0,0,0,0,0,0],[56,6,1,56,0,0,0,0,0,0,0],[56,7,1,56,0,0,0,0,0,0,0],[56,7,1,56,0,0,0,0,0,0,0],[56,8,1,56,0,0,0,0,0,0,0],[0,8,0,0,0,0,0,0,0,0,0],[0,8,0,0,0,0,0,0,0,0,0],[0,8,0,0,0,0,0,0,0,0,0],[0,8,0,0,0,0,0,0,0,0,0],[0,8,0,0,0,0,0,0,0,0,0],[0,8,0,0,0,0,0,0,0,0,0],[108,9,1,0,0,0,0,108,0,0,0],[108,11,1,0,0,0,0,108,0,0,0],[108,14,1,0,0,0,0,108,0,0,0],[108,18,1,0,0,0,0,108,0,0,0],[108,20,1,0,0,0,0,108,0,0,0],[108,22,1,0,0,0,0,108,0,0,0],[108,23,1,0,0,0,0,108,0,0,0],[420,27,2,0,0,312,0,108,0,0,0],[420,32,2,0,0,312,0,108,0,0,0],[420,39,2,0,0,312,0,108,0,0,0],[420,46,2,0,0,312,0,108,0,0,0],[420,52,2,0,0,312,0,108,0,0,0],[420,56,2,0,0,312,0,108,0,0,0],[420,62,2,0,0,312,0,108,0,0,0],[420,67,2,0,0,312,0,108,0,0,0],[462,70,3,0,42,312,0,108,0,0,0],[462,76,3,0,42,312,0,108,0,0,0],[462,80,3,0,42,312,0,108,0,0,0],[462,84,3,0,42,312,0,108,0,0,0],[462,87,3,0,42,312,0,108,0,0,0],[462,92,3,0,42,312,0,108,0,0,0],[462,94,3,0,42,312,0,108,0,0,0],[462,96,3,0,42,312,0,108,0,0,0],[354,99,2,0,42,312,0,0,0,0,0],[354,101,2,0,42,312,0,0,0,0,0],[354,102,2,0,42,312,0,0,0,0,0],[354,103,2,0,42,312,0,0,0,0,0],[354,104,2,0,42,312,0,0,0,0,0],[354,107,2,0,42,312,0,0,0,0,0],[354,107,2,0,42,312,0,0,0,0,0],[354,109,2,0,42,312,0,0,0,0,0],[354,109,2,0,42,312,0,0,0,0,0],[354,110,2,0,42,312,0,0,0,0,0],[312,111,1,0,0,312,0,0,0,0,0],[312,111,1,0,0,312,0,0,0,0,0],[312,112,1,0,0,312,0,0,0,0,0],[312,112,1,0,0,312,0,0,0,0,0],[312,113,1,0,0,312,0,0,0,0,0],[312,113,1,0,0,312,0,0,0,0,0],[0,113,0,0,0,0,0,0,0,0,0],[0,113,0,0,0,0,0,0,0,0,0],[0,113,0,0,0,0,0,0,0,0,0],[0,113,0,0,0,0,0,0,0,0,0],[0,113,0,0,0,0,0,0,0,0,0]]
const nodes = [["ridge","Ridgeview",248],["market","Market Road",186],["garden","Garden Estate",312],["north","North Park",274],["lake","Lakeside",228],["mill","Mill Lane",192],["hill","Hilltop",334],["east","Eastgate",274]]
const sites = {
  ridge: [130, 105, 'M485 207L385 155L224 155L130 105'],
  north: [409, 68, 'M485 207L431 153L431 90L409 68'],
  garden: [665, 113, 'M485 207L530 162L616 162L665 113'],
  east: [848, 215, 'M485 207L745 207L809 186L848 215'],
  hill: [130, 310, 'M485 207L423 269L232 269L130 310'],
  mill: [402, 355, 'M485 207L485 296L402 355'],
  market: [296, 198, 'M485 207L340 207L296 198'],
  lake: [669, 320, 'M485 207L557 279L628 279L669 320'],
}
const colours = { healthy: '#4be2bc', degraded: '#ffba52', offline: '#ff636d' }
function paint(canvas) {
  const c = canvas.getContext('2d')
  c.setTransform(2, 0, 0, 2, 0, 0)
  let seed = 8821
  const rand = () => (seed = (seed * 16807) % 2147483647) / 2147483647
  const fill = (d, col) => {
    c.fillStyle = col
    c.fill(new Path2D(d))
  }
  const path = (d, col, w) => {
    c.strokeStyle = col
    c.lineWidth = w
    c.stroke(new Path2D(d))
  }
  c.fillStyle = '#172337'
  c.fillRect(0, 0, 960, 440)
  // Different street grids follow district boundaries.
  const blocks = [
    ['M0 0H340L277 121L178 167L0 240Z', -0.38],
    ['M0 240L178 167L277 121L352 244L219 440H0Z', 0.52],
    ['M340 0H534L497 203L352 244L277 121Z', -0.21],
    ['M352 244L497 203L548 440H219Z', 0.13],
    ['M534 0H795L732 142L497 203Z', -0.29],
    ['M497 203L732 142L807 285L548 440Z', 0.44],
    ['M795 0H960V241L807 285L732 142Z', 0.23],
    ['M548 440L807 285L960 241V440Z', -0.5],
  ]
  for (const [d, angle] of blocks) {
    c.save()
    c.clip(new Path2D(d))
    c.translate(480, 220)
    c.rotate(angle)
    for (let y = -520; y < 540; y += 29) {
      let shift = rand() * 22
      for (let x = -590 + shift; x < 600; x += 52) {
        if (rand() < 0.065) continue
        c.fillStyle = rand() < 0.55 ? '#1b293f' : '#1e2c42'
        c.fillRect(x + 1, y + 1, 48, 25)
        c.strokeStyle = '#2d3c52'
        c.lineWidth = 1.05
        c.strokeRect(x, y, 51, 28)
        for (let i = 0; i < 5; i++)
          for (let j = 0; j < 2; j++) {
            if (rand() < 0.15) continue
            c.fillStyle = rand() < 0.64 ? '#263449' : '#223045'
            c.fillRect(x + 3 + i * 9.5, y + 3 + j * 12, 4 + rand() * 4, 4 + rand() * 5)
          }
      }
    }
    c.restore()
    path(d, '#35445a', 2.7)
  }
  const land = [
    'M-5 0H147L112 42L71 49L38 89L0 88Z',
    'M292 -4L358 -3L311 96L282 111L245 67Z',
    'M68 249L137 213L192 249L129 273L112 290Z',
    'M715 -8L839 -5L772 69L730 72L688 35Z',
    'M790 287Q733 240 707 297T601 367L590 442H834Z',
    'M5 369L94 347L144 452H-4Z',
    'M524 83L555 47L618 81L587 110L550 112Z',
    'M885 152L965 84V171L933 186Z',
  ]
  for (const d of land) {
    fill(d, '#183a3c')
    c.save()
    c.clip(new Path2D(d))
    for (let i = 0; i < 5600; i++) {
      c.fillStyle = i % 2 ? '#204641' : '#1b413f'
      c.fillRect(rand() * 960, rand() * 440, 3 + rand() * 3, 3 + rand() * 3)
    }
    c.restore()
  }
  const river = 'M601 -10C588 45 678 29 665 91S756 105 724 160S676 193 691 236S755 263 736 324'
  path(river, '#205073', 12)
  path(river, '#163e61', 9)
  const lake =
    'M561 440Q570 393 631 394T711 337T785 290Q818 301 807 334T874 379Q904 382 882 410T955 443Z'
  fill(lake, '#173e60')
  path(lake, '#285476', 2)
  const roads = [
    'M-20 173L171 105Q230 77 273 119L357 247Q388 277 449 261L736 142L966 94',
    'M-30 352L140 293L353 244L496 202L735 144Q812 122 872 -5',
    'M-15 53L157 159L319 191Q396 220 435 321L555 453',
    'M839 458L788 330Q790 252 746 207L595 86L531 -10',
    'M215 452L353 244L419 151L438 -12',
    'M11 472L197 352Q341 304 439 318T721 254L987 200',
    'M352 -18L315 121L417 154L509 167L595 87L757 70L949 153',
    'M824 294L868 264L936 276L973 309',
    'M549 454L517 285L496 202L537 -13',
  ]
  for (const d of roads) {
    path(d, '#142234', 5.7)
    path(d, '#3b4b62', 2.9)
  }
  const bypass = 'M-25 263C95 226 200 166 283 196S443 233 515 204S644 136 709 161S865 297 990 252'
  path(bypass, '#16273a', 11)
  path(bypass, '#526078', 7.3)
  path(bypass, '#20304a', 3.5)
  c.setLineDash([4, 5])
  path(bypass, '#43536a', 0.8)
  c.setLineDash([])
  c.textAlign = 'center'
  c.font = '600 10px Arial'
  c.fillStyle = '#75889c'
  for (const [t, x, y, a] of [
    ['RING ROAD', 85, 228, -0.36],
    ['BYPASS', 847, 244, 0.31],
    ['OLD MILL RD', 314, 326, -0.18],
    ['A  2', 542, 121, -0.8],
    ['C E N T R A L', 505, 373, 0],
    ['K I J A N I   L A K E', 762, 408, 0.04],
    ['N O R T H   W O O D S', 756, 26, 0],
  ]) {
    c.save()
    c.translate(x, y)
    c.rotate(a)
    c.fillText(t, 0, 0)
    c.restore()
  }
}
const get = id => document.getElementById(id)
const track = get('minute')
const clock = get('clock')
const visual = get('cells')
const play = get('play')
const ns = 'http://www.w3.org/2000/svg'
paint(get('map'))
const points = nodes.map(([id,name,total])=>{
 const [x,y,path]=sites[id]
 const line=document.createElementNS(ns,'path')
 line.setAttribute('d',path)
 get('links').append(line)
 const pin=document.createElement('span')
 pin.style.left=x/9.6+'%'
 pin.style.top=y/4.4+'%'
 pin.className='pin '+id
 const label=document.createElement('small')
 pin.append(label)
 visual.append(pin)
 return {line,pin,label,name,total}
})
const fmt = n => n===60 ? '19:00' : '18:'+String(n).padStart(2,'0')
function show(n){
 const [offline,reports,faults,...losses]=readings[n]
 clock.textContent=fmt(n)
 track.value=n
 track.setAttribute('aria-valuetext',fmt(n)+' East Africa Time, '+offline+' lines offline')
 track.style.setProperty('--progress',(n/60*100)+'%')
 get('down').textContent=offline
 get('reports').textContent=reports
 get('faults').textContent=faults
 const desc=[]
 points.forEach(({line,pin,label,name,total},i)=>{
   const lost=losses[i]
   const color=lost===0?colours.healthy:lost===total?'#ff806e':'#ffd48a'
   line.style.stroke=color
   line.classList.toggle('broken',!!lost)
   pin.style.setProperty('--c',color)
   pin.classList.toggle('broken',!!lost)
   label.textContent=lost?name+' · '+lost:name
   if(lost)desc.push(name+' '+lost)
 })
 get('mapText').textContent=desc.length?'Lines offline by area. '+desc.join(', '):'All eight service areas online.'
}
let timer
function pause(){
 clearInterval(timer)
 timer=null
 play.classList.remove('playing')
 play.setAttribute('aria-label','Play shift')
}
play.addEventListener('click',()=>{
 if(timer)return pause()
 if(+track.value===60)show(0)
 play.classList.add('playing')
 play.setAttribute('aria-label','Pause shift')
 timer=setInterval(()=>{
  show(+track.value+1)
  if(+track.value>=60)pause()
 },420)
})
track.addEventListener('input',()=>{pause();show(+track.value)})
get('reset').onclick=()=>{pause();show(36)}
document.addEventListener('visibilitychange',()=>{if(document.hidden)pause()})
show(36)
