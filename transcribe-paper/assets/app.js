'use strict';

const $ = id => document.getElementById(id);
const clone = id => $(id).content.firstElementChild.cloneNode(true);
const normal = text => text.normalize('NFKC').toLowerCase().replace(/[-–\s]+/g, ' ').trim();
const plural = (n, word) => n + ' ' + word + (n === 1 ? '' : 's');
const tags = ['chapter', 'subtopic', 'concept', 'skill'];
const bank = new Map();
const pageSize = 12;
let page = 0, results = [], asText = false;
let cart = new Map(), cleared, busy = false;
const storageKey = 'worksheet:' + location.pathname;

function element(type, text, className = '') {
  const node = document.createElement(type);
  node.className = className;
  node.textContent = text;
  return node;
}

function indexBank() {
  const tagValues = new Map(tags.map(tag => [tag, new Set()]));
  for (const paper of BANK.papers) {
    $('paper').add(new Option(paper.title, paper.id));
    for (const q of paper.questions) {
      const source = paper.title + ' · Q' + q.n;
      const letters = [...new Set(q.parts.map(part => part.letter).filter(Boolean))];
      const text = q.parts.flatMap(part => part.pieces.map(piece => piece.transcript));
      const fields = [source, q.title, q.stem, ...Object.values(q.choices || {}), ...text];
      for (const tag of tags) {
        for (const value of q[tag + 's'] || []) {
          tagValues.get(tag).add(value);
          fields.push(value);
        }
      }
      const missing = !q.answer && (!letters.length || q.parts.some(p => p.letter && !p.answer));
      const warnings = [q, ...q.parts].some(part => part.warnings?.length);
      bank.set(q.id, {...q, paper: paper.id, source, letters, missing, warningsPresent: warnings,
                      searchable: normal(fields.join(' '))});
    }
  }
  for (const [tag, values] of tagValues) {
    for (const value of [...values].sort((a,b) => a.localeCompare(b, undefined, {numeric:true}))) {
      $(tag).add(new Option(value, value));
    }
  }
  $('inventory').textContent = plural(bank.size, 'question') + ' · ' + plural(BANK.papers.length, 'paper');
}

function restore() {
  try {
    const data = JSON.parse(localStorage.getItem(storageKey));
    if (!data) return;
    for (const [id, selected] of data.questions) {
      const q = bank.get(id);
      if (!q) continue;
      if (selected === null) cart.set(id, null);
      else if (Array.isArray(selected) && selected.length && selected.every(c => q.letters.includes(c))) {
        cart.set(id, new Set(selected));
      }
    }
    $('title').value = data.title || '';
  } catch {
    $('warning').textContent = 'Could not restore the previous worksheet.';
  }
}

function save() {
  $('status').textContent = '';
  try {
    const questions = Array.from(cart, ([id, selected]) => [id, selected && [...selected]]);
    localStorage.setItem(storageKey, JSON.stringify({title:$('title').value, questions}));
    $('warning').textContent = '';
  } catch {
    $('warning').textContent = 'This browser cannot save the worksheet. Download it before closing the tab.';
  }
}

function toggle(q, letter) {
  const current = cart.get(q.id);
  if (!letter) {
    if (current === null) cart.delete(q.id);
    else cart.set(q.id, null);
  } else {
    const selected = new Set(current === null ? q.letters : current);
    if (selected.has(letter)) selected.delete(letter);
    else selected.add(letter);
    if (!selected.size) cart.delete(q.id);
    else cart.set(q.id, selected.size === q.letters.length ? null : selected);
  }
  updateCart();
}

function chosenParts(q, selected) {
  if (!selected) return q.parts;
  return q.parts.filter(p => p.letter ? selected.has(p.letter)
    : !p.applies || p.applies.some(letter => selected.has(letter)));
}

function syncCard(card) {
  const current = cart.get(card.dataset.id);
  const whole = card.querySelector('.whole');
  whole.setAttribute('aria-pressed', current === null);
  whole.textContent = current === null ? '✓ Added' : current ? 'Add whole question' : '+ Add question';
  whole.title = current === null ? 'Remove question' : 'Add the whole question';
  for (const button of card.querySelectorAll('[data-part]')) {
    button.setAttribute('aria-pressed', current === null || !!current?.has(button.dataset.part));
  }
}

function cartEntry([id, selected], index) {
  const q = bank.get(id);
  const row = clone('entry');
  row.dataset.id = id;
  row.querySelector('.order').textContent = index + 1;
  const suffix = selected ? q.letters.filter(c => selected.has(c)).map(c => '('+c+')').join(' ') : '';
  row.querySelector('.view span').textContent = q.source + suffix;
  row.querySelector('.view strong').textContent = q.title;
  row.querySelector('.view').onclick = () => {
    if (!results.includes(q)) reset();
    page = Math.floor(results.indexOf(q) / pageSize);
    render();
    const card = $('results').children[results.indexOf(q) % pageSize];
    card.focus({preventScroll:true});
    card.scrollIntoView();
  };
  for (const [action, delta] of [['up', -1], ['down', 1]]) {
    const button = row.querySelector('.' + action);
    const target = index + delta;
    button.disabled = target < 0 || target >= cart.size;
    button.onclick = () => {
      const entries = [...cart];
      [entries[index], entries[target]] = [entries[target], entries[index]];
      cart = new Map(entries);
      updateCart();
      const moved = $('list').children[target];
      moved.scrollIntoView({block:'nearest'});
      (moved.querySelector('.'+action+':enabled') || moved.querySelector('.view')).focus({preventScroll:true});
    };
  }
  row.querySelector('.remove').onclick = () => {
    cart.delete(id);
    updateCart();
  };
  return row;
}

function downloads() {
  $('student').disabled = $('teacher').disabled = busy || cart.size === 0;
}

function updateCart(undo = null) {
  cleared = undo;
  $('undo').hidden = !cleared;
  $('start').hidden = !!cart.size;
  $('clear').hidden = !cart.size;
  $('total').textContent = $('count').textContent = cart.size;
  $('list').replaceChildren(...Array.from(cart, cartEntry));
  for (const card of $('results').children) syncCard(card);
  downloads();
  save();
}

function localImage(path) {
  if (!/^papers\/[\w./-]+\.(png|svg)$/.test(path) || path.includes('../')) {
    throw Error('Invalid image path');
  }
  return path;
}

function drawText(piece, preview, links) {
  const canvas = element('div', '', 'transcribed');
  const {width,height} = piece;
  canvas.style.aspectRatio = width + ' / ' + height;
  function place(node,x,y) {
    node.style.left = x*100/width + '%';
    node.style.top = y*100/height + '%';
    canvas.append(node);
  }
  for (const block of piece.blocks) {
    if (block.type === 'art') {
      const image = new Image();
      const link = element('a', 'SVG ' + links.childElementCount);
      image.alt = 'Diagram ' + links.childElementCount + ', page ' + piece.page;
      image.src = link.href = localImage(block.svg);
      link.download = block.svg.split('/').at(-1);
      links.append(link);
      image.style.width = block.width*100/width + '%';
      image.style.height = block.height*100/height + '%';
      place(image,block.x,block.y);
    } else {
      for (const [i,col] of block.cols.entries()) {
        const row = element('span','');
        row.style.fontSize = block.size*100/width + 'cqw';
        row.dataset.room = ((block.cols[i+1]?.x ?? width)-col.x)/width;
        for (const [text,marks] of col.runs) {
          const span = element(marks.includes('^') ? 'sup' : marks.includes('_') ? 'sub' : 'span', text);
          if (marks.includes('b')) span.style.fontWeight = 'bold';
          if (marks.includes('i')) span.style.fontStyle = 'italic';
          row.append(span);
        }
        place(row, col.x, block.y-block.size*.84);
      }
    }
  }
  preview.append(canvas);
}

function teacherNotes(q, details) {
  const summary = details.querySelector('summary');
  if (q.missing) summary.append(element('span','Missing answer','flag'));
  if (q.warningsPresent) summary.append(element('span','Check notes','flag'));
  for (const part of [q,...q.parts]) {
    const notes = [];
    if (part.answer) notes.push('Answer ' + part.answer);
    if (part.explanation) notes.push(part.explanation);
    for (const [key, text] of Object.entries(part.distractors || {})) notes.push(key + ' · ' + text);
    if (!notes.length && !part.warnings?.length && (!part.letter || q.answer)) continue;
    if (part.letter) details.append(element('strong','Part (' + part.letter + ')'));
    if (part.letter && !part.answer && !q.answer) notes.unshift('No answer recorded.');
    for (const note of notes) details.append(element('p',note));
    for (const note of part.warnings || []) {
      if (part === q || !q.warnings?.includes(note)) details.append(element('p',note,'caution'));
    }
  }
  if (q.missing && !q.letters.length) details.append(element('p','No answer recorded.'));
}

function questionCard(q) {
  const card = clone('card');
  card.dataset.id = q.id;
  card.querySelector('.source').textContent = q.source;
  card.querySelector('h2').textContent = q.title;
  card.querySelector('.whole').onclick = () => toggle(q);
  const group = card.querySelector('.parts');
  group.hidden = !q.letters.length;
  for (const letter of q.letters) {
    const button = element('button', '(' + letter + ')');
    button.dataset.part = letter;
    button.onclick = () => toggle(q,letter);
    group.lastElementChild.before(button);
  }
  syncCard(card);
  for (const tag of tags) {
    for (const value of q[tag + 's'] || []) {
      const button = element('button',value,tag);
      button.title = 'Filter by ' + tag;
      button.onclick = () => {
        $(tag).value = value;
        filter();
        $('browse').scrollIntoView();
      };
      card.querySelector('.tags').append(button);
    }
  }
  const preview = card.querySelector('.preview');
  const links = card.querySelector('.resources');
  for (const part of q.parts) {
    for (const piece of part.pieces) {
      if (asText && piece.blocks.length) drawText(piece,preview,links);
      else {
        const image = new Image();
        image.src = localImage(piece.png);
        image.loading = 'lazy';
        image.alt = piece.transcript || q.source + ', page ' + piece.page;
        image.width = Math.round(piece.width * 10);
        image.height = Math.round(piece.height * 10);
        preview.append(image);
      }
    }
  }
  const zoom = card.querySelector('.zoom');
  zoom.onclick = () => {
    const large = preview.classList.toggle('large');
    zoom.setAttribute('aria-pressed',large);
    zoom.textContent = large ? 'Fit to width' : 'Enlarge';
  };
  teacherNotes(q,card.querySelector('.solution'));
  return card;
}

function render() {
  const start = page * pageSize;
  $('found').textContent = plural(results.length,'question');
  $('empty').hidden = results.length > 0;
  $('original').setAttribute('aria-pressed', !asText);
  $('transcript').setAttribute('aria-pressed', asText);
  $('pages').hidden = results.length <= pageSize;
  $('page').textContent = (page+1) + ' / ' + Math.ceil(results.length/pageSize);
  $('prev').disabled = page === 0;
  $('next').disabled = start + pageSize >= results.length;
  $('results').replaceChildren(...results.slice(start,start+pageSize).map(questionCard));
  if (asText) {
    const fits = Array.from(document.querySelectorAll('[data-room]'), row =>
      [row, row.dataset.room * row.parentElement.clientWidth / row.getBoundingClientRect().width]);
    for (const [row, factor] of fits) {
      if (factor > 0 && factor < 1) row.style.transform = 'scaleX('+factor+')';
    }
  }
}

function filter() {
  const words = normal($('search').value).split(' ');
  const paper = $('paper').value, review = $('review').value;
  const filters = tags.filter(tag => $(tag).value).map(tag => [tag+'s', $(tag).value]);
  results = [...bank.values()].filter(q =>
    (!paper || paper === q.paper) &&
    (review !== 'missing' || q.missing) && (review !== 'warnings' || q.warningsPresent) &&
    filters.every(([name,value]) => q[name]?.includes(value)) &&
    words.every(word => q.searchable.includes(word)));
  page = 0;
  render();
}

function reset() {
  for (const control of $('filters').querySelectorAll('input,select')) control.value = '';
  filter();
}

// file:// browsers can load local scripts even when they block fetch().
window.wordParts = new Map();
async function wordArchive(paper) {
  if (!wordParts.has(paper)) {
    await new Promise((resolve, reject) => {
      const script = document.createElement('script');
      script.src = 'papers/' + encodeURIComponent(paper) + '/word.js';
      script.onload = resolve;
      script.onerror = reject;
      document.head.append(script);
    });
  }
  return JSZip.loadAsync(wordParts.get(paper), {base64:true});
}

async function download(copy) {
  busy = true;
  downloads();
  $('status').textContent = 'Preparing Word document…';
  try {
    const title = $('title').value.trim() || 'Worksheet';
    const safe = title.replace(/[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]/g,'')
      .replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;');
    const body = ['<w:p><w:pPr><w:keepNext/><w:spacing w:after="240"/></w:pPr>' +
      '<w:r><w:rPr><w:b/><w:sz w:val="32"/></w:rPr><w:t>'+safe+'</w:t></w:r></w:p>'];
    const archives = new Map();
    let n = 0;
    for (const [id,selected] of [...cart]) {
      const q = bank.get(id), parts = chosenParts(q,selected);
      if (!archives.has(q.paper)) archives.set(q.paper, await wordArchive(q.paper));
      n++;
      for (const [i,piece] of parts.flatMap(p => p.pieces).entries()) {
        const numeral = i ? '' : '<w:r><w:rPr><w:b/><w:sz w:val="21"/></w:rPr><w:t>'+n+'</w:t></w:r>';
        const gap = i ? 120 : n > 1 ? 320 : 0;
        const xml = await archives.get(q.paper).file(piece.fragment).async('string');
        body.push(xml.replace('__NEWPAGE__', '')
                           .replace('w:before="0"', 'w:before="'+gap+'"')
                           .replace('__NUMERAL__', numeral));
      }
      if (copy === 'teacher') body.push(q.teacher, ...parts.map(p => p.teacher));
    }
    const doc = await JSZip.loadAsync(BANK.template,{base64:true});
    const path = 'word/document.xml';
    const xml = await doc.file(path).async('string');
    if (!xml.includes('__CONTENT__')) throw Error('Invalid Word template');
    doc.file(path,xml.replace('__CONTENT__', () => body.join('')));
    const blob = await doc.generateAsync({type:'blob',compression:'DEFLATE',
      mimeType:'application/vnd.openxmlformats-officedocument.wordprocessingml.document'});
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = title.replace(/[\\/:*?"<>|\x00-\x1f]/g,'_') + ' - ' + copy + '.docx';
    document.body.append(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href),60000);
    $('status').textContent = 'Prepared ' + copy + ' copy with ' + plural(n,'question') + '.';
  } catch (error) {
    $('status').textContent = 'Could not create the Word file. Check that the bank folder is complete.';
    console.error(error);
  } finally {
    busy = false;
    downloads();
  }
}

$('filters').oninput = filter;
$('reset').onclick = reset;
$('title').oninput = save;
$('clear').onclick = () => {
  const previous = cart;
  cart = new Map();
  updateCart(previous);
};
$('restore').onclick = () => { cart = cleared; updateCart(); };
$('original').onclick = () => { asText = false; render(); };
$('transcript').onclick = () => { asText = true; render(); };
for (const [id,delta] of [['prev',-1],['next',1]]) {
  $(id).onclick = () => { page += delta; render(); $('browse').scrollIntoView(); };
}
for (const copy of ['student','teacher']) $(copy).onclick = () => download(copy);

if (window.BANK) {
  indexBank();
  restore();
  filter();
  updateCart();
} else {
  $('warning').textContent = 'Cannot load bank.js. Open index.html in the complete bank folder.';
}
