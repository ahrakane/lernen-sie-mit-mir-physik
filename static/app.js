(function(){
  const root = document.documentElement;
  const savedTheme = localStorage.getItem('lernen-theme');
  if(savedTheme){ root.setAttribute('data-theme', savedTheme); }

  document.addEventListener('click', async (event)=>{
    const menuBtn = event.target.closest('[data-menu-toggle]');
    if(menuBtn){ document.querySelector('.sidebar')?.classList.toggle('open'); }

    const themeBtn = event.target.closest('[data-theme-toggle]');
    if(themeBtn){
      const next = root.getAttribute('data-theme') === 'dark' ? 'light' : 'dark';
      root.setAttribute('data-theme', next);
      localStorage.setItem('lernen-theme', next);
    }

    const copyBtn = event.target.closest('[data-copy]');
    if(copyBtn){
      const text = copyBtn.getAttribute('data-copy') || '';
      try{ await navigator.clipboard.writeText(text); copyBtn.textContent = 'تم النسخ'; setTimeout(()=>copyBtn.textContent='نسخ الرابط', 1400); }
      catch(e){ alert(text); }
    }

    const saveSelection = event.target.closest('[data-save-selection]');
    if(saveSelection){
      const selected = String(window.getSelection ? window.getSelection() : '').trim();
      if(!selected){ alert('حدد كلمة أو جملة أولا.'); return; }
      const source = saveSelection.getAttribute('data-source') || document.title;
      const res = await fetch('/api/terms', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({term:selected, source})});
      if(res.ok){ alert('تم حفظ التحديد في مصطلحاتي.'); }
      else{ alert('تعذر الحفظ.'); }
    }
  });

  if('serviceWorker' in navigator){
    window.addEventListener('load', ()=> navigator.serviceWorker.register('/sw.js').catch(()=>{}));
  }

  // Render MCQ options stored as JSON in data attributes.
  document.querySelectorAll('.options[data-options-json]').forEach(container=>{
    let opts=[];
    try{ opts = JSON.parse(container.dataset.optionsJson || '[]'); }catch(e){ opts=[]; }
    const qid = container.dataset.question;
    if(!opts.length){ return; }
    container.innerHTML = opts.map(opt=>{
      const label = String(opt.label || '').replace(/[<>&"]/g, '');
      const text = String(opt.text || '').replace(/</g,'&lt;').replace(/>/g,'&gt;');
      return `<label><input type="radio" name="q_${qid}" value="${label}" required><b>${label})</b> <span>${text}</span></label>`;
    }).join('');
  });

  // Exam countdown.
  document.querySelectorAll('[data-exam-duration]').forEach(form=>{
    const minutes = parseInt(form.dataset.examDuration || '0',10);
    const timer = document.getElementById('examTimer');
    if(!minutes || !timer){ return; }
    const end = Date.now() + minutes * 60 * 1000;
    const tick = ()=>{
      const left = Math.max(0, end - Date.now());
      const mm = Math.floor(left/60000);
      const ss = Math.floor((left%60000)/1000);
      timer.textContent = String(mm).padStart(2,'0') + ':' + String(ss).padStart(2,'0');
      if(left <= 0){ alert('انتهى وقت الامتحان. سيتم إرسال الإجابة.'); form.submit(); }
      else{ requestAnimationFrame(()=>setTimeout(tick, 250)); }
    };
    tick();
  });

  // Whiteboard.
  const canvas = document.getElementById('whiteboardCanvas');
  if(canvas){
    const ctx = canvas.getContext('2d');
    let drawing = false;
    let erasing = false;
    let last = null;
    const colorInput = document.getElementById('boardColor');
    const sizeInput = document.getElementById('boardSize');
    const setWhite = ()=>{ ctx.save(); ctx.fillStyle = '#ffffff'; ctx.fillRect(0,0,canvas.width,canvas.height); ctx.restore(); };
    setWhite();
    const pos = (e)=>{
      const rect = canvas.getBoundingClientRect();
      return {x:(e.clientX-rect.left)*(canvas.width/rect.width), y:(e.clientY-rect.top)*(canvas.height/rect.height)};
    };
    const start = (e)=>{ drawing=true; last=pos(e); canvas.setPointerCapture?.(e.pointerId); };
    const move = (e)=>{
      if(!drawing){ return; }
      const p=pos(e);
      ctx.lineCap='round'; ctx.lineJoin='round'; ctx.lineWidth=parseInt(sizeInput?.value||'5',10);
      ctx.strokeStyle = erasing ? '#ffffff' : (colorInput?.value || '#111827');
      ctx.beginPath(); ctx.moveTo(last.x,last.y); ctx.lineTo(p.x,p.y); ctx.stroke(); last=p;
    };
    const end = ()=>{ drawing=false; last=null; };
    canvas.addEventListener('pointerdown', start); canvas.addEventListener('pointermove', move); canvas.addEventListener('pointerup', end); canvas.addEventListener('pointerleave', end);
    document.getElementById('eraserBtn')?.addEventListener('click', ()=>{ erasing=!erasing; document.getElementById('eraserBtn').textContent = erasing ? 'قلم' : 'ممحاة'; });
    document.getElementById('clearBoard')?.addEventListener('click', ()=>{ if(confirm('مسح السبورة؟')) setWhite(); });
    document.getElementById('saveBoard')?.addEventListener('click', async ()=>{
      const payload = {
        image: canvas.toDataURL('image/png'),
        title: document.getElementById('boardTitle')?.value || 'سبورة درس',
        level_id: document.getElementById('boardLevel')?.value || '',
        group_id: document.getElementById('boardGroup')?.value || ''
      };
      const res = await fetch('/whiteboard/save', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(payload)});
      const data = await res.json().catch(()=>({ok:false}));
      if(data.ok){ alert('تم حفظ السبورة في المكتبة.'); window.location.href = data.url || '/library'; }
      else{ alert('تعذر حفظ السبورة.'); }
    });
  }
})();
