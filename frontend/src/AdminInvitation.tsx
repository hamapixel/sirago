import {useRef,useState,type FormEvent} from 'react';
import {UserRoundPlus,KeyRound,Copy,ShieldCheck} from 'lucide-react';
import {authPost} from './auth-api';
import {dossierGroups,optionalDossierFields} from './CompanyDossier';
import './invitation.css';

type Role='COMPANY'|'TRAVELER';
type Invitation={id:number;code:string;expires_at:string};
const blank={first_name:'',last_name:'',phone:'',email:''};
export default function AdminInvitation({role,onSaved}:{role:Role;onSaved:()=>void}){
 const [mode,setMode]=useState<'closed'|'create'|'reissue'>('closed'),[person,setPerson]=useState(blank),[details,setDetails]=useState<Record<string,string>>({country:'Mali'}),[reason,setReason]=useState(''),[confirmed,setConfirmed]=useState(false),[busy,setBusy]=useState(false),[result,setResult]=useState<Invitation|null>(null),[error,setError]=useState(''),[copied,setCopied]=useState(false);
 const pending=useRef(false);
 function open(next:typeof mode){if(pending.current)return;setMode(next);setPerson(blank);setDetails({country:'Mali'});setReason('');setConfirmed(false);setResult(null);setError('');setCopied(false)}
 async function submit(e:FormEvent){e.preventDefault();if(pending.current||!confirmed||mode==='closed'||result)return;pending.current=true;setBusy(true);setError('');
 try{const data=await authPost<Invitation>('supervision/invitations/'+mode,mode==='create'?{role,...person,details:role==='COMPANY'?details:{},reason,confirm:true}:{role,phone:person.phone,reason,confirm:true});setResult(data);setPerson(blank);setDetails({country:'Mali'});setReason('');setConfirmed(false);onSaved()}
 catch(e){setError(e instanceof Error?e.message:'Opération impossible.');setConfirmed(false)}finally{pending.current=false;setBusy(false)}}
 const noun=role==='COMPANY'?'une compagnie':'un voyageur';
 return <section className="panel invitation-admin"><div className="invitation-title"><UserRoundPlus size={22}/><div><h3>Création assistée</h3><p>Le titulaire définit lui-même son mot de passe.</p></div></div>
 {mode==='closed'?<div className="invitation-buttons"><button type="button" className="primary" onClick={()=>open('create')}>Créer {noun}</button><button type="button" className="outline" onClick={()=>open('reissue')}>Renouveler une invitation</button></div>:result?<div className="invitation-result" role="status"><h3><KeyRound size={20}/> Invitation créée</h3><p>Valable jusqu’au {new Date(result.expires_at).toLocaleString('fr-FR',{timeZone:'Africa/Bamako'})} (heure du Mali). Communiquez le code uniquement au titulaire après contrôle de son identité. Il n’est affiché qu’ici.</p><label>Code d’activation<input readOnly value={result.code} onFocus={e=>e.target.select()}/></label><button type="button" className="outline" onClick={async()=>{try{await navigator.clipboard.writeText(result.code);setCopied(true)}catch{setError('Copie automatique indisponible. Sélectionnez le code pour le copier.')}}}><Copy size={17}/> {copied?'Code copié':'Copier le code'}</button><p>Le titulaire ouvre la page de connexion SiraGo, puis « Activer mon invitation ».</p>{role==='COMPANY'&&<p>La compagnie reste en attente : le responsable complète les justificatifs et soumet le dossier avant toute validation.</p>}{error&&<p className="auth-error">{error}</p>}<button type="button" className="primary" onClick={()=>open('closed')}>Terminer et masquer le code</button></div>:<form className="profile-form" onSubmit={submit}>
 <h3>{mode==='create'?'Créer '+noun:'Renouveler une invitation non utilisée'}</h3>
 {(mode==='create'?['first_name','last_name','phone','email'] as const:['phone'] as const).map(k=><label key={k}>{({first_name:'Prénom du titulaire',last_name:'Nom du titulaire',phone:'Téléphone malien (+223)',email:'Email (facultatif)'})[k]}<input type={k==='phone'?'tel':k==='email'?'email':'text'} required={k!=='email'} maxLength={k==='phone'?30:k==='email'?254:150} value={person[k]} disabled={busy} onChange={e=>{setPerson(v=>({...v,[k]:e.target.value}));setConfirmed(false)}}/></label>)}
 {mode==='create'&&role==='COMPANY'&&<><p>Renseignez les informations officielles du dossier. Les scans seront déposés par le responsable après activation.</p>{dossierGroups.map(({title,Icon,fields})=><section className="invitation-group" key={title}><h3><Icon size={19}/> {title}</h3>{fields.map(([key,label,max])=><label key={key}>{label}<input required={!optionalDossierFields.has(key)} maxLength={max} type={key==='business_email'?'email':key==='business_phone'?'tel':'text'} value={details[key]||''} disabled={busy||key==='country'} onChange={e=>{setDetails(v=>({...v,[key]:e.target.value}));setConfirmed(false)}}/></label>)}</section>)}</>}
 <label>Motif administratif<textarea required minLength={5} maxLength={300} value={reason} disabled={busy} onChange={e=>{setReason(e.target.value);setConfirmed(false)}}/></label>
 <label className="invitation-check"><input type="checkbox" required checked={confirmed} disabled={busy} onChange={e=>setConfirmed(e.target.checked)}/> Je confirme avoir contrôlé la demande du titulaire et l’exactitude des informations renseignées.</label>
 {mode==='reissue'&&<small>Le précédent code sera immédiatement invalidé. Seuls les comptes invités non activés sont concernés.</small>}
 {error&&<p role="alert" className="auth-error">{error}</p>}
 <div className="invitation-buttons"><button type="button" className="outline" disabled={busy} onClick={()=>open('closed')}>Annuler</button><button className="primary" disabled={busy||!confirmed||reason.trim().length<5}><ShieldCheck size={17}/> {busy?'Enregistrement…':'Générer l’invitation'}</button></div>
 </form>}
 </section>
}
