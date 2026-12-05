import {h,api,btn,dialog,form,toast,panel,empty,actionBar,safeLink} from './ui.js';
const app=document.querySelector('#app'), pages=['Overview','Inbox','Tasks','Calendar','Announcements','Campus events','Quick links','Notifications','Insights','Connections','Settings'];
let user,page,main,revision=0,authMode='Sign in',filters={},view='List',calendarMode='Agenda',anchor=new Date(),data={},search='';
let found={},searchTicket=0,searchTimer;
const kinds={Inbox:'messages',Tasks:'tasks',Calendar:'calendar','Quick links':'links'};
const date=(v)=>v?new Intl.DateTimeFormat(undefined,{dateStyle:'medium',timeStyle:'short',timeZone:user.timezone}).format(new Date(v)):'';
const dayDate=(v)=>v?new Intl.DateTimeFormat(undefined,{dateStyle:'medium',timeZone:user.timezone}).format(new Date(v+'T12:00:00Z')):'';
const currentDay=(v)=>new Intl.DateTimeFormat('sv-SE',{timeZone:user.timezone}).format(new Date(v));
const fields={
 tasks:[['title','Task title','text!'],['notes','Notes','area'],['category','Category'],['priority','Priority','select',['normal','high','low']],['status','Status','select',['todo','in progress','completed','cancelled']],['due','Due','datetime-local'],['reminder','Remind me','datetime-local'],['recurrence','Recurrence','select',['none','daily','weekly','monthly']]],
 calendar:[['title','Event title','text!'],['starts','Starts','datetime-local!'],['ends','Ends','datetime-local!'],['category','Category'],['notes','Notes','area'],['reminder','Remind me','datetime-local'],['recurrence','Recurrence','select',['none','daily','weekly','monthly']]],
 messages:[['source','Source','select',['Manual','WhatsApp']],['title','Subject','text!'],['sender','Sender'],['body','Original message','area!'],['category','Category'],['url','Original HTTPS link','url']],
 links:[['title','Link name','text!'],['url','HTTPS URL','url!'],['category','Category'],['pinned','Pin to top','checkbox'],['position','Sort position','number']],
 publications:[['title','Title','text!'],['body','Details','area!'],['category','Category'],['audience','Audience','select',['all','student','faculty','club','admin']],['department','Department (blank for all)'],['course','Course (blank for all)'],['starts','Starts','datetime-local'],['expires','Visible until','datetime-local'],['registration_deadline','Registration closes','datetime-local'],['review','Publication status','select',['published','submitted','draft']],['location','Location'],['url','Registration or information link','url'],['pinned','Pin','checkbox']]
};
const promotionFields=[['title','Event title','text!'],['details','What should students know?','area!'],['starts','Event date and time','datetime-local!'],['location','Location'],['url','Event information link (optional)','url']];
const names={tasks:'task',calendar:'calendar event',messages:'message',links:'quick link',publications:'publication'};
function theme(){document.documentElement.dataset.theme=user?.theme==='auto'?(matchMedia('(prefers-color-scheme:dark)').matches?'dark':'light'):user?.theme||'light'}
function navigate(p){location.hash=encodeURIComponent(p)}
function auth(){
  const token=location.hash.match(/^#(verify|reset)=([\w-]+)$/),mode=token?(token[1]==='verify'?'Verify email':'Reset password'):authMode;
  const authFields=mode==='Verify email'?[]:mode==='Reset password'?[['password','New password (12 characters minimum)','password!']]:[['email','Email','email!']];
  if(mode==='Create account')authFields.unshift(['name','Full name','text!']);
  if(['Sign in','Create account'].includes(mode))authFields.push(['password',mode==='Sign in'?'StudentOS password':'StudentOS password (12 characters minimum)','password!']);
  if(mode==='Create account')authFields.push(['invite','Email-specific invitation code (optional)'],['join_code','Shared STUDENTOS join code (optional)']);
  const note=h('p',{role:'status',class:'muted'});
  const f=form(authFields,{},mode,async body=>{
    const paths={'Sign in':'login','Create account':'register','Forgot password':'email/reset','Resend verification':'email/verify','Verify email':'verify','Reset password':'reset'};
    if(token)body.token=token[2];
    const result=await api('auth/'+paths[mode],'POST',body);
    if(mode==='Sign in'){user=await api('auth/me');history.replaceState(null,'','/');await render();return}
    if(token)history.replaceState(null,'','/');
    authMode='Sign in';auth();document.querySelector('#authnote').textContent=result.message;
  });
  note.id='authnote';
  const choices=['Sign in','Create account','Forgot password','Resend verification'].filter(s=>s!==mode).map(s=>btn(s,()=>{history.replaceState(null,'','/');authMode=s;auth()}));
  app.replaceChildren(h('main',{class:'panel auth',id:'content'},h('div',{class:'brand'},'StudentOS'),h('h1',{},mode),h('div',{class:'tabs'},...choices),note,f));
  if(mode==='Create account')api('auth/setup').then(setup=>{
    const notes=[];
    if(setup.institution_domain)notes.push(`Verified @${setup.institution_domain} accounts join ${setup.institution_name} automatically as students.`);
    if(setup.shareable_join_enabled)notes.push('Other email addresses can join with the shared code.');
    if(notes.length)notes.push('After creating and verifying your StudentOS account, connect Gmail from Connections.');
    note.textContent=notes.join(' ');
  }).catch(()=>{});
}
async function all(kind){
  let result=[];
  for(let offset=0;;offset+=250){const part=await api('items/'+kind+'?limit=250&offset='+offset);result.push(...part);if(part.length<250)return result}
}
function shell(){
  const rail=h('aside',{class:'rail'},h('div',{class:'brand'},'StudentOS'),h('nav',{'aria-label':'Workspace'},...pages.map(p=>h('a',{href:'#'+encodeURIComponent(p),'aria-current':p===page?'page':null},p))));
  const query=h('input',{type:'search',placeholder:'Search workspace','aria-label':'Search workspace',value:search});
  query.oninput=()=>{search=query.value;const ticket=++searchTicket;clearTimeout(searchTimer);
    if(!search.trim()){paint();return}
    main.replaceChildren(empty('Searching…'));searchTimer=setTimeout(async()=>{try{
      const rows=await api('search?q='+encodeURIComponent(search.trim()));
      if(ticket===searchTicket){found=rows;paint()}
    }catch(e){if(ticket===searchTicket)main.replaceChildren(empty(e.message))}},180);
  };
  main=h('main',{id:'content',tabindex:'-1'});
  app.replaceChildren(h('div',{class:'shell'},rail,h('div',{class:'main'},h('header',{class:'bar'},btn('Menu',()=>rail.classList.toggle('open')),query,h('a',{href:'#Settings'},user.name)),main)));
  document.querySelector('.bar button').classList.add('menu');
}
async function render(){
  const ticket=++revision;
  if(!user){auth();return}
  const route=decodeURIComponent(location.hash.slice(1));page=pages.includes(route)?route:'Overview';
  theme();shell();main.append(empty('Loading workspace…'));
  try{
    const routes={
      Overview:{tasks:'items/tasks?limit=20',messages:'items/messages?limit=50',overview:'overview'},
      Inbox:{messages:'items/messages'},Tasks:{tasks:'items/tasks',calendar:'items/calendar',messages:'items/messages'},
      Calendar:{calendar:'items/calendar',tasks:'items/tasks'},
      Announcements:{publications:'publications',promotion:'promotions/payment'},'Campus events':{publications:'publications'},
      'Quick links':{links:'items/links',campusLinks:'campus-links'},Notifications:{notifications:'notifications'},
      Insights:{overview:'overview',insights:'insights'},Connections:{integrations:'integrations'},Settings:{prefs:'preferences'}
    };
    const loaded=await Promise.all(Object.entries(routes[page]).map(async ([k,path])=>{
      const value=path.startsWith('items/')&&!path.includes('?')?await all(k):await api(path);return [k,value];
    }));
    if(ticket!==revision)return;
    data=Object.fromEntries(loaded);
    if(search.trim())found=await api('search?q='+encodeURIComponent(search.trim()));
    if(ticket===revision)paint();
  }catch(err){if(ticket===revision)main.replaceChildren(empty(err.message),btn('Retry',render),btn('Sign in',()=>{user=null;auth()}))}
}
function edit(kind,record={},extra={}){
  const title=(record.id?'Edit ':'New ')+names[kind];
  const defaults={category:'Personal',...record};
  let formFields=fields[kind];
  if(kind==='publications'&&user.role==='club')formFields=formFields.map(f=>f[0]==='review'?['review','Publication status','select',['submitted','draft']]:f);
  if(kind==='publications'&&extra.kind==='event')formFields=formFields.map(f=>f[0]==='starts'?[f[0],f[1],'datetime-local!']:f);
  dialog(title,form(formFields,defaults,'Save',async body=>{
    for(const key of ['source_id','parent_id','kind','publication_id'])if(record[key]!=null)body[key]=record[key];
    await api(kind+(record.id?'/'+record.id:''),record.id?'PUT':'POST',{...body,...extra});
    document.querySelector('dialog').close();await render();toast('Saved.');
  }));
}
function promotionPayment(){
  const payment=data.promotion;
  if(!payment?.configured)return h('div',{class:'promotion-pay'},h('div',{class:'qr-placeholder','aria-label':'UPI QR placeholder'},h('strong',{},'QR'),h('span',{},'To be added')),h('p',{class:'muted'},'The institution’s UPI QR will be added here once its UPI ID is set.'));
  return h('div',{class:'promotion-pay'},h('img',{src:'/api/promotions/qr.svg',alt:'UPI QR code for event promotion',width:220,height:220}),h('div',{},h('strong',{},'UPI payment QR'),h('p',{},[payment.payee,payment.upi_id].filter(Boolean).join(' · ')),h('p',{class:'muted'},'Apply first. Pay only after an administrator confirms the price by email, then enter that agreed amount in your UPI app.'),h('p',{class:'muted'},'StudentOS does not process or verify payments.')));
}
function promoteEvent(){
  const submit=form(promotionFields,{},'Email application',async body=>{
    const result=await api('promotions/requests','POST',body);
    document.querySelector('dialog').close();toast(result.message);
  });
  dialog('Apply to promote an event',h('div',{},h('p',{class:'muted spaced'},'Your application is emailed to the institution administrators. They will contact you by email to agree on the price. After the price is confirmed, pay the agreed amount using the UPI QR on Announcements.'),submit));
}
function remove(kind,r){
  dialog('Delete '+names[kind]+'?',h('div',{},h('p',{},r.title),actionBar(btn('Cancel',()=>document.querySelector('dialog').close()),btn('Delete',async()=>{
    await api('items/'+kind+'/'+r.id,'DELETE');document.querySelector('dialog').close();await render();
  }))));
}
const card=(title,meta,body,actions)=>h('article',{class:'card'},h('h3',{},title),meta?h('div',{class:'meta'},meta):null,body?h('p',{class:'bodytext'},body):null,actions);
function tabRow(options,active,select){
  return h('div',{class:'tabs'},...options.map(t=>h('button',{type:'button','aria-pressed':String(t===active),onclick:()=>{select(t);paint()}},t)));
}
async function flags(r,values){await api('messages/'+r.id,'PATCH',values);await render()}
function message(r){
  const mailLink=safeLink(r.source==='Gmail'?'Open in Gmail':'Open original email',r.url);
  const nextStep=r.action_required||r.suggested_deadline;
  const meta=[r.source,r.sender,r.suggested_category||r.category,r.unread?'Unread':'Read',r.message_type==='task'?'Task candidate':r.message_type==='newsletter'?'Newsletter':r.message_type==='event'?'Event information':'Information',r.task_confidence&&r.action_required?'Task match: '+r.task_confidence+' confidence':'',r.suggested_deadline?'Possible deadline: '+dayDate(r.suggested_deadline):''].filter(Boolean).join(' · ');
  const makeTask=(suggestion={})=>{
    const deadline=r.suggested_deadline||suggestion.date_suggestion||'';
    const due=deadline?new Date(deadline+'T23:59:00').toISOString():'';
    edit('tasks',{title:suggestion.task_title||r.suggested_task_title||r.title,notes:(suggestion.task_summary||r.suggested_task_summary||r.body).slice(0,16000),category:r.suggested_category||suggestion.category||r.category||'Personal',due},{source_id:r.id});
  };
  const cardBody=r.action_required&&r.suggested_task_title?'Suggested task: '+r.suggested_task_title:r.body.slice(0,180);
  return card(r.title,meta,cardBody,actionBar(mailLink,nextStep?btn('Review task',()=>makeTask()):null,btn('Open message',async()=>{
    if(r.unread)await flags(r,{unread:false});
    const suggestion=await api('messages/'+r.id+'/suggestion');
    dialog(r.title,h('div',{},h('p',{class:'meta'},r.source+' · '+r.sender),h('p',{class:'bodytext'},r.body),suggestion.classification?h('p',{class:'meta'},[suggestion.classification.primary_category,suggestion.classification.priority+' priority',suggestion.classification.corrected?'Edited by you':suggestion.classification.confidence].join(' · ')):null,safeLink(r.source==='Gmail'?'Open in Gmail':'Open original email',r.url),
      suggestion.message_type==='task'?h('section',{class:'suggestion'},h('strong',{},'Suggested task'),suggestion.task_title?h('p',{},suggestion.task_title):null,suggestion.task_summary&&suggestion.task_summary!==suggestion.task_title?h('p',{class:'muted'},suggestion.task_summary):null,h('p',{class:'meta'},'Match confidence: '+suggestion.task_confidence)):h('p',{class:'muted'},suggestion.message_type==='newsletter'?'This looks like a newsletter or digest.':'No clear action was found in this message.'),
      suggestion.date_suggestion?h('p',{},'Possible deadline: '+dayDate(suggestion.date_suggestion)+' · '+suggestion.basis):null,
      suggestion.action_required?h('p',{class:'muted'},'Check the original email before saving; this suggestion is based on its text.'):null,
      actionBar(suggestion.action_required?btn('Review suggested task',()=>makeTask(suggestion)):null,
      btn('Ask AI',()=>dialog('Review with AI',h('div',{},h('p',{},'Send this message to the configured AI provider for a suggested category and summary?'),btn('Send for review',async()=>{
        const v=await api('messages/'+r.id+'/assist','POST');dialog('Classification suggestion',v.advice?h('div',{},h('h3',{},v.advice.category),h('p',{},v.advice.summary),h('blockquote',{},v.advice.evidence),btn('Apply category',async()=>{await flags(r,{category:v.advice.category});document.querySelector('dialog').close()})):empty(v.message));
      })))),btn('Change category',()=>dialog('Message category',form([['category','Category','text!']],r,'Save',async body=>{await flags(r,body);document.querySelector('dialog').close()}))))));
  }),...['unread','starred','pinned','saved','archived'].map((k,i)=>btn((r[k]?['Mark read','Unstar','Unpin','Unsave','Unarchive']:['Mark unread','Star','Pin','Save','Archive'])[i],()=>flags(r,{[k]:!r[k]})))));
}
async function toggleTask(r){
  const values=Object.fromEntries(fields.tasks.map(([key])=>[key,r[key]]));
  await api('tasks/'+r.id,'PUT',{...values,status:r.status==='completed'?'todo':'completed',source_id:r.source_id,parent_id:r.parent_id});await render();
}
function task(r){
  return card(r.title,[r.due&&new Date(r.due)<new Date()&&!['completed','cancelled'].includes(r.status)?'Overdue':'',r.parent_id?'Subtask':'',r.status,r.priority,r.category,date(r.due)].filter(Boolean).join(' · '),r.notes,actionBar(btn(r.status==='completed'?'Reopen':'Complete',()=>toggleTask(r)),btn('Edit',()=>edit('tasks',r)),!r.parent_id?btn('Add subtask',()=>edit('tasks',{},{parent_id:r.id})):null,btn('Delete',()=>remove('tasks',r))));
}
function suggestedTask(r){
  const deadline=r.suggested_deadline||'',due=deadline?new Date(deadline+'T23:59:00').toISOString():'';
  const title=r.suggested_task_title||r.title,notes=(r.suggested_task_summary||r.body||'').slice(0,16000);
  return card(title,[r.source+' email',r.suggested_category||r.category,deadline?'Possible deadline: '+dayDate(deadline):'Deadline not found'].filter(Boolean).join(' · '),notes,actionBar(safeLink('Open original email',r.url),btn('Review and add task',()=>edit('tasks',{title,notes,category:r.suggested_category||r.category||'Personal',due},{source_id:r.id}))));
}
function emailTaskSuggestions(){
  const rows=(data.messages||[]).filter(m=>m.source==='Gmail'&&!m.archived&&(m.message_type==='task'||m.action_required||m.suggested_deadline))
    .sort((a,b)=>(a.suggested_deadline||'9999').localeCompare(b.suggested_deadline||'9999')||b.created-a.created);
  return panel('Suggested from email',h('p',{class:'muted'},'Review the original email before adding a suggestion to your task list.'),...list(rows.slice(0,12),suggestedTask,'No email tasks or explicit deadlines found. Sync Gmail to check for new messages.'));
}
function eventCard(r){
  if(r.origin==='task')return task(r);
  return card(r.title,[date(r.starts),date(r.ends),r.category,r.recurrence!=='none'?r.recurrence:''].filter(Boolean).join(' · '),r.notes,actionBar(btn('Edit',()=>edit('calendar',r)),btn('Delete',()=>remove('calendar',r))));
}
function publication(r){
  const mine=user.role==='admin'||user.id===r.owner;
  const interact=async (key)=>{await api('publications/'+r.id+'/interaction','PUT',{saved:!!r.saved,acknowledged:!!r.acknowledged,[key]:!r[key]});await render()};
  return card(r.title,[r.club||'Official campus publication',r.review==='published'?'Published':r.review,r.author,r.category,r.location,date(r.starts)].filter(Boolean).join(' · '),r.body,actionBar(r.registration_deadline&&new Date(r.registration_deadline)<new Date()?empty('Registration closed'):safeLink('Open registration or details',r.url),btn(r.saved?'Unsave':'Save',()=>interact('saved')),btn(r.acknowledged?'Mark unread':'Acknowledge',()=>interact('acknowledged')),r.kind==='event'?btn('Copy to calendar',()=>edit('calendar',{title:r.title,starts:r.starts,notes:r.body,category:r.category},{publication_id:r.id})):null,btn('Documents',async()=>{
    const files=await api('publications/'+r.id+'/attachments');
    const wrap=h('div',{},...files.map(f=>h('p',{},h('a',{href:'/api/publications/'+r.id+'/attachments/'+f.id},f.filename))));
    if(!files.length)wrap.append(empty('No documents attached.'));
    if(mine){const file=h('input',{type:'file',accept:'application/pdf','aria-label':'PDF document'});
      wrap.append(file,btn('Upload PDF',async()=>{const selected=file.files[0];if(!selected)throw Error('Choose a PDF first.');
        const result=await fetch('/api/publications/'+r.id+'/attachments',{method:'POST',headers:{'x-filename':selected.name.replace(/[^A-Za-z0-9_. -]/g,'_')},body:selected});
        if(!result.ok)throw Error((await result.json()).detail);document.querySelector('dialog').close();toast('Document attached.');}));}
    dialog('Publication documents',wrap);
  }),mine?btn('Edit',()=>edit('publications',r,{kind:r.kind})):null,mine?btn('Delete publication',()=>dialog('Delete publication?',btn('Confirm deletion',async()=>{await api('publications/'+r.id,'DELETE');document.querySelector('dialog').close();await render()}))):null));
}
function linkCard(r){return card(r.title,r.category,null,actionBar(safeLink('Open link',r.url),btn('Edit',()=>edit('links',r)),btn('Delete',()=>remove('links',r))))}
function list(rows,mapper,msg){return rows.length?rows.map(mapper):[empty(msg)]}
function stats(){
  return h('div',{class:'stats'},...Object.entries({open:'Open tasks',completed:'Completed tasks',overdue:'Overdue tasks',unread:'Unread messages'}).map(([k,v])=>h('section',{class:'stat'},h('span',{},v),h('strong',{},data.overview[k]))));
}
function settings(){
  const photo=h('input',{type:'file',accept:'image/png,image/jpeg','aria-label':'Profile picture'});
  const picture=h('div',{},h('img',{src:'/api/auth/avatar',alt:'',width:52,height:52}),photo,btn('Save picture',async()=>{
    if(!photo.files[0])throw Error('Choose a picture first.');const r=await fetch('/api/auth/avatar',{method:'PUT',body:photo.files[0]});
    if(!r.ok)throw Error((await r.json()).detail);await render();toast('Picture saved.');
  }));
  const profile=form([['name','Full name','text!'],['timezone','Display time zone','text!'],['theme','Appearance','select',['auto','light','dark']]],user,'Save profile',async v=>{await api('auth/me','PATCH',v);user=await api('auth/me');await render();toast('Profile saved.')});
  const prefs=form([['reminders','Workspace reminders','checkbox'],['email_enabled','Also email me reminders','checkbox'],['quiet_start','Quiet hours start (0–23)','number'],['quiet_end','Quiet hours end (same hour disables)','number']],data.prefs,'Save preferences',async v=>{await api('preferences','PUT',v);toast('Preferences saved.')});
  const joinInstitution=user.domain_join_available?btn('Join '+user.domain_institution_name,async()=>{await api('auth/join-institution','POST',{});user=await api('auth/me');await render();toast('Joined '+user.institution+'.')}):user.shareable_join_available?btn('Join '+user.domain_institution_name+' with code',()=>dialog('Join '+user.domain_institution_name,form([['join_code','Shared STUDENTOS join code','text!']],{},'Join',async v=>{await api('auth/join-institution','POST',v);user=await api('auth/me');document.querySelector('dialog').close();await render();toast('Joined '+user.institution+'.')}))):user.personal?btn('Join institution with invitation',()=>dialog('Accept institution invitation',form([['invite','Invitation code','text!']],{},'Join',async v=>{await api('admin/accept-invite','POST',v);user=await api('auth/me');document.querySelector('dialog').close();await render()}))):null;
  return h('div',{class:'grid'},panel('Profile',picture,joinInstitution,h('p',{class:'meta'},user.email+' · '+user.role+' · '+user.institution),profile,actionBar(btn('Sign out',async()=>{await api('auth/logout','POST');user=null;data={};search='';location.hash='';auth()}))),panel('Notifications',prefs),panel('Your data',
    btn('Export workspace data',async()=>{const json=await api('privacy/export');const url=URL.createObjectURL(new Blob([JSON.stringify(json,null,2)],{type:'application/json'}));const a=h('a',{href:url,download:'studentos-data.json'});a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)}),
    btn('Delete account',()=>dialog('Permanently delete your account and publications?',form([['password','Confirm password','password!']],{},'Permanently delete',async body=>{
      await api('privacy/delete','POST',body);document.querySelector('dialog').close();user=null;data={};search='';location.hash='';auth();
    })))));
}
function calendar(){
  const rows=[...data.calendar,...data.tasks.filter(t=>t.due).map(t=>({...t,starts:t.due,origin:'task'}))].sort((a,b)=>a.starts.localeCompare(b.starts));
  const modes=tabRow(['Agenda','Month','Week','Day'],calendarMode,v=>calendarMode=v);
  if(calendarMode==='Agenda')return h('section',{},modes,...list(rows,eventCard,'No scheduled events or task deadlines.'));
  const start=new Date(anchor.getFullYear(),anchor.getMonth(),calendarMode==='Month'?1:anchor.getDate(),12);
  if(calendarMode==='Week')start.setDate(start.getDate()-(start.getDay()+6)%7);
  const days=calendarMode==='Month'?new Date(start.getFullYear(),start.getMonth()+1,0).getDate():calendarMode==='Week'?7:1;
  const change=n=>{if(calendarMode==='Month'){anchor.setDate(1);anchor.setMonth(anchor.getMonth()+n)}else anchor.setDate(anchor.getDate()+n*days);paint()};
  const grid=h('div',{class:calendarMode==='Day'?'':'month'});
  if(calendarMode!=='Day')for(const day of ['Mon','Tue','Wed','Thu','Fri','Sat','Sun'])grid.append(h('div',{class:'calendarhead'},day));
  if(calendarMode==='Month')for(let i=0;i<(start.getDay()+6)%7;i++)grid.append(h('span'));
  for(let i=0;i<days;i++){
    const d=new Date(start);d.setDate(d.getDate()+i);
    const key=[d.getFullYear(),String(d.getMonth()+1).padStart(2,'0'),String(d.getDate()).padStart(2,'0')].join('-');
    const hits=rows.filter(r=>{const first=currentDay(r.starts);if(first===key)return true;
      if(first>key)return false;
      const diff=(Date.parse(key)-Date.parse(first))/86400000;
      return r.recurrence==='daily'||(r.recurrence==='weekly'&&diff%7===0)||(r.recurrence==='monthly'&&key.slice(-2)===first.slice(-2));
    });
    grid.append(h('div',{class:'day'},h('strong',{},String(d.getDate())),...hits.map(r=>h('small',{},r.title))));
  }
  return h('section',{},modes,h('div',{class:'heading'},btn('Previous',()=>change(-1)),h('h2',{},start.toLocaleDateString(undefined,{month:'long',year:'numeric',...(calendarMode==='Month'?{}:{day:'numeric'})})),btn('Next',()=>change(1))),grid);
}
function paint(){
  if(!main)return;
  const searching=!!search.trim(),kind=kinds[page];
  const canPublish=['faculty','admin','club'].includes(user.role);
  const add=kind?btn('New '+names[kind],()=>edit(kind),true):page==='Announcements'&&canPublish?btn('Publish announcement',()=>edit('publications',{}, {kind:'announcement'}),true):page==='Campus events'&&canPublish?btn('Publish event',()=>edit('publications',{}, {kind:'event'}),true):null;
  main.replaceChildren(h('div',{class:'heading'},h('h1',{},searching?'Search results':page),searching?null:add));
  if(searching){
    for(const [key,label,mapper] of [['tasks','Tasks',task],['messages','Inbox',message],['calendar','Calendar',eventCard],['links','Quick links',linkCard],['publications','Campus',publication]]){
      const hits=found[key]||[];if(hits.length)main.append(panel(label,...hits.map(mapper)));
    }if(main.children.length===1)main.append(empty('No matching records.'));else main.append(empty('Showing up to 50 matches per section.'));return;
  }
  if(page==='Insights'){
    main.append(stats());
    const groups=[['Messages by source',data.insights.sources,'source'],['Messages by category',data.insights.categories,'category'],['Tasks by status',data.insights.statuses,'status']];
    main.append(h('div',{class:'grid'},...groups.map(([name,rows,key])=>panel(name,...list(rows,r=>h('div',{},h('span',{},r[key]+' · '+r.total),h('progress',{'aria-label':r[key],max:rows[0].total,value:r.total})),'No records yet.')))));return;
  }
  if(page==='Overview'){
    main.append(stats());
    const tasks=data.tasks.filter(t=>t.status!=='completed'&&t.status!=='cancelled');
    const followups=data.messages.filter(m=>m.source==='Gmail'&&!m.archived&&(m.action_required||m.suggested_deadline)).slice(0,6);
    main.append(h('div',{class:'grid'},panel('Tasks and deadlines',...list(tasks.slice(0,8),task,'No open tasks yet. Create a task from a message when you spot something to do.')),panel('Possible next steps from Gmail',h('p',{class:'muted'},'StudentOS checks synced email text on this server and suggests actions. Open the original email to confirm details before creating a task.'),...list(followups,message,'No possible follow-ups found in the latest Gmail sync.')),panel('Recent messages',...list(data.messages.filter(m=>!m.archived).slice(0,4),message,'Your inbox is empty.'))));return;
  }
  if(page==='Inbox'){
    const selected=filters.inbox||'Active';
    main.append(tabRow(['Active','Unread','Starred','Pinned','Saved','Archived'],selected,v=>filters.inbox=v));
    const rows=data.messages.filter(m=>(selected==='Archived'?m.archived:!m.archived)&&(selected==='Active'||m[selected.toLowerCase()]));
    const select=h('select',{'aria-label':'Filter by source'},...['All sources',...new Set(data.messages.map(m=>m.source))].map(v=>h('option',{value:v},v)));
    select.value=filters.source||'All sources';select.onchange=()=>{filters.source=select.value;paint()};const category=h('select',{'aria-label':'Message category'},...['All categories',...new Set(data.messages.map(m=>m.category))].map(v=>h('option',{value:v},v)));
    category.value=filters.msgCategory||'All categories';category.onchange=()=>{filters.msgCategory=category.value;paint()};
    const order=h('select',{'aria-label':'Message order'},...['Recent first','Oldest first','Subject'].map(v=>h('option',{value:v},v)));
    order.value=filters.msgOrder||'Recent first';order.onchange=()=>{filters.msgOrder=order.value;paint()};
    const triage=h('select',{'aria-label':'Filter by message type'},...['All types','Task candidates','Information','Event information','Newsletters'].map(v=>h('option',{value:v},v)));
    triage.value=filters.msgType||'All types';triage.onchange=()=>{filters.msgType=triage.value;paint()};
    const typeMap={'Task candidates':'task','Information':'information','Event information':'event','Newsletters':'newsletter'};
    const selectedRows=rows.filter(m=>(select.value==='All sources'||m.source===select.value)&&(category.value==='All categories'||m.category===category.value)&&(triage.value==='All types'||m.message_type===typeMap[triage.value]));
    selectedRows.sort((a,b)=>b.pinned-a.pinned||(order.value==='Subject'?a.title.localeCompare(b.title):(a.created-b.created)*(order.value==='Oldest first'?1:-1)));
    main.append(h('div',{class:'tabs'},select,category,triage,order),...list(selectedRows,message,'No messages in this view.'));return;
  }
  if(page==='Tasks'){
    main.append(btn('New task',()=>edit('tasks',{}),true),tabRow(['List','Board','Calendar'],view,v=>view=v));
    if(view==='Calendar'){main.append(emailTaskSuggestions(),calendar());return}
    if(view==='List'){
      const status=h('select',{'aria-label':'Task status'},...['All statuses','todo','in progress','completed','cancelled','overdue'].map(v=>h('option',{value:v},v)));
      const order=h('select',{'aria-label':'Task order'},...['Due date','Priority','Title'].map(v=>h('option',{value:v},v)));
      status.value=filters.taskStatus||'All statuses';order.value=filters.taskOrder||'Due date';
      status.onchange=()=>{filters.taskStatus=status.value;paint()};order.onchange=()=>{filters.taskOrder=order.value;paint()};
      const listTasks=data.tasks.filter(r=>status.value==='All statuses'||r.status===status.value||(status.value==='overdue'&&r.due&&new Date(r.due)<new Date()&&!['completed','cancelled'].includes(r.status)));
      if(order.value==='Title')listTasks.sort((a,b)=>a.title.localeCompare(b.title));
      if(order.value==='Priority'){const weight={high:0,normal:1,low:2};listTasks.sort((a,b)=>weight[a.priority]-weight[b.priority])}
      main.append(emailTaskSuggestions(),h('div',{class:'tabs'},status,order),...list(listTasks,task,'No tasks in this view.'));return;
    }
    main.append(emailTaskSuggestions(),h('div',{class:'board'},...['todo','in progress','completed','cancelled'].map(s=>panel(s,...list(data.tasks.filter(t=>t.status===s),task,'No tasks.')))));return;
  }
  if(page==='Calendar'){main.append(h('a',{href:'/api/calendar/export.ics'},'Export events (.ics)'),calendar());return}
  if(page==='Quick links'){main.append(...list(data.links,linkCard,'Save a campus portal or personal link.'),panel('Institution links',...list(data.campusLinks,r=>card(r.title,r.category,null,actionBar(safeLink('Open link',r.url),user.role==='admin'?btn('Remove campus link',()=>dialog('Remove campus link?',btn('Confirm removal',async()=>{await api('campus-links/'+r.id,'DELETE');document.querySelector('dialog').close();await render()}))):null)),'No campus links published.'),
      user.role==='admin'?btn('Add institution link',()=>dialog('Institution link',form(fields.links.slice(0,3),{},'Publish',async v=>{await api('campus-links','POST',v);document.querySelector('dialog').close();await render()}))):null));return}
  if(['Announcements','Campus events'].includes(page)){
    if(page==='Announcements'){
      main.append(panel('Promote your event',h('p',{},'Apply to have your event featured in campus announcements. Your application is emailed to the admin.'),btn('Apply for event promotion',promoteEvent,true),promotionPayment()));
    }
    const rows=data.publications.filter(p=>p.kind===(page==='Campus events'?'event':'announcement')&&(page!=='Campus events'||p.review==='published'));
    main.append(...list(rows,publication,page==='Campus events'?'No published campus events yet.':'No publications for your audience.'));return;
  }
  if(page==='Notifications'){main.append(...list(data.notifications,r=>card(r.title,date(r.created*1000),r.unread?'Unread reminder':'Read reminder',r.unread?btn('Mark read',async()=>{await api('notifications/'+r.id+'/read','POST');await render()}):null),'No reminders yet.'));return}
  if(page==='Connections'){
    main.append(...data.integrations.map(p=>card(({google:'Gmail',microsoft:'Outlook',teams:'Microsoft Teams'})[p.provider],p.account?.identity||'Disconnected',p.account?(p.account.error||'Last sync: '+(p.account.last_sync?date(p.account.last_sync*1000):'Awaiting worker')):(p.configured?'Ready to connect':'Server setup required. See ENVIRONMENT.md.'),actionBar(p.configured?btn(p.account?'Reconnect':'Connect',async()=>location.assign((await api('integrations/'+p.provider+'/connect','POST')).url)):null,p.account?btn('Sync now',async()=>{const result=await api('integrations/'+p.provider+'/sync','POST');await render();toast(result.message)}):null,p.account?btn('Disconnect',async()=>{await api('integrations/'+p.provider,'DELETE');await render()}):null))),card('WhatsApp','Manual capture','Save a message and its original link.',btn('Capture message',()=>edit('messages',{source:'WhatsApp'}))));return;
  }
  if(page==='Settings'){
    main.append(settings());
    if(user.role==='admin')main.append(panel('Institution members',btn('Manage members',manageMembers)));
  }
}
window.addEventListener('hashchange',()=>{search='';++searchTicket;render()});
try{user=await api('auth/me')}catch{user=null}
if(/^#(verify|reset)=/.test(location.hash))auth();else await render();

async function manageMembers(){
  const roles=['student','faculty','club','admin'];
  const access=[['role','Role','select',roles],['department','Department'],['course','Course'],['club','Club']];
  const members=await api('admin/members');
  const invite=btn('Create invitation',()=>dialog('Invite a member',form([['email','Email','email!'],...access],{},'Generate code',async v=>{
    const result=await api('admin/invitations','POST',v);dialog('One-time invitation',h('div',{},h('p',{},'Send this code privately to '+v.email+'. It expires in seven days.'),h('code',{},result.invite)));
  })));
  dialog('Institution members',h('div',{},invite,...members.map(m=>card(m.name,m.email,m.role,m.id===user.id?null:btn('Change access',()=>dialog('Change member access',form(access,m,'Save',async v=>{
    await api('admin/members/'+m.id,'PUT',v);await manageMembers();
  })))))));
}
