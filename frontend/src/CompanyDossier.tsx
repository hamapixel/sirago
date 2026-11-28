import {useEffect,useState,useRef} from 'react';
import {Building2,MapPin,UserRound,ShieldCheck,Send,Save} from 'lucide-react';
import {authPost} from './auth-api';
import './company-dossier.css';

const groups=[
 {title:'Identité juridique',Icon:Building2,fields:[['legal_name','Raison sociale',150],['trade_name','Nom commercial',150],['legal_form','Forme juridique',100],['rccm','RCCM',100],['nif','NIF',100],['transport_authorization','Autorisation de transport',100]]},
 {title:'Siège social et gares',Icon:MapPin,fields:[['country','Pays',100],['region','Région',100],['city','Ville',100],['commune','Commune',100],['district','Quartier',100],['address','Adresse complète du siège',250],['main_station','Gare principale',150],['secondary_stations','Gares secondaires (facultatif)',500],['business_phone','Téléphone professionnel',30],['business_email','Email professionnel (facultatif)',254],['website','Site internet (facultatif)',250]]},
 {title:'Responsable légal',Icon:UserRound,fields:[['representative_name','Nom complet du représentant',150],['representative_function','Fonction',100]]}
] as const;
const optional=new Set(['secondary_stations','business_email','website']);
export const dossierLabels:Record<string,string>={DRAFT:'Brouillon',SUBMITTED:'En cours de vérification',CORRECTION:'À compléter',VERIFIED:'Vérifié'};
export type CompanyDossierData={status:string;revision:number;details:Record<string,string>;correction_reason:string;submitted_at:string|null;company_status:string};
export function DossierSummary({dossier}:{dossier:CompanyDossierData}){
 return <div className="kyb-summary"><strong>État du dossier : {dossierLabels[dossier.status]||dossier.status}</strong>{dossier.submitted_at&&<small>Soumis le {new Date(dossier.submitted_at).toLocaleString('fr-FR',{timeZone:'Africa/Bamako'})}</small>}{dossier.correction_reason&&<p>Correction demandée : {dossier.correction_reason}</p>}{groups.map(({title,fields})=><section key={title}><h3>{title}</h3><dl>{fields.map(([key,label])=><div key={key}><dt>{label}</dt><dd>{dossier.details[key]||'Non renseigné'}</dd></div>)}</dl></section>)}</div>;
}
export default function CompanyDossier(){
 const [dossier,setDossier]=useState<CompanyDossierData|null>(null),[values,setValues]=useState<Record<string,string>>({}),[error,setError]=useState(''),[notice,setNotice]=useState(''),[busy,setBusy]=useState(false),[revision,setRevision]=useState(0),[confirm,setConfirm]=useState(false);
 const pending=useRef(false);
 useEffect(()=>{const c=new AbortController();setError('');fetch('/api/v1/auth/company/dossier/',{credentials:'same-origin',cache:'no-store',signal:c.signal}).then(async r=>{const body=await r.json();if(!r.ok)throw Error(body.detail||'Dossier indisponible.');return body as CompanyDossierData}).then(d=>{if(!c.signal.aborted){setDossier(d);setValues(d.details)}}).catch(e=>{if(!c.signal.aborted)setError(e.message)});return()=>c.abort()},[revision]);
 const editable=!!dossier&&['DRAFT','CORRECTION'].includes(dossier.status)&&!['REJECTED','SUSPENDED'].includes(dossier.company_status);
 const complete=groups.every(g=>g.fields.every(([key])=>optional.has(key)||!!values[key]?.trim()));
 async function save(action:'save'|'submit'){
  if(!dossier||!editable||pending.current||(action==='submit'&&(!complete||!confirm)))return;
  pending.current=true;setBusy(true);setError('');setNotice('');
  try{const d=await authPost<CompanyDossierData>('company/dossier',{action,revision:dossier.revision,details:values});setDossier(d);setValues(d.details);setConfirm(false);setNotice(action==='submit'?'Dossier transmis au Superadmin.':'Brouillon enregistré.')}
  catch(e){setError(e instanceof Error?e.message:'Enregistrement impossible.')}finally{pending.current=false;setBusy(false)}
 }
 return <div className="kyb-workspace"><div className="panel kyb-intro"><ShieldCheck size={24}/><div><h3>Dossier administratif confidentiel</h3><p>Renseignez les informations officielles de votre entreprise. La publication des nouvelles compagnies nécessite une vérification administrative et documentaire.</p>{dossier&&<strong>{dossierLabels[dossier.status]}</strong>}</div></div>
 {error&&<p className="auth-error" role="alert">{error} {!dossier&&<button className="outline" onClick={()=>setRevision(x=>x+1)}>Réessayer</button>}</p>}
 {notice&&<p className="profile-success" role="status">{notice}</p>}
 {!dossier&&!error&&<p role="status">Chargement du dossier…</p>}
 {dossier&&<>{dossier.correction_reason&&<p className="panel">Corrections demandées : {dossier.correction_reason}</p>}{!editable?<article className="panel"><DossierSummary dossier={dossier}/></article>:<><form className="kyb-form" onSubmit={e=>{e.preventDefault();if(complete)setConfirm(true)}}>{groups.map(({title,Icon,fields})=><section className="panel kyb-section" key={title}><h3><Icon size={20}/> {title}</h3>{fields.map(([key,label,max])=><label key={key}>{label}<input type={key==='business_email'?'email':key==='business_phone'?'tel':'text'} maxLength={max} value={values[key]||''} required={!optional.has(key)} disabled={busy||key==='country'} onChange={e=>{setValues(v=>({...v,[key]:e.target.value}));setConfirm(false)}}/></label>)}</section>)}<div className="panel kyb-actions"><small>Les justificatifs seront traités dans le module documentaire. Ne saisissez pas de mot de passe ou de données bancaires ici.</small><button type="button" className="outline" disabled={busy} onClick={()=>void save('save')}><Save size={18}/> Enregistrer le brouillon</button>{confirm?<><p>Confirmez l’exactitude des informations. Le dossier sera verrouillé après transmission.</p><button type="button" className="outline" disabled={busy} onClick={()=>setConfirm(false)}>Revenir au formulaire</button><button type="button" className="primary" disabled={busy||!complete} onClick={()=>void save('submit')}><Send size={18}/> Confirmer la soumission</button></>:<button className="primary" disabled={busy||!complete}>Soumettre le dossier</button>}</div></form></>}</>}
 </div>;
}
