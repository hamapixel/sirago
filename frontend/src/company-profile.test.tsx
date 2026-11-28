import {it,expect} from 'vitest';
import {renderToStaticMarkup} from 'react-dom/server';
import CompanyProfile from './CompanyProfile';
import {DossierSummary,type CompanyDossierData} from './CompanyDossier';
import {choices} from './AdminOperations';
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
