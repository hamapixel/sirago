import {it,expect} from 'vitest';
import {renderToStaticMarkup} from 'react-dom/server';
import CompanyProfile from './CompanyProfile';
import {DossierSummary,DocumentList,type CompanyDossierData} from './CompanyDossier';
import {choices} from './AdminOperations';
import {AgentDetails,type Agent} from './CompanyAgents';
import type {Account} from './auth-api';
const account:Account={first_name:'Awa',last_name:'Test',phone:null,email:'test@example.com',role:'COMPANY',company:{name:'Transport Test',status:'VERIFIED',city:'Bamako'}};
it('affiche le profil professionnel et distingue les fonctions à venir',()=>{const html=renderToStaticMarkup(<CompanyProfile account={account} onUpdated={()=>{}} onLogout={()=>{}}/>);for(const v of ['Transport Test','Compagnie vérifiée','Informations de la compagnie','Informations du responsable','Sécurité du compte','Agents de la compagnie','Réservations et embarquements','Déconnexion'])expect(html).toContain(v)});

it('rend le dossier accessible depuis le profil compagnie',()=>{
 const html=renderToStaticMarkup(<CompanyProfile account={account} onUpdated={()=>{}} onLogout={()=>{}}/>);
 expect(html).toContain('Dossier administratif');
});
it('affiche les champs du dossier et bloque l’activation sans vérification documentaire',()=>{
 const dossier:CompanyDossierData={status:'SUBMITTED',revision:2,details:{legal_name:'Entreprise Test',nif:'NIF-TEST',address:'Siège test'},correction_reason:'',submitted_at:null,company_status:'PENDING'};
 const html=renderToStaticMarkup(<DossierSummary dossier={dossier}/>);
 for(const label of ['Entreprise Test','NIF-TEST','RCCM','Siège test','Responsable légal'])expect(html).toContain(label);
 const actions=choices('companies',{id:1,created_at:'',status:'PENDING',dossier});
 expect(actions).toContain('KYB_CORRECT');
 expect(actions).not.toContain('VERIFIED');
});

it('affiche les liens privés des justificatifs et la validation seulement pour un dossier complet',()=>{
 const dossier:CompanyDossierData={status:'SUBMITTED',revision:8,details:{},correction_reason:'',submitted_at:null,company_status:'PENDING',documents:[{kind:'RCCM',updated_at:'2026-11-28T12:00:00Z'}],documents_complete:false};
 const owner=renderToStaticMarkup(<DocumentList dossier={dossier}/>);
 const admin=renderToStaticMarkup(<DocumentList dossier={dossier} companyId={42}/>);
 expect(owner).toContain('/api/v1/auth/company/dossier/documents/RCCM/');
 expect(admin).toContain('/api/v1/auth/supervision/companies/42/dossier/documents/RCCM/');
 expect(admin).toContain('Non déposé · obligatoire');
 expect(choices('companies',{id:42,created_at:'',status:'PENDING',dossier})).not.toContain('KYB_APPROVE');
 expect(choices('companies',{id:42,created_at:'',status:'PENDING',dossier:{...dossier,documents_complete:true}})).toContain('KYB_APPROVE');
});

it('présente le matricule, la gare et le contrôle déclaré sans prétendre à une vérification indépendante',()=>{
 const a:Agent={id:1,matricule:'SRG-AG-00000001',first_name:'Awa',last_name:'Test',phone:'+22370000000',email:'',role:'CLERK',active:true,station_city:'Bamako',station_name:'Gare A',hired_on:'2025-01-01',identity_checked_at:'2026-11-28T12:00:00Z',identity_checked_by:'Responsable Test',created_at:'2026-11-28T12:00:00Z',last_login:null};
 const html=renderToStaticMarkup(<AgentDetails agent={a}/>);
 for(const value of ['SRG-AG-00000001','Bamako · Gare A','2025-01-01','Attesté par Responsable Test','Jamais'])expect(html).toContain(value);
 expect(renderToStaticMarkup(<AgentDetails agent={{...a,station_name:'',identity_checked_at:null}}/>)).toContain('À régulariser');
});
