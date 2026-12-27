const routes = {"home":["index.html","Automotive & Real Estate Photography"],"gallery":["gallery.html","Photography Gallery"],"auto":["automotive.html","Automotive Photography"],"real":["real-estate.html","Real Estate Photography"],"about":["about.html","About Nicholas Manwaring"],"book":["book.html","Book a Shoot"]};
function route(destination) {
  const [key, type] = destination.split('/');
  return routes[key][0] + (type ? '?type=' + encodeURIComponent(type) : '');
}

const photos=["_DSC7560.jpeg","_DSC7588.jpg","DSC01499.jpg","dsc02800.jpg","dsc4035.jpg","dsc4052.jpg","dsc4060.jpg","dsc4452.jpg","dsc4455.jpg","dsc4524.jpg","dsc4573.jpg","dsc4575.jpg","dsc4576.jpg","hero-image-web.jpg","dia-4194.jpg","dia-4153-2.jpg"], pages={home:'Home',gallery:'Gallery',auto:'Automotive',real:'Real Estate',about:'About'},titles=['Hillside home','Stone terrace','Porsche in garage','Kitchen and dining','Race car','Showroom display','Black supercar','Hallway','Bugatti front view','Bugatti rear detail','Porsche outside garage','Porsche in sunlight','Orange Porsche','Bugatti at a meet','Sculpture in the sunlit Detroit Institute of Arts courtyard','Framed paintings and a glass display case in a dark museum gallery'],real=[3,0,7,1],auto=[11,13,6,12,4,9,2,5,8,10],all=[11,3,13,0,6,7,12,4,1,9,2,5,8,10,14,15]
let slide=0,list=[],idx=0,estimate=''
const link=(url,label,secondary=false)=>'<a class="btn '+(secondary?'outline':'')+'" href="'+route(url)+'">'+label+' <span class="arrow arrow--up-right" aria-hidden="true"></span></a>'
function hero(i,title,sub,buttons,home=false){return `<div class=hero><img id=cover src="${photos[i]}" alt="${titles[i]}"><div><span class=tag>● &nbsp; Metro Detroit, Michigan</span><h1>${title}</h1><p>${sub}</p><div class=actions>${buttons}</div></div>${home?'<div class=controls><span class=tag id=number>01 / 04</span><button class=circle aria-label="Previous photo" onclick="rotate(-1)"><span class="arrow arrow--left" aria-hidden="true"></span></button><button class=circle aria-label="Next photo" onclick="rotate(1)"><span class="arrow arrow--right" aria-hidden="true"></span></button></div>':''}</div>`}
function rotate(n){slide=(slide+n+4)%4;let i=[11,3,13,0][slide];cover.src=photos[i];cover.alt=titles[i];number.textContent='0'+(slide+1)+' / 04'}
function grid(arr){list=arr;return '<div class=grid>'+arr.map((i,j)=>`<button onclick="show(${j})"><img loading=lazy src="${photos[i]}" alt="${titles[i]}"></button>`).join('')+'</div>'}
function show(j){idx=j;large.src=photos[list[j]];count.textContent=titles[list[j]]+' · '+(j+1)+' / '+list.length;if(!viewer.open)viewer.showModal()}
function move(n){show((idx+n+list.length)%list.length)}
document.onkeydown=e=>{if(viewer.open&&['ArrowLeft','ArrowRight'].includes(e.key))move(e.key==='ArrowLeft'?-1:1)}
let start;large.ontouchstart=e=>start=e.touches[0].clientX;large.ontouchend=e=>{let d=e.changedTouches[0].clientX-start;if(Math.abs(d)>50)move(d<0?1:-1)}
function tile(i,key){return `<a class=tile href="${route(key)}"><img src="${photos[i]}" alt=""><div><h3>${pages[key]} <span class="arrow arrow--up-right" aria-hidden="true"></span></h3>Explore services</div></a>`}
const packages=['Essential','Aerial','Immersive','Signature'],rates=[175,245,365,545]
function pricing(){return `<section id=pricing><div class=pair><div><span class=tag>Clarkston, MI · Within 25 driving miles</span><h2>Listing packages<b>.</b></h2><p>For one home up to 4,500 sq ft. For larger properties, commercial photography or travel, request a custom quote.</p>${link('book/custom','Custom quote',true)}</div><div class=panel onchange="calc()">${packages.map((s,i)=>`<label><input type=radio name=p value=${i} ${i===2?'checked':''}> <strong>${s} · $${rates[i]}</strong><br>${['25–35 edited interior and exterior photos','Essential + 6–10 aerial photos','Aerial + 90-day 3D tour','Immersive + 60–90 second film'][i]}</label>`).join('')}<label>Home size<select id=size><option value=0>Up to 2,500 sq ft</option><option value=50>2,501–3,500 (+$50)</option><option value=100>3,501–4,500 (+$100)</option></select></label><label id=tourLabel><input id=tour type=checkbox> 90-day 3D tour +$145</label><label id=filmLabel><input id=film type=checkbox> Cinematic video +$225</label><h3 id=total aria-live=polite></h3><p id=savings></p>Estimate before applicable tax. We’ll confirm the date, flight conditions and final price before sending a secure Stripe checkout link. No payment is due today.<div class=actions>${'<button class=btn type=button onclick="requestEstimate()">Request this shoot <span class="arrow arrow--right" aria-hidden="true"></span></button>'}</div></div></div></section>`}
function calc(){let i=+document.querySelector('[name=p]:checked').value;tourLabel.style.display=i>=2?'none':'';filmLabel.style.display=i===3?'none':'';if(i>=2)tour.checked=false; if(i===3)film.checked=false; let a=i<2&&tour.checked,b=i<3&&film.checked;const base=rates[i]+145*a+225*b; const amount=base+Number(size.value); total.textContent='$'+amount; total.title=base>545?'Save $'+(base-545)+' with Signature':''; estimate=packages[i]+' · '+size.selectedOptions[0].text+(a?' + tour':'')+(b?' + film':'')+' · '+total.textContent; const savings=document.getElementById('savings'); if(savings)savings.textContent=base>545?'Save $'+(base-545)+' with Signature.':base===390?'Save $25 with Immersive.':''}
function book(k){return `<section><span class=tag>Metro Detroit photography</span><h2>Book a shoot<b>.</b></h2><div class=actions>${['auto','real','custom'].map(x=>link('book/'+x,pages[x]||'Custom shoot',x!==(k==='estimate'?'real':k))).join('')}</div><br>${k?`<form class=panel onsubmit="review(event)"><p id=estimate-summary></p><div class=pair><label>Name<input required name=Name></label><label>Email<input required type=email name=Email></label><label>${k==='auto'?'Year, make and model':k==='custom'?'Project type':'Property address'}<input required name=Subject></label><label>Preferred date<input type=date name=Date></label></div><label>${k==='auto'?'Location and shot ideas':k==='custom'?'Project details':'Property size and services'}<textarea name=Details></textarea></label><button class=btn type=submit>Send booking request <span class="arrow arrow--right" aria-hidden="true"></span></button><p id=formMsg role=status>Usually reply within 48 hours.</p></form>`:'<p>Choose a shoot type to get started.</p>'}</section>`}
function requestEstimate() {
  calc();
  sessionStorage.setItem('phantomListingEstimate', estimate);
  location.href = route('book/estimate');
}

async function review(event) {
  event.preventDefault();
  const contactForm = event.target;
  const formMsg = contactForm.querySelector('[role=status]');
  const submitButton = contactForm.querySelector('button[type=submit]');
  const data = new FormData(contactForm);
  const labels = { auto: 'Automotive', real: 'Real Estate', estimate: 'Real Estate', custom: 'Custom' };
  const type = new URLSearchParams(location.search).get('type');
  const name = data.get('Name').trim();
  const email = data.get('Email').trim();
  const subject = data.get('Subject').trim();
  if (!name || !email || !subject) {
    formMsg.textContent = 'Please complete all required fields.';
    return;
  }
  const details = [labels[type] + ' booking request', listingEstimate(type), subject,
    data.get('Date') ? 'Preferred date: ' + data.get('Date') : '', data.get('Details').trim()]
    .filter(Boolean).join('\n');
  submitButton.disabled = true;
  formMsg.textContent = 'Sending…';
  try {
        const response = await fetch('/api/contact', {
          method: 'POST',
          headers: {'Content-Type': 'application/json'},
          body: JSON.stringify({name, email, details})
        });
        const result = await response.json().catch(() => ({
          ok: false,
          message: 'The server returned an unexpected response.'
        }));

        if (!response.ok || !result.ok) {
          throw new Error(result.message || 'The message could not be sent.');
        }

        contactForm.reset();
        formMsg.textContent = result.message || 'Message sent successfully.';
    if (type === 'estimate') {
      sessionStorage.removeItem('phantomListingEstimate');
      document.getElementById('estimate-summary').textContent = '';
    }
  } catch (error) {
    formMsg.textContent = error.message || 'The message could not be sent. Please try again.';
  } finally {
    submitButton.disabled = false;
  }
}

function listingEstimate(type) {
  return type === 'estimate' ? sessionStorage.getItem('phantomListingEstimate') || '' : '';
}
function render(){let [p,k]=[document.body.dataset.page,new URLSearchParams(location.search).get('type')||'']; if(!['auto','real','custom','estimate'].includes(k))k='';;nav.className='';nav.innerHTML=Object.entries(pages).map(([x,y])=>`<a class="${x===p?'on':''}" href="${route(x)}">${y}</a>`).join('');slide=0
if(p==='home')app.innerHTML=hero(11,'Capturing cars<b>.</b><br>Defining spaces<b>.</b>','Automotive & real estate photography by Nicholas Manwaring.',link('gallery','View gallery')+link('book','Book a shoot',true),true)+`<section><span class=tag>// 001 &nbsp; Choose your shoot</span><br><br><div class=pair>${tile(13,'auto')+tile(3,'real')}</div></section><section><div class=row><h2>Selected work<b>.</b></h2>${link('gallery','Full gallery',true)}</div>${grid([12,0,6])}</section><section class=panel><span class=tag>// Behind the lens</span><h2>Nicholas Manwaring</h2><p>Michigan photographer working with car owners, builders and real estate professionals.</p>${link('about','About me')}</section>`
if(p==='gallery')app.innerHTML='<section><span class=tag>// Portfolio</span><h1>Gallery<b>.</b></h1><div class=actions>'+['','auto','real'].map(x=>link('gallery'+(x?'/'+x:''),pages[x]||'All work',x!==(k||''))).join('')+'</div>'+grid(k==='auto'?auto:k==='real'?real:all)+'<div class=actions>'+link('book'+(k?'/'+k:''),'Book a shoot')+'</div></section>'
if(p==='auto'||p==='real'){let r=p==='real';app.innerHTML=hero(r?3:13,r?'Real estate<b>.</b>':'Shot at the<br>redline<b>.</b><br>Printed with grain<b>.</b>',r?'Listing photography, aerial imagery, 3D tours and cinematic video.':'Vehicle portraits, rolling shots and details for owners and builders.',(r?'<button class=btn onclick="document.querySelectorAll(\'section\')[1].scrollIntoView()">View packages from $175 <span class="arrow arrow--down" aria-hidden="true"></span></button>':link('book/auto','Request a quote'))+link('gallery/'+p,'Explore gallery',true))+'<section><span class=tag>// Selected work</span>'+grid(r?[0,7,3]:[12,9,4])+'</section>'+(r?pricing():'<section class=panel><h2>Plan your shoot<b>.</b></h2><p>Choose a parked portrait session, rolling shots, or photos of you with your car. Tell me about the vehicle and location for a custom quote.</p>'+link('book/auto','Start an inquiry')+'</section>');if(r)calc()}
if(p==='about')app.innerHTML='<section class=pair><div><span class=tag>// Behind the lens</span><h2>Nicholas<br>Manwaring<b>.</b></h2><p>I’m a Michigan photographer based in Metro Detroit. I photograph cars and real estate, from the details of a custom build to the way natural light moves through a home.</p><p>I also take on portraits, landscapes and custom projects.</p>'+link('book','Let’s work together')+'</div><img class=wide src="'+photos[2]+'" alt="Porsche in a garage"></section>'
if(p==='book'){app.innerHTML=book(k); const field=document.getElementById('estimate-summary'); if(field)field.textContent=listingEstimate(k);}window.scrollTo(0,0)}
render(); if(location.hash==='#pricing') document.getElementById('pricing')?.scrollIntoView()
