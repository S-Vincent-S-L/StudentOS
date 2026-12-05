export function h(tag,attrs={},...children){
  const node=document.createElement(tag);
  for(const [k,v] of Object.entries(attrs)){
    if(v==null || v===false) continue;
    if(k.startsWith('on')) node.addEventListener(k.slice(2),v);
    else if(k==='class') node.className=v;
    else node.setAttribute(k,v===true?'':String(v));
  }
  node.append(...children.flat().filter(x=>x!=null)); return node;
}
export function toast(text){
  const n=document.querySelector('#notice'); n.textContent=text;
  clearTimeout(toast.timer); toast.timer=setTimeout(()=>n.textContent='',4800);
}
export async function api(path,method='GET',body){
  const r=await fetch('/api/'+path,{method,headers:body?{'Content-Type':'application/json'}:{},body:body?JSON.stringify(body):undefined});
  const j=await r.json();
  if(!r.ok) throw Error(Array.isArray(j.detail)?j.detail.map(x=>x.msg).join('. '):j.detail||'Request failed');
  return j;
}
export function btn(label,action,primary=false){
  return h('button',{type:'button',class:primary?'primary':'',onclick:async e=>{
    const b=e.currentTarget;b.disabled=true;
    try{await action()}catch(err){toast(err.message)}finally{b.disabled=false}
  }},label);
}
export const actionBar=(...c)=>h('div',{class:'actions'},...c);
export const panel=(title,...c)=>h('section',{class:'panel'},h('h2',{},title),...c);
export const empty=text=>h('p',{class:'muted'},text);
export const safeLink=(text,url)=>/^https:\/\//.test(url)?h('a',{href:url,target:'_blank',rel:'noopener noreferrer',class:'linkbtn'},text):null;
export function dialog(title,content){
  const d=document.querySelector('dialog');document.querySelector('#dialog-body').replaceChildren(h('div',{class:'heading'},h('h2',{},title),btn('Close',()=>d.close())),content);
  if(!d.open)d.showModal();return d;
}
export function form(fields,values,submitLabel,save){
  const f=h('form'),controls={};
  for(const [name,label,type='text',options] of fields){
    const required=type.endsWith('!'),kind=type.replace('!','');
    const input=kind==='select'?h('select'):kind==='area'?h('textarea'):h('input',{type:kind});
    if(options)for(const option of options)input.append(h('option',{value:option},option));
    input.name=name;input.required=required;
    let v=values[name];
    if(kind==='datetime-local' && v){const d=new Date(v);v=new Date(d-d.getTimezoneOffset()*60000).toISOString().slice(0,16)}
    if(kind==='checkbox')input.checked=Boolean(v);
    else if(v!=null)input.value=v;
    if(kind==='password')input.autocomplete=name==='password'&&submitLabel==='Sign in'?'current-password':'new-password';
    controls[name]=[input,kind];f.append(h('label',{},label,input));
  }
  const error=h('p',{class:'error',role:'alert'}),submit=h('button',{type:'submit',class:'primary'},submitLabel);
  f.append(error,submit);f.onsubmit=async e=>{
    e.preventDefault();error.textContent='';submit.disabled=true;
    try{
      const data={};
      for(const [k,[i,t]] of Object.entries(controls))
        data[k]=t==='checkbox'?i.checked:t==='number'?Number(i.value):t==='datetime-local'&&i.value?new Date(i.value).toISOString():i.value;
      await save(data);
    }catch(err){error.textContent=err.message}finally{submit.disabled=false}
  };return f;
}
