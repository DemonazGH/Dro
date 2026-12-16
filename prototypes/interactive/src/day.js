// A walkthrough, never a request to dispatch a workflow.
let jobIndex = 0;
const jobButtons = document.querySelectorAll('[data-step]');
function showStep(i) {
  jobIndex = i;
  jobButtons.forEach(b => b.setAttribute('aria-pressed',Number(b.dataset.step)===i));
  const r = current, choices = `${esc(r.a)} ${r.toward.a} — ${r.toward.b} ${esc(r.b)}`;
  const first = esc(question());
  const jobs = [
    {
      title:tr('Вопрос из очереди','A question from the queue'),
      text:tr('Раз в день GitHub Actions берёт очередную пару. Новые пары заранее проверяют на 20 запусках с разными начальными условиями. Эта проверка помогает отобрать вопросы и не определяет ответ дня.',
              'Once a day GitHub Actions takes the next pair. New pairs are screened over 20 seeds before joining the queue. The daily decision gets its own seed.'),
      art:`<small class="proof-header"><svg class="icon"><use href="#list"/></svg> questions.json</small><b>${first}</b><div class="row"><span class="a">A · ${esc(r.a)}</span><span class="b">B · ${esc(r.b)}</span></div>`,
      link:source+'questions.json',label:tr('Очередь','Question queue')
    },{
      title:tr('Две пробы за один запуск','Two trials, one decision'),
      text:tr('В модели 165 122 нейрона. Контраст картинки задаёт сигнал для зрительных клеток. Импульсы проходят по сети. После смены сторон программа складывает импульсы нейронов поворота DNa02 по каждой картинке.',
              'Contrast drives visual cells in a network of 165,122 neurons. Activity spreads along the connections. After the swap, the program sums DNa02 steering spikes for each image.'),
      art:`<small class="proof-header"><svg class="icon"><use href="#wave"/></svg>${tr('Слева и справа','Left and right')} · DNa02</small>`+
        r.trials.map(t=>`<div class="row"><span class="${t.left}">${esc(r[t.left])} · ${t.steerL.length}</span>↔<span class="${t.right}">${esc(r[t.right])} · ${t.steerR.length}</span></div>`).join('')+`<b>${esc(outcome(r))}</b>`,
      link:source+'runs/'+r.id+'.json',label:tr('Журнал запуска','Run log')
    },{
      title:tr('Результат попадает в архив','The result enters the archive'),
      text:tr('GitHub Actions сохраняет журнал, график активности и текст публикации. Затем собирает сайт Dro и обновляет архив на GitHub Pages. У каждого результата остаётся ссылка на исходные данные.',
              'GitHub Actions commits the log, activity plot and post, then builds the site and updates the archive on GitHub Pages. Each decision links to its evidence.'),
      art:`<small class="proof-header"><svg class="icon"><use href="#web"/></svg>Dro / ${r.id}</small><b>${first}</b><div class="row"><img alt="" src="${r.pic.a}"><img alt="" src="${r.pic.b}"></div><b>${choices}</b>`,
      link:'https://demonazgh.github.io/Dro/decisions/'+r.id+'/',label:tr('Этот день в архиве','View this day')
    },{
      title:tr('Публикация в Telegram','Publishing to Telegram'),
      text:tr('После обновления сайта бот отправляет запись в канал. Если доставку нельзя подтвердить, владелец получает личное уведомление и проверяет канал перед повторной отправкой.',
              'After the site update, a bot posts to the channel. If delivery cannot be confirmed, the owner gets a private alert and checks the channel before retrying.'),
      art:`<small class="proof-header"><svg class="icon"><use href="#send"/></svg>@dro_flycorp</small><p lang="en">${esc(r.excerpt)}</p><small>${tr('Фрагмент записи','Post excerpt')} · ${r.id}</small>`,
      link:'https://t.me/dro_flycorp',label:tr('Канал Dro','Dro channel')
    }
  ];
  const job = jobs[i];
  $('job-art').dataset.scene = i;
  $('job-art').innerHTML = `<div class="proof">${job.art}</div>`;
  $('job-copy').innerHTML = `<span class="caption">0${i+1} / 04 · ${date()}</span><h3>${job.title}</h3><p>${job.text}</p>`;
  $('job-link').href = job.link;
  put('job-link',job.label+' ↗');
  put('job-next',i===3 ? tr('В начало ↺','Start over ↺') : tr('Дальше →','Next →'));
}
jobButtons.forEach(button => button.onclick = () => showStep(Number(button.dataset.step)));
$('job-next').onclick = () => showStep((jobIndex+1)%4);
