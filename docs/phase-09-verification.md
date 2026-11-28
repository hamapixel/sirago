# Phase 09 — Vérification des entreprises et des identités

## 09A — Socle KYB (candidat de développement)

- Dossier administratif privé, indépendant des informations publiques.
- Accès propriétaire uniquement, lecture et demande de correction réservées au superadministrateur authentifié avec MFA.
- Brouillon, soumission verrouillée, correction motivée, versionnement optimiste.
- Notification générique à l'administration à la soumission, notification au responsable à la demande de correction.
- Activation d'une compagnie PENDING interdite tant que le dossier n'est pas VERIFIED. Aucun endpoint ne peut encore attribuer VERIFIED au dossier : cette opération sera livrée avec 09B.
- Les compagnies déjà VERIFIED conservent leur état historique. Le traitement de leur régularisation doit être décidé avant déploiement commercial.
- Les champs de contact sont déclaratifs, non vérifiés par OTP. Les données administratives sont dans PostgreSQL ; le chiffrement au repos, la rétention et les sauvegardes doivent être validés avant la production.
- La migration 0012 crée une table, sans modifier les anciens dossiers ou comptes.

## Étapes restantes (non livrées)

09B : dépôt privé des justificatifs, contrôle du contenu, stockage chiffré, revue documentaire, décision auditable et cohérence des données publiques approuvées.
09C : fiche individuelle des agents, affectations et permissions par gare.
09D : création administrative et invitations à usage unique pour les comptes compagnie et voyageur.
09E : MFA obligatoire des responsables, révocation des sessions et contrôles d'accès.
09F : notifications administratives et journal d'audit étendus.
09G : recette, tests d'isolation, de concurrence et de sécurité.
09H : fusion après validation de l'ensemble.

Ne pas déployer cette branche en production tant que la phase 09 n'est pas achevée. Utiliser uniquement des données fictives pour la recette.
