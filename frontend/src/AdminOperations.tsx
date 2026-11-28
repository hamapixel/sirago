import {useEffect,useId,useRef,useState} from 'react';
import {ShieldCheck,History,X} from 'lucide-react';
import {authPost} from './auth-api';
import {DossierSummary,DocumentList,documentLabels,type CompanyDossierData} from './CompanyDossier';
import {Pagination} from './listing';
import CompanyMfaAdmin from './CompanyMfaAdmin';
import {AgentDetails,type Agent} from './CompanyAgents';
import {AgentAdminReview} from './AgentReview';
import {dayText} from './travel-api';
import './admin-operations.css';

export type AdminKind='companies'|'travelers'|'support';
type Detail={id:number;name?:string;city?:string;address?:string;registration_number?:string;owner?:string;owner_phone?:string|null;owner_email?:string;owner_mfa_enabled?:boolean;dossier?:CompanyDossierData;agents?:Agent[];active?:boolean;status?:string;reference?:string;subject?:string;category?:string;requester?:string;message?:string;reply?:string;updated_at?:string;created_at:string};
type Audit={id:number;actor:string;target_type:string;target_id:number;before:string;after:string;reason:string;created_at:string};
type AuditPage={items:Audit[];total:number;page_size:number;page:number};
const labels:Record<string,string>={PENDING:'En attente',VERIFIED:'Validée',REJECTED:'Refusée',SUSPENDED:'Suspendue',ACTIVE:'Actif',INACTIVE:'Inactif',OPEN:'Reçue',IN_PROGRESS:'En cours',RESOLVED:'Résolue',COMPANY:'Compagnie',TRAVELER:'Voyageur',SUPPORT:'Assistance',KYB_SUBMITTED:'Dossier soumis',KYB_CORRECTION:'Dossier à compléter',KYB_CORRECT:'Demander une correction',KYB_APPROVE:'Valider le dossier et la compagnie',KYB_VERIFIED:'Dossier vérifié',KYB_DOCUMENT:'Justificatif',KYB_DOC_READ:'Justificatif consulté',MFA_ENABLED:'MFA activée',MFA_PENDING:'MFA en attente',MFA_ISSUED:'Code MFA émis',MFA_RESET:'MFA réinitialisée',AGENT:'Agent',LEGACY:'À régulariser',AGENT_DOCUMENT:'Justificatif agent',AGENT_DOC_UPLOADED:'Justificatif déposé',AGENT_DOC_READ:'Justificatif consulté'};
const transitions:Record<string,string[]>={PENDING:['VERIFIED','REJECTED'],REJECTED:['PENDING'],VERIFIED:['SUSPENDED'],SUSPENDED:['VERIFIED']};
export function choices(kind:AdminKind,d:Detail):string[]{
 if(kind==='companies'){const actions=(transitions[d.status||'']||[]).filter(v=>v!=='VERIFIED'||d.status!=='PENDING');return d.dossier?.status==='SUBMITTED'&&['PENDING','VERIFIED'].includes(d.status||'')?[...actions,'KYB_CORRECT',...(d.dossier.documents_complete?['KYB_APPROVE']:[])]:d.status==='VERIFIED'&&d.dossier?.status==='VERIFIED'?[...actions,'KYB_CORRECT']:actions;}
 if(kind==='travelers')return [d.active?'INACTIVE':'ACTIVE'];
 return ['OPEN','IN_PROGRESS','RESOLVED'];
}
async function read<T>(path:string,signal:AbortSignal):Promise<T>{
 const r=await fetch('/api/v1/auth/supervision/'+path,{credentials:'same-origin',cache:'no-store',signal});
 const body=await r.json().catch(()=>null);
 if(!r.ok)throw new Error(body?.detail||'Données indisponibles.');
 return body as T;
}
export default function AdminOperations({kind,id,onSaved}:{kind:AdminKind;id:number;onSaved:()=>void}){
 const [open,setOpen]=useState(false),[detail,setDetail]=useState<Detail|null>(null),[target,setTarget]=useState(''),[reply,setReply]=useState(''),[reason,setReason]=useState(''),[confirm,setConfirm]=useState(false),[busy,setBusy]=useState(false),[error,setError]=useState(''),[reviewed,setReviewed]=useState<string[]>([]);
 const node=useRef<HTMLDialogElement>(null),pending=useRef(false),title=useId();
 useEffect(()=>{if(!open)return;const c=new AbortController();setDetail(null);setError('');setReason('');setConfirm(false);setReviewed([]);
 read<Detail>(kind+'/'+id+'/',c.signal).then(d=>{if(c.signal.aborted)return;setDetail(d);setTarget(kind==='support'?d.status||'OPEN':'');setReply(d.reply||'')}).catch(e=>{if(!c.signal.aborted)setError(e.message)});
 return()=>c.abort()},[open,kind,id]);
 useEffect(()=>{if(open&&!node.current?.open)node.current?.showModal();if(!open&&node.current?.open)node.current.close()},[open]);
 const dossier=detail?.dossier;
 const documents=dossier?.documents??[];
 const allDocumentsReviewed=dossier?.documents_complete===true&&documents.length>0&&documents.every(d=>reviewed.includes(d.kind));
 const supportChanged=kind!=='support'||target!==detail?.status||reply.trim()!==(detail?.reply||'');
 const valid=!!detail&&!!target&&reason.trim().length>=5
  &&supportChanged
  &&(target!=='RESOLVED'||!!reply.trim())
  &&(target!=='KYB_APPROVE'||allDocumentsReviewed);
 async function save(){if(!detail||!valid||!confirm||pending.current)return;pending.current=true;setBusy(true);setError('');
 const values=kind==='companies'?{status:target,expected_status:detail.status}:kind==='travelers'?{active:target==='ACTIVE',expected_active:detail.active}:{status:target,reply,expected_updated_at:detail.updated_at};
 try{if(kind==='companies'&&target==='KYB_APPROVE'&&detail.dossier){await authPost('supervision/companies/'+id+'/dossier/approve',{revision:detail.dossier.revision,reviewed_documents:reviewed,reason,confirm:true})}else if(kind==='companies'&&target==='KYB_CORRECT'&&detail.dossier){await authPost('supervision/companies/'+id+'/dossier/correction',{revision:detail.dossier.revision,reason,confirm:true})}else{await authPost('supervision/'+kind+'/'+id,{...values,reason,confirm:true})};setOpen(false);onSaved()}catch(e){setError(e instanceof Error?e.message:'Opération impossible.');setConfirm(false)}finally{pending.current=false;setBusy(false)}}
 return <><button type="button" className="outline" onClick={()=>setOpen(true)}>Ouvrir la fiche</button><dialog ref={node} className="admin-operation-dialog" aria-labelledby={title} onCancel={e=>{if(busy)e.preventDefault();else setOpen(false)}} onClose={()=>setOpen(false)}>
 <div className="admin-operation-head"><div><small>OPÉRATION SÉCURISÉE</small><h2 id={title}>{detail?.name||detail?.subject||'Fiche administrative'}</h2></div><button type="button" className="outline" aria-label="Fermer la fiche" disabled={busy} onClick={()=>setOpen(false)}><X size={20}/></button></div>
 {error&&<p role="alert" className="auth-error">{error}</p>}
 {!detail&&!error&&<p role="status">Chargement…</p>}
 {detail&&<><div className="admin-operation-info"><strong>{labels[detail.status||(detail.active?'ACTIVE':'INACTIVE')]}</strong>{detail.city&&<p>{detail.city} · {detail.address}</p>}{detail.registration_number&&<p>Immatriculation : {detail.registration_number}</p>}{detail.owner&&<p>Responsable : {detail.owner}</p>}{detail.owner_phone&&<p>Téléphone : {detail.owner_phone}</p>}{detail.owner_email&&<p>Email : {detail.owner_email}</p>}{detail.requester&&<p>{detail.reference} · {detail.requester} · {detail.category}</p>}{detail.message&&<p className="admin-operation-message">{detail.message}</p>}</div>
 {kind==='companies'&&detail.dossier&&<><DossierSummary dossier={detail.dossier}/><DocumentList dossier={detail.dossier} companyId={id}/>{detail.status==='PENDING'&&detail.dossier.status!=='VERIFIED'&&<p>Activation bloquée jusqu’à la vérification documentaire.</p>}</>}
 {open&&kind==='companies'&&typeof detail.owner_mfa_enabled==='boolean'&&<CompanyMfaAdmin id={id} enabled={detail.owner_mfa_enabled}/>}
 {kind==='companies'&&detail.agents&&<section className="admin-agent-list"><h3>Agents de la compagnie ({detail.agents.length})</h3>{detail.agents.length===0&&<p>Aucun agent déclaré.</p>}{detail.agents.map(a=><details key={a.id}><summary>{a.first_name} {a.last_name} · {a.role==='CLERK'?'Guichetier':'Contrôleur'} · {a.review_status==='SUSPENDED'?'Suspendu':a.review_status==='PENDING'?'À vérifier':a.review_status==='LEGACY'?'À régulariser':a.active?'Actif':'Désactivé'}</summary><p>{a.phone} · {a.email||'Sans email'}</p><AgentDetails agent={a}/><AgentAdminReview agent={a} companyId={id} onChanged={updated=>setDetail(old=>old?{...old,agents:old.agents?.map(x=>x.id===updated.id?updated:x)}:old)}/></details>)}</section>}
 <label>Action<select value={target} disabled={busy} onChange={e=>{setTarget(e.target.value);setConfirm(false)}}>{kind!=='support'&&<option value="">Choisir une action</option>}{choices(kind,detail).map(v=><option key={v} value={v}>{labels[v]}</option>)}</select></label>
 {target==='KYB_CORRECT'&&detail.dossier?.status==='VERIFIED'&&<p>Le dossier sera rouvert pour correction. L’identité publique déjà approuvée restera inchangée jusqu’à une nouvelle validation.</p>}
 {target==='KYB_APPROVE'&&detail.dossier&&<div className="admin-operation-info"><strong>Examen des pièces déposées</strong><p>Téléchargez et vérifiez chaque justificatif avant de confirmer. La validation rendra la compagnie active et mettra à jour son identité publique.</p>{detail.dossier.documents?.map(doc=><label className="kyb-review-check" key={doc.kind}><input type="checkbox" checked={reviewed.includes(doc.kind)} disabled={busy} onChange={e=>{setReviewed(old=>e.target.checked?[...old,doc.kind]:old.filter(k=>k!==doc.kind));setConfirm(false)}}/> {documentLabels[doc.kind]||doc.kind} vérifié</label>)}</div>}
 {kind==='support'&&<label>Réponse au demandeur<textarea rows={5} maxLength={4000} value={reply} disabled={busy} onChange={e=>{setReply(e.target.value);setConfirm(false)}}/></label>}
 <label>{target==='KYB_CORRECT'?'Corrections à communiquer au responsable (également journalisées)':"Motif de l’action (journal interne)"}<textarea rows={3} maxLength={300} value={reason} disabled={busy} onChange={e=>{setReason(e.target.value);setConfirm(false)}}/></label><small>Ne saisissez aucun secret ou donnée bancaire dans le motif.</small>
 {kind==='travelers'&&target==='INACTIVE'&&<p>Les sessions du voyageur seront révoquées. Son mot de passe et son historique restent conservés.</p>}
 {kind==='companies'&&target==='SUSPENDED'&&<p>Les nouvelles réservations seront bloquées. Les réservations futures actives doivent être traitées auparavant.</p>}
 {!confirm?<button type="button" className="outline" disabled={!valid||busy} onClick={()=>setConfirm(true)}>Préparer la confirmation</button>:<div className="admin-operation-confirm"><ShieldCheck size={22}/><strong>Confirmer : {labels[target]}</strong><p>Cette action sera enregistrée dans l’historique administratif.</p><div><button type="button" className="outline" disabled={busy} onClick={()=>setConfirm(false)}>Annuler</button><button type="button" className="admin-operation-primary" disabled={busy||!valid} onClick={save}>{busy?'Enregistrement…':'Confirmer et enregistrer'}</button></div></div>}</>}
 </dialog></>
}
export function AdminActionHistory({revision}:{revision:number}){
 const [kind,setKind]=useState(''),[page,setPage]=useState(1),[data,setData]=useState<AuditPage|null>(null),[error,setError]=useState('');
 useEffect(()=>{const c=new AbortController();setData(null);setError('');read<AuditPage>('actions/?'+new URLSearchParams({kind,page:String(page),page_size:'10'}),c.signal).then(d=>{if(!c.signal.aborted)setData(d)}).catch(e=>{if(!c.signal.aborted)setError(e.message)});return()=>c.abort()},[kind,page,revision]);
 return <article className="panel super-list"><h3><History size={20}/> Historique des opérations</h3><small>Journal en lecture seule · compagnies, agents, voyageurs et assistance.</small><label>Type d'opération<select value={kind} onChange={e=>{setKind(e.target.value);setPage(1)}}><option value="">Toutes</option>{['COMPANY','AGENT','TRAVELER','SUPPORT'].map(v=><option key={v} value={v}>{labels[v]}</option>)}</select></label>{error&&<p role="alert" className="auth-error">{error}</p>}{!data&&!error&&<p role="status">Chargement…</p>}{data&&<>{data.items.length===0&&<p>Aucune opération enregistrée.</p>}{data.items.map(a=><article key={a.id} className="super-row admin-audit-row"><div><strong>{labels[a.target_type]} #{a.target_id}</strong><small>{labels[a.before]||a.before} → {labels[a.after]||a.after}</small><p>{a.reason}</p><small>{a.actor} · {dayText(a.created_at)} · {new Date(a.created_at).toLocaleTimeString('fr-FR',{timeZone:'Africa/Bamako'})}</small></div></article>)}<Pagination page={page} size={data.page_size} total={data.total} onChange={setPage}/></>}</article>
}
