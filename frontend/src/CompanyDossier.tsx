import {useEffect,useState,useRef} from 'react';
import {Building2,MapPin,UserRound,ShieldCheck,Send,Save,FileCheck,Download,Upload} from 'lucide-react';
import {authPost} from './auth-api';
import './company-dossier.css';

export const dossierGroups=[
 {title:'Identité juridique',Icon:Building2,fields:[['legal_name','Raison sociale',150],['trade_name','Nom commercial',150],['legal_form','Forme juridique',100],['rccm','RCCM',100],['nif','NIF',100],['transport_authorization','Autorisation de transport',100]]},
 {title:'Siège social et gares',Icon:MapPin,fields:[['country','Pays',100],['region','Région',100],['city','Ville',100],['commune','Commune',100],['district','Quartier',100],['address','Adresse complète du siège',250],['main_station','Gare principale',150],['secondary_stations','Gares secondaires (facultatif)',500],['business_phone','Téléphone professionnel',30],['business_email','Email professionnel (facultatif)',254],['website','Site internet (facultatif)',250]]},
 {title:'Responsable légal',Icon:UserRound,fields:[['representative_name','Nom complet du représentant',150],['representative_function','Fonction',100]]}
] as const;
export const optionalDossierFields=new Set(['secondary_stations','business_email','website']);
export const dossierLabels:Record<string,string>={DRAFT:'Brouillon',SUBMITTED:'En cours de vérification',CORRECTION:'À compléter',VERIFIED:'Vérifié'};
export const documentLabels:Record<string,string>={RCCM:'Certificat RCCM',NIF:'Justificatif NIF',TRANSPORT:'Autorisation de transport',ID_FRONT:'Pièce du représentant — recto',ID_BACK:'Pièce du représentant — verso',HEADQUARTERS:'Justificatif du siège',MANDATE:'Mandat du représentant (si applicable)'};
export type DossierDocument={kind:string;updated_at:string};
export type CompanyDossierData={status:string;revision:number;details:Record<string,string>;correction_reason:string;submitted_at:string|null;company_status:string;documents?:DossierDocument[];required_documents?:string[];documents_complete?:boolean};
export function DossierSummary({dossier}:{dossier:CompanyDossierData}){
 return <div className="kyb-summary"><strong>État du dossier : {dossierLabels[dossier.status]||dossier.status}</strong>{dossier.submitted_at&&<small>Soumis le {new Date(dossier.submitted_at).toLocaleString('fr-FR',{timeZone:'Africa/Bamako'})}</small>}{dossier.correction_reason&&<p>Correction demandée : {dossier.correction_reason}</p>}{dossierGroups.map(({title,fields})=><section key={title}><h3>{title}</h3><dl>{fields.map(([key,label])=><div key={key}><dt>{label}</dt><dd>{dossier.details[key]||'Non renseigné'}</dd></div>)}</dl></section>)}</div>;
}
export function DocumentList({dossier,companyId}:{dossier:CompanyDossierData;companyId?:number}){
 const base=companyId===undefined?'/api/v1/auth/company/dossier/documents/':'/api/v1/auth/supervision/companies/'+companyId+'/dossier/documents/';
 return <div className="kyb-documents"><h3><FileCheck size={20}/> Pièces justificatives</h3>{Object.entries(documentLabels).map(([kind,label])=>{const doc=dossier.documents?.find(d=>d.kind===kind);return <div className="kyb-document" key={kind}><div><strong>{label}</strong><small>{doc?'Déposé le '+new Date(doc.updated_at).toLocaleDateString('fr-FR',{timeZone:'Africa/Bamako'}):kind==='MANDATE'?'Non déposé · facultatif':'Non déposé · obligatoire'}</small></div>{doc&&<a className="outline" href={base+kind+'/'} download><Download size={16}/> Télécharger</a>}</div>})}</div>
}
export default function CompanyDossier(){
 const [dossier,setDossier]=useState<CompanyDossierData|null>(null),[values,setValues]=useState<Record<string,string>>({}),[error,setError]=useState(''),[notice,setNotice]=useState(''),[busy,setBusy]=useState(false),[revision,setRevision]=useState(0),[confirm,setConfirm]=useState(false);
 const pending=useRef(false);
 useEffect(()=>{const c=new AbortController();setError('');fetch('/api/v1/auth/company/dossier/',{credentials:'same-origin',cache:'no-store',signal:c.signal}).then(async r=>{const body=await r.json();if(!r.ok)throw Error(body.detail||'Dossier indisponible.');return body as CompanyDossierData}).then(d=>{if(!c.signal.aborted){setDossier(d);setValues(d.details)}}).catch(e=>{if(!c.signal.aborted)setError(e.message)});return()=>c.abort()},[revision]);
 const editable=!!dossier&&['DRAFT','CORRECTION'].includes(dossier.status)&&!['REJECTED','SUSPENDED'].includes(dossier.company_status);
 const fieldsComplete=dossierGroups.every(g=>g.fields.every(([key])=>optionalDossierFields.has(key)||!!values[key]?.trim()));
 const complete=fieldsComplete&&dossier?.documents_complete===true;
 async function save(action:'save'|'submit'){
  if(!dossier||!editable||pending.current||(action==='submit'&&(!complete||!confirm)))return;
  pending.current=true;setBusy(true);setError('');setNotice('');
  try{const d=await authPost<CompanyDossierData>('company/dossier',{action,revision:dossier.revision,details:values});setDossier(d);setValues(d.details);setConfirm(false);setNotice(action==='submit'?'Dossier transmis au Superadmin.':'Brouillon enregistré.')}
  catch(e){setError(e instanceof Error?e.message:'Enregistrement impossible.')}finally{pending.current=false;setBusy(false)}
 }
 async function upload(kind:string,file:File){
  if(!dossier||!editable||!dossier.revision||pending.current)return;
  if(file.size>2*1024*1024){setError('Scan de 2 Mo maximum.');return}
  pending.current=true;setBusy(true);setConfirm(false);setError('');setNotice('');
  try{
   const csrf=await fetch('/api/v1/auth/csrf/',{credentials:'same-origin',cache:'no-store'});if(!csrf.ok)throw Error('Session indisponible.');
   const {csrfToken}=await csrf.json();const body=new FormData();body.append('revision',String(dossier.revision));body.append('file',file);
   const response=await fetch('/api/v1/auth/company/dossier/documents/'+kind+'/',{method:'POST',credentials:'same-origin',headers:{'X-CSRFToken':csrfToken},body});
   const d=await response.json();if(!response.ok)throw Error(d.detail||'Dépôt impossible.');
   setDossier(d);setNotice('Justificatif enregistré.');
  }catch(e){setError(e instanceof Error?e.message:'Dépôt impossible.')}finally{pending.current=false;setBusy(false)}
 }
 return <div className="kyb-workspace"><div className="panel kyb-intro"><ShieldCheck size={24}/><div><h3>Dossier administratif confidentiel</h3><p>Renseignez les informations officielles de votre entreprise. La publication des nouvelles compagnies nécessite une vérification administrative et documentaire.</p>{dossier&&<strong>{dossierLabels[dossier.status]}</strong>}</div></div>
 {error&&<p className="auth-error" role="alert">{error} {!dossier&&<button className="outline" onClick={()=>setRevision(x=>x+1)}>Réessayer</button>}</p>}
 {notice&&<p className="profile-success" role="status">{notice}</p>}
 {!dossier&&!error&&<p role="status">Chargement du dossier…</p>}
 {dossier&&<>{dossier.correction_reason&&<p className="panel">Corrections demandées : {dossier.correction_reason}</p>}{!editable?<article className="panel"><DossierSummary dossier={dossier}/><DocumentList dossier={dossier}/></article>:<><form className="kyb-form" onSubmit={e=>{e.preventDefault();if(complete)setConfirm(true)}}>{dossierGroups.map(({title,Icon,fields})=><section className="panel kyb-section" key={title}><h3><Icon size={20}/> {title}</h3>{fields.map(([key,label,max])=><label key={key}>{label}<input type={key==='business_email'?'email':key==='business_phone'?'tel':'text'} maxLength={max} value={values[key]||''} required={!optionalDossierFields.has(key)} disabled={busy||key==='country'} onChange={e=>{setValues(v=>({...v,[key]:e.target.value}));setConfirm(false)}}/></label>)}</section>)}<section className="panel kyb-section"><DocumentList dossier={dossier}/><small>Scans lisibles JPEG ou PNG, 2 Mo maximum par pièce. Les documents sont privés. Enregistrez le brouillon avant le premier dépôt.</small>{Object.entries(documentLabels).map(([kind,label])=><label key={kind} className="kyb-upload"><span><Upload size={16}/> {dossier.documents?.some(d=>d.kind===kind)?'Remplacer : ':'Déposer : '}{label}</span><input type="file" accept="image/jpeg,image/png" disabled={busy||!dossier.revision} onChange={e=>{const file=e.currentTarget.files?.[0];e.currentTarget.value='';if(file)void upload(kind,file)}}/></label>)}</section><div className="panel kyb-actions"><small>Ne saisissez pas de mot de passe ou de données bancaires ici. Les six pièces obligatoires doivent être déposées pour soumettre le dossier.</small><button type="button" className="outline" disabled={busy} onClick={()=>void save('save')}><Save size={18}/> Enregistrer le brouillon</button>{confirm?<><p>Confirmez l’exactitude des informations. Le dossier sera verrouillé après transmission.</p><button type="button" className="outline" disabled={busy} onClick={()=>setConfirm(false)}>Revenir au formulaire</button><button type="button" className="primary" disabled={busy||!complete} onClick={()=>void save('submit')}><Send size={18}/> Confirmer la soumission</button></>:<button className="primary" disabled={busy||!complete}>Soumettre le dossier</button>}</div></form></>}</>}
 </div>;
}
