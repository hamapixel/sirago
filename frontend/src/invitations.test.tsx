import {it,expect} from 'vitest';
import {renderToStaticMarkup} from 'react-dom/server';
import AdminInvitation from './AdminInvitation';
import InvitationActivation from './InvitationActivation';

it('propose la création assistée des deux types de compte et le renouvellement',()=>{
 for(const [role,label] of [['COMPANY','Créer une compagnie'],['TRAVELER','Créer un voyageur']] as const){
  const html=renderToStaticMarkup(<AdminInvitation role={role} onSaved={()=>{}}/>);
  expect(html).toContain(label);
  expect(html).toContain('Renouveler une invitation');
  expect(html).toContain('Le titulaire définit lui-même son mot de passe.');
  expect(html).not.toContain('type="password"');
 }
});
it('demande au titulaire son code et son propre mot de passe',()=>{
 const html=renderToStaticMarkup(<InvitationActivation/>);
 for(const label of ['Activer mon invitation','Code d’activation','Nouveau mot de passe','Confirmer le mot de passe','Activer mon compte'])expect(html).toContain(label);
 expect(html.match(/autoComplete="new-password"/g)?.length).toBe(2);
 expect(html).toMatch(/<button[^>]*disabled/);
});
