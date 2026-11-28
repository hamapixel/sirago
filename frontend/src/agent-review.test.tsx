import {it,expect} from 'vitest';
import {renderToStaticMarkup} from 'react-dom/server';
import {AgentDocuments,AgentAdminReview} from './AgentReview';
import type {Agent} from './CompanyAgents';
const agent:Agent={id:4,first_name:'Awa',last_name:'Test',phone:'+22370000002',email:'',role:'CLERK',active:true,matricule:'SRG-AG-00000004',station_city:'Bamako',station_name:'Gare A',hired_on:'2024-01-01',identity_checked_at:null,identity_checked_by:null,created_at:'2026-11-28',last_login:null,review_status:'PENDING',review_revision:1,documents:['ID_FRONT']};
it('displays private owner upload and admin download routes without exposing document content',()=>{
 const owner=renderToStaticMarkup(<AgentDocuments agent={agent} onChanged={()=>{}}/>);
 const admin=renderToStaticMarkup(<AgentDocuments agent={agent} companyId={7}/>);
 expect(owner).toContain('/api/v1/auth/company/agents/4/documents/ID_FRONT/');
 expect(admin).toContain('/api/v1/auth/supervision/companies/7/agents/4/documents/ID_FRONT/');
 expect(owner).toContain('type="file"');
 expect(admin).not.toContain('type="file"');
});
it('suspended agents cannot upload documents and must be reopened by supervision',()=>{
 const suspended={...agent,review_status:'SUSPENDED'};
 expect(renderToStaticMarkup(<AgentDocuments agent={suspended}/>)).not.toContain('type="file"');
 const html=renderToStaticMarkup(<AgentAdminReview agent={suspended} companyId={7} onChanged={()=>{}}/>);
 expect(html).toContain('Rouvrir pour corrections');
 expect(html).toContain('Lever la suspension après contrôle');
 expect(html).not.toContain('Suspendre l’agent');
});
